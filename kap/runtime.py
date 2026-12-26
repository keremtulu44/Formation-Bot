"""Formation-Bot için KAP bağlamı çalışma zamanı köprüsü.

Sorumluluk sınırı:
  - Yalnızca genel sistem uyumu: arşiv dosya yolu (`DATA_DIR`), sembol/saat
    normalizasyonu, salt okunur alarm sorgusu ve senkron bot döngüsünü
    bloklamayan arka plan toplayıcı yaşam döngüsü (`KapBackgroundRunner`).
  - `config.KAP_BAGLAM_AKTIF` (varsayılan AÇIK, `0` ile kapatılabilir): kapalıysa
    ağa çıkmaz, SQLite dosyası açmaz ve alarm akışına müdahale etmez.
  - Ayrıntılı AI prompt biçimlendirmesi `ai_prompt/kap_bridge.py` içindedir;
    burada yalnızca salt-okunur kısa DM ipucu ve `/kap` özeti yardımcıları bulunur.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import config
from state.paths import kap_arsiv_yolu as _default_kap_arsiv_yolu

from .baglam import (
    DEFAULT_MAX_AGE,
    KapCollectorService,
    Origin,
    PublishedRow,
    kap_baglami_ekle,
    open_archive,
    seans_durumu,
)

logger = logging.getLogger(__name__)

_TRT_TZ = timezone(timedelta(hours=3), name="TRT")


def normalize_bist_ticker(symbol: Any) -> str:
    """BIST sembolünü KAP formatına normalize eder (örn. `THYAO.IS` -> `THYAO`)."""
    raw = str(symbol or "").strip().upper()
    if raw.endswith(".IS"):
        raw = raw[:-3]
    return raw


def active_kap_universe(stocks: Sequence[str] | None = None) -> tuple[str, ...]:
    """Formation-Bot aktif evreninden yalnızca BIST hisse KAP sembollerini üretir."""
    source = stocks if stocks is not None else getattr(config, "ACTIVE_STOCKS", ())
    tickers = [normalize_bist_ticker(s) for s in source]
    return tuple(
        dict.fromkeys(
            t for t in tickers
            if t and config.sembol_turu(t) == "hisse"
        )
    )


def kap_arsiv_yolu(data_dir: str | Path | None = None) -> Path:
    """KAP SQLite WAL arşiv yolunu döndürür (öncelik: `KAP_ARSIV_YOLU`, yoksa `DATA_DIR`)."""
    configured = str(getattr(config, "KAP_ARSIV_YOLU", "") or "").strip()
    if data_dir is None and configured:
        return Path(configured)
    return Path(_default_kap_arsiv_yolu(str(data_dir) if data_dir is not None else None))


def _normalize_trigger_time(tetik_zamani: datetime | str | None) -> datetime:
    """Tetik zamanını UTC'ye çevirir; ISO metin ve Timestamp-benzeri kabul eder.

    Alarm kartları olay zamanını genelde ISO metin taşır (`bar_kapanis`,
    `bar_close_ts`); kuyruktan dönen kayıt da metindir. Çözülemeyen değer
    duvar saatine düşer (eski davranış).
    """
    if tetik_zamani is None:
        return datetime.now(timezone.utc)
    if isinstance(tetik_zamani, str):
        try:
            tetik_zamani = datetime.fromisoformat(tetik_zamani.replace("Z", "+00:00"))
        except ValueError:
            return datetime.now(timezone.utc)
    try:
        tz = tetik_zamani.tzinfo
    except AttributeError:
        return datetime.now(timezone.utc)
    if tz is None:
        return tetik_zamani.replace(tzinfo=_TRT_TZ).astimezone(timezone.utc)
    return tetik_zamani.astimezone(timezone.utc)


def _resolve_max_age(max_age_gun: int | None) -> timedelta:
    if max_age_gun is not None:
        return timedelta(days=max(1, int(max_age_gun)))
    configured = getattr(config, "KAP_MAX_YAS_GUN", None)
    if configured is None:
        return DEFAULT_MAX_AGE
    return timedelta(days=max(1, int(configured)))


def alarm_kap_baglami_ekle(
    yorum_istegi: dict[str, object],
    hisse: str,
    tetik_zamani: datetime | None = None,
    *,
    arsiv_yolu: str | Path | None = None,
    max_age_gun: int | None = None,
    origin: Origin = "kap_arsiv",
    force: bool = False,
    log: logging.Logger | None = None,
) -> dict[str, object] | None:
    """Formation-Bot alarm sözlüğüne (aktifse) salt-okunur KAP bağlamı ekler.

    - `config.KAP_BAGLAM_AKTIF` kapalıysa (`force=False`) önceki KAP anahtarlarını
      temizler ve ağ/disk erişimi yapmadan `None` döner.
    - Arşiv dosyası henüz yoksa veya hata oluşursa `'haber yok'` uydurmadan
      `None` döner; ana alarm akışını asla kesmez.
    """
    if not force and not config.kap_baglam_enabled():
        for key in ("kap_baglami", "kap_bekleyen_bildirim", "kap_sirket_profili", "kap_sessizlik"):
            yorum_istegi.pop(key, None)
        return None

    ticker = normalize_bist_ticker(hisse)
    if not ticker:
        return None
    path = Path(arsiv_yolu) if arsiv_yolu is not None else kap_arsiv_yolu()
    if not path.is_file():
        for key in ("kap_baglami", "kap_bekleyen_bildirim", "kap_sirket_profili", "kap_sessizlik"):
            yorum_istegi.pop(key, None)
        return None

    return kap_baglami_ekle(
        yorum_istegi,
        path,
        ticker,
        _normalize_trigger_time(tetik_zamani),
        max_age=_resolve_max_age(max_age_gun),
        origin=origin,
        logger=log or logger,
    )


def alarm_kap_baglami_oku(
    hisse: str,
    tetik_zamani: datetime | None = None,
    *,
    arsiv_yolu: str | Path | None = None,
    max_age_gun: int | None = None,
    origin: Origin = "kap_arsiv",
    force: bool = False,
) -> dict[str, object] | None:
    """Mevcut sözlüğü değiştirmeden tek hisse için salt-okunur KAP bağlamını okur."""
    hedef: dict[str, object] = {}
    return alarm_kap_baglami_ekle(
        hedef,
        hisse,
        tetik_zamani,
        arsiv_yolu=arsiv_yolu,
        max_age_gun=max_age_gun,
        origin=origin,
        force=force,
    )


def kap_arsiv_durumu(
    arsiv_yolu: str | Path | None = None,
    *,
    origin: Origin = "kap_arsiv",
) -> dict[str, Any]:
    """KAP arşivinin salt-okunur durum özeti (komutlar / tanılama için)."""
    path = Path(arsiv_yolu) if arsiv_yolu is not None else kap_arsiv_yolu()
    out: dict[str, Any] = {
        "enabled": config.kap_baglam_enabled(),
        "archive_path": str(path),
        "archive_exists": path.is_file(),
        "stats": None,
    }
    if not path.is_file():
        return out
    try:
        with open_archive(path) as arsiv:
            out["stats"] = arsiv.stats(origin=origin)
    except (ValueError, OSError, sqlite3.Error) as exc:
        out["error"] = str(exc)
    return out


class _ShutdownKapClient:
    """Korunan KAP collector'ı için ağ metodlarına SIGTERM kapısı ekler."""

    _NETWORK_METHODS = frozenset({
        "get_text", "light", "detail", "member_history_raw", "fetch_history", "fetch_body",
    })

    def __init__(self, client: Any, on_shutdown: Any) -> None:
        self._client = client
        self._on_shutdown = on_shutdown

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._client, name)
        if name not in self._NETWORK_METHODS or not callable(attr):
            return attr

        async def guarded(*args: Any, **kwargs: Any) -> Any:
            if config.shutdown_requested():
                self._on_shutdown()
                from .client import KapError

                raise KapError("shutdown_requested")
            return await attr(*args, **kwargs)

        return guarded


