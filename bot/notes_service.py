# -*- coding: utf-8 -*-
"""Beklenti notu servisi — komutlar, hatırlatma, AI özeti ve sonuç kararı.

Sözleşme (docs/tasarim/BEKLENTI_NOTU.md):
  * Not bir ALARMA bağlı değildir: sembol + giriş tarihi/fiyatı + ufuk + hatırlatma.
  * AI'ya iki kez gider: (1) girişte notu veriyle karşılaştırır, (2) hatırlatma
    gününde "oldu mu olmadı mı" kararını verir. Başka tetik yok.
  * AI çalışmazsa not yine kaydedilir; hatırlatma düz metinle gider, not açık kalır.
  * Kayıt Supabase `bot_store` aynasına yazılır (Render'da kalıcı disk yoktur).
"""
from __future__ import annotations

import logging
import re
import threading
import time as _time
from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Any, Dict, List, Optional, Tuple

import config
from config import ISTANBUL_TZ
from state import notes as _notes
from state.notes import (
    ACIK_DURUMLAR,
    DURUM_ACIK,
    DURUM_OLDU,
    DURUM_OLMADI,
    DURUM_SURESI_DOLDU,
    NotDefteri,
)

logger = logging.getLogger(__name__)

AY_KISA = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
DURUM_TR = {
    DURUM_ACIK: "açık",
    DURUM_OLDU: "oldu",
    DURUM_OLMADI: "olmadı",
    DURUM_SURESI_DOLDU: "süresi doldu",
}
HATIRLATMA_SAATI = time(18, 45)
MAKS_UFUK_GUN = 60
MAKS_METIN = 300

_UFUK_DESEN = re.compile(
    r"(?i)(?:^|\s)(\d{1,3})\s*(işlem\s*günü|islem\s*gunu|işlem\s*gunu|islem\s*günü|gün|gun|hafta|ay)(?=\s|$)"
)
_AY_ADLARI = {
    "ocak": 1, "oca": 1, "şubat": 2, "subat": 2, "şub": 2, "sub": 2, "mart": 3, "mar": 3,
    "nisan": 4, "nis": 4, "mayıs": 5, "mayis": 5, "may": 5, "haziran": 6, "haz": 6,
    "temmuz": 7, "tem": 7, "ağustos": 8, "agustos": 8, "ağu": 8, "agu": 8,
    "eylül": 9, "eylul": 9, "eyl": 9, "ekim": 10, "eki": 10, "kasım": 11, "kasim": 11, "kas": 11,
    "aralık": 12, "aralik": 12, "ara": 12,
}
# "15 Aralık", "15 Aralık'ta" (ek sonrası kesilir).
_TARIH_DESEN = re.compile(r"(?i)^(\d{1,2})\s+([a-zçğıöşü]+)(?:['’][a-zçğıöşü]*)?(?=\s|$)")
_SEVİYE_DESEN = re.compile(
    r"(?i)(\d+(?:[.,]\d+)?)\s*(?:TL|tl)?\s*(üstü|üzerinde|ustu|uzerinde|altı|altında|alti|altinda)(?=\s|$|[.,;])"
)
_TF_DESEN = re.compile(r"(?i)\b(1s|2s|4s|1g|1h|2h|4h|1d)\b")
_TF_NORM = {"1s": "1h", "2s": "2h", "4s": "4h", "1g": "1d", "1h": "1h", "2h": "2h", "4h": "4h", "1d": "1d"}
_USTU = {"üstü", "üzerinde", "ustu", "uzerinde"}

_DEFTER: Optional[NotDefteri] = None
_KILIT = threading.RLock()


# --------------------------------------------------------------------- defter
def defter_ayarla(defter: Optional[NotDefteri]) -> None:
    """Test/çağıran tarafı defteri değiştirir (None = sıfırla)."""
    global _DEFTER
    with _KILIT:
        _DEFTER = defter


def _defter() -> NotDefteri:
    global _DEFTER
    with _KILIT:
        if _DEFTER is None:
            _DEFTER = NotDefteri()
            try:
                # Yerel JSON constructor ile her zaman yüklenir; SIGTERM
                # sonrasında uzak aynadan yeni bir GET başlatılmaz.
                if not config.shutdown_requested():
                    _uzak_yukle(_DEFTER, _uzak_store())
            except Exception as exc:  # noqa: BLE001 - ayna sorunu notu engellemesin
                logger.debug("Not defteri uzak aynadan yüklenemedi: %s", exc)
        return _DEFTER


