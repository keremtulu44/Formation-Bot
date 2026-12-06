"""AI alarm kuyruğu köprüsü: tarama → SQLite kuyruk → AI → teslim.

Tarama AI'ı beklemez. Olay SQLite kuyruğuna alınır; işçi AI'ı çalıştırır ve
sonucu (AI'lı ya da düz kart) teslim katmanına devreder. Sınırlar:

  * Kuyruğa alınamazsa çağıran senkron AI/düz kart yedeğine döner; bu yol
    bekleyebilir ve gerçek Telegram teslimi ayrıca doğrulanmalıdır.
  * Kuyruk tamamlanması Telegram teslimi değildir. Özel alarm outbox'ları
    belirsiz gönderimi incelemeye alır; normal formasyon DM teslim kuyruğu
    belirsiz isteği tekrar deneyebilir. Kesin bir kez teslim garantisi yoktur.
  * Geçici diskte redeploy bekleyen işleri silebilir; kart henüz gönderilmemiş
    olabilir. Yol ayarı tek başına disk kalıcılığını kanıtlamaz.
"""
from __future__ import annotations

from datetime import datetime
import json
import logging
import math
import threading
from pathlib import Path
from typing import Any

import config

from ai_prompt.alarm_queue import (
    AlarmJobStore,
    AlarmJobWorker,
    QueueFull,
    decode_frame,
    encode_frame,
)

logger = logging.getLogger(__name__)

# Teslim aktarımı bu kadar kez başarısız olursa iş incelemeye alınır; aksi halde
# `ready` durumundaki iş tekrar anahtarını sonsuza dek meşgul tutardı.
_MAX_TESLIM_DENEME = 20

_KILIT = threading.RLock()
_RUNTIME: "_Runtime | None" = None
_SAYACLAR: dict[str, int] = {
    "kuyruga_alindi": 0,
    "kuyrukta_tekrar": 0,
    "kuyruga_alinamadi": 0,
    "ai_ile_teslim": 0,
    "duz_kart_teslim": 0,
    "teslim_ertelendi": 0,
    "teslim_inceleme": 0,
}


class _Runtime:
    def __init__(self, store: AlarmJobStore, worker: AlarmJobWorker, notifier: Any):
        self.store = store
        self.worker = worker
        self.notifier = notifier


def _say(ad: str, miktar: int = 1) -> None:
    with _KILIT:
        _SAYACLAR[ad] = int(_SAYACLAR.get(ad, 0)) + miktar


def _runtime() -> "_Runtime | None":
    with _KILIT:
        return _RUNTIME


def kuyruk_aktif() -> bool:
    return _runtime() is not None


# --- yaşam döngüsü -----------------------------------------------------------

def baslat(notifier: Any, *, data_dir: str | None = None) -> bool:
    """Kuyruğu ve işçiyi başlat. Başlatılamazsa çağıran senkron yedeği kullanır."""
    global _RUNTIME
    with _KILIT:
        if _RUNTIME is not None:
            return True
        if not bool(getattr(config, "AI_ALARM_KUYRUK_AKTIF", True)):
            logger.info("AI alarm kuyruğu kapalı (AI_ALARM_KUYRUK_AKTIF=0); senkron yedek yolu kullanılacak")
            return False
        dizin = (str(getattr(config, "AI_ALARM_KUYRUK_DIZINI", "") or "").strip()
                 or data_dir or str(getattr(config, "DATA_DIR", ".")))
        store = None
        try:
            store = AlarmJobStore(Path(dizin) / "ai_alarm_kuyrugu.sqlite",
                                  max_pending=int(getattr(config, "AI_ALARM_KUYRUK_DERINLIK", 50)))
            worker = AlarmJobWorker(
                store, _ai_calistir, _teslime_devret,
                timeout=float(config.ai_alarm_is_butce_sn()),
                interval=1.0,
                concurrency=int(getattr(config, "AI_ALARM_ESZAMANLI", 3)),
                max_wait=float(getattr(config, "AI_ALARM_KUYRUK_BEKLEME_SN", 600)),
                handoff_backoff=float(getattr(config, "AI_ALARM_TESLIM_TEKRAR_SN", 15)),
            )
            worker.start()
        except Exception as exc:  # noqa: BLE001 - kuyruk yoksa senkron yedek çalışır
            if store is not None:
                try:
                    store.close()
                except Exception as kapatma_hatasi:  # noqa: BLE001
                    logger.debug("AI alarm deposu kapatılamadı: %s", type(kapatma_hatasi).__name__)
            logger.error("AI alarm kuyruğu başlatılamadı (%s); senkron yedek yolu kullanılacak",
                         type(exc).__name__)
            return False
        _RUNTIME = _Runtime(store, worker, notifier)
        # Önceki süreç ayırma yapıp işi kuyruğa yazamadan düşmüş (ya da geçici
        # diskte kuyruk silinmiş) olabilir: karşılığı olmayan ayırmalar hikâye
        # kapısını kilitlerdi; açılışta temizlenir.
        try:
            delivery = getattr(notifier, "_delivery", None)
            if delivery is not None:
                # Defter satırının kimliği olay kimliğidir; iş kimliği onun
                # "formasyon:" önekli hâlidir.
                gecerli = {jid.split(":", 1)[1] if jid.startswith("formasyon:") else jid
                           for jid in store.in_flight_ids("formasyon:")}
                silinen = int(delivery.temizle_ai_ayirmalari(gecerli) or 0)
                if silinen:
                    logger.warning("AI alarm kuyruğu: karşılığı kalmamış %d teslim ayırması "
                                   "temizlendi", silinen)
        except Exception as exc:  # noqa: BLE001 - açılışı bozmasın
            logger.warning("AI alarm ayırmaları karşılaştırılamadı (%s)", type(exc).__name__)
        logger.info("AI alarm kuyruğu hazır: %s · eşzamanlı %d · iş bütçesi %d sn",
                    store.path, worker.concurrency, int(worker.timeout))
        return True