class KapBackgroundRunner:
    """`KapCollectorService.run_forever()` için senkron bot uyumlu daemon thread sarmalayıcı."""

    def __init__(
        self,
        archive_path: str | Path | None = None,
        *,
        universe: Sequence[str] | None = None,
        statements: Sequence[PublishedRow] = (),
        interval_seconds: float | None = None,
        warmup_on_start: bool | None = None,
        origin: Origin = "kap_arsiv",
        kap: Any = None,
        log: logging.Logger | None = None,
    ) -> None:
        self.archive_path = Path(archive_path) if archive_path is not None else kap_arsiv_yolu()
        self.universe = active_kap_universe(universe)
        self.statements = tuple(statements)
        self.interval_seconds = float(
            interval_seconds
            if interval_seconds is not None
            else getattr(config, "KAP_TARAMA_ARALIK_SN", 180)
        )
        self.warmup_on_start = (
            bool(warmup_on_start)
            if warmup_on_start is not None
            else bool(getattr(config, "KAP_WARMUP_ACILISTA", False))
        )
        self.origin: Origin = origin
        self._kap = kap
        self._log = log or logger

        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._ready = threading.Event()
        self._last_error: str | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        """Arka plan KAP toplayıcısını başlatır (zaten çalışıyorsa `False`)."""
        if config.shutdown_requested():
            return False
        with self._lock:
            if config.shutdown_requested():
                return False
            if self._thread is not None and self._thread.is_alive():
                return False
            self.archive_path.parent.mkdir(parents=True, exist_ok=True)
            self._ready.clear()
            self._last_error = None
            thread = threading.Thread(
                target=self._run_thread,
                name="kap-collector",
                daemon=True,
            )
            self._thread = thread
            thread.start()
        self._ready.wait(timeout=2.0)
        return True

    def _run_thread(self) -> None:
        if config.shutdown_requested():
            self._ready.set()
            return
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        stop_event = asyncio.Event()
        with self._lock:
            self._loop = loop
            self._stop_event = stop_event
        self._ready.set()
        owned_kap = None

        def request_stop() -> None:
            try:
                loop.call_soon_threadsafe(stop_event.set)
            except RuntimeError:
                pass

        try:
            kap = self._kap
            if kap is None:
                from .client import KapClient

                owned_kap = KapClient()
                kap = owned_kap
            service = KapCollectorService(
                self.archive_path,
                universe=self.universe,
                statements=self.statements,
                kap=_ShutdownKapClient(kap, request_stop),
                origin=self.origin,
                logger=self._log,
            )
            loop.run_until_complete(
                service.run_forever(
                    interval_seconds=self.interval_seconds,
                    warmup_on_start=self.warmup_on_start,
                    stop_event=stop_event,
                )
            )
        except Exception as exc:  # noqa: BLE001 - arka plan thread ana süreci düşürmez
            self._last_error = f"{type(exc).__name__}: {exc}"
            self._log.warning("KAP arka plan toplayıcısı durdu: %s", self._last_error)
        finally:
            if owned_kap is not None:
                try:
                    loop.run_until_complete(owned_kap.aclose())
                except Exception as exc:  # noqa: BLE001
                    self._log.debug("KAP istemcisi kapatma uyarısı: %s", exc)
            try:
                loop.close()
            except Exception as exc:  # noqa: BLE001
                self._log.debug("KAP event loop kapatma uyarısı: %s", exc)
            with self._lock:
                self._loop = None
                self._stop_event = None

    def stop(self, timeout: float = 5.0) -> bool:
        """Duruşu iste; timeout sonunda işçi bittiyse True, sürüyorsa False."""
        with self._lock:
            loop = self._loop
            stop_event = self._stop_event
            thread = self._thread
        if loop is not None and stop_event is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(stop_event.set)
            except RuntimeError as exc:
                self._log.debug("KAP stop sinyali atlandı (loop kapalı): %s", exc)
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        with self._lock:
            stopped = thread is None or not thread.is_alive()
            if self._thread is thread and stopped:
                self._thread = None
            return stopped

    def status(self) -> Mapping[str, Any]:
        return {
            "running": self.is_running,
            "archive_path": str(self.archive_path),
            "universe_size": len(self.universe),
            "interval_seconds": self.interval_seconds,
            "warmup_on_start": self.warmup_on_start,
            "last_error": self._last_error,
        }