def _uzak_store() -> Any:
    """Not aynası için store: dar yazıcı (açıksa) ya da genel salt-okunur store.

    Render'da kalıcı disk yoktur; genel store salt okunur olduğu için notlar
    deploy'da silinir. `NOT_UZAK_YAZMA=1` iken yalnız not anahtarını yazan cephe
    kullanılır. Hiçbiri yoksa None döner ve notlar yerel dosyada kalır.
    """
    if config.shutdown_requested():
        return None
    try:
        import main as _pkg

        genel = getattr(_pkg, "_supabase_store_ref", None)
    except Exception:  # noqa: BLE001 - main yüklenemezse yerel çalış
        genel = None
    if getattr(config, "NOT_UZAK_YAZMA", True):
        try:
            from state.notes_mirror import not_yazici

            yazici = not_yazici()
            if yazici is not None:
                return yazici
        except Exception as exc:  # noqa: BLE001
            logger.debug("Not aynası alınamadı: %s", exc)
    return genel


def _uzak_yukle(defter: NotDefteri, store: Any) -> None:
    from state import persistence as _p

    eklenen = _p.not_defteri_yukle(defter, store)
    if eklenen:
        logger.info("Not defteri uzak aynadan birleştirildi: +%d kayıt", eklenen)


def _uzak_kaydet() -> None:
    try:
        from state import persistence as _p

        _p.not_defteri_kaydet(_defter(), _uzak_store())
    except Exception as exc:  # noqa: BLE001 - ayna yazılamazsa yerel kayıt geçerli
        logger.debug("Not defteri uzak aynaya yazılamadı: %s", exc)


# ------------------------------------------------------------------ biçimleme
def _tr(an: Optional[datetime]) -> str:
    if an is None:
        return "—"
    return f"{an.day:02d} {AY_KISA[an.month - 1]} {an.hour:02d}:{an.minute:02d}"


def _tr_tarih(gun: Optional[date]) -> str:
    if gun is None:
        return "—"
    return f"{gun.day:02d} {AY_KISA[gun.month - 1]}"


def _fiyat_tr(deger: Any) -> str:
    if deger is None:
        return "bilinmiyor"
    try:
        return f"{float(deger):.2f}".replace(".", ",")
    except (TypeError, ValueError):
        return "bilinmiyor"


def _yuzde_tr(ilk: Any, son: Any) -> str:
    try:
        ilk_f, son_f = float(ilk), float(son)
        if ilk_f <= 0:
            return ""
        return f"%{((son_f - ilk_f) / ilk_f * 100):+.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return ""


def _zaman(deger: Any) -> Optional[datetime]:
    if isinstance(deger, datetime):
        return deger.astimezone(ISTANBUL_TZ) if deger.tzinfo else ISTANBUL_TZ.localize(deger)
    if not deger:
        return None
    try:
        import pandas as pd

        ts = pd.Timestamp(deger)
        if ts.tzinfo is None:
            return ISTANBUL_TZ.localize(ts.to_pydatetime())
        return ts.tz_convert(ISTANBUL_TZ).to_pydatetime()
    except Exception:  # noqa: BLE001 - bozuk zaman kaydı
        return None


# --------------------------------------------------------------------- takvim
def _islem_gunu_mu(gun: date) -> bool:
    from data.replay import islem_gunu_mu

    return bool(islem_gunu_mu(ISTANBUL_TZ.localize(datetime.combine(gun, time(12, 0)))))


def _sonraki(gun: date) -> date:
    from data.replay import sonraki_islem_gunu

    return sonraki_islem_gunu(gun)


def bitis_tarihi_hesapla(now: datetime, islem_gunu: int) -> date:
    """Giriş gününden itibaren `islem_gunu` işlem günü sonrası (seans kapandıysa bugün sayılmaz)."""
    n = max(1, min(int(islem_gunu or 1), MAKS_UFUK_GUN))
    gun = now.date()
    if _islem_gunu_mu(gun) and now.hour < 18:
        gun = now.date()                      # seans sürüyor: bugün 1. gün
    else:
        gun = _sonraki(gun)                   # seans kapandı: 1. gün yarın
    for _ in range(n - 1):
        gun = _sonraki(gun)
    return gun


