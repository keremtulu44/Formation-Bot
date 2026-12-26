"""Dış MCP istemcisi için salt-okunur veri aracı gövdeleri (2026-12-25).

Her araç JSON'a çevrilebilir bir sözlük döner. Veri yoksa ya da henüz
hazır değilse istisna fırlatmak yerine dürüst bir durum etiketi döner:

- ``var``: istenen veri mevcut.
- ``yok``: veri arandı, bulunamadı (kayıtlı formasyon yok, arşivde KAP yok...).
- ``hazir_degil``: bot açılışı / ilk tarama sürüyor; tekrar denenmeli.
- ``hata``: beklenmedik bir hata oluştu (yalnız hata tipi döner, ayrıntı logda).

Bu modüldeki hiçbir araç Telegram'a mesaj göndermez, tarama tetiklemez veya
diske yazmaz; işlemler ayrı `mcp_actions` modülündedir.
Erişimciler (`_canli_formasyonlar` vb.) testlerde yamalanabilir olsun diye
ayrı fonksiyonlardır; geç bağlama `_pkg` (main) üzerinden yapılır.
"""

from __future__ import annotations

import dataclasses
import enum
import logging
import math
import sys
from datetime import date, datetime
from typing import Any

import pandas as pd

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Erişimciler (geç bağlama + test yaması yüzeyi)
# ---------------------------------------------------------------------------

def _main():
    mod = sys.modules.get("main")
    if mod is None:  # pragma: no cover - normal akışta main önce yüklenir
        import main as mod
    return mod


def _canli_formasyonlar() -> list:
    kayitlar = _main()._live_state.formations()
    return list(kayitlar or [])


def _canli_durum() -> dict:
    durum = _main()._live_state.status()
    return dict(durum or {})


def _deque_yoneticisi():
    return getattr(_main(), "_deque_manager_ref", None)


def _notifier():
    return getattr(_main(), "_notifier_ref", None)


def _saglik_ozeti() -> dict:
    from bot.commands import _saglik_ozeti as saglik

    return saglik()


def _komut_cagir(ad: str, arguman: str) -> str:
    """Komut gövdesini metin olarak çağırır (salt okuma komutları).

    Bazı komutlar main namespace'ine yeniden dışa aktarılmaz
    (ör. `_komut_genislik`); önce main, sonra bot.commands denenir.
    """
    fn = getattr(_main(), ad, None)
    if fn is None:
        from bot import commands as _komutlar

        fn = getattr(_komutlar, ad)
    return str(fn(arguman))


# ---------------------------------------------------------------------------
# Küçük yardımcılar
# ---------------------------------------------------------------------------

def _json_safe(nesne: Any, derinlik: int = 0) -> Any:
    """Kayıt/paket yapılarını JSON'a güvenli biçime çevirir."""
    if nesne is None or isinstance(nesne, (str, int, bool)):
        return nesne
    if isinstance(nesne, float):
        return nesne if math.isfinite(nesne) else None
    if derinlik > 14:
        return "..."
    if isinstance(nesne, dict):
        return {str(k): _json_safe(v, derinlik + 1) for k, v in nesne.items()}
    if isinstance(nesne, (list, tuple)):
        return [_json_safe(v, derinlik + 1) for v in nesne]
    if isinstance(nesne, (set, frozenset)):
        return [_json_safe(v, derinlik + 1) for v in nesne]
    if isinstance(nesne, enum.Enum):
        return _json_safe(nesne.value, derinlik + 1)
    if dataclasses.is_dataclass(nesne) and not isinstance(nesne, type):
        return {alan.name: _json_safe(getattr(nesne, alan.name), derinlik + 1)
                for alan in dataclasses.fields(nesne)}
    if isinstance(nesne, (datetime, date)):
        return nesne.isoformat()
    item = getattr(nesne, "item", None)
    if callable(item):
        try:
            return _json_safe(item(), derinlik + 1)
        except (TypeError, ValueError):
            pass
    return str(nesne)


def _yok(aciklama: str, **ek: Any) -> dict:
    return {"durum": "yok", "aciklama": aciklama, **ek}


def _hazir_degil(aciklama: str, **ek: Any) -> dict:
    return {"durum": "hazir_degil", "aciklama": aciklama, **ek}


def _hata(arac: str, exc: Exception, aciklama: str) -> dict:
    logger.warning("MCP araci hata verdi (%s): %s", arac, type(exc).__name__)
    return {
        "durum": "hata",
        "arac": arac,
        "hata_tipi": type(exc).__name__,
        "aciklama": aciklama,
    }


def _sembol_dogrula(sembol: str | None) -> tuple[str, dict | None]:
    """Sembolü normalize eder; geçersizse hazır hata sözlüğü döner."""
    sym = str(sembol or "").strip().upper().replace(" ", "")
    if sym.endswith(".IS"):
        sym = sym[:-3]
    if not sym or not sym.isalnum() or len(sym) > 12:
        return "", {
            "durum": "hata",
            "hata_tipi": "gecersiz_sembol",
            "aciklama": "Geçerli bir BIST hisse kodu verin (ör. THYAO).",
        }
    return sym, None


_TF_ESLEME = {
    "1h": "1h", "1s": "1h", "saatlik": "1h",
    "2h": "2h", "2s": "2h",
    "4h": "4h", "4s": "4h",
    "1d": "1d", "1g": "1d", "gunluk": "1d", "günlük": "1d",
}


def _tf_normalize(timeframe: str | None) -> str | None:
    return _TF_ESLEME.get(str(timeframe or "").strip().lower())


def _kayit_kalite_deger(kayit: dict) -> float | None:
    """Kayıttaki kaliteyi doğrulanmış sayı olarak döndürür; yoksa None."""
    for anahtar in ("quality", "confidence_score", "kalite"):
        deger = kayit.get(anahtar)
        if isinstance(deger, (int, float)) and math.isfinite(float(deger)):
            return float(deger)
    return None


def _kayit_kalite(kayit: dict) -> float:
    """Filtre/sıralama için kaliteyi döndürür; kayıp değeri 0 sayar."""
    deger = _kayit_kalite_deger(kayit)
    return deger if deger is not None else 0.0