# --- Sade DM KAP ipucu ve `/kap` komutu yardımcıları (salt-okunur, ağsız) ---

_KAP_KONU_TR: dict[str, str] = {
    "satis_sozlesmesi": "satış/iş sözleşmesi",
    "uretim_durusu": "üretim/faaliyet duruşu",
    "sirket_aciklamasi": "şirket açıklaması",
    "endeks_parametresi": "piyasa/endeks duyurusu",
}
_KAP_SEANS_TR: dict[str, str] = {
    "seans_ici": "seans içi",
    "seans_oncesi": "seans öncesi",
    "seans_sonrasi": "seans sonrası",
    "hafta_sonu": "hafta sonu",
}
_KAP_ALISKANLIK_TR: dict[str, str] = {
    "seyrek": "seyrek",
    "normal": "normal",
    "sik": "sık",
}
_KAP_EKSIK_NEDEN_TR: dict[str, str] = {
    "detay_bekleniyor": "Yeni bir KAP bildirimi algılandı ancak detayı henüz bekleniyor.",
    "surum_celiskisi": "Bildirim sürümleri arasında doğrulama bekleniyor.",
    "tarama_geride": "Arka plan KAP taraması geride; haber yokluğu doğrulanamadı.",
    "tarama_kaydi_yok": "KAP arşivi henüz ilk taramasını tamamlamadı.",
}