def _islem_gunu_sayisi(baslangic: date, bitis: date) -> int:
    sayi, gun = 0, baslangic
    while gun <= bitis and sayi < MAKS_UFUK_GUN:
        if _islem_gunu_mu(gun):
            sayi += 1
        gun += timedelta(days=1)
    return sayi


def ufuk_ayristir(metin: str, now: datetime) -> Tuple[int, str, str]:
    """Metinden ufku çıkarır: `(islem_gunu, kalan_metin, kaynak)`.

    Desteklenen biçimler: "3 gün", "2 hafta", "1 ay", "15 Aralık". Yoksa varsayılan.
    Geçmiş bir tarih verilirse ValueError.
    """
    ham = str(metin or "").strip()
    m = _UFUK_DESEN.search(ham)
    if m:
        adet = int(m.group(1))
        birim = re.sub(r"\s+", " ", m.group(2).casefold())
        if adet <= 0:
            raise ValueError("Süre pozitif olmalı.")
        if birim.startswith("hafta"):
            gun = adet * 5
        elif birim.startswith("ay"):
            gun = adet * 20
        else:
            gun = adet
        kalan = (ham[:m.start()] + " " + ham[m.end():]).strip()
        return max(1, min(gun, MAKS_UFUK_GUN)), kalan, f"{adet} {birim}"
    m = _TARIH_DESEN.match(ham)
    ay_key = m.group(2).replace("İ", "i").replace("I", "ı").lower() if m else ""
    if m and ay_key in _AY_ADLARI:
        ay_no = _AY_ADLARI[ay_key]
        gun_no = int(m.group(1))
        try:
            hedef = date(now.year, ay_no, gun_no)
        except ValueError:
            raise ValueError("Tarih geçersiz.") from None
        if hedef < now.date():
            try:
                hedef = date(now.year + 1, hedef.month, hedef.day)
            except ValueError:
                # 29 Şubat gibi artık yıl tarihi ertesi yılda yoksa en yakın artık yıla veya hata ver.
                raise ValueError("Tarih geçersiz (ertesi yıl artık yıl değil).") from None
        baslangic = now.date() if (_islem_gunu_mu(now.date()) and now.hour < 18) else _sonraki(now.date())
        gun = _islem_gunu_sayisi(baslangic, hedef)
        if gun <= 0:
            raise ValueError("Tarih bugünden sonra olmalı.")
        return gun, ham[m.end():].strip(), f"{hedef.day} {AY_KISA[hedef.month - 1]}"
    varsayilan = max(1, int(getattr(config, "NOT_VARSAYILAN_UFUK_GUN", 3)))
    return varsayilan, ham, f"varsayılan {varsayilan} gün"


# ---------------------------------------------------------------------- veri
def _son_fiyat(sembol: str, deque_manager: Any) -> Optional[float]:
    if deque_manager is None:
        return None
    for ad in ("to_dataframe", "to_gunluk_dataframe"):
        try:
            df = getattr(deque_manager, ad)(sembol)
            if df is not None and len(df):
                return float(df["close"].iloc[-1])
        except Exception:  # noqa: BLE001 - sonraki kaynağa geç
            continue
    return None


def _seri(sembol: str, tf: str, deque_manager: Any):
    """Sembolün TF serisi: 1d günlük; 2h/4h 1s'ten kova; 1h olduğu gibi."""
    if deque_manager is None:
        return None
    try:
        if tf == "1d":
            return deque_manager.to_gunluk_dataframe(sembol)
        df = deque_manager.to_dataframe(sembol)
        if df is None or len(df) == 0:
            return None
        if tf in ("2h", "4h"):
            from data.replay import resample_ohlcv

            kova = resample_ohlcv(df, tf)
            return kova if len(kova) else None
        return df
    except Exception as exc:  # noqa: BLE001 - veri hatası notu engellemez
        logger.debug("Not serisi alınamadı (%s %s): %s", sembol, tf, exc)
        return None


