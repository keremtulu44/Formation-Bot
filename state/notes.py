# -*- coding: utf-8 -*-
"""Beklenti notları defteri — sembol + giriş tarihi + ufuk + hatırlatma.

Neden ayrı modül: not bir ALARMA değil, kullanıcının kendi beklentisine bağlıdır.
Kayıt (stock, tf, stable_id) taşımaz; yalnız sembol, giriş zamanı/fiyatı, ufuk ve
hatırlatma zamanı tutar. Dosya atomik yazılır; Supabase aynası `state/persistence.py`
üzerinden yapılır (Render'da kalıcı disk yoktur, ayna ŞARTTIR).
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from config import DATA_DIR, ISTANBUL_TZ

logger = logging.getLogger(__name__)

NOTLAR_DOSYA = "beklenti_notlari.json"
NOTLAR_SURUM = 1
# Uzak ayna tek satır JSONB'dir: her yazımda tüm defter gider. Açık notlar hiç
# silinmez; kapanmışlardan yalnız en yeni SAKLAMA_ADET kadarı tutulur.
SAKLAMA_ADET = 200

DURUM_ACIK = "acik"
DURUM_OLDU = "oldu"
DURUM_OLMADI = "olmadi"
DURUM_SURESI_DOLDU = "suresi_doldu"
DURUMLAR = (DURUM_ACIK, DURUM_OLDU, DURUM_OLMADI, DURUM_SURESI_DOLDU)
ACIK_DURUMLAR = (DURUM_ACIK, DURUM_SURESI_DOLDU)


def _simdi() -> str:
    return datetime.now(ISTANBUL_TZ).isoformat()


class NotDefteri:
    """Tek dosyalık, kilitli, atomik yazılan not defteri."""

    def __init__(self, data_dir: Optional[str] = None, dosya: Optional[str] = None):
        self._kilit = threading.RLock()
        self._dizin = data_dir or DATA_DIR
        self._dosya = dosya or NOTLAR_DOSYA
        self._kayitlar: Dict[int, dict] = {}
        self._son_id = 0
        self.yukle()

    # ------------------------------------------------------------------ yol
    @property
    def yol(self) -> str:
        return os.path.join(self._dizin, self._dosya)

    # --------------------------------------------------------------- okuma
    def yukle(self) -> int:
        """Yerel dosyayı okur. Bozuk/eksik dosyada 0 döner (exception yok)."""
        with self._kilit:
            try:
                with open(self.yol, "r", encoding="utf-8") as fh:
                    veri = json.load(fh)
            except (FileNotFoundError, ValueError, OSError) as exc:
                logger.debug("Not defteri okunamadı (%s): %s", self.yol, exc)
                return 0
            return self._uygula(veri)

    def _uygula(self, veri: Any) -> int:
        eklenen, _ = self._uygula_detay(veri)
        return eklenen

    def _uygula_detay(self, veri: Any) -> tuple[int, bool]:
        if not isinstance(veri, dict):
            return 0, False
        kayitlar = veri.get("kayitlar")
        if not isinstance(kayitlar, list):
            return 0, False
        eklenen = 0
        degisti = False
        for ham in kayitlar:
            if not isinstance(ham, dict):
                continue
            try:
                kimlik = int(ham.get("id"))
            except (TypeError, ValueError):
                continue
            onceki = self._kayitlar.get(kimlik)
            # Aynı kimlik iki yerde varsa en yeni güncelleme kazanır.
            yeni_ts = str(ham.get("guncelleme") or "")
            eski_ts = str(onceki.get("guncelleme") or "") if onceki is not None else ""
            if onceki is None or yeni_ts >= eski_ts:
                yeni_kayit = dict(ham)
                if onceki is None:
                    eklenen += 1
                    degisti = True
                elif yeni_kayit != onceki:
                    degisti = True
                self._kayitlar[kimlik] = yeni_kayit
            self._son_id = max(self._son_id, kimlik)
        try:
            eski_son = self._son_id
            self._son_id = max(self._son_id, int(veri.get("son_id") or 0))
            if self._son_id != eski_son:
                degisti = True
        except (TypeError, ValueError):
            pass
        return eklenen, degisti

    def kaydet(self) -> bool:
        with self._kilit:
            gecici = self.yol + ".tmp"
            try:
                os.makedirs(self._dizin, exist_ok=True)
                with open(gecici, "w", encoding="utf-8") as fh:
                    json.dump(self.snapshot(), fh, ensure_ascii=False, indent=1)
                os.replace(gecici, self.yol)
                return True
            except OSError as exc:
                logger.debug("Not defteri yazılamadı (%s): %s", self.yol, exc)
                return False

    # --------------------------------------------------------------- yazma
    def ekle(self, *, sembol: str, metin: str, giris_zamani: str,
             giris_fiyati: Optional[float] = None, ufuk_islem_gunu: int = 3,
             bitis_tarihi: str = "", hatirlatma_zamani: str = "",
             ai_ozet: str = "", simdi: Optional[str] = None) -> dict:
        with self._kilit:
            self._son_id += 1
            an = simdi or _simdi()
            kayit = {
                "id": self._son_id,
                "sembol": str(sembol or "").strip().upper(),
                "metin": str(metin or "").strip(),
                "giris_zamani": str(giris_zamani or an),
                "giris_fiyati": giris_fiyati,
                "ufuk_islem_gunu": int(ufuk_islem_gunu or 1),
                "bitis_tarihi": str(bitis_tarihi or ""),
                "hatirlatma_zamani": str(hatirlatma_zamani or ""),
                "durum": DURUM_ACIK,
                "ai_ozet": str(ai_ozet or ""),
                "hatirlatildi": False,
                "sonuc_zamani": "",
                "sonuc_fiyati": None,
                "ai_sonuc": "",
                "olusturma": an,
                "guncelleme": an,
            }
            self._kayitlar[self._son_id] = kayit
            self.buda()
            self.kaydet()
            return dict(kayit)

    def getir(self, kimlik: Any) -> Optional[dict]:
        with self._kilit:
            try:
                return dict(self._kayitlar[int(kimlik)])
            except (KeyError, TypeError, ValueError):
                return None

    def guncelle(self, kimlik: Any, **alanlar: Any) -> Optional[dict]:
        with self._kilit:
            try:
                kayit = self._kayitlar[int(kimlik)]
            except (KeyError, TypeError, ValueError):
                return None
            for ad, deger in alanlar.items():
                if ad in kayit and ad not in ("id", "olusturma"):
                    kayit[ad] = deger
            kayit["guncelleme"] = _simdi()
            self.kaydet()
            return dict(kayit)

    def sil(self, kimlik: Any) -> bool:
        with self._kilit:
            try:
                del self._kayitlar[int(kimlik)]
            except (KeyError, TypeError, ValueError):
                return False
            self.kaydet()
            return True

    def buda(self, saklama_adet: int = SAKLAMA_ADET) -> int:
        """Kapanmış eski kayıtları siler; açık kayıtlara DOKUNMAZ. Silinen sayısı."""
        with self._kilit:
            sinir = max(1, int(saklama_adet or SAKLAMA_ADET))
            kapanmis = [k for k in sorted(self._kayitlar)
                        if self._kayitlar[k].get("durum") not in ACIK_DURUMLAR]
            silinecek = kapanmis[:-sinir] if len(kapanmis) > sinir else []
            for kimlik in silinecek:
                del self._kayitlar[kimlik]
            return len(silinecek)

    # --------------------------------------------------------------- sorgu
    def kayitlar(self) -> List[dict]:
        with self._kilit:
            return [dict(self._kayitlar[k]) for k in sorted(self._kayitlar)]

    def aciklar(self) -> List[dict]:
        return [k for k in self.kayitlar() if k.get("durum") in ACIK_DURUMLAR]

    def boyut(self) -> int:
        with self._kilit:
            return len(self._kayitlar)

    # --------------------------------------------------------------- ayna
    def snapshot(self) -> dict:
        with self._kilit:
            return {
                "surum": NOTLAR_SURUM,
                "son_id": self._son_id,
                "kayitlar": [dict(self._kayitlar[k]) for k in sorted(self._kayitlar)],
            }

    def birlestir(self, veri: Any) -> int:
        """Uzak aynayı yerelle birleştirir; eklenen kayıt sayısını döner."""
        with self._kilit:
            eklenen, degisti = self._uygula_detay(veri)
            if degisti:
                self.kaydet()
            return eklenen