def _kap_temiz_metin(text: Any, limit: int) -> str:
    temiz = " ".join(str(text or "").split())
    if len(temiz) > limit:
        return temiz[: max(0, limit - 1)].rstrip() + "…"
    return temiz


def _kap_dt_utc(raw: Any) -> datetime | None:
    if raw is None or raw == "":
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _kap_yas_etiketi(yayin_utc: datetime | None, simdi_utc: datetime) -> str:
    if yayin_utc is None:
        return ""
    fark_sn = max(0, int((simdi_utc - yayin_utc).total_seconds()))
    if fark_sn < 3600:
        return f"{max(1, fark_sn // 60)}dk önce"
    saat = fark_sn // 3600
    if saat < 48:
        return f"{saat}s önce"
    return f"{saat // 24}g önce"


def kap_alarm_ipucu(
    hisse: str,
    tetik_zamani: datetime | str | None = None,
    *,
    arsiv_yolu: str | Path | None = None,
    max_age_gun: int = 2,
    origin: Origin = "kap_arsiv",
    force: bool = False,
) -> str:
    """Son `max_age_gun` içinde doğrulanmış KAP varsa tek satırlık DM ipucu döner.

    KAP kapalıysa, arşiv yoksa veya doğrulanmış haber yoksa boş metin `""` döner;
    kartlara fazladan satır eklemez ve ağa çıkmaz.
    """
    ticker = normalize_bist_ticker(hisse)
    if not ticker or config.sembol_turu(ticker) != "hisse":
        return ""
    sonuc = alarm_kap_baglami_oku(
        ticker,
        tetik_zamani,
        arsiv_yolu=arsiv_yolu,
        max_age_gun=max_age_gun,
        origin=origin,
        force=force,
    )
    if not isinstance(sonuc, Mapping) or sonuc.get("durum") != "var":
        return ""
    baglam = sonuc.get("baglam")
    if not isinstance(baglam, Mapping):
        return ""
    simdi_utc = _normalize_trigger_time(tetik_zamani)
    yayin_utc = _kap_dt_utc(baglam.get("yayin_zamani"))
    if yayin_utc is not None and yayin_utc > simdi_utc:
        return ""
    konu_raw = str(baglam.get("konu") or "").strip()
    konu = _KAP_KONU_TR.get(konu_raw, konu_raw or "bildirim")
    yas = _kap_yas_etiketi(yayin_utc, simdi_utc)
    baslik_parca = " · ".join(p for p in (yas, konu) if p)
    ozet = _kap_temiz_metin(baglam.get("olay"), 95)
    if ozet:
        return f"📰 KAP ({baslik_parca}): {ozet} · /kap {ticker}"
    return f"📰 KAP ({baslik_parca}) · /kap {ticker}"


def kap_ipucu_ekle(
    metin: str,
    hisse: str,
    tetik_zamani: datetime | str | None = None,
    *,
    arsiv_yolu: str | Path | None = None,
    max_age_gun: int = 2,
    skip_if_ai_mentions_kap: bool = False,
    force: bool = False,
) -> str:
    """DM alarm kartına (yalnızca güncel KAP varsa) tek satırlık ipucu yerleştirir.

    Public kanal/grup mesajları için ÇAĞRILMAMALIDIR.
    """
    govde = str(metin or "")
    if not govde or "📰 KAP" in govde:
        return govde
    if skip_if_ai_mentions_kap and "kap" in govde.lower():
        return govde
    try:
        ipucu = kap_alarm_ipucu(
            hisse,
            tetik_zamani,
            arsiv_yolu=arsiv_yolu,
            max_age_gun=max_age_gun,
            force=force,
        )
    except Exception as exc:  # noqa: BLE001 - KAP hatası alarmı asla durdurmaz
        logger.debug("KAP alarm ipucu okunamadı (%s): %s", hisse, exc)
        return govde
    if not ipucu:
        return govde
    satirlar = govde.splitlines()
    for i in range(len(satirlar) - 1, -1, -1):
        if "yatırım tavsiyesi değildir" in satirlar[i].lower():
            satirlar.insert(i, ipucu)
            return "\n".join(satirlar)
    satirlar.append(ipucu)
    return "\n".join(satirlar)