def _fiyat_yolu(sembol: str, giris: datetime, now: datetime, deque_manager: Any) -> Optional[dict]:
    """Girişten şimdiye fiyat yolu: ilk/son/en yüksek/en düşük ve günlük kapanışlar."""
    if deque_manager is None:
        return None
    try:
        import pandas as pd

        df = deque_manager.to_dataframe(sembol)
        if df is None or len(df) == 0:
            return None
        son = df[df.index > pd.Timestamp(giris)]
        if len(son) == 0:
            son = df.tail(1)
        kapanislar = [float(x) for x in son["close"].dropna()]
        if not kapanislar:
            return None
        gunluk: List[float] = []
        try:
            gun = deque_manager.to_gunluk_dataframe(sembol)
            if gun is not None and len(gun):
                gunluk = [float(x) for x in gun["close"].dropna().tail(6)]
        except Exception:  # noqa: BLE001 - günlük yoksa saatlik yeter
            gunluk = []
        return {
            "ilk": kapanislar[0],
            "simdi": kapanislar[-1],
            "yuksek": max(kapanislar),
            "dusuk": min(kapanislar),
            "adet": len(kapanislar),
            "gunluk": gunluk,
        }
    except Exception as exc:  # noqa: BLE001
        logger.debug("Fiyat yolu hesaplanamadı (%s): %s", sembol, exc)
        return None


def _yol_metni(giris_fiyati: Any, giris: datetime, yol: Optional[dict], now: datetime) -> str:
    parcalar = [f"giriş {_fiyat_tr(giris_fiyati)} ({_tr(giris)})"]
    if yol:
        parcalar.append(f"şimdi {_fiyat_tr(yol['simdi'])} ({_tr(now)})")
        parcalar.append(f"ara en yüksek {_fiyat_tr(yol['yuksek'])}, en düşük {_fiyat_tr(yol['dusuk'])}")
        if yol.get("gunluk"):
            parcalar.append("günlük kapanışlar: " + " · ".join(_fiyat_tr(x) for x in yol["gunluk"]))
    return "; ".join(parcalar)


def _kisa_kesit(df_1h: Any) -> str:
    """Domain paketi kurulamazsa yedek: son kapanışlar, ortalama, hacim oranı."""
    try:
        kapanis = df_1h["close"].dropna()
        hacim = df_1h["volume"].dropna()
        sonlar = " · ".join(_fiyat_tr(x) for x in kapanis.tail(5))
        ort = float(kapanis.tail(20).mean())
        oran = float(hacim.iloc[-1]) / float(hacim.tail(20).mean()) if float(hacim.tail(20).mean()) > 0 else 0.0
        return (f"Son kapanışlar: {sonlar}; 20 mum ortalaması {_fiyat_tr(ort)}; "
                f"son mum hacmi / 20 mum ortalaması: {oran:.1f}x")
    except Exception:  # noqa: BLE001
        return "(veri yok)"


def _kesit_metni(sembol: str, deque_manager: Any, now: datetime) -> str:
    """AI için veri kesiti: domain paketi (yapı, hacim, OB/FVG, stabil) varsa o, yoksa yedek."""
    if deque_manager is None:
        return "(veri yok)"
    try:
        df_1h = deque_manager.to_dataframe(sembol)
        df_1d = deque_manager.to_gunluk_dataframe(sembol)
    except Exception:  # noqa: BLE001
        return "(veri yok)"
    if df_1h is None or len(df_1h) < 5:
        return "(yeterli saatlik mum yok)"
    try:
        from ai_prompt.builder import build_from_frames
        from ai_prompt.compact import render_compact_prompt

        paket = build_from_frames(
            sembol, df_1h, as_of=now, main_tf="4h", daily=df_1d,
            research_mode="strict", source="beklenti notu", render_charts=False,
        )
        return _veri_kesiti(render_compact_prompt(paket, history_bars=20))
    except Exception as exc:  # noqa: BLE001 - paket kurulamazsa yedek kesit
        logger.debug("Not kesiti kurulamadı (%s): %s", sembol, exc)
        return _kisa_kesit(df_1h)


def _veri_kesiti(metin: str) -> str:
    """Kompakt istemin yalnız VERİ kısmı: başındaki yazım talimatı atılır.

    Kompakt istem "120–180 kelime, üç başlık" ister; not yanıtı ise en fazla 2
    cümledir. Talimat kısmı kalırsa model onu izleyip uzun yazar ve doğrulama
    katmanı yanıtı reddeder. Veri "GRAFİK VERİSİ" satırından başlar.
    """
    if not isinstance(metin, str):
        return ""
    konum = metin.find("GRAFİK VERİSİ")
    return metin[konum:].strip() if konum >= 0 else metin.strip()