def _kayit_sembol(kayit: dict) -> str:
    return str(kayit.get("stock") or kayit.get("stock_name") or "").strip().upper()


def _kayit_tf(kayit: dict) -> str:
    return str(kayit.get("timeframe") or "").strip().lower()


def _kayit_durum(kayit: dict) -> str:
    deger = (kayit.get("state") or kayit.get("notification_state")
             or kayit.get("durum") or "")
    return str(deger).strip().upper()


def _formasyon_ozet(kayit: dict) -> dict:
    """Tek kaydın kompakt özeti: durum + kalite + sıkışma + simetri.

    Simetri ayrı bir alan değildir; motorun `slope_shape_score`'u
    (Simetrik Üçgen'de üst-alçalan + alt-yükselen eğim uyumu) ve
    `geometry_score`'u kalitenin içindedir. Kayıtta bu alt puanlar
    yoksa (eski tarama) alan `None` döner; uydurma yapılmaz.
    """
    def _al(anahtar):
        deger = kayit.get(anahtar)
        return _json_safe(deger) if deger is not None else None

    return {
        "sembol": _kayit_sembol(kayit) or None,
        "timeframe": _kayit_tf(kayit) or None,
        "pattern_name": _al("pattern_name"),
        "state": _kayit_durum(kayit) or None,
        # Kayıtta kalite yoksa 0 uydurulmaz; null olarak kalır.
        "quality": _kayit_kalite_deger(kayit),
        # Sıkışma: (başlangıç genişliği - güncel genişlik) / başlangıç.
        # Puanı profilin min_contraction eşiğine göre hesaplanır.
        "contraction": _al("contraction"),
        "contraction_score": _al("contraction_score"),
        # Simetri/geometri alt puanları (kalitenin girdileri).
        "slope_shape_score": _al("slope_shape_score"),
        "geometry_score": _al("geometry_score"),
        "touch_score": _al("touch_score"),
        "maturity_score": _al("maturity_score"),
        "upper_slope": _al("upper_slope"),
        "lower_slope": _al("lower_slope"),
        "start_width": _al("start_width"),
        "current_width": _al("current_width"),
        "progress": _al("progress"),
        "break_strength": _al("break_strength"),
        "break_dir": _al("break_dir"),
        "upper_touches": _al("upper_touches"),
        "lower_touches": _al("lower_touches"),
        "age_bars": _al("age_bars"),
        "mtf_destek": _al("mtf_destek"),
        "mtf_uyum": _al("mtf_uyum"),
        "critical_price": _al("critical_price"),
        "candle_close_price": _al("candle_close_price"),
        "bar_kapanis": _al("bar_kapanis"),
        "stable_id": _al("stable_id"),
    }


def _formasyon_bul(sembol: str, timeframe: str | None = None) -> tuple[dict | None, list, list]:
    """(tek kayıt | None, sembolün tüm kayıtları, hata kayıtları) döner."""
    kayitlar = _canli_formasyonlar()
    sembolunkiler = [k for k in kayitlar if _kayit_sembol(k) == sembol]
    if timeframe:
        for kayit in sembolunkiler:
            if _kayit_tf(kayit) == timeframe:
                return kayit, sembolunkiler, kayitlar
        return None, sembolunkiler, kayitlar
    if len(sembolunkiler) == 1:
        return sembolunkiler[0], sembolunkiler, kayitlar
    return None, sembolunkiler, kayitlar