def kap_komut_yaniti(
    arguman: str = "",
    *,
    evren: Sequence[str] | None = None,
    now: datetime | None = None,
    arsiv_yolu: str | Path | None = None,
    ozet_gun: int = 2,
    hisse_gun: int | None = None,
    maks_liste: int = 15,
    origin: Origin = "kap_arsiv",
) -> str:
    """DM `/kap [SEMBOL]` komutu için salt-okunur, ağsız Türkçe özet üretir."""
    if not config.kap_baglam_enabled():
        return "ℹ️ KAP bağlamı kapalı (KAP_BAGLAM_AKTIF=0)."
    path = Path(arsiv_yolu) if arsiv_yolu is not None else kap_arsiv_yolu()
    if not path.is_file():
        return (
            "ℹ️ KAP arşivi henüz oluşmadı (arka plan toplayıcısı ilk taramayı bekliyor).\n"
            "Haber yokluğu varsayılmaz; birkaç dakika sonra tekrar /kap deneyin."
        )

    simdi_utc = _normalize_trigger_time(now)
    simdi_trt = simdi_utc.astimezone(_TRT_TZ)
    ham = str(arguman or "").strip()

    if ham:
        parca = ham.split()[0]
        ticker = normalize_bist_ticker(parca)
        if not ticker or not ticker.isalnum() or len(ticker) > 12:
            return "Kullanım: /kap [SEMBOL]  (ör. /kap THYAO veya tüm son 48s için /kap)"
        if config.sembol_turu(ticker) != "hisse":
            return f"ℹ️ {ticker} bir BIST hissesi değil; KAP arşivi yalnızca hisseleri kapsar."
        pencere_gun = int(hisse_gun) if hisse_gun is not None else max(1, int(_resolve_max_age(None).days))
        sonuc = alarm_kap_baglami_oku(
            ticker,
            simdi_utc,
            arsiv_yolu=path,
            max_age_gun=pencere_gun,
            origin=origin,
            force=True,
        )
        if not isinstance(sonuc, Mapping):
            return f"⚠️ {ticker} için KAP arşivi şu an okunamadı; haber yokluğu varsayılmaz."
        if sonuc.get("durum") == "var" and isinstance(sonuc.get("baglam"), Mapping):
            baglam = sonuc["baglam"]
            konu_raw = str(baglam.get("konu") or "").strip()
            konu = _KAP_KONU_TR.get(konu_raw, konu_raw or "bildirim")
            seans_raw = str(baglam.get("seans_durumu") or "").strip()
            seans = _KAP_SEANS_TR.get(seans_raw, seans_raw)
            yayin_utc = _kap_dt_utc(baglam.get("yayin_zamani"))
            yayin_tr = yayin_utc.astimezone(_TRT_TZ).strftime("%d.%m.%Y %H:%M TSİ") if yayin_utc else "saat bilinmiyor"
            yas = _kap_yas_etiketi(yayin_utc, simdi_utc)
            zaman_meta = " · ".join(p for p in (yayin_tr, seans, yas) if p)
            satirlar = [
                f"📰 {ticker} · KAP Özeti",
                f"Konu: {konu}",
                f"Zaman: {zaman_meta}",
            ]
            olay = _kap_temiz_metin(baglam.get("olay"), 600)
            if olay:
                satirlar.extend(["", olay])
            onemi = _kap_temiz_metin(baglam.get("onemi"), 220)
            if onemi:
                satirlar.append(f"Ölçek/not: {onemi}")
            if isinstance(baglam.get("revizyon"), Mapping):
                satirlar.append("ℹ️ Bu bildirim önceki bir açıklamanın düzeltmesidir.")
            profil = sonuc.get("sirket_profili")
            if isinstance(profil, Mapping):
                aliskanlik = _KAP_ALISKANLIK_TR.get(str(profil.get("aliskanlik") or ""), "")
                adet30 = profil.get("son_30_gun_bildirim_sayisi")
                if aliskanlik and adet30 is not None:
                    satirlar.append(f"Sıklık: {aliskanlik} (son 30 gün: {adet30})")
            bekleyen = sonuc.get("bekleyen_bildirim")
            if isinstance(bekleyen, Mapping):
                b_utc = _kap_dt_utc(bekleyen.get("yayin_zamani"))
                b_tr = b_utc.astimezone(_TRT_TZ).strftime("%d.%m %H:%M TSİ") if b_utc else "yeni"
                satirlar.append(f"⏳ Ek bekleyen bildirim ({b_tr}): detay bekleniyor.")
            kaynak = str(baglam.get("kaynak") or "").strip()
            if kaynak.startswith("https://"):
                satirlar.append(f"🔗 {kaynak}")
            satirlar.append("📌 yatırım tavsiyesi değildir")
            return "\n".join(satirlar)

        neden = str(sonuc.get("neden") or "").strip()
        son_tarama_utc = _kap_dt_utc(sonuc.get("son_tarama"))
        # Normal 180s tarama döngüsünde iki tur arası `now > son_tarama` olur;
        # son tarama tazeyse (<= 2×aralık, en az 10dk) o ana kadar doğrulandığını yaz.
        if neden == "tarama_geride" and son_tarama_utc is not None:
            taze_esik_sn = max(600.0, float(getattr(config, "KAP_TARAMA_ARALIK_SN", 180) or 180) * 2.0)
            gecikme_sn = (simdi_utc - son_tarama_utc).total_seconds()
            st_tr = son_tarama_utc.astimezone(_TRT_TZ).strftime("%d.%m %H:%M TSİ")
            if 0 <= gecikme_sn <= taze_esik_sn:
                return (
                    f"📰 {ticker} · Son {pencere_gun} günde doğrulanmış KAP bildirimi yok.\n"
                    f"Son arşiv taraması: {st_tr} (o ana kadar doğrulandı)"
                )
            return (
                f"⏳ {ticker} · Arka plan KAP taraması geride (son tarama: {st_tr}); "
                "haber yokluğu doğrulanamadı."
            )
        if neden in _KAP_EKSIK_NEDEN_TR:
            return f"⏳ {ticker} · {_KAP_EKSIK_NEDEN_TR[neden]}"
        ek = ""
        if son_tarama_utc is not None:
            ek = f"\nSon arşiv taraması: {son_tarama_utc.astimezone(_TRT_TZ).strftime('%d.%m %H:%M TSİ')}"
        return f"📰 {ticker} · Son {pencere_gun} günde doğrulanmış KAP bildirimi yok.{ek}"

    # Sembol verilmediyse: aktif hisse evreninde son 48 saatteki doğrulanmış KAP'lar
    hisseler = active_kap_universe(evren)
    bulunanlar: list[tuple[float, str, str, str, str]] = []
    max_age = timedelta(days=max(1, int(ozet_gun)))
    son_tarama_iso: str | None = None
    try:
        with open_archive(path) as arsiv:
            stats = arsiv.stats(origin=origin)
            son_tarama_iso = str(stats.get("son_tarama") or "") or None
            for ticker in hisseler:
                res = arsiv.alarm_baglami(ticker, simdi_utc, max_age=max_age, origin=origin)
                if res.get("durum") != "var" or not isinstance(res.get("baglam"), Mapping):
                    continue
                b = res["baglam"]
                y_utc = _kap_dt_utc(b.get("yayin_zamani"))
                if y_utc is not None and y_utc > simdi_utc:
                    continue
                konu_raw = str(b.get("konu") or "").strip()
                konu = _KAP_KONU_TR.get(konu_raw, konu_raw or "bildirim")
                yas = _kap_yas_etiketi(y_utc, simdi_utc)
                olay = _kap_temiz_metin(b.get("olay"), 75)
                bulunanlar.append((y_utc.timestamp() if y_utc else 0.0, ticker, yas, konu, olay))
    except (ValueError, OSError, sqlite3.Error) as exc:
        logger.warning("KAP toplu özet okunamadı: %s", exc)
        return "⚠️ KAP arşivi şu an okunamadı; biraz sonra tekrar deneyin."

    saat_pencere = max(1, int(ozet_gun)) * 24
    if not bulunanlar:
        if not son_tarama_iso:
            return "⏳ KAP arşivi henüz ilk taramasını tamamlamadı."
        st_utc = _kap_dt_utc(son_tarama_iso)
        st_tr = st_utc.astimezone(_TRT_TZ).strftime("%d.%m %H:%M TSİ") if st_utc else son_tarama_iso
        return (
            f"📰 Son {saat_pencere} saatte doğrulanmış öne çıkan KAP bildirimi yok "
            f"({len(hisseler)} hisse).\n"
            f"Son tarama: {st_tr} · Tek hisse (7g): /kap THYAO"
        )

    bulunanlar.sort(key=lambda x: (-x[0], x[1]))
    satirlar = [f"📰 Son {saat_pencere}s KAP Bildirimleri · {simdi_trt.strftime('%d.%m %H:%M')} ({len(bulunanlar)} hisse)", ""]
    for _ts, ticker, yas, konu, olay in bulunanlar[: max(1, int(maks_liste))]:
        meta = " · ".join(p for p in (yas, konu) if p)
        satirlar.append(f"• {ticker} ({meta})" + (f": {olay}" if olay else ""))
    if len(bulunanlar) > maks_liste:
        satirlar.append(f"… {len(bulunanlar) - maks_liste} hisse daha")
    satirlar.append("")
    satirlar.append("Detay: /kap SEMBOL (son 7 gün) · 📌 yatırım tavsiyesi değildir")
    return "\n".join(satirlar)