def _depoyu_kapat(rt: _Runtime) -> None:
    try:
        rt.store.close()
    except Exception as exc:  # noqa: BLE001 - kapanışı bozmasın
        logger.warning("AI alarm deposu kapatılamadı: %s", type(exc).__name__)


def _teslim_bitince_kapat(rt: _Runtime) -> None:
    # Gecikmiş ağ yanıtı tamamlanıp SQLite durumuna yazılmadan kilidi bırakma.
    # Daemon, ana süreç normal ya da zorla bitince sonlanabilir; bu yaklaşım
    # kalıcı disk veya Telegram'ın kesin-bir-kez teslim garantisi sağlamaz.
    try:
        if rt.worker.wait_stopped():
            _depoyu_kapat(rt)
    except Exception as exc:  # noqa: BLE001 - kilidi erken bırakmaktansa koru
        logger.warning("AI alarm kapanış beklemesi başarısız: %s", type(exc).__name__)


def durdur() -> None:
    global _RUNTIME
    with _KILIT:
        rt = _RUNTIME
        _RUNTIME = None
    if rt is None:
        return
    tamamlandi = False
    try:
        tamamlandi = rt.worker.stop(5.0)
    except Exception as exc:  # noqa: BLE001 - kapanışı bozmasın
        logger.warning("AI alarm işçisi durdurulamadı: %s", type(exc).__name__)
    if tamamlandi:
        _depoyu_kapat(rt)
    else:
        logger.warning("AI alarm teslimi hâlâ sürüyor; süreç yaşadığı sürece depo kilidi korunacak")
        threading.Thread(target=_teslim_bitince_kapat, args=(rt,),
                         name="ai-alarm-close", daemon=True).start()


def durum() -> dict[str, Any]:
    """`/health` ve `/durum` için kuyruk/teslim görünürlüğü."""
    rt = _runtime()
    with _KILIT:
        sayaclar = dict(_SAYACLAR)
    if rt is None:
        return {
            "aktif": False,
            "neden": "kapali" if not bool(getattr(config, "AI_ALARM_KUYRUK_AKTIF", True)) else "baslatilmadi",
            "kopru_sayaclari": sayaclar,
        }
    try:
        ozet = rt.worker.status()
    except Exception as exc:  # noqa: BLE001 - görünürlük botu düşürmesin
        return {"aktif": True, "hata": type(exc).__name__, "kopru_sayaclari": sayaclar}
    ozet["aktif"] = True
    # İşçi kendi sayaçlarını `sayaclar` altında taşır; köprünün sayıları ayrı tutulur.
    ozet["kopru_sayaclari"] = sayaclar
    # Bir yolun açıkça ayarlanmış olması o yola kalıcı disk bağlandığını
    # kanıtlamaz; DATA_DIR de hem geçici hem kalıcı bir mount olabilir. Altyapı
    # sürekliliği bu süreçten belirlenemediği için eski boolean alanı bilinmeyen
    # (JSON null) olarak koru; operatör mount ve restart davranışını doğrulasın.
    ozet["gecici_disk"] = None
    ozet["disk_kaliciligi"] = "dogrulanmadi"
    return ozet


