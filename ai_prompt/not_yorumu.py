# -*- coding: utf-8 -*-
"""Beklenti notu için kısa AI yanıtları: giriş özeti, sonuç kararı, haftalık ders.

AI burada grafik ANLATMAZ; kullanıcının kendi beklentisini veriyle karşılaştırır
veya sonuçlandırır. Üç kural her yanıtta geçerlidir:
  * en fazla 2 cümle ve 40 kelime (doğrulama katmanı zorlar; aşarsa yanıt YOK),
  * al/sat/tut, hedef fiyat, stop, kesin yön yok (mevcut yasak desenler),
  * veride olmayan seviye/haber/neden uydurma; dayanak veride yoksa "verim yok" denir
    ve eldeki tek gerçek olan fiyat hareketi söylenir.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Optional, Tuple

from .commentary import (
    _DISCLAIMER_RE,
    _FORBIDDEN_DIRECTIVE_RE,
    _LITERARY_FLUFF_RE,
    _MARKDOWN_TABLE_RE,
    _RAW_ENUM_OR_JARGON_RE,
    _WORD_RE,
)

logger = logging.getLogger(__name__)

MAX_CUMLE = 2
MAX_KELIME = 40

_GIRIS_SISTEM = """BIST beklenti notu danışmanısın. Kullanıcı bir hisse için beklenti yazdı; görevin notu VERİYLE karşılaştırmak.
KURALLAR
- En fazla 2 cümle ve 40 kelime. Başlık, madde imi, tablo, selam yok.
- Yorumu yargılama; al/sat/tut deme, hedef fiyat ve stop yazma.
- Notun dayanağı veride varsa karşılaştır ve "Veri:" ile başla.
- Dayanak veride yoksa (haber, akış, sezgi) açıkça "Bu konuda verim yok." de; ardından fiyat hareketini söyle (giriş fiyatı → şimdi) ve yönle karşılaştır.
- Veride olmayan seviye, haber veya neden uydurma."""

_SONUC_SISTEM = """BIST beklenti notu hakemisin. Kullanıcının beklentisinin gerçekleşip gerçekleşmediğini verilere göre kararlaştır.
KURALLAR
- İlk kelime yalnız "Oldu:" veya "Olmadı:" olsun; ardından en fazla 1 cümleyle nedenini yaz.
- Toplam en fazla 2 cümle ve 40 kelime. Al/sat/tut, hedef fiyat, stop yok.
- Karar veremiyorsan yalnız "Karar veremedim:" ile başla ve nedenini tek cümleyle yaz.
- Veride olmayan seviye veya haber uydurma."""

_DERS_SISTEM = """Haftalık borsa istatistiklerini ve kullanıcının beklenti notlarını birlikte okuyup tek bir ders cümlesi yaz.
KURALLAR
- En fazla 2 cümle ve 40 kelime. Yalnız verilen sayıları kullan; sayı uydurma.
- Al/sat/tut, hedef fiyat, stop yok; yatırım tavsiyesi verme."""

_YASAK_DESENLER = (
    _FORBIDDEN_DIRECTIVE_RE,
    _RAW_ENUM_OR_JARGON_RE,
    _LITERARY_FLUFF_RE,
    _DISCLAIMER_RE,
    _MARKDOWN_TABLE_RE,
)


def _cumlelere_bol(metin: str) -> list[str]:
    """Cümlelere ayırır; ondalık (`1.5x`) ve kısaltmalar bölünmez."""
    parcalar = re.split(r"(?<=[.!?…])\s+", metin.strip())
    return [p.strip() for p in parcalar if p.strip()]


def dogrula(metin: Any, *, max_cumle: int = MAX_CUMLE, max_kelime: int = MAX_KELIME) -> Optional[str]:
    """Metni tek satıra indirger; kurallara uymuyorsa None döner (kısaltma YAPILMAZ)."""
    if not isinstance(metin, str):
        return None
    duz = re.sub(r"\s+", " ", metin).strip()
    duz = re.sub(r"\*\*|__|`", "", duz)          # kalın/italik/kod işaretleri
    duz = duz.strip("*_#>-• ").strip()
    if not duz:
        return None
    if len(_cumlelere_bol(duz)) > max(1, int(max_cumle)):
        return None
    if len(_WORD_RE.findall(duz)) > max(1, int(max_kelime)):
        return None
    for desen in _YASAK_DESENLER:
        if desen.search(duz):
            return None
    return duz


def _varsayilan_router():
    try:
        from .service import get_shared_live_router

        return get_shared_live_router()
    except Exception as exc:  # noqa: BLE001 - router kurulamazsa yanıt yok
        logger.debug("Not AI router kurulamadı: %s", exc)
        return None


def _sor(sistem: str, kullanici: str, *, router: Any = None, toplam_sn: float = 45.0,
         saglayici_sn: float = 30.0) -> Optional[str]:
    """Tek bir kısa AI çağrısı; ham metni döner (doğrulama çağıran tarafta)."""
    aktif = router if router is not None else _varsayilan_router()
    if aktif is None or not getattr(aktif, "providers", None):
        return None
    try:
        cevap = aktif.ask_bundle(
            {"system": sistem, "user": kullanici},
            parse_response=False,
            max_total_seconds=float(toplam_sn),
            max_wall_seconds_per_provider=float(saglayici_sn),
            read_timeout=float(saglayici_sn),
        )
    except Exception as exc:  # noqa: BLE001 - AI hatası notu bozmaz
        logger.warning("Not AI çağrısı başarısız: %s", exc)
        return None
    sonuc = cevap.get("result") if isinstance(cevap, dict) else None
    metin = getattr(sonuc, "text", None)
    if not (isinstance(cevap, dict) and cevap.get("ok")) or not metin:
        return None
    return str(metin)


def _fiyat(deger: Any) -> str:
    if deger is None:
        return "bilinmiyor"
    try:
        return f"{float(deger):.2f}".replace(".", ",")
    except (TypeError, ValueError):
        return "bilinmiyor"


def giris_ozeti(*, sembol: str, not_metni: str, kesit: str, giris_fiyati: Any = None,
                simdi_fiyati: Any = None, router: Any = None, toplam_sn: float = 45.0,
                saglayici_sn: float = 30.0) -> Optional[str]:
    """Giriş anında notu veriyle karşılaştıran en fazla 2 cümlelik özet."""
    kullanici = "\n".join([
        f"SEMBOL: {sembol}",
        f"GİRİŞ FİYATI: {_fiyat(giris_fiyati)}",
        f"ŞİMDİKİ FİYAT: {_fiyat(simdi_fiyati if simdi_fiyati is not None else giris_fiyati)}",
        f"BEKLENTİ NOTU: {not_metni}",
        "VERİ KESİTİ:",
        kesit or "(veri yok)",
    ])
    ham = _sor(_GIRIS_SISTEM, kullanici, router=router, toplam_sn=toplam_sn, saglayici_sn=saglayici_sn)
    return dogrula(ham) if ham else None


def sonuc_karari(*, sembol: str, not_metni: str, giris_fiyati: Any, simdi_fiyati: Any,
                 yol_metni: str, kesit: str = "", router: Any = None, toplam_sn: float = 45.0,
                 saglayici_sn: float = 30.0) -> Tuple[Optional[str], Optional[str]]:
    """Hatırlatma anında "oldu mu olmadı mı" kararı: `(durum, metin)`.

    `durum` ∈ {"oldu", "olmadi", None}; None = karar verilemedi (not açık kalır).
    """
    kullanici = "\n".join([
        f"SEMBOL: {sembol}",
        f"BEKLENTİ NOTU: {not_metni}",
        f"GİRİŞ FİYATI: {_fiyat(giris_fiyati)}",
        f"ŞİMDİKİ FİYAT: {_fiyat(simdi_fiyati)}",
        f"FİYAT YOLU: {yol_metni or 'yok'}",
        "VERİ KESİTİ:",
        kesit or "(veri yok)",
    ])
    ham = _sor(_SONUC_SISTEM, kullanici, router=router, toplam_sn=toplam_sn, saglayici_sn=saglayici_sn)
    metin = dogrula(ham) if ham else None
    if not metin:
        return None, None
    kucuk = metin.casefold()
    if kucuk.startswith("oldu:"):
        return "oldu", metin
    if kucuk.startswith("olmadı:") or kucuk.startswith("olmadi:"):
        return "olmadi", metin
    if kucuk.startswith("karar veremedim:"):
        return None, metin
    return None, None


def haftalik_ders(*, istatistik: str, not_ozeti: str, router: Any = None,
                  toplam_sn: float = 45.0, saglayici_sn: float = 30.0) -> Optional[str]:
    """Haftalık karnenin sonuna eklenen en fazla 2 cümlelik ders."""
    if not istatistik and not not_ozeti:
        return None
    kullanici = "\n".join([
        "HAFTALIK İSTATİSTİK:",
        istatistik or "(yok)",
        "KULLANICININ BEKLENTİ NOTLARI:",
        not_ozeti or "(yok)",
    ])
    ham = _sor(_DERS_SISTEM, kullanici, router=router, toplam_sn=toplam_sn, saglayici_sn=saglayici_sn)
    return dogrula(ham) if ham else None