_SELECT_COKLU_KAP = """
SELECT v.ticker, v.answer, v.published, v.disclosure_id
FROM alarm_versions v
WHERE v.origin = :origin
  AND v.published BETWEEN :since AND :at
  AND v.known <= :at
  AND v.answer IS NOT NULL
  AND (v.valid_until IS NULL OR :at < v.valid_until)
  AND (:ticker IS NULL OR v.ticker = :ticker)
  AND NOT EXISTS (
    SELECT 1 FROM alarm_versions other
    WHERE other.origin = v.origin
      AND other.disclosure_id = v.disclosure_id
      AND other.known <= :at
      AND (other.strength, other.known) >= (v.strength, v.known)
      AND other.version != v.version
  )
  AND NOT EXISTS (
    SELECT 1 FROM alarm_replacements r
    WHERE r.origin = v.origin
      AND r.target = v.disclosure_id
      AND r.known <= :at
  )
ORDER BY v.published DESC, v.disclosure_id DESC
LIMIT :limit
"""


def kap_haber_baglami_topla(
    hisse: str | None = None,
    *,
    now: datetime | None = None,
    evren: Sequence[str] | None = None,
    arsiv_yolu: str | Path | None = None,
    days: int | None = None,
    limit: int | None = None,
    max_per_ticker: int = 2,
    origin: Origin = "kap_arsiv",
) -> dict[str, Any]:
    """`/haber` AI yorumu için yerel KAP arşivinden çoklu doğrulanmış kayıt toplar.

    Salt-okunur ve ağsızdır. Tek hissede son `days` (varsayılan `KAP_MAX_YAS_GUN`)
    içinden en yeni `limit` (varsayılan 5) bildirimi, şirket unvanını, 30 günlük
    sıklığı ve varsa bekleyen bildirim uyarısını döner. Genel modda (`hisse=None`)
    evrendeki en yeni `limit` (varsayılan 10) bildirimi hisse başı en fazla
    `max_per_ticker` ile sınırlar.
    """
    simdi_utc = _normalize_trigger_time(now)
    ticker = normalize_bist_ticker(hisse) if hisse else None
    aktif_evren = set(active_kap_universe(evren))
    in_universe = (ticker in aktif_evren) if ticker else True
    pencere_gun = (
        max(1, int(days))
        if days is not None
        else (max(1, int(_resolve_max_age(None).days)) if ticker else 3)
    )
    kayit_limiti = max(1, int(limit if limit is not None else (5 if ticker else 10)))
    base: dict[str, Any] = {
        "status": "empty",
        "symbol": ticker,
        "days": pencere_gun,
        "in_archive_universe": in_universe,
        "company_title": None,
        "last_scan": None,
        "habit": None,
        "pending_disclosure": None,
        "items": [],
    }
    if not config.kap_baglam_enabled():
        base["status"] = "disabled"
        return base
    path = Path(arsiv_yolu) if arsiv_yolu is not None else kap_arsiv_yolu()
    if not path.is_file():
        base["status"] = "no_archive"
        return base

    since_utc = simdi_utc - timedelta(days=pencere_gun)
    at_stamp = simdi_utc.isoformat(timespec="microseconds")
    since_stamp = since_utc.isoformat(timespec="microseconds")
    taze_esik_sn = max(600.0, float(getattr(config, "KAP_TARAMA_ARALIK_SN", 180) or 180) * 2.0)

    try:
        with open_archive(path) as arsiv:
            stats = arsiv.stats(origin=origin)
            last_scan_iso = str(stats.get("son_tarama") or "") or None
            base["last_scan"] = last_scan_iso

            if ticker:
                for entry in arsiv.load_companies(max_age=None):
                    if entry.ticker.upper() == ticker:
                        base["company_title"] = _kap_temiz_metin(entry.title, 120) or None
                        break
                base["habit"] = arsiv.sirket_profili(ticker, simdi_utc, origin=origin)
                tek = arsiv.alarm_baglami(
                    ticker, simdi_utc, max_age=timedelta(days=pencere_gun), origin=origin
                )
                if isinstance(tek.get("bekleyen_bildirim"), Mapping):
                    base["pending_disclosure"] = dict(tek["bekleyen_bildirim"])
                elif tek.get("neden") in {"detay_bekleniyor", "surum_celiskisi"}:
                    base["pending_disclosure"] = {"neden": str(tek["neden"])}

            sql_limit = kayit_limiti if ticker else kayit_limiti * 4
            with arsiv._lock:
                tablo = arsiv._db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alarm_versions'"
                ).fetchone()
                rows = (
                    arsiv._db.execute(
                        _SELECT_COKLU_KAP,
                        {
                            "origin": origin,
                            "ticker": ticker,
                            "since": since_stamp,
                            "at": at_stamp,
                            "limit": sql_limit,
                        },
                    ).fetchall()
                    if tablo is not None
                    else []
                )

            per_ticker: dict[str, int] = {}
            items: list[dict[str, Any]] = []
            for row_ticker, raw_answer, raw_pub, disc_id in rows:
                t_code = str(row_ticker or "").strip().upper()
                if not ticker and aktif_evren and t_code not in aktif_evren:
                    continue
                if not ticker:
                    adet = per_ticker.get(t_code, 0)
                    if adet >= max(1, int(max_per_ticker)):
                        continue
                    per_ticker[t_code] = adet + 1
                try:
                    baglam = json.loads(raw_answer)
                except (TypeError, ValueError):
                    continue
                if not isinstance(baglam, Mapping):
                    continue
                pub_utc = _kap_dt_utc(raw_pub)
                if pub_utc is not None and pub_utc > simdi_utc:
                    continue
                konu_raw = str(baglam.get("konu") or "").strip()
                konu_tr = _KAP_KONU_TR.get(konu_raw, konu_raw or "bildirim")
                seans_raw = seans_durumu(pub_utc) if pub_utc is not None else ""
                seans_tr = _KAP_SEANS_TR.get(seans_raw, seans_raw)
                olay = _kap_temiz_metin(baglam.get("olay"), 520)
                onemi = _kap_temiz_metin(baglam.get("onemi"), 180)
                rev = arsiv.revizyon_bilgisi(int(disc_id), origin=origin)
                kaynak_url = str(baglam.get("kaynak") or "").strip()
                if not kaynak_url.startswith("https://") and origin == "kap_arsiv":
                    kaynak_url = f"https://www.kap.org.tr/tr/Bildirim/{int(disc_id)}"
                snippet = olay
                if onemi and onemi not in snippet:
                    snippet = f"{snippet} | Ölçek/not: {onemi}" if snippet else onemi
                items.append({
                    "source_id": f"K{len(items) + 1}",
                    "kind": "kap_arsiv",
                    "ticker": t_code,
                    "topic": konu_raw or "bildirim",
                    "topic_label": konu_tr,
                    "title": f"{t_code} — {konu_tr} (KAP #{int(disc_id)})",
                    "snippet": snippet or konu_tr,
                    "published_at": pub_utc.isoformat() if pub_utc is not None else str(raw_pub or ""),
                    "publication_time_verified": pub_utc is not None,
                    "session": seans_tr,
                    "age_label": _kap_yas_etiketi(pub_utc, simdi_utc),
                    "revision": rev is not None,
                    "domain": "kap.org.tr",
                    "url": kaynak_url if kaynak_url.startswith("https://") else "",
                })
                if len(items) >= kayit_limiti:
                    break
    except (ValueError, OSError, sqlite3.Error) as exc:
        logger.warning("KAP haber bağlamı okunamadı (%s): %s", ticker or "genel", exc)
        base["status"] = "error"
        return base

    base["items"] = items
    if items:
        base["status"] = "ok"
    elif not base["last_scan"]:
        base["status"] = "no_scan"
    else:
        st_utc = _kap_dt_utc(base["last_scan"])
        if st_utc is not None and (simdi_utc - st_utc).total_seconds() > taze_esik_sn:
            base["status"] = "stale"
        else:
            base["status"] = "empty"
    return base