def kuyrukta_anahtar(anahtar: str) -> bool:
    """Bu tekrar anahtarıyla bekleyen/çalışan AI işi var mı? (Stabil/domain cooldown'u)"""
    rt = _runtime()
    if rt is None:
        return False
    try:
        return bool(rt.store.in_flight_dedup(str(anahtar)))
    except Exception:  # noqa: BLE001 - okuma hatası taramayı durdurmasın
        return False


def gunluk_sayac_artir(ad: str, miktar: int = 1) -> None:
    """Kuyruk işçisi teslim ettiği kartın günlük sayacını da artırsın."""
    try:
        import main as _pkg

        _pkg.daily_stats[ad] = int(_pkg.daily_stats.get(ad) or 0) + int(miktar)
    except Exception as exc:  # noqa: BLE001 - sayaç hatası teslimi bozmasın
        logger.debug("Günlük sayaç yazılamadı (%s): %s", ad, type(exc).__name__)


# --- yardımcılar ---------------------------------------------------------------

def _iso(deger: Any) -> str | None:
    if deger is None:
        return None
    try:
        return deger.isoformat() if hasattr(deger, "isoformat") else str(deger)
    except (TypeError, ValueError):
        return str(deger)


def _oncedonustur(deger: Any) -> Any:
    """numpy dizileri, NaN/Inf ve pandas NA'yı JSON güvenli hale getir."""
    import numpy as np

    try:
        import pandas as pd
    except Exception:  # pragma: no cover - pandas olmadan köprü çalışmaz
        pd = None
    if pd is not None and (deger is pd.NaT or deger is getattr(pd, "NA", object())):
        return None
    if isinstance(deger, np.ndarray):
        return [_oncedonustur(v) for v in deger.tolist()]
    if isinstance(deger, np.generic):
        return _oncedonustur(deger.item())
    if isinstance(deger, dict):
        return {str(k): _oncedonustur(v) for k, v in deger.items()}
    if isinstance(deger, (list, tuple)):
        return [_oncedonustur(v) for v in deger]
    if isinstance(deger, float) and (math.isnan(deger) or math.isinf(deger)):
        return None
    return deger


def _snapshot(deger: Any) -> Any:
    """Teslim katmanının kendi tagged codec'iyle uyumlu JSON güvenli kopya."""
    from notification_delivery import snapshot_to_json

    return snapshot_to_json(_oncedonustur(deger))


def _hedef(notifier: Any) -> dict[str, str | None]:
    dm = str(getattr(notifier, "chat_id", "") or "").strip() if getattr(notifier, "enabled", False) else ""
    pub = (str(getattr(notifier, "public_chat_id", "") or "").strip()
           if getattr(notifier, "public_enabled", False) else "")
    return {"dm": dm or None, "public": pub or None}


def _hedef_json(notifier: Any) -> str:
    return json.dumps(_hedef(notifier), sort_keys=True)


def _birak(delivery: Any, veri: Any) -> None:
    """Kuyruk ayırmalarını geri al (yalnız gönderilmemişse)."""
    if delivery is None:
        return
    for ad in ("release", "release_public"):
        try:
            getattr(delivery, ad)(veri)
        except Exception as exc:  # noqa: BLE001 - ayırma geri alınamazsa görünür kalsın
            logger.warning("AI alarm ayırması geri alınamadı (%s): %s", ad, type(exc).__name__)


def _onceki_kayit(rt: "_Runtime", job_id: str) -> str:
    """'' (kayıt yok) | 'uctu' (bekliyor/çalışıyor/teslim sırası) | 'tamam' | 'inceleme'."""
    row = rt.store.get(job_id)
    if row is None:
        return ""
    state = str(row.get("state") or "")
    if state == "complete":
        return "tamam"
    if state == "review":
        return "inceleme"
    return "uctu"