# ------------------------------------------------------------------- koşullar
def seviye_kosulu(metin: str) -> Optional[Tuple[str, float, str]]:
    """Not metninden doğrulanabilir koşul: `(yon, seviye, tf)` ya da None.

    Yalnız açık yön kelimesi varsa çıkarılır ("312,40 üstü", "305 altı"). TF
    belirtilmemişse günlük kapanış varsayılır. Onay adımı YOKTUR; koşul sessizce
    kullanılır ve yalnız gerçekleştiğinde haber verilir.
    """
    m = _SEVİYE_DESEN.search(str(metin or ""))
    if not m:
        return None
    try:
        seviye = float(m.group(1).replace(",", "."))
    except (TypeError, ValueError):
        return None
    if seviye <= 0:
        return None
    yon = "ustu" if m.group(2).casefold() in _USTU else "alti"
    tfm = _TF_DESEN.search(str(metin or ""))
    tf = _TF_NORM.get(tfm.group(1).casefold(), "1d") if tfm else "1d"
    return yon, seviye, tf


def erken_kontrol(kayit: dict, now: datetime, deque_manager: Any) -> Optional[Tuple[str, float]]:
    """Seviye koşulu girişten sonra gerçekleştiyse `(zaman_metni, kapanış)` döner."""
    kosul = seviye_kosulu(kayit.get("metin", ""))
    if not kosul or deque_manager is None:
        return None
    yon, seviye, tf = kosul
    seri = _seri(kayit.get("sembol", ""), tf, deque_manager)
    if seri is None:
        return None
    try:
        import pandas as pd

        giris = pd.Timestamp(kayit.get("giris_zamani"))
        son = seri[seri.index > giris]
        for zaman, kapanis in son["close"].dropna().items():
            deger = float(kapanis)
            if (yon == "ustu" and deger > seviye) or (yon == "alti" and deger < seviye):
                return _tr(_zaman(zaman)), deger
    except Exception as exc:  # noqa: BLE001 - kontrol hatası notu bozmaz
        logger.debug("Erken kontrol yapılamadı (%s): %s", kayit.get("sembol"), exc)
    return None


# ------------------------------------------------------------------ komutlar
def _gecmis_ozeti(defter: NotDefteri, sembol: str, haric: int) -> str:
    oncekiler = [k for k in defter.kayitlar() if k.get("sembol") == sembol and k.get("id") != haric]
    if not oncekiler:
        return ""
    say = Counter(k.get("durum") for k in oncekiler)
    parcalar = [f"{len(oncekiler)} beklenti"]
    if say.get(DURUM_OLDU):
        parcalar.append(f"{say[DURUM_OLDU]}'i oldu")
    if say.get(DURUM_OLMADI):
        parcalar.append(f"{say[DURUM_OLMADI]}'i olmadı")
    return "Daha önce: " + ", ".join(parcalar) + "."


