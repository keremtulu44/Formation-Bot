# -*- coding: utf-8 -*-
"""Kırılım sicili — "sonra ne oldu": teyitli kırılım ve retest için 3 barlık akıbet.

Saf hesap: ağ ve dosya yok. Ölçüm `karne.sinyal_sonucu` motorunu aynı argümanlarla
çağırır (matematik DEĞİŞMEZ); yalnız ufuk 3 bara sabitlenir ve seri, sinyalin KENDİ
zaman dilimine çevrilir (karne 2s/4s kayıtlarını 1s seride ölçer; burada 2s/4s
kovaları kullanılır, böylece "3 bar" gerçekten 3 sinyal barıdır).

Tanımlar (3 bar sonra):
  * iptal   : 3 bar içinde stop seviyesi (KARNE_STOP_ATR × ATR) dokunuldu.
  * korunan : stop yok VE 3. bar kapanışı hâlâ sinyal yönünde (son_pct > 0).
  * nötr    : stop yok ama kapanış yönün tersine döndü.
  * bekleyen: kayıttan sonra henüz bar yok (paydaya GİRMEZ, ayrı sayılır).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional

from config import ISTANBUL_TZ

VARSAYILAN_HAFTA = 4
VARSAYILAN_HORIZON = 3
_TF_KISA = {"1h": "1s", "2h": "2s", "4h": "4s", "1d": "1g"}


def _zaman(deger: Any) -> Optional[datetime]:
    if not deger:
        return None
    try:
        import pandas as pd

        ts = pd.Timestamp(deger)
        if ts.tzinfo is None:
            return ISTANBUL_TZ.localize(ts.to_pydatetime())
        return ts.tz_convert(ISTANBUL_TZ).to_pydatetime()
    except Exception:  # noqa: BLE001 - bozuk zaman kaydı ölçüm dışı kalır
        return None


def _seri_hazirla(saglayici: Callable[[str, str], Any], stock: str, tf: str):
    """Sinyalin kendi TF'inde seri: 1d için günlük, 2s/4s için 1s'ten kova."""
    try:
        seri = saglayici(stock, tf)
    except Exception:  # noqa: BLE001 - sağlayıcı hatası ölçümü düşürmesin
        return None
    if seri is None or len(seri) == 0:
        return None
    tf_norm = str(tf or "").strip().lower()
    if tf_norm in ("2h", "4h"):
        try:
            from data.replay import resample_ohlcv

            kova = resample_ohlcv(seri, tf_norm)
            return kova if len(kova) else None
        except Exception:  # noqa: BLE001 - kova kurulamazsa kayıt ölçülmez
            return None
    return seri


def _kategori(sonuc: dict) -> str:
    from karne import DURUM_BEKLIYOR, DURUM_STOP

    if sonuc.get("durum") == DURUM_BEKLIYOR:
        return "bekleyen"
    if sonuc.get("durum") == DURUM_STOP:
        return "iptal"
    return "korunan" if float(sonuc.get("son_pct") or 0) > 0 else "notr"


def _bos() -> dict:
    return {"n": 0, "korunan": 0, "iptal": 0, "notr": 0, "bekleyen": 0, "olculemedi": 0}


def _olc(kayit: dict, seri, now: datetime, horizon: int) -> Optional[dict]:
    from karne import sinyal_sonucu

    try:
        return sinyal_sonucu(kayit, seri, now=now, horizon=horizon)
    except Exception:  # noqa: BLE001 - ölçüm hatası kaydı atlar
        return None


def kirilim_sicili(kayitlar: Iterable[dict], saglayici: Callable[[str, str], Any], *,
                   now: Optional[datetime] = None, hafta: int = VARSAYILAN_HAFTA,
                   horizon: int = VARSAYILAN_HORIZON) -> Dict[str, Any]:
    """Son `hafta` haftanın teyitli kırılım ve retest kayıtlarının 3 barlık akıbeti."""
    from karne import atr_hesapla

    now = now or datetime.now(ISTANBUL_TZ)
    hafta = max(1, int(hafta or VARSAYILAN_HAFTA))
    horizon = max(1, int(horizon or VARSAYILAN_HORIZON))
    sinir = now - timedelta(weeks=hafta)
    kayitlar = [k for k in (kayitlar or []) if isinstance(k, dict)]

    def _pencere(k: dict) -> bool:
        z = _zaman(k.get("kayit_zaman")) or _zaman(k.get("bar_time"))
        return bool(z and z >= sinir)

    kirilimlar = [k for k in kayitlar if k.get("tip") == "kirilim" and _pencere(k)]
    # Retest olayları performans taşımaz; yön/ATR'yi bağlı kırılım kaydından alır.
    yon_kaynak: Dict[str, dict] = {}
    for k in kirilimlar:
        sid = k.get("stable_id")
        if sid and sid not in yon_kaynak:
            yon_kaynak[sid] = k
    retestler = [k for k in kayitlar
                 if k.get("tip") == "olay" and k.get("state") == "RETEST_BASARILI" and _pencere(k)]

    sonuc: Dict[str, Any] = {"teyitli": _bos(), "retest": _bos(), "hafta": hafta,
                             "horizon": horizon, "retest_baglantisiz": 0}

    def _ekle(grup: str, sonuc_kaydi: Optional[dict]) -> None:
        kova = sonuc[grup]
        if sonuc_kaydi is None:
            kova["olculemedi"] += 1
            return
        kat = _kategori(sonuc_kaydi)
        if kat == "bekleyen":
            kova["bekleyen"] += 1
            return
        kova["n"] += 1
        kova[kat] += 1

    for k in kirilimlar:
        seri = _seri_hazirla(saglayici, k.get("stock"), k.get("tf"))
        _ekle("teyitli", _olc(k, seri, now, horizon))

    for olay in retestler:
        kaynak = yon_kaynak.get(olay.get("stable_id"))
        yon = int((kaynak or {}).get("dir") or 0)
        if yon not in (1, -1):
            sonuc["retest_baglantisiz"] += 1
            continue
        seri = _seri_hazirla(saglayici, olay.get("stock"), olay.get("tf"))
        if seri is None:
            _ekle("retest", None)
            continue
        # Giriş = retest barının kapanışı (kırılım kaydıyla aynı sözleşme).
        try:
            import pandas as pd

            konum = seri.index.get_indexer([pd.Timestamp(olay.get("bar_time"))], method="nearest")[0]
            if konum < 0:
                _ekle("retest", None)
                continue
            giris = float(seri["close"].iloc[konum])
            bar_zamani = seri.index[konum]
        except Exception:  # noqa: BLE001 - konum bulunamazsa kayıt ölçülmez
            _ekle("retest", None)
            continue
        atr = (kaynak or {}).get("atr")
        try:
            atr = float(atr) if atr else atr_hesapla(seri)
        except Exception:  # noqa: BLE001
            atr = None
        sentetik = {
            "tip": "kirilim", "stock": olay.get("stock"), "tf": olay.get("tf"),
            "bar_time": bar_zamani, "entry": giris, "dir": yon, "atr": atr,
        }
        _ekle("retest", _olc(sentetik, seri, now, horizon))

    return sonuc


def _yuzde(adet: int, toplam: int) -> str:
    return f"%{round(adet * 100 / toplam)}" if toplam else "—"


def _satir(etiket: str, kova: dict) -> str:
    n = int(kova.get("n") or 0)
    if n <= 0:
        bekleyen = int(kova.get("bekleyen") or 0)
        if bekleyen:
            return f"{etiket}: {bekleyen} kayıt henüz ölçülmedi"
        return f"{etiket}: yeterli kayıt yok"
    parcalar = [
        f"korunan {_yuzde(kova['korunan'], n)}",
        f"iptal {_yuzde(kova['iptal'], n)}",
        f"nötr {_yuzde(kova['notr'], n)}",
    ]
    ek = ""
    if kova.get("bekleyen"):
        ek = f" · {kova['bekleyen']} bekliyor"
    return f"{etiket}: {n} kayıt · " + " · ".join(parcalar) + ek


def sicil_metni(istatistik: Optional[dict]) -> str:
    """İki satırlık sicil metni. Ölçülebilir kayıt yoksa boş döner."""
    if not isinstance(istatistik, dict):
        return ""
    teyitli, retest = istatistik.get("teyitli") or {}, istatistik.get("retest") or {}
    if int(teyitli.get("n") or 0) + int(retest.get("n") or 0) <= 0:
        return ""
    horizon = int(istatistik.get("horizon") or VARSAYILAN_HORIZON)
    hafta = int(istatistik.get("hafta") or VARSAYILAN_HAFTA)
    return "\n".join([
        f"📊 Sonra ne oldu (son {hafta} hafta · {horizon} bar)",
        _satir("Teyitli kırılım", teyitli),
        _satir("Retest başarılı", retest),
    ])


def sicil_ozeti(istatistik: Optional[dict]) -> str:
    """AI dersi için tek satırlık sayısal özet (uydurma olmasın diye yalnız sayı)."""
    if not isinstance(istatistik, dict):
        return ""
    satirlar: List[str] = []
    for etiket, anahtar in (("Teyitli kırılım", "teyitli"), ("Retest başarılı", "retest")):
        kova = istatistik.get(anahtar) or {}
        n = int(kova.get("n") or 0)
        if n <= 0:
            continue
        satirlar.append(
            f"{etiket}: {n} kayıt, korunan {kova.get('korunan')}, iptal {kova.get('iptal')}, "
            f"nötr {kova.get('notr')}, bekleyen {kova.get('bekleyen')}"
        )
    return " | ".join(satirlar)