def _as_of_coz(as_of: str | None) -> datetime:
    """ISO metni Istanbul saat dilimine çevirir; verilmezse şimdi döner."""
    if not as_of:
        return datetime.now(config.ISTANBUL_TZ)
    stamp = pd.Timestamp(str(as_of).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize(config.ISTANBUL_TZ)
    return stamp.to_pydatetime()


# ---------------------------------------------------------------------------
# Araçlar
# ---------------------------------------------------------------------------

def bot_status() -> dict:
    """Botun `/health` canlılık özetinin aynısı + bu MCP kapısının durumu."""
    try:
        ozet = _saglik_ozeti()
    except Exception as exc:  # noqa: BLE001 - araç çökmemeli
        return _hata("bot_status", exc, "Sağlık özeti alınamadı.")
    mcp_ozet = ozet.get("mcp", {}) if isinstance(ozet, dict) else {}
    return {
        "durum": "var",
        "saglik": _json_safe(ozet),
        "mcp": {
            "aktif": bool(mcp_ozet.get("aktif")),
            "yol": "/mcp",
            "mod": mcp_ozet.get("mod") or ("okuma_islem" if getattr(config, "MCP_ACTIONS_ENABLED", False) else "salt_okuma"),
            "islemler_aktif": bool(mcp_ozet.get("islemler_aktif", getattr(config, "MCP_ACTIONS_ENABLED", False))),
            "islem_isleri": mcp_ozet.get("islem_isleri", 0),
            "hedef": mcp_ozet.get("hedef"),
            "son_hata": mcp_ozet.get("son_hata"),
        },
    }


def scan_status() -> dict:
    """Son taramanın canlı durumu (LiveState.status)."""
    try:
        durum = _canli_durum()
    except Exception as exc:  # noqa: BLE001
        return _hata("scan_status", exc, "Tarama durumu okunamadı.")
    if not durum:
        return _hazir_degil(
            "Canlı tarama durumu henüz oluşmamış (bot açılışta olabilir).")
    return {"durum": "var", "tarama": _json_safe(durum)}


def get_universe() -> dict:
    """Taranan hisse evreni (ACTIVE_STOCKS)."""
    hisseler = [str(s).strip().upper() for s in (config.ACTIVE_STOCKS or [])]
    return {"durum": "var", "adet": len(hisseler), "hisseler": hisseler}


def list_formations(symbol: str | None = None, timeframe: str | None = None,
                    state: str | None = None, min_quality: float | None = None,
                    limit: int = 50, ozet: bool = False) -> dict:
    """Kayıtlı canlı formasyonları filtreleyerek listeler (kalite sırası).

    `limit` 1..500 (varsayılan 50; 50 hisse tek çağrıda alınır).
    `ozet=True` ise yalnız kompakt özet listesi döner (durum, kalite,
    sıkışma, simetri/geometri alt puanları, temaslar, kritik fiyat);
    aksi hâlde tam kayıtlar + özet birlikte döner.
    """
    try:
        kayitlar = _canli_formasyonlar()
    except Exception as exc:  # noqa: BLE001
        return _hata("list_formations", exc, "Formasyon listesi okunamadı.")
    filtreler: dict[str, Any] = {}
    if symbol:
        sym, hata = _sembol_dogrula(symbol)
        if hata:
            return hata
        filtreler["sembol"] = sym
        kayitlar = [k for k in kayitlar if _kayit_sembol(k) == sym]
    tf = None
    if timeframe:
        tf = _tf_normalize(timeframe)
        if tf is None:
            return _hata("list_formations", ValueError("gecersiz_tf"),
                         "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
        filtreler["timeframe"] = tf
        kayitlar = [k for k in kayitlar if _kayit_tf(k) == tf]
    if state:
        filtreler["state"] = str(state).strip().upper()
        kayitlar = [k for k in kayitlar
                    if _kayit_durum(k) == filtreler["state"]]
    if min_quality is not None:
        try:
            esik = float(min_quality)
        except (TypeError, ValueError):
            return _hata("list_formations", ValueError("gecersiz_kalite"),
                         "min_quality sayı olmalı.")
        filtreler["min_quality"] = esik
        kayitlar = [k for k in kayitlar if _kayit_kalite(k) >= esik]
    # Kalite sırası (büyükten küçüğe); eşitlikte sembol/TF ile sabit sıra.
    kayitlar = sorted(
        kayitlar,
        key=lambda k: (-_kayit_kalite(k), _kayit_sembol(k), _kayit_tf(k)))
    toplam = len(kayitlar)
    sinir = max(1, min(500, int(limit or 50)))
    if toplam == 0:
        return _yok(
            "Filtreye uyan kayıtlı formasyon yok. Tarama sürüyor olabilir; "
            "scan_status ile durumu kontrol edin.",
            adet=0, filtreler=filtreler)
    secilen = kayitlar[:sinir]
    sonuc: dict[str, Any] = {
        "durum": "var",
        "adet": toplam,
        "dönen": min(toplam, sinir),
        "filtreler": filtreler,
        "ozet": [_formasyon_ozet(k) for k in secilen],
    }
    if not ozet:
        sonuc["kayitlar"] = _json_safe(secilen)
    return sonuc


def get_formation(symbol: str, timeframe: str | None = None) -> dict:
    """Tek hissenin (ve istenirse tek TF'nin) kayıtlı formasyon ayrıntısı."""
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return hata
    tf = _tf_normalize(timeframe) if timeframe else None
    if timeframe and tf is None:
        return _hata("get_formation", ValueError("gecersiz_tf"),
                     "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    try:
        kayit, sembolunkiler, _tumu = _formasyon_bul(sym, tf)
    except Exception as exc:  # noqa: BLE001
        return _hata("get_formation", exc, "Formasyon kaydı okunamadı.")
    if not sembolunkiler:
        return _yok(
            f"{sym} için kayıtlı formasyon yok (son taramada aday çıkmadı "
            "ya da tarama bu hisseye henüz ulaşmadı).",
            sembol=sym)
    mevcut_tfler = sorted({_kayit_tf(k) for k in sembolunkiler})
    if kayit is None:
        if tf:
            return _yok(
                f"{sym} için {tf} kaydında formasyon yok.",
                sembol=sym, timeframe=tf, mevcut_tf=mevcut_tfler)
        return {
            "durum": "var",
            "sembol": sym,
            "aciklama": "Sembolün birden çok TF kaydı var; timeframe ile "
                        "tekini seçin veya kayitlar listesinden okuyun.",
            "mevcut_tf": mevcut_tfler,
            "kayitlar": _json_safe(sembolunkiler),
        }
    return {
        "durum": "var",
        "sembol": sym,
        "timeframe": _kayit_tf(kayit),
        "kayit": _json_safe(kayit),
    }


def get_card(symbol: str, timeframe: str, include_kap_hint: bool = True) -> dict:
    """Kayıtlı formasyonun sade B kartı metni (DM = public aynı motor).

    `include_kap_hint` açıksa kartın altına DM ipucundaki gibi tek satır
    KAP ipucu eklenir (olay zamanı = bar kapanışı).
    """
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return hata
    tf = _tf_normalize(timeframe)
    if tf is None:
        return _hata("get_card", ValueError("gecersiz_tf"),
                     "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    try:
        kayit, sembolunkiler, _tumu = _formasyon_bul(sym, tf)
    except Exception as exc:  # noqa: BLE001
        return _hata("get_card", exc, "Kart kaydı okunamadı.")
    if kayit is None:
        mevcut = sorted({_kayit_tf(k) for k in sembolunkiler})
        return _yok(
            f"{sym} {tf} için kart üretilecek kayıtlı formasyon yok.",
            sembol=sym, timeframe=tf, mevcut_tf=mevcut)
    notifier = _notifier()
    if notifier is None:
        return _hazir_degil(
            "Notifier henüz kurulmamış (bot açılışta olabilir).",
            sembol=sym, timeframe=tf, kayit=_json_safe(kayit))
    metin = None
    son_hata: Exception | None = None
    # Önce çevrilmiş aday: LiveState kaydı `stock` taşır, format_message
    # `stock_name` bekler; ham kayıt önce denenirse sembol "BILINMIYOR"
    # görünür (elle duman testinde yakalandı).
    donusmus = dict(kayit)
    donusmus["stock_name"] = _kayit_sembol(kayit)
    if donusmus.get("state") is None:
        donusmus["state"] = kayit.get("notification_state")
    adaylar = [donusmus, dict(kayit)]
    for aday in adaylar:
        try:
            metin = notifier.format_message(aday)
            if metin:
                break
        except Exception as exc:  # noqa: BLE001 - sonraki aday denenir
            son_hata = exc
    if not metin:
        return _hata("get_card", son_hata or ValueError("bos_kart"),
                     "Kayıt var ancak kart metni üretilemedi; ham kayıt eklendi.",
                     ) | {"kayit": _json_safe(kayit)}
    if include_kap_hint:
        try:
            from kap.runtime import kap_ipucu_ekle

            metin = kap_ipucu_ekle(
                metin, sym,
                kayit.get("bar_kapanis") or kayit.get("bar_time"))
        except Exception as exc:  # noqa: BLE001 - ipucu kartı bozmasın
            logger.debug("MCP kartında KAP ipucu atlandı (%s): %s",
                         sym, type(exc).__name__)
    return {"durum": "var", "sembol": sym, "timeframe": tf, "kart": metin}


def get_panel(argument: str | None = None) -> dict:
    """`/panel` metni (argüman: TF veya hisse filtresi, ör. "4h" / "THYAO")."""
    try:
        metin = _komut_cagir("_panel_raporu", str(argument or ""))
    except Exception as exc:  # noqa: BLE001
        return _hata("get_panel", exc, "Panel raporu üretilemedi.")
    return {"durum": "var", "panel": metin}


def _cerceve_sec(dm, sym: str, tf: str):
    """Deque önbelleğinden TF çerçevesini döner; yoksa (None, kaynak)."""
    hourly = dm.to_dataframe(sym)
    if hourly is None or getattr(hourly, "empty", True):
        return None, "yok"
    if tf == "1h":
        return hourly, str(hourly.attrs.get("veri_kaynagi", "bilinmiyor"))
    if tf == "1d":
        gunluk = None
        try:
            gunluk = dm.to_gunluk_dataframe(sym)
        except Exception:  # noqa: BLE001 - türetilmiş çerçeveye düşülür
            gunluk = None
        if gunluk is not None and not gunluk.empty:
            return gunluk, str(gunluk.attrs.get("veri_kaynagi", "günlük önbellek"))
    from data import resample_ohlcv

    cerceve = resample_ohlcv(hourly, tf)
    return cerceve, "saatlikten türetilmiş"


def get_candles(symbol: str, timeframe: str | None = "1h", limit: int = 100,
                as_of: str | None = None) -> dict:
    """Hissenin mumları (en yeniler sonda). Limit 1..500 arası kırpılır."""
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return hata
    tf = _tf_normalize(timeframe or "1h")
    if tf is None:
        return _hata("get_candles", ValueError("gecersiz_tf"),
                     "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    dm = _deque_yoneticisi()
    if dm is None:
        return _hazir_degil("Mum önbelleği (deque) henüz kurulmamış.",
                            sembol=sym, timeframe=tf)
    try:
        cerceve, kaynak = _cerceve_sec(dm, sym, tf)
    except Exception as exc:  # noqa: BLE001
        return _hata("get_candles", exc, "Mum çerçevesi okunamadı.")
    if cerceve is None or cerceve.empty:
        return _yok(
            f"{sym} için mum önbelleği boş (henüz indirilmedi veya evren dışı).",
            sembol=sym, timeframe=tf)
    try:
        if as_of:
            kesim = pd.Timestamp(_as_of_coz(as_of))
            cerceve = cerceve[cerceve.index <= kesim]
    except Exception as exc:  # noqa: BLE001
        return _hata("get_candles", exc, "as_of çözümlenemedi (ISO zaman verin).")
    if cerceve.empty:
        return _yok("Verilen as_of kesiminde mum yok.",
                    sembol=sym, timeframe=tf, as_of=as_of)
    sinir = max(1, min(500, int(limit or 100)))
    dilim = cerceve.tail(sinir)
    sutunlar = set(cerceve.columns)
    barlar = []
    for zaman, satir in dilim.iterrows():
        barlar.append({
            "zaman": pd.Timestamp(zaman).isoformat(),
            "open": _json_safe(float(satir["open"])) if "open" in sutunlar else None,
            "high": _json_safe(float(satir["high"])) if "high" in sutunlar else None,
            "low": _json_safe(float(satir["low"])) if "low" in sutunlar else None,
            "close": _json_safe(float(satir["close"])) if "close" in sutunlar else None,
            "volume": (_json_safe(float(satir["volume"]))
                       if "volume" in sutunlar else None),
        })
    return {
        "durum": "var",
        "sembol": sym,
        "timeframe": tf,
        "kaynak": kaynak,
        "toplam_bar": int(len(cerceve)),
        "donen_bar": len(barlar),
        "ilk_bar": barlar[0]["zaman"] if barlar else None,
        "son_bar": barlar[-1]["zaman"] if barlar else None,
        "barlar": barlar,
    }


def get_domain_outputs(symbol: str, timeframe: str) -> dict:
    """Kayıtlı kart yükündeki domain bölümleri (MS/OB/FVG/hacim vb.)."""
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return hata
    tf = _tf_normalize(timeframe)
    if tf is None:
        return _hata("get_domain_outputs", ValueError("gecersiz_tf"),
                     "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    try:
        kayit, sembolunkiler, _tumu = _formasyon_bul(sym, tf)
    except Exception as exc:  # noqa: BLE001
        return _hata("get_domain_outputs", exc, "Domain kaydı okunamadı.")
    if kayit is None:
        mevcut = sorted({_kayit_tf(k) for k in sembolunkiler})
        return _yok(f"{sym} {tf} için kayıtlı formasyon yok.",
                    sembol=sym, timeframe=tf, mevcut_tf=mevcut)
    bolumler = kayit.get("domain_bolumleri")
    baglam = kayit.get("domain_context")
    if not bolumler and not baglam:
        guncel = _en_guncel_domain(sym, tf)
        if guncel:
            return {
                "durum": "var",
                "sembol": sym,
                "timeframe": tf,
                "not": "Kayıtlı kart yükünde bölüm yok; canlı domain "
                       "kayıtları (son tarama) döndürüldü.",
                "domain_sonuclari": {
                    ad: _domain_serilestir(sonuc)
                    for ad, sonuc in sorted(guncel.items())
                },
            }
        return _yok(
            "Bu kayıtla domain bölümleri taşınmamış (domain çıktısı yalnız "
            "alarm anında üretilen kart yüküne girer) ve canlı domain "
            "kaydı da yok. get_domain ile izole hesaplatabilirsiniz.",
            sembol=sym, timeframe=tf)
    return {
        "durum": "var",
        "sembol": sym,
        "timeframe": tf,
        "domain_bolumleri": _json_safe(bolumler or {}),
        "domain_context": baglam or "",
    }


# ---------------------------------------------------------------------------
# Domainler (OB / Stabil / MS / FVG / hacim): liste + tekil + toplu ayrıntı
# ---------------------------------------------------------------------------

DOMAINLER: dict[str, dict[str, str]] = {
    "order_block": {
        "aciklama": "A/B zıt mum çiftinden aday bölge; kaynak sonrası "
                    "3.-5. barda imbalance onayı, %70 dolumda iptal. "
                    "En yakın aktif bull/bear kalan bölge export edilir.",
        "tf_notu": "1h, 2h, 4h, 1d",
    },
    "stabil": {
        "aciklama": "Günlük destek lifecycle'ı + rol hazır oluşu; "
                    "sweep/recovery bar davranışları ve W/D/H4 trend bağlamı.",
        "tf_notu": "1h, 2h, 4h, 1d (günlük destek rolünden beslenir)",
    },
    "market_structure": {
        "aciklama": "Swing kırılım/yapı durumu ve seviyeleri "
                    "(profil: Dengeli).",
        "tf_notu": "1h, 2h, 4h, 1d",
    },
    "fvg": {
        "aciklama": "Fair Value Gap bölgeleri ve engulfing onayı.",
        "tf_notu": "yalnız 4h ve 1d (2h deneysel, varsayılan kapalı; 1h yok)",
    },
    "volume_participation": {
        "aciklama": "Hacim katılımı: RVOL kademeleri ve seviye ilişkisi.",
        "tf_notu": "1h, 2h, 4h, 1d",
    },
}


def _en_guncel_domain(sembol: str, timeframe: str) -> dict:
    """Canlı taramanın en son domain sonuçlarını döner (yoksa {})."""
    try:
        from domain_engines.runner import get_latest_domain_results

        return get_latest_domain_results(sembol, timeframe) or {}
    except Exception:  # noqa: BLE001 - kayıt yoksa hesap yoluna düşülür
        return {}


def _tum_en_guncel_domainler() -> dict:
    try:
        from domain_engines.runner import get_all_latest_domain_results

        return get_all_latest_domain_results() or {}
    except Exception:  # noqa: BLE001
        return {}


def _tamamlanmis_cerceve(cerceve, tf: str):
    try:
        from data import tamamlanmis_mumlar

        son = tamamlanmis_mumlar(cerceve, tf)
        return son if son is not None and not getattr(son, "empty", True) else cerceve
    except Exception:  # noqa: BLE001 - gevşek çerçeve hesabı yine de denenir
        return cerceve


def _izole_domain_sonuclari(sembol: str, timeframe: str) -> dict:
    """Önbellek çerçevesiyle canlı duruma dokunmadan domainleri hesaplar."""
    dm = _deque_yoneticisi()
    if dm is None:
        return {}
    cerceve, _kaynak = _cerceve_sec(dm, sembol, timeframe)
    if cerceve is None or getattr(cerceve, "empty", True):
        return {}
    frame = _tamamlanmis_cerceve(cerceve, timeframe).tail(2000)
    from domain_engines.runner import run_domain_engines, run_stabil_domain

    sonuc: dict = dict(run_domain_engines(sembol, timeframe, frame, isolated=True))
    try:
        gunluk, _ = _cerceve_sec(dm, sembol, "1d")
        h4, _ = _cerceve_sec(dm, sembol, "4h")
        sonuc["stabil"] = run_stabil_domain(
            sembol, timeframe, frame,
            daily_frame=_tamamlanmis_cerceve(gunluk, "1d").tail(2000) if gunluk is not None else None,
            h4_frame=_tamamlanmis_cerceve(h4, "4h").tail(2000) if h4 is not None else None,
            isolated=True)
    except Exception as exc:  # noqa: BLE001 - Stabil ayrı düşebilir
        logger.debug("İzole Stabil hesabı atlandı (%s %s): %s",
                     sembol, timeframe, type(exc).__name__)
    return sonuc


def _domain_serilestir(sonuc: Any) -> dict:
    """DomainRunResult'ı JSON'a güvenli özet sözlüğe çevirir."""
    ham = getattr(sonuc, "result", None)
    details = dict(getattr(sonuc, "details", {}) or {})
    if getattr(sonuc, "domain", None) == "stabil":
        # Bar bazlı uzun listeler son 5 ile sınırlanır (+ toplam adet).
        for anahtar in ("bar_projection", "bar_behaviors",
                        "support_timeline", "support_observations"):
            deger = details.get(anahtar)
            if isinstance(deger, (list, tuple)) and len(deger) > 5:
                details[f"{anahtar}_adet"] = len(deger)
                details[anahtar] = list(deger[-5:])
    return {
        "domain": getattr(sonuc, "domain", None),
        "state": getattr(ham, "state", None) if ham is not None else None,
        "direction": _json_safe(getattr(ham, "direction", None)),
        "reasons": _json_safe(getattr(ham, "reasons", ()) or ()),
        "export": _json_safe(getattr(sonuc, "export", None)),
        "details": _json_safe(details),
        "skipped": bool(getattr(sonuc, "skipped", False)),
        "reason": getattr(sonuc, "reason", None),
        "error": getattr(sonuc, "error", None),
        "data_quality": _json_safe(getattr(sonuc, "data_quality", None)),
    }


def _tek_domain(sembol: str, timeframe: str, domain: str,
                hesapla: bool = True) -> dict:
    """Tek domainin serileştirilmiş sonucu: önce canlı kayıt, sonra hesap."""
    guncel = _en_guncel_domain(sembol, timeframe)
    sonuc = guncel.get(domain)
    kaynak = "canli_kayit"
    if sonuc is None and hesapla:
        try:
            sonuc = _izole_domain_sonuclari(sembol, timeframe).get(domain)
            kaynak = "izole_hesap"
        except Exception as exc:  # noqa: BLE001
            return _hata(f"get_{domain}", exc,
                         "Domain hesabı yapılamadı (mum önbelleği eksik olabilir).")
    if sonuc is None:
        return _yok(
            f"{domain} sonucu yok (canlı kayıt bulunamadı"
            + ("" if hesapla else "; hesap kapalı") + ").",
            sembol=sembol, timeframe=timeframe, domain=domain)
    return {
        "durum": "var",
        "sembol": sembol,
        "timeframe": timeframe,
        "domain": domain,
        "kaynak": kaynak,
        "sonuc": _domain_serilestir(sonuc),
    }


def _domain_ve_tf_dogrula(symbol: str, timeframe: str | None,
                          ) -> tuple[str, str, dict | None]:
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return "", "", hata
    tf = _tf_normalize(timeframe)
    if tf is None:
        return "", "", _hata("get_domain", ValueError("gecersiz_tf"),
                             "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    return sym, tf, None


def list_domains() -> dict:
    """Dışarıdan istenebilen domainlerin kataloğu."""
    return {
        "durum": "var",
        "adet": len(DOMAINLER),
        "domainler": [
            {"ad": ad, **bilgi} for ad, bilgi in DOMAINLER.items()
        ],
    }


def list_domain_results(domain: str | None = None, symbol: str | None = None,
                        timeframe: str | None = None,
                        limit: int = 100) -> dict:
    """Canlı domain kayıtlarının listesi (hangi hisse/TF/domain hazır)."""
    kayit_defteri = _tum_en_guncel_domainler()
    if domain and domain not in DOMAINLER:
        return _hata("list_domain_results", ValueError("gecersiz_domain"),
                     f"Domain şunlardan biri olmalı: {', '.join(DOMAINLER)}")
    sym = None
    if symbol:
        sym, hata = _sembol_dogrula(symbol)
        if hata:
            return hata
    tf = _tf_normalize(timeframe) if timeframe else None
    if timeframe and tf is None:
        return _hata("list_domain_results", ValueError("gecersiz_tf"),
                     "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    satirlar = []
    for (k_sembol, k_tf), sonuclar in sorted(kayit_defteri.items()):
        if sym and str(k_sembol).upper() != sym:
            continue
        if tf and str(k_tf).lower() != tf:
            continue
        for ad, sonuc in sorted((sonuclar or {}).items()):
            if domain and ad != domain:
                continue
            ham = getattr(sonuc, "result", None)
            satirlar.append({
                "sembol": str(k_sembol).upper(),
                "timeframe": str(k_tf).lower(),
                "domain": ad,
                "state": getattr(ham, "state", None) if ham is not None else None,
                "direction": _json_safe(getattr(ham, "direction", None)),
                "skipped": bool(getattr(sonuc, "skipped", False)),
            })
    sinir = max(1, min(1000, int(limit or 100)))
    if not satirlar:
        return _yok(
            "Filtreye uyan canlı domain kaydı yok (tarama henüz "
            "koşmadıysa get_domain ile izole hesap alınabilir).",
            adet=0)
    return {"durum": "var", "adet": len(satirlar),
            "kayitlar": satirlar[:sinir]}


def get_domain(symbol: str, timeframe: str, domain: str | None = None,
               compute: bool = True) -> dict:
    """Tek hissenin domain sonucu/sahaları. domain verilmezse hepsi."""
    sym, tf, hata = _domain_ve_tf_dogrula(symbol, timeframe)
    if hata:
        return hata
    hesapla = bool(compute)
    if domain:
        ad = str(domain).strip().lower()
        if ad not in DOMAINLER:
            return _hata("get_domain", ValueError("gecersiz_domain"),
                         f"Domain şunlardan biri olmalı: {', '.join(DOMAINLER)}")
        return _tek_domain(sym, tf, ad, hesapla=hesapla)
    # Hepsi: önce canlı kayıtlar; eksikler istenirse izole hesapla tamamlanır.
    guncel = _en_guncel_domain(sym, tf)
    kaynaklar = {ad: "canli_kayit" for ad in guncel}
    sonuclar = dict(guncel)
    eksikler = [ad for ad in DOMAINLER if ad not in sonuclar]
    if eksikler and hesapla:
        try:
            hesaplanan = _izole_domain_sonuclari(sym, tf)
        except Exception as exc:  # noqa: BLE001
            return _hata("get_domain", exc, "Domain hesabı yapılamadı.")
        for ad in eksikler:
            if ad in hesaplanan:
                sonuclar[ad] = hesaplanan[ad]
                kaynaklar[ad] = "izole_hesap"
    if not sonuclar:
        return _yok("Hiçbir domain sonucu yok (mum önbelleği eksik olabilir).",
                    sembol=sym, timeframe=tf)
    return {
        "durum": "var",
        "sembol": sym,
        "timeframe": tf,
        "kaynaklar": kaynaklar,
        "domainler": {ad: _domain_serilestir(sonuclar[ad])
                      for ad in DOMAINLER if ad in sonuclar},
        "eksik_domainler": [ad for ad in DOMAINLER if ad not in sonuclar],
    }


def get_order_blocks(symbol: str, timeframe: str) -> dict:
    """Tek hissenin Order Block sonucu (aktif bölgeler + export)."""
    sym, tf, hata = _domain_ve_tf_dogrula(symbol, timeframe)
    if hata:
        return hata
    return _tek_domain(sym, tf, "order_block")


def get_stabil(symbol: str, timeframe: str) -> dict:
    """Tek hissenin Stabil sonucu (destek lifecycle + son bar davranışı)."""
    sym, tf, hata = _domain_ve_tf_dogrula(symbol, timeframe)
    if hata:
        return hata
    return _tek_domain(sym, tf, "stabil")


def get_market_structure(symbol: str, timeframe: str) -> dict:
    """Tek hissenin Market Structure sonucu."""
    sym, tf, hata = _domain_ve_tf_dogrula(symbol, timeframe)
    if hata:
        return hata
    return _tek_domain(sym, tf, "market_structure")


def get_fvg(symbol: str, timeframe: str) -> dict:
    """Tek hissenin FVG sonucu (1h'de ve 2h'de atlanmış dönebilir)."""
    sym, tf, hata = _domain_ve_tf_dogrula(symbol, timeframe)
    if hata:
        return hata
    return _tek_domain(sym, tf, "fvg")


def get_volume_participation(symbol: str, timeframe: str) -> dict:
    """Tek hissenin hacim katılımı (RVOL) sonucu."""
    sym, tf, hata = _domain_ve_tf_dogrula(symbol, timeframe)
    if hata:
        return hata
    return _tek_domain(sym, tf, "volume_participation")


def get_symbol_detail(symbol: str, timeframe: str | None = None,
                      include_candles: int = 0) -> dict:
    """Bir hissenin her şeyi: formasyon + kart + mumlar + TÜM domainler + KAP.

    `timeframe` verilirse eksik domainler izole hesaplanır (birkaç saniye
    sürebilir); verilmezse kayıtlı TF'ler için yalnız canlı kayıtlar
    kullanılır. Bölümlerin her biri kendi `durum` etiketini taşır;
    genel durum, herhangi bir bölümde veri varsa `var`dır.
    """
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return hata
    tf_verildi = _tf_normalize(timeframe) if timeframe else None
    if timeframe and tf_verildi is None:
        return _hata("get_symbol_detail", ValueError("gecersiz_tf"),
                     "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    try:
        kayitlar = [k for k in _canli_formasyonlar() if _kayit_sembol(k) == sym]
    except Exception as exc:  # noqa: BLE001
        return _hata("get_symbol_detail", exc, "Kayıtlar okunamadı.")
    tfler = [tf_verildi] if tf_verildi else sorted({_kayit_tf(k) for k in kayitlar}) or ["4h"]
    bar_sayi = max(0, min(500, int(include_candles or 0)))
    bolumler: dict[str, Any] = {}
    herhangi_var = False
    for tf in tfler:
        mumlar = get_candles(sym, tf, limit=max(1, bar_sayi))
        if bar_sayi == 0 and isinstance(mumlar, dict):
            mumlar = {k: v for k, v in mumlar.items() if k != "barlar"}
            mumlar["barlar"] = []
            mumlar["not"] = "Barlar için include_candles>0 verin."
        formasyon = get_formation(sym, tf)
        kart = get_card(sym, tf)
        domainler_sonuclari = get_domain(
            sym, tf, compute=bool(tf_verildi))
        bolum: dict[str, Any] = {
            "formasyon": formasyon,
            "kart": kart,
            "mumlar": mumlar,
            "domainler": domainler_sonuclari,
        }
        # Kolay erişim: OB ve Stabil ayrıca üst düzeyde de bulunur.
        bulunan = (domainler_sonuclari.get("domainler") or {}) \
            if isinstance(domainler_sonuclari, dict) else {}
        bolum["order_block"] = bulunan.get("order_block") or _tek_domain(
            sym, tf, "order_block", hesapla=bool(tf_verildi))
        bolum["stabil"] = bulunan.get("stabil") or _tek_domain(
            sym, tf, "stabil", hesapla=bool(tf_verildi))
        for parca in bolum.values():
            if isinstance(parca, dict) and parca.get("durum") == "var":
                herhangi_var = True
        bolumler[tf] = bolum
    kap = get_kap_context(sym)
    if isinstance(kap, dict) and kap.get("durum") == "var":
        herhangi_var = True
    return {
        "durum": "var" if herhangi_var else "yok",
        "sembol": sym,
        "timeframe": tf_verildi,
        "tf_listesi": tfler,
        "bolumler": bolumler,
        "kap": kap,
        "aciklama": "Bölümler bağımsız durum taşır; domain eksikse ilgili "
                    "bölümde durum='yok' ve gerekçe bulunur.",
    }


def get_kap_context(symbol: str, as_of: str | None = None,
                    max_age_days: int | None = None) -> dict:
    """Olay zamanı nedenselliğiyle doğrulanmış KAP bağlamı (salt-okunur).

    `as_of` verilmezse şimdi; yalnız yayın+bilinme zamanı öncesinde kalan
    bildirimler döner. Arşiv yoksa "haber yok" uydurulmaz, durum `yok` olur.
    """
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return hata
    try:
        tetik = _as_of_coz(as_of)
    except Exception as exc:  # noqa: BLE001
        return _hata("get_kap_context", exc, "as_of çözümlenemedi (ISO zaman verin).")
    try:
        from kap.runtime import alarm_kap_baglami_oku

        gun = None
        if max_age_days is not None:
            gun = max(1, min(60, int(max_age_days)))
        sonuc = alarm_kap_baglami_oku(sym, tetik, max_age_gun=gun)
    except Exception as exc:  # noqa: BLE001
        return _hata("get_kap_context", exc, "KAP bağlamı okunamadı.")
    if sonuc is None:
        return _yok(
            "KAP arşivi yok veya okunamadı; haber yokluğu varsayılmaz.",
            sembol=sym, as_of=tetik.isoformat())
    durum = "var" if sonuc.get("durum") == "var" else "yok"
    return {"durum": durum, "sembol": sym, "as_of": tetik.isoformat(),
            "sonuc": _json_safe(sonuc)}


def get_kap_recent(symbol: str | None = None) -> dict:
    """`/kap` metin özeti: argümansız son 48 saat, hisseyle son dönem."""
    try:
        from kap.runtime import kap_komut_yaniti

        metin = kap_komut_yaniti(str(symbol or ""))
    except Exception as exc:  # noqa: BLE001
        return _hata("get_kap_recent", exc, "KAP özeti üretilemedi.")
    return {"durum": "var", "metin": metin}


def _paket_temizle(nesne: Any, derinlik: int = 0) -> Any:
    """AI paketinden ağır/gereksiz alanları budar (görsel veri, dev metinler)."""
    if derinlik > 14:
        return "..."
    if isinstance(nesne, dict):
        temiz = {}
        for anahtar, deger in nesne.items():
            ad = str(anahtar).lower()
            if ad in ("png", "base64", "image_data", "gorsel", "gorsel_verisi"):
                continue
            temiz[str(anahtar)] = _paket_temizle(deger, derinlik + 1)
        return temiz
    if isinstance(nesne, (list, tuple)):
        degerler = [_paket_temizle(v, derinlik + 1) for v in nesne]
        if len(degerler) > 1000:
            return degerler[:1000] + [f"... {len(degerler) - 1000} öğe kırpıldı (mcp)"]
        return degerler
    if isinstance(nesne, str) and len(nesne) > 8000:
        return nesne[:8000] + f"...[kırpıldı, toplam {len(nesne)} kr]"
    return _json_safe(nesne)


def build_ai_packet(symbol: str, timeframe: str | None = "4h",
                    as_of: str | None = None) -> dict:
    """`/ai`nin kurduğu v3 veri paketinin JSON hâli (LLM çağrısı YAPMAZ).

    Buluttaki ajan bu paketi kendi modeliyle yorumlayabilir. Yetersiz mum
    veya evren dışı sembolde dürüst hata/yok yanıtı döner.
    """
    sym, hata = _sembol_dogrula(symbol)
    if hata:
        return hata
    if config.sembol_turu(sym) != "hisse":
        return _hata("build_ai_packet", ValueError("hisse_disi"),
                     "AI paketi yalnız BIST hisseleri için kurulur.")
    tf = _tf_normalize(timeframe or "4h")
    if tf is None:
        return _hata("build_ai_packet", ValueError("gecersiz_tf"),
                     "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.")
    dm = _deque_yoneticisi()
    if dm is None:
        return _hazir_degil("Mum önbelleği henüz kurulmamış.",
                            sembol=sym, timeframe=tf)
    try:
        hourly = dm.to_dataframe(sym)
    except Exception as exc:  # noqa: BLE001
        return _hata("build_ai_packet", exc, "Saatlik çerçeve okunamadı.")
    if hourly is None or getattr(hourly, "empty", True) or len(hourly) < 5:
        adet = 0 if hourly is None else int(len(hourly))
        return _yok(
            f"{sym} için yeterli saatlik mum yok ({adet} bar; en az 5 gerekli).",
            sembol=sym, timeframe=tf)
    try:
        daily = dm.to_gunluk_dataframe(sym)
    except Exception:  # noqa: BLE001 - builder saatlikten türetir
        daily = None
    try:
        kesim = _as_of_coz(as_of)
        from ai_prompt.builder import build_from_frames

        paket = build_from_frames(
            sym, hourly, as_of=kesim, main_tf=tf, daily=daily,
            research_mode="strict",
            source=(f"mcp salt-okuma istemcisi; 1H kaynak="
                    f"{hourly.attrs.get('veri_kaynagi', 'bilinmiyor')}"),
            render_charts=False)
    except ValueError as exc:
        return {"durum": "hata", "arac": "build_ai_packet",
                "hata_tipi": "ValueError", "aciklama": str(exc)[:300]}
    except Exception as exc:  # noqa: BLE001
        return _hata("build_ai_packet", exc, "AI paketi kurulamadı.")
    return {
        "durum": "var",
        "sembol": sym,
        "timeframe": tf,
        "as_of": kesim.isoformat(),
        "packet": _paket_temizle(paket),
    }


def get_karne(days: int | None = None) -> dict:
    """`/karne` doğruluk karnesi metni (sayı = son N gün)."""
    arguman = ""
    if days is not None:
        try:
            arguman = str(max(1, min(365, int(days))))
        except (TypeError, ValueError):
            return _hata("get_karne", ValueError("gecersiz_gun"),
                         "days pozitif tam sayı olmalı.")
    try:
        metin = _komut_cagir("_komut_karne", arguman)
    except Exception as exc:  # noqa: BLE001
        return _hata("get_karne", exc, "Karne üretilemedi.")
    return {"durum": "var", "metin": metin}


def get_backtest(argument: str | None = None) -> dict:
    """`/backtest` raporu metni (kayıtlı veriden, yeniden hesaplama yok)."""
    try:
        metin = _komut_cagir("_komut_backtest", str(argument or ""))
    except Exception as exc:  # noqa: BLE001
        return _hata("get_backtest", exc, "Backtest raporu üretilemedi.")
    return {"durum": "var", "metin": metin}


def get_breadth() -> dict:
    """`/genislik` piyasa genişliği metni (20/100/200 günlük ortalamalar)."""
    try:
        metin = _komut_cagir("_komut_genislik", "")
    except Exception as exc:  # noqa: BLE001
        return _hata("get_breadth", exc, "Genişlik hesaplanamadı.")
    return {"durum": "var", "metin": metin}


def list_notes() -> dict:
    """Beklenti notları listesi metni (`/notlar` ile aynı içerik)."""
    try:
        from bot.notes_service import notlari_listele

        metin = str(notlari_listele())
    except Exception as exc:  # noqa: BLE001
        return _hata("list_notes", exc, "Notlar okunamadı.")
    return {"durum": "var", "metin": metin}


def get_forward_summary(symbol: str | None = None, limit: int = 20) -> dict:
    """İleri-test defterinden özet kayıtlar (sonuç izleme, salt okuma)."""
    try:
        import ileri_test

        defter = ileri_test.defter_yukle(data_dir=str(config.DATA_DIR))
    except Exception as exc:  # noqa: BLE001
        return _hata("get_forward_summary", exc, "İleri-test defteri okunamadı.")
    kayitlar = []
    if isinstance(defter, dict):
        kayitlar = list(defter.get("kayitlar") or [])
    if symbol:
        sym, hata = _sembol_dogrula(symbol)
        if hata:
            return hata
        kayitlar = [k for k in kayitlar
                    if str((k or {}).get("sembol") or (k or {}).get("stock") or "")
                    .strip().upper() == sym]
    sinir = max(1, min(200, int(limit or 20)))
    if not kayitlar:
        return _yok("İleri-test defterinde filtreye uyan kayıt yok.",
                    adet=0)
    return {
        "durum": "var",
        "adet": len(kayitlar),
        "kayitlar": _json_safe(kayitlar[-sinir:]),
    }