def not_olustur(arguman: str, *, now: Optional[datetime] = None, deque_manager: Any = None,
                router: Any = None) -> str:
    """`/not SEMBOL [süre] beklenti` — kaydeder ve AI özetini döner."""
    now = now or datetime.now(ISTANBUL_TZ)
    parcalar = str(arguman or "").split(maxsplit=1)
    if len(parcalar) < 2:
        return ("Kullanım: /not SEMBOL [süre] beklenti\n"
                "Örnek: /not THYAO 3 gün içinde 312,40 üstü kapanış bekliyorum")
    sembol = parcalar[0].strip().upper().lstrip("/")
    evren = {str(s).upper() for s in (getattr(config, "ACTIVE_STOCKS", None) or [])}
    if (not re.fullmatch(r"[A-Z0-9]{2,12}", sembol)
            or config.sembol_turu(sembol) != "hisse" or sembol not in evren):
        return f"⚠️ {sembol or '—'} tarama evrenindeki bir BIST hissesi değil."
    try:
        gun, kalan, _kaynak = ufuk_ayristir(parcalar[1], now)
    except ValueError as exc:
        return f"⚠️ {exc}"
    if len(kalan) < 3:
        return "⚠️ Beklenti metni çok kısa. Örnek: /not THYAO 3 gün içinde 312,40 üstü kapanış"
    metin = parcalar[1].strip()            # kullanıcının cümlesi TAM saklanır (ufuk ayrı alanda)
    if len(metin) > MAKS_METIN:
        return f"⚠️ Beklenti metni en fazla {MAKS_METIN} karakter olabilir."

    defter = _defter()
    maks = max(1, int(getattr(config, "NOT_MAKS_ACIK", 10)))
    if len(defter.aciklar()) >= maks:
        return (f"⚠️ En fazla {maks} açık not var. /notlar ile bak; "
                "/not_sonuc ya da /not_sil ile kapat.")
    bitis = bitis_tarihi_hesapla(now, gun)
    hatirlatma = ISTANBUL_TZ.localize(datetime.combine(bitis, HATIRLATMA_SAATI))
    fiyat = _son_fiyat(sembol, deque_manager)
    kayit = defter.ekle(
        sembol=sembol, metin=metin, giris_zamani=now.isoformat(), giris_fiyati=fiyat,
        ufuk_islem_gunu=gun, bitis_tarihi=bitis.isoformat(),
        hatirlatma_zamani=hatirlatma.isoformat(),
    )
    _uzak_kaydet()

    ai = ""
    if getattr(config, "NOT_AI", True):
        try:
            ai = ai_prompt_not_ozeti(
                sembol=sembol, metin=metin, now=now, deque_manager=deque_manager,
                giris_fiyati=fiyat, router=router,
            ) or ""
        except Exception as exc:  # noqa: BLE001 - AI hatası kaydı bozmaz
            logger.warning("Not AI özeti üretilemedi (%s): %s", sembol, exc)
            ai = ""
        if ai:
            defter.guncelle(kayit["id"], ai_ozet=ai)
            _uzak_kaydet()

    satirlar = [
        f"✍️ Kaydedildi · {sembol} · {_tr(now)} · hatırlatma {_tr(hatirlatma)} ({gun} işlem günü)",
        f"Giriş fiyatı: {_fiyat_tr(fiyat)}",
        f"Not: \"{metin}\"",
    ]
    if ai:
        satirlar.append(f"🤖 {ai}")
    elif getattr(config, "NOT_AI", True):
        satirlar.append("🤖 Veri özeti üretilemedi; not kaydedildi.")
    gecmis = _gecmis_ozeti(defter, sembol, kayit["id"])
    if gecmis:
        satirlar.append(gecmis)
    satirlar.append("📌 yatırım tavsiyesi değildir")
    return "\n".join(satirlar)


def ai_prompt_not_ozeti(*, sembol: str, metin: str, now: datetime, deque_manager: Any,
                        giris_fiyati: Any, router: Any = None) -> Optional[str]:
    """Giriş özetini üretir (kesit kurar ve AI'ya sorar)."""
    from ai_prompt.not_yorumu import giris_ozeti

    kesit = _kesit_metni(sembol, deque_manager, now)
    return giris_ozeti(
        sembol=sembol, not_metni=metin, kesit=kesit, giris_fiyati=giris_fiyati,
        simdi_fiyati=_son_fiyat(sembol, deque_manager) or giris_fiyati, router=router,
        toplam_sn=float(getattr(config, "NOT_AI_TOPLAM_SN", 45)),
        saglayici_sn=float(getattr(config, "NOT_AI_SAGLAYICI_SN", 30)),
    )


def notlari_listele() -> str:
    """`/notlar` — açık notlar ve son kapananlar."""
    kayitlar = _defter().kayitlar()
    if not kayitlar:
        return "✍️ Henüz beklenti notun yok.\nÖrnek: /not THYAO 3 gün içinde 312,40 üstü kapanış bekliyorum"
    acik = [k for k in kayitlar if k.get("durum") in ACIK_DURUMLAR]
    satirlar = [f"✍️ Beklenti notların ({len(acik)} açık)"]
    for k in reversed(kayitlar[-10:]):
        giris = _zaman(k.get("giris_zamani"))
        bitis = _zaman(k.get("bitis_tarihi"))
        satirlar.append(
            f"#{k['id']} {k['sembol']} · {_tr_tarih(giris.date() if giris else None)} → "
            f"{_tr_tarih(bitis.date() if bitis else None)} · {DURUM_TR.get(k.get('durum'), k.get('durum'))}"
        )
        satirlar.append(f"   \"{str(k.get('metin') or '')[:80]}\"")
    return "\n".join(satirlar)