def _kaydet(rt: "_Runtime", job_id: str, notifier: Any, payload: dict[str, Any], *,
            kind: str, dedup_key: str = "") -> bool:
    """Depoya yaz. Hata/taşma → False; çağıran senkron yedeğe döner."""
    try:
        created = rt.store.submit(job_id, _hedef_json(notifier), payload, kind=kind, dedup_key=dedup_key)
    except QueueFull as exc:
        _say("kuyruga_alinamadi")
        logger.warning("%s; senkron yedek yolu kullanılacak", exc)
        return False
    except Exception as exc:  # noqa: BLE001 - serileştirme/disk hatası
        _say("kuyruga_alinamadi")
        logger.warning("AI alarm kuyruğa alınamadı (%s); senkron yedek yolu kullanılacak", type(exc).__name__)
        return False
    if not created:
        _say("kuyrukta_tekrar")
        return False
    _say("kuyruga_alindi")
    rt.worker.wake()
    return True


# --- kuyruğa alma (üç alarm yolu) ---------------------------------------------

def formasyon_alarmi_kuyruga_al(alert_data: dict[str, Any], *, df_1h: Any, df_1d: Any, as_of: Any,
                                 notifier: Any, dm_gerekli: bool, public_gerekli: bool,
                                 dm_engel: bool) -> bool:
    """Formasyon alarmını kuyruğa al. True → tarama DM/public gönderimini atlar.

    Dönen False: kuyruk yok/dolu/serileştirilemedi veya kayıt incelemede;
    çağıran senkron AI/düz kart yolunu sürdürür.
    """
    from notification_delivery import event_id, snapshot_from_json

    rt = _runtime()
    if rt is None or not isinstance(alert_data, dict):
        _say("kuyruga_alinamadi")
        return False
    delivery = getattr(notifier, "_delivery", None)
    with _KILIT:
        # Ayırma ve teslim aynı JSON biçiminden kimliklenir: teslimdeki olay
        # kimliği ayırmadakiyle birebir aynı olmalı (zaman alanları ISO'ya döner).
        try:
            snap_json = _snapshot(alert_data)
            snap = snapshot_from_json(snap_json)
            job_id = "formasyon:" + event_id(snap)
        except Exception as exc:  # noqa: BLE001 - serileştirilemeyen payload
            _say("kuyruga_alinamadi")
            logger.warning("AI alarm kaydı hazırlanamadı (%s); senkron yedek yolu kullanılacak", type(exc).__name__)
            return False
        try:
            durum = _onceki_kayit(rt, job_id)
        except Exception as exc:  # noqa: BLE001
            _say("kuyruga_alinamadi")
            logger.warning("AI alarm deposu okunamadı (%s); senkron yedek yolu kullanılacak", type(exc).__name__)
            return False
        if durum == "tamam":
            # Bu olay kuyruktan teslim edilmiş: tarama yeniden kart basmamalı.
            alert_data["_ai_kuyrukta"] = True
            return True
        if durum == "uctu":
            _say("kuyrukta_tekrar")
            alert_data["_ai_kuyrukta"] = True
            return True
        if durum == "inceleme":
            return False  # teslim edilememiş: düz kart yolu yeniden denesin
        dm_aktif = bool(dm_gerekli) and not dm_engel and bool(getattr(notifier, "enabled", False))
        if dm_aktif:
            try:
                if delivery is None or not delivery.reserve(snap):
                    return False  # tekrar/başka kapı: mevcut yol karar versin
            except Exception as exc:  # noqa: BLE001
                logger.warning("AI alarm teslim ayırması yapılamadı (%s); senkron yedek yolu kullanılacak",
                               type(exc).__name__)
                return False
        pub_bekleniyor = bool(public_gerekli)
        public_kabul = getattr(notifier, "public_kabul_eder_mi", None)
        if not pub_bekleniyor and callable(public_kabul):
            try:
                # Public AI kapalı olsa bile normal kartın teslimini takip et.
                pub_bekleniyor = bool(public_kabul(snap))
            except Exception as exc:
                logger.warning("AI alarm public ön kontrolü okunamadı (%s)", type(exc).__name__)
        pub_ayrildi = False
        if public_gerekli and delivery is not None and getattr(notifier, "public_enabled", False):
            try:
                pub_ayrildi = bool(delivery.reserve_public(snap))
            except Exception as exc:  # noqa: BLE001
                logger.warning("AI alarm public ayırması yapılamadı (%s)", type(exc).__name__)
        try:
            payload = {
                "surum": 1,
                "yol": "formasyon",
                "ai": {
                    "sembol": str(alert_data.get("stock_name") or "").strip().upper(),
                    "timeframe": str(alert_data.get("timeframe") or "4h").strip().lower(),
                    "as_of": _iso(as_of),
                    "df_1h": encode_frame(df_1h),
                    "df_1d": encode_frame(df_1d),
                },
                "teslim": {
                    "alert": snap_json,
                    "dm_engel": bool(dm_engel),
                    "public_ayrildi": pub_ayrildi,
                    "public_bekleniyor": pub_bekleniyor,
                },
            }
        except Exception as exc:  # noqa: BLE001 - payload kurulamadı
            _birak(delivery, snap)
            _say("kuyruga_alinamadi")
            logger.warning("AI alarm kaydı hazırlanamadı (%s); senkron yedek yolu kullanılacak", type(exc).__name__)
            return False
        if not _kaydet(rt, job_id, notifier, payload, kind="formasyon"):
            _birak(delivery, snap)
            return False
    alert_data["_ai_kuyrukta"] = True
    return True