def not_sonuc_ayarla(arguman: str, *, now: Optional[datetime] = None) -> str:
    """`/not_sonuc N oldu|olmadı` — AI kararını düzeltir ya da açık notu kapatır."""
    now = now or datetime.now(ISTANBUL_TZ)
    parcalar = str(arguman or "").split()
    if len(parcalar) < 2:
        return "Kullanım: /not_sonuc N oldu|olmadı"
    try:
        kimlik = int(parcalar[0].lstrip("#"))
    except ValueError:
        return "⚠️ Not numarası sayı olmalı. Örnek: /not_sonuc 3 olmadı"
    durum = {"oldu": DURUM_OLDU, "olmadı": DURUM_OLMADI, "olmadi": DURUM_OLMADI}.get(parcalar[1].casefold())
    if not durum:
        return "⚠️ Sonuç 'oldu' ya da 'olmadı' olmalı."
    defter = _defter()
    if not defter.getir(kimlik):
        return f"⚠️ #{kimlik} numaralı not yok."
    defter.guncelle(kimlik, durum=durum, sonuc_zamani=now.isoformat())
    _uzak_kaydet()
    return f"✍️ #{kimlik} notu '{DURUM_TR[durum]}' olarak işaretlendi."


def not_sil(arguman: str) -> str:
    """`/not_sil N` — notu tamamen siler."""
    parcalar = str(arguman or "").split()
    if not parcalar:
        return "Kullanım: /not_sil N"
    try:
        kimlik = int(parcalar[0].lstrip("#"))
    except ValueError:
        return "⚠️ Not numarası sayı olmalı. Örnek: /not_sil 3"
    if not _defter().sil(kimlik):
        return f"⚠️ #{kimlik} numaralı not yok."
    _uzak_kaydet()
    return f"🗑️ #{kimlik} numaralı not silindi."


# --------------------------------------------------------------- hatırlatma
def _hatirlatma_uret(kayit: dict, now: datetime, deque_manager: Any,
                     router: Any) -> Tuple[str, str, Optional[float], str]:
    """Hatırlatma mesajı, yeni durum, sonuç fiyatı ve AI metni."""
    sembol = kayit.get("sembol", "")
    giris = _zaman(kayit.get("giris_zamani")) or now
    yol = _fiyat_yolu(sembol, giris, now, deque_manager)
    simdi = yol["simdi"] if yol else _son_fiyat(sembol, deque_manager)
    satirlar = [
        f"⏰ Not hatırlatması · {sembol}",
        f"\"{kayit.get('metin', '')}\" ({_tr(giris)})",
    ]
    if yol:
        yuzde = _yuzde_tr(kayit.get("giris_fiyati"), simdi)
        satirlar.append(
            f"Fiyat: {_fiyat_tr(kayit.get('giris_fiyati'))} → {_fiyat_tr(simdi)}"
            + (f" ({yuzde})" if yuzde else "")
            + f" · ara en yüksek {_fiyat_tr(yol['yuksek'])} · en düşük {_fiyat_tr(yol['dusuk'])}"
        )
    else:
        satirlar.append("Fiyat verisi alınamadı.")

    durum, ai_metin = None, None
    if getattr(config, "NOT_AI", True):
        try:
            from ai_prompt.not_yorumu import sonuc_karari

            durum, ai_metin = sonuc_karari(
                sembol=sembol, not_metni=kayit.get("metin", ""),
                giris_fiyati=kayit.get("giris_fiyati"), simdi_fiyati=simdi,
                yol_metni=_yol_metni(kayit.get("giris_fiyati"), giris, yol, now),
                kesit=_kesit_metni(sembol, deque_manager, now), router=router,
                toplam_sn=float(getattr(config, "NOT_AI_TOPLAM_SN", 45)),
                saglayici_sn=float(getattr(config, "NOT_AI_SAGLAYICI_SN", 30)),
            )
        except Exception as exc:  # noqa: BLE001 - AI hatası notu açık bırakır
            logger.warning("Not sonuç kararı üretilemedi (%s): %s", sembol, exc)
    if ai_metin:
        satirlar.append(f"🤖 {ai_metin}")
    else:
        satirlar.append("🤖 AI kararı üretilemedi; not açık kaldı. "
                        "/not_sonuc N oldu|olmadı ile kapatabilirsin.")
    satirlar.append("📌 yatırım tavsiyesi değildir")
    yeni = {None: DURUM_SURESI_DOLDU, "oldu": DURUM_OLDU, "olmadi": DURUM_OLMADI}[durum]
    return "\n".join(satirlar), yeni, simdi, (ai_metin or "")