def stabil_alarmi_kuyruga_al(cand: Any, *, frames: Any, notifier: Any, state_path: str | None,
                             duz_metin: str, dm_ai: bool, pub_ai: bool) -> bool:
    """Stabil 4s tekil kartını kuyruğa al. True → teslim ve state işaretleme işçide."""
    from public_aux_outbox import auxiliary_event_id

    rt = _runtime()
    if rt is None:
        _say("kuyruga_alinamadi")
        return False
    job_id = auxiliary_event_id("stabil", [(cand.symbol, cand.bar_open_ts)])
    with _KILIT:
        try:
            durum = _onceki_kayit(rt, job_id)
        except Exception as exc:  # noqa: BLE001
            _say("kuyruga_alinamadi")
            logger.warning("AI alarm deposu okunamadı (%s); senkron yedek yolu kullanılacak", type(exc).__name__)
            return False
        if durum == "tamam":
            return True  # state dosyası kaybolsa bile aynı olay ikinci kez basılmaz
        if durum == "uctu":
            _say("kuyrukta_tekrar")
            return True
        if durum == "inceleme":
            return False
        try:
            df_1h, df_1d, as_of = frames
            from bot.stabil_service import _stabil_public_identity

            kimlik = _stabil_public_identity(cand)
            payload = {
                "surum": 1,
                "yol": "stabil",
                "ai": {
                    "sembol": str(cand.symbol).strip().upper(),
                    "timeframe": "4h",
                    "as_of": _iso(as_of),
                    "df_1h": encode_frame(df_1h),
                    "df_1d": encode_frame(df_1d),
                    "sinyal": {
                        "pattern_name": kimlik["pattern_name"],
                        "state": "STABIL_GERI_ALIM",
                        "close_price": cand.close_price,
                        "bar_metni": cand.bar_label,
                        "direction": "yukarı",
                        "support_level": cand.support_level,
                        "reclaim_kind": getattr(cand.behavior, "reclaim_kind", None),
                        "bar_open": cand.bar_open_ts,
                        "bar_close": cand.bar_close_ts,
                        "reasons": list(cand.card_lines or ()),
                    },
                },
                "teslim": {
                    "duz_metin": str(duz_metin),
                    "event_id": job_id,
                    "identity": _snapshot(kimlik),
                    "graphics_public": _snapshot(cand.grafik_verisi_public),
                    "state_path": state_path,
                    "isaret": {
                        "symbol": cand.symbol,
                        "last_bar_open": cand.bar_open_ts,
                        "last_bar_close": cand.bar_close_ts,
                        "kind": getattr(cand.behavior, "reclaim_kind", None),
                        "signal_status": "active",
                    },
                },
            }
        except Exception as exc:  # noqa: BLE001
            _say("kuyruga_alinamadi")
            logger.warning("Stabil AI alarm kaydı hazırlanamadı (%s); senkron yedek yolu kullanılacak",
                           type(exc).__name__)
            return False
        if not _kaydet(rt, job_id, notifier, payload, kind="stabil", dedup_key=str(cand.symbol)):
            return False
    return True


def domain_alarmi_kuyruga_al(cand: Any, *, frames: Any, notifier: Any, state_path: str | None,
                             duz_metin: str, dm_ai: bool, pub_ai: bool) -> bool:
    """Teknik tetikleme (yeni domain) tekil kartını kuyruğa al."""
    from public_aux_outbox import auxiliary_event_id

    rt = _runtime()
    if rt is None:
        _say("kuyruga_alinamadi")
        return False
    job_id = auxiliary_event_id("domain", [(cand.symbol, cand.timeframe, cand.bar_open)])
    with _KILIT:
        try:
            durum = _onceki_kayit(rt, job_id)
        except Exception as exc:  # noqa: BLE001
            _say("kuyruga_alinamadi")
            logger.warning("AI alarm deposu okunamadı (%s); senkron yedek yolu kullanılacak", type(exc).__name__)
            return False
        if durum == "tamam":
            return True
        if durum == "uctu":
            _say("kuyrukta_tekrar")
            return True
        if durum == "inceleme":
            return False
        try:
            df_1h, df_1d, as_of = frames
            identity = {"stock_name": cand.symbol, "timeframe": cand.timeframe,
                        "state": "YENI_DOMAIN", "pattern_name": "DOMAİN TETİKLEME"}
            payload = {
                "surum": 1,
                "yol": "domain",
                "ai": {
                    "sembol": str(cand.symbol).strip().upper(),
                    "timeframe": str(cand.timeframe).strip().lower(),
                    "as_of": _iso(as_of),
                    "df_1h": encode_frame(df_1h),
                    "df_1d": encode_frame(df_1d),
                    "sinyal": {
                        "pattern_name": "Teknik Tetikleme",
                        "state": "YENI_DOMAIN",
                        "close_price": cand.close_price,
                        "bar_metni": cand.bar_label,
                        "support_level": cand.support_level,
                        "relation": cand.relation,
                        "bar_open": cand.bar_open,
                        "bar_close": cand.bar_close,
                        "reasons": list(cand.card_lines) if cand.card_lines else list(cand.reasons),
                        "summary": cand.relation,
                    },
                },
                "teslim": {
                    "duz_metin": str(duz_metin),
                    "event_id": job_id,
                    "identity": _snapshot(identity),
                    "state_path": state_path,
                    "aday": _snapshot({
                        "symbol": cand.symbol, "timeframe": cand.timeframe,
                        "bar_open": cand.bar_open, "bar_close": cand.bar_close,
                        "bar_label": cand.bar_label, "bar_index": cand.bar_index,
                        "close_price": cand.close_price, "support_level": cand.support_level,
                        "dist_atr": cand.dist_atr, "relation": cand.relation,
                        "reasons": list(cand.reasons), "volume_rvol": cand.volume_rvol,
                        "volume_tier": cand.volume_tier, "volume_source": cand.volume_source,
                        "data_quality": cand.data_quality, "card_lines": list(cand.card_lines),
                        "rank_score": cand.rank_score, "grafik_verisi": cand.grafik_verisi,
                        "grafik_verisi_public": cand.grafik_verisi_public,
                        "recent_bar_opens": list(cand.recent_bar_opens),
                    }),
                },
            }
        except Exception as exc:  # noqa: BLE001
            _say("kuyruga_alinamadi")
            logger.warning("Teknik tetikleme AI alarm kaydı hazırlanamadı (%s); senkron yedek yolu kullanılacak",
                           type(exc).__name__)
            return False
        if not _kaydet(rt, job_id, notifier, payload, kind="domain", dedup_key=str(cand.dedup_key)):
            return False
    return True


# --- AI çalıştırma (işçi) -------------------------------------------------------

def _as_of_coz(deger: Any) -> Any:
    """Kuyruktaki ISO metni tarihe çevir (tz yoksa İstanbul duvar saati)."""
    if not isinstance(deger, str) or not deger.strip():
        return deger
    try:
        dt = datetime.fromisoformat(deger.strip().replace("Z", "+00:00"))
    except ValueError:
        return deger
    if dt.tzinfo is None:
        from config import ISTANBUL_TZ

        try:
            dt = ISTANBUL_TZ.localize(dt)
        except Exception:  # noqa: BLE001 - zoneinfo/pytz farkı
            dt = dt.replace(tzinfo=ISTANBUL_TZ)
    return dt