def gunluk_not_kontrolu(*, now: Optional[datetime] = None, deque_manager: Any = None,
                        router: Any = None, maks_sn: float = 150.0) -> List[str]:
    """18:45'te çağrılır: hatırlatması gelen ve koşulu erken tutan notları işler.

    Her not en fazla BİR kez mesaj üretir: durum değiştiği için tekrar çağrılarda
    listeden düşer. Gönderilecek mesajları döner (gönderim çağıran tarafta).
    `maks_sn` duvar saati bütçesidir: ana döngüyü AI çağrılarıyla kilitlememek
    için aşılınca kalan notlar bir sonraki çalıştırmaya bırakılır (açık kalırlar).
    """
    now = now or datetime.now(ISTANBUL_TZ)
    defter = _defter()
    mesajlar: List[str] = []
    degisti = False
    baslangic = _time.monotonic()
    for kayit in defter.aciklar():
        if _time.monotonic() - baslangic > float(maks_sn):
            logger.warning("Not kontrolü %.0f sn bütçesini aştı; kalan notlar "
                           "bir sonraki çalıştırmada işlenecek", maks_sn)
            break
        if kayit.get("durum") != DURUM_ACIK:
            continue                      # süresi dolmuş ama kapanmamış: kullanıcı bekliyor
        hatirlatma = _zaman(kayit.get("hatirlatma_zamani"))
        if hatirlatma is not None and now >= hatirlatma:
            metin, yeni, simdi, ai_metin = _hatirlatma_uret(kayit, now, deque_manager, router)
            defter.guncelle(kayit["id"], durum=yeni, hatirlatildi=True,
                            sonuc_zamani=now.isoformat(), sonuc_fiyati=simdi, ai_sonuc=ai_metin)
            mesajlar.append(metin)
            degisti = True
            continue
        erken = erken_kontrol(kayit, now, deque_manager)
        if erken:
            zaman_tr, kapanis = erken
            defter.guncelle(kayit["id"], durum=DURUM_OLDU, sonuc_zamani=now.isoformat(),
                            sonuc_fiyati=kapanis,
                            ai_sonuc=f"Koşul {zaman_tr} kapanışında sağlandı.")
            mesajlar.append("\n".join([
                f"⏰ Notun gerçekleşti · {kayit.get('sembol', '')}",
                f"\"{kayit.get('metin', '')}\"",
                f"Kapanış {_fiyat_tr(kapanis)} ({zaman_tr}) — koşul sağlandı.",
                "📌 yatırım tavsiyesi değildir",
            ]))
            degisti = True
    if degisti:
        _uzak_kaydet()
    return mesajlar


# --------------------------------------------------------------------- karne
def _son_yedi_gun(now: datetime) -> List[dict]:
    sinir = now - timedelta(days=7)
    return [k for k in _defter().kayitlar() if (_zaman(k.get("olusturma")) or now) >= sinir]


def haftalik_not_ozeti(now: Optional[datetime] = None) -> str:
    """Karnenin "Beklentilerin" bloğu (kayıt yoksa boş)."""
    now = now or datetime.now(ISTANBUL_TZ)
    kayitlar = _son_yedi_gun(now)
    if not kayitlar:
        return ""
    say = Counter(k.get("durum") for k in kayitlar)
    acik = say.get(DURUM_ACIK, 0) + say.get(DURUM_SURESI_DOLDU, 0)
    satirlar = [
        "✍️ Beklentilerin (son 7 gün)",
        f"{len(kayitlar)} kayıt · {say.get(DURUM_OLDU, 0)} oldu · "
        f"{say.get(DURUM_OLMADI, 0)} olmadı · {acik} açık",
    ]
    for k in kayitlar[-5:]:
        satirlar.append(f"#{k['id']} {k['sembol']} · {DURUM_TR.get(k.get('durum'), '—')} · "
                        f"\"{str(k.get('metin') or '')[:60]}\"")
    return "\n".join(satirlar)


def not_ozeti_metni(now: Optional[datetime] = None) -> str:
    """AI dersi için not dökümü (sayı uydurmasın diye yalnız kayıtlar)."""
    now = now or datetime.now(ISTANBUL_TZ)
    parcalar = []
    for k in _son_yedi_gun(now)[-8:]:
        parcalar.append(f"{k['sembol']}: \"{str(k.get('metin') or '')[:80]}\" → "
                        f"{DURUM_TR.get(k.get('durum'), '—')}")
    return " | ".join(parcalar)