def _ai_calistir(job: dict[str, Any]) -> dict[str, Any]:
    """Kuyruktaki iş için AI yorumunu üret. Hata/başarısızlık düz karta döner."""
    from notification_delivery import snapshot_from_json

    payload = job["payload"]
    ai = payload["ai"]
    df_1h = decode_frame(ai.get("df_1h"))
    df_1d = decode_frame(ai.get("df_1d"))
    as_of = _as_of_coz(ai.get("as_of"))
    if payload.get("yol") == "formasyon":
        from ai_prompt.service import enrich_alarm_with_ai

        alert = snapshot_from_json(payload["teslim"]["alert"])
        ok = enrich_alarm_with_ai(alert, df_1h=df_1h, df_1d=df_1d, as_of=as_of)
        mesaj = alert.get("ai_yorum_mesaji") if ok else None
        if isinstance(mesaj, str) and mesaj.strip():
            # Zenginleşmiş alarmın tamamı saklanır: teslim, senkron yolun
            # bıraktığı kayıtla birebir aynı alanları taşır.
            return {"ai_mesaj": mesaj, "durum": "ok", "alert": _snapshot(alert),
                    "saglayici": alert.get("ai_yorum_saglayici")}
        return {"hata": str(alert.get("ai_yorum_durum") or "hata"),
                "data_note": alert.get("ai_veri_notu")}

    from ai_prompt.service import build_ai_replacement_text_for_signal

    sinyal = dict(ai.get("sinyal") or {})
    metin = build_ai_replacement_text_for_signal(
        symbol=ai["sembol"], timeframe=ai["timeframe"], df_1h=df_1h, df_1d=df_1d,
        as_of=as_of, **sinyal,
    )
    if isinstance(metin, str) and metin.strip():
        return {"ai_mesaj": metin, "durum": "ok"}
    return {"hata": "ai_yok"}


# --- teslime devretme (işçi) ----------------------------------------------------

def _teslime_devret(job: dict[str, Any]) -> str:
    """Sonucu teslim katmanına aktar: 'complete' | 'retry' | 'review'."""
    rt = _runtime()
    if rt is None or rt.notifier is None:
        return "retry"
    notifier = rt.notifier
    payload = job["payload"]
    if job["target"] != _hedef_json(notifier):
        # Hedef (DM/public sohbeti) kuyruğa alındıktan sonra değişti: kart
        # eski kitleye göre hazırlanmıştı, otomatik gönderilmez. Teslim
        # ayırmaları geri bırakılır ki defterde hayalet bekleyen kalmasın.
        _ayirmayi_birak(job, notifier)
        logger.error("AI alarm hedefi değişti (%s); eski hedefe gönderilmeyecek, incelemeye alındı",
                     job["id"])
        _say("teslim_inceleme")
        return "review"
    result = job.get("result") or {}
    hata = job.get("error")
    if isinstance(hata, str) and hata.startswith("handoff:"):
        hata = None  # Eski worker teslim hatasını AI sonucunun üstüne yazabiliyordu.
    ai_mesaj = result.get("ai_mesaj") if not hata else None
    if int(job.get("attempts") or 0) >= _MAX_TESLIM_DENEME:
        _ayirmayi_birak(job, notifier)
        logger.error("AI alarm teslimi %d kez denenip kalıcı yere yazılamadı (%s); "
                     "incelemeye alındı", _MAX_TESLIM_DENEME, job["id"])
        _say("teslim_inceleme")
        return "review"
    try:
        if payload.get("yol") == "formasyon":
            sonuc = _teslim_formasyon(job, notifier, result, hata)
        elif payload.get("yol") == "stabil":
            from bot.stabil_service import stabil_kuyruk_teslimi

            sonuc = stabil_kuyruk_teslimi(notifier, payload["teslim"], ai_mesaj=ai_mesaj)
        elif payload.get("yol") == "domain":
            from bot.domain_alarm_service import domain_kuyruk_teslimi

            sonuc = domain_kuyruk_teslimi(notifier, payload["teslim"], ai_mesaj=ai_mesaj)
        else:
            logger.error("AI alarm işi bilinmeyen yol (%s); incelemeye alındı", payload.get("yol"))
            _say("teslim_inceleme")
            return "review"
    except Exception as exc:  # noqa: BLE001 - kayıt yerinde kalır, yeniden denenir
        logger.warning("AI alarm teslimi aktarılamadı (%s): %s", job["id"], type(exc).__name__)
        return "retry"
    if sonuc == "complete":
        _say("ai_ile_teslim" if ai_mesaj else "duz_kart_teslim")
    elif sonuc == "retry":
        _say("teslim_ertelendi")
    elif sonuc == "review":
        _say("teslim_inceleme")
    return sonuc


def _ayirmayi_birak(job: dict[str, Any], notifier: Any) -> None:
    """Formasyon işinin teslim ayırmalarını (DM + public) geri bırak."""
    try:
        from notification_delivery import snapshot_from_json

        teslim = (job.get("payload") or {}).get("teslim") or {}
        if teslim.get("alert") is None:
            return
        _birak(getattr(notifier, "_delivery", None), snapshot_from_json(teslim["alert"]))
    except Exception as exc:  # noqa: BLE001 - ayırma geri alınamazsa görünür kalsın
        logger.warning("AI alarm ayırması geri alınamadı (%s): %s", job.get("id"),
                       type(exc).__name__)


def _dm_kayitli(notifier: Any, alert: dict[str, Any], delivery: Any) -> bool:
    try:
        kuyrukta = getattr(notifier, "kuyrukta_mi", None)
        if callable(kuyrukta) and kuyrukta(alert):
            return True
        if delivery is not None and delivery.kayitli_mi(alert):
            return True
    except Exception:  # noqa: BLE001 - okuma hatası yeniden denemeyi engellemesin
        return False
    return False


def _teslim_formasyon(job: dict[str, Any], notifier: Any, result: dict[str, Any],
                      hata: str | None) -> str:
    from notification_delivery import snapshot_from_json

    teslim = job["payload"]["teslim"]
    if result.get("alert"):
        alert = snapshot_from_json(result["alert"])
    else:
        alert = snapshot_from_json(teslim["alert"])
        alert["ai_yorum_durum"] = str(hata or result.get("hata") or "yok")
        if result.get("data_note"):
            alert["ai_veri_notu"] = result["data_note"]
    delivery = getattr(notifier, "_delivery", None)
    # Public: kendi kuyruk ayırması tekrar sayılmaz; karar public'in kapılarında.
    # Bülten beklenmez: kart AI işi biter bitmez tek mesaj olarak gider.
    public_kabul_edildi = False
    try:
        public_kabul_edildi = bool(notifier.public_kuyruk(dict(alert)))
    except Exception as exc:  # noqa: BLE001 - public hatası DM'i düşürmesin
        logger.warning("AI alarm public kuyruğuna alınamadı (%s): %s", job["id"], type(exc).__name__)
    try:
        notifier.public_bosalt()
    except Exception as exc:  # noqa: BLE001
        logger.debug("AI alarm public kuyruğu boşaltılamadı: %s", type(exc).__name__)
    ok = False
    if not teslim.get("dm_engel") and bool(getattr(notifier, "enabled", False)):
        try:
            gonder = getattr(notifier, "send_with_prepare", None) or getattr(notifier, "send", None)
            ok = bool(gonder(alert))
        except Exception as exc:  # noqa: BLE001 - belirsiz sonuç yeniden denenir
            logger.warning("AI alarm DM teslimi başarısız (%s): %s", job["id"], type(exc).__name__)
        engel = str(getattr(notifier, "_son_engel", "") or "")
        if not ok and engel != "tekrar" and not _dm_kayitli(notifier, alert, delivery):
            # Hiçbir kalıcı yere yazılmadı: ayırma yerinde kalır, işçi yeniden dener.
            return "retry"
    if ok:
        _formasyon_teslim_sayaclari(alert)
    if teslim.get("public_bekleniyor", teslim.get("public_ayrildi")):
        kayitli = getattr(notifier, "_public_kayitli_mi", None)
        kaydet = getattr(notifier, "_public_durum_kaydet", None)
        if callable(kayitli):
            # Kuyruk kabulü yalnız bellekte kalmış olabilir. Teslim edilmiş
            # mühür veya kuyruk kaydı diske alınmadan AI işini kapatma.
            public_kabul_edildi = bool(kayitli(alert)) and (not callable(kaydet) or kaydet() is not False)
        if not public_kabul_edildi:
            logger.warning("AI alarm public aktarımı tamamlanmadı (%s); yeniden denenecek", job["id"])
            return "retry"
    _birak(delivery, alert)
    return "complete"


def _formasyon_teslim_sayaclari(alert: dict[str, Any]) -> None:
    """Tarama döngüsünün gönderim sonrası yaptığı işaretleri işçi de yapsın."""
    try:
        import main as _pkg

        stock = str(alert.get("stock_name") or "")
        tf = str(alert.get("timeframe") or "")
        state = str(alert.get("state") or "")
        _pkg.daily_stats["alerts_sent"] = int(_pkg.daily_stats.get("alerts_sent") or 0) + 1
        _pkg._gun_sayacini_gonderimle_hizala(stock, tf, state)
        _pkg._live_state.mark_alert_sent(stock, tf)
        _pkg._ileri_test_kaydet(alert)
    except Exception as exc:  # noqa: BLE001 - sayaç hatası teslimi bozmasın
        logger.debug("AI alarm teslim sayaçları yazılamadı: %s", type(exc).__name__)
