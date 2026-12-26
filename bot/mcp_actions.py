"""Dış MCP için yetkilendirilmiş, asenkron işlem araçları.

Bu modül salt-okuma ``mcp_tools`` gövdelerini değiştirmez. Telegram komutlarının
var olan gövdelerini ana döngü dışındaki daemon iş parçacıklarında çalıştırır;
Telegram'a gerçek bir teslim yapmaz. AI ve grafik yanıtları bir capture notifier
üzerinden MCP yanıtına alınır. Tarama ise mevcut ana-döngü FIFO'sunu kullanır ve
tamamlanma kancalarıyla job durumunu günceller.

``MCP_ACTIONS_ENABLED=1`` olmadan bütün yazma/işlem araçları fail-closed döner.
Job geçmişi proses belleğinde tutulur; restart'ta canlı job iddia edilmez.
"""

from __future__ import annotations

import base64
import importlib
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

import config
from bot import mcp_tools as _tools

logger = logging.getLogger(__name__)

_PENDING = object()  # handler ana-döngü tamamlama kancasını bekliyor demektir
_MAX_IMAGE_BYTES = 2 * 1024 * 1024
_MAX_IMAGES = 2
_MAX_IMAGE_TOTAL_BYTES = 4 * 1024 * 1024
_MAX_HISTORY = 25  # base64 sonuçlarıyla bellek kullanımını da sınırlar
_MAX_RESULT_NODES = 1000
_MAX_RESULT_TEXT_CHARS = 250_000
_MAX_RESULT_STRING_CHARS = 10_000
_MAX_BASE64_CHARS = ((_MAX_IMAGE_TOTAL_BYTES + 2) // 3) * 4
_SCAN_JOB_TIMEOUT_SN = 35 * 60  # mevcut 30 dk kuyruk süresine teslim payı
_NOT_KILIDI = threading.RLock()


def _main():
    """main'i çağrı anında bağla; import döngüsünü ve test yamasını koru."""
    import sys

    mod = sys.modules.get("main")
    if mod is None:
        mod = importlib.import_module("main")
    return mod


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _worker_limit() -> int:
    try:
        return max(1, min(8, int(getattr(config, "MCP_ACTION_WORKERS", 3))))
    except (TypeError, ValueError):
        return 3


def _queue_limit() -> int:
    try:
        return max(1, min(100, int(getattr(config, "MCP_ACTION_QUEUE_LIMIT", 20))))
    except (TypeError, ValueError):
        return 20


def _safe_text(deger: Any, limit: int = 1200) -> str:
    """Hata/metin alanını sır sızdırmadan ve yanıt boyutunu sınırlayarak kes."""
    metin = str(deger if deger is not None else "")
    # Sağlayıcı/Telegram hatasında anahtarın kendisi geçmesin. Bilinen anahtarların
    # yanı sıra KEY/TOKEN/SECRET/PASSWORD içeren ortam değişkenlerini de maskele.
    try:
        from secrets_redaction import redact_sensitive_text

        adlar = {
            "MCP_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET",
            "TELEGRAM_CHAT_ID", "AI_WRAPPER_API_KEY", "GEMINI_API_KEY",
            "GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "SUPABASE_SERVICE_ROLE_KEY",
        }
        adlar.update(
            ad for ad in os.environ
            if any(isaret in ad.upper() for isaret in ("KEY", "TOKEN", "SECRET", "PASSWORD"))
        )
        secrets = [os.getenv(ad, "").strip() for ad in adlar if os.getenv(ad, "").strip()]
        secrets.extend(
            str(getattr(config, ad, "") or "").strip()
            for ad in (
                "MCP_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET",
                "TELEGRAM_CHAT_ID", "AI_WRAPPER_API_KEY", "GEMINI_API_KEY",
                "GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "SUPABASE_SERVICE_ROLE_KEY",
            )
            if str(getattr(config, ad, "") or "").strip()
        )
        if secrets:
            metin = redact_sensitive_text(metin, *dict.fromkeys(secrets))
    except Exception:  # noqa: BLE001 - redaction hatasında ham metni asla döndürme
        metin = "[REDACTED]"
    return metin[:max(0, int(limit))]


def _safe_messages(degerler: list[str]) -> list[str]:
    return [_safe_text(deger, limit=_MAX_RESULT_STRING_CHARS) for deger in degerler[-5:]]


def _action_json(deger: Any) -> Any:
    """MCP sonucunu derinlemesine maskele ve düğüm/metin/base64 bütçesini sınırlar.

    ``_json_safe`` yalnız tip dönüşümü yapar; sağlayıcı hatası veya tarama paketi
    içindeki nested string'ler ayrıca redaction gerekir. Base64 alanları görsel
    bütünlüğü için normal metin gibi kesilmez; toplam bütçe aşılırsa None döner.
    """
    try:
        temiz = _tools._json_safe(deger)
    except Exception:  # noqa: BLE001 - bozuk sonuc job'u açıkça hata yapar
        return {
            "durum": "hata", "hata_tipi": "sonuc_donusturulemedi",
            "aciklama": "İşlem sonucu JSON güvenli biçime dönüştürülemedi.",
        }
    budget = {
        "nodes": _MAX_RESULT_NODES,
        "text": _MAX_RESULT_TEXT_CHARS,
        "base64": _MAX_BASE64_CHARS,
    }

    def temizle(nesne: Any, derinlik: int = 0, alan: str = "") -> Any:
        budget["nodes"] -= 1
        if budget["nodes"] < 0 or derinlik > 14:
            return "..."
        if isinstance(nesne, dict):
            sonuc = {}
            for ham_alan, ham_deger in nesne.items():
                alan_adi = _safe_text(ham_alan, limit=200)
                sonuc[alan_adi] = temizle(ham_deger, derinlik + 1, alan_adi)
            return sonuc
        if isinstance(nesne, list):
            return [temizle(ogre, derinlik + 1, alan) for ogre in nesne]
        if isinstance(nesne, str):
            if alan == "base64":
                if len(nesne) > budget["base64"]:
                    return None
                budget["base64"] -= len(nesne)
                return _safe_text(nesne, limit=len(nesne))
            sinir = min(_MAX_RESULT_STRING_CHARS, max(0, budget["text"]))
            if sinir == 0:
                return "..."
            budget["text"] -= min(len(nesne), sinir)
            return _safe_text(nesne, limit=sinir)
        return nesne

    return temizle(temiz)


def _error(arac: str, tip: str, aciklama: Any, **ek: Any) -> dict:
    return {
        "durum": "hata",
        "arac": arac,
        "hata_tipi": tip,
        "aciklama": _safe_text(aciklama),
        **ek,
    }


def _exception(arac: str, exc: BaseException) -> dict:
    # Ham exception metni provider anahtarı/sohbet kimliği içerebilir; yalnız
    # sınıf adını ve kontrollü bir açıklama döndür.
    logger.warning("MCP işlem hatası (%s): %s", arac, type(exc).__name__)
    return _error(arac, type(exc).__name__, "İşlem beklenmedik bir hatayla tamamlanamadı.")


def _gate(arac: str) -> dict | None:
    if not bool(getattr(config, "MCP_ACTIONS_ENABLED", False)):
        return _error(
            arac,
            "mcp_islemleri_kapali",
            "MCP işlem araçları varsayılan olarak kapalıdır. Operatör "
            "MCP_ACTIONS_ENABLED=1 yapmalı; mevcut MCP_TOKEN tek başına yazma yetkisi vermez.",
        )
    if config.shutdown_requested():
        return _error(
            arac, "mcp_kapanis_istendi",
            "MCP işlemi SIGTERM sonrasında başlatılamaz.",
        )
    return None


def _notes_gate(arac: str) -> dict | None:
    kapali = _gate(arac)
    if kapali:
        return kapali
    if not bool(getattr(config, "NOT_AKTIF", True)):
        return _error(arac, "notlar_kapali", "Beklenti notları NOT_AKTIF=0 ile kapalı.")
    return None


def _symbol(value: Any) -> tuple[str, dict | None]:
    return _tools._sembol_dogrula(value)


def _timeframe(value: Any, default: str = "4h") -> tuple[str, dict | None]:
    tf = _tools._tf_normalize(value or default)
    if tf is None:
        return "", _error(
            "timeframe", "gecersiz_tf",
            "Zaman dilimi 1h, 2h, 4h veya 1d olmalı.",
        )
    return tf, None


def _active_universe() -> set[str]:
    return {str(s).strip().upper().removesuffix(".IS") for s in (config.ACTIVE_STOCKS or [])}


def _is_bist_stock(symbol: str) -> bool:
    try:
        return config.sembol_turu(symbol) == "hisse"
    except Exception:  # noqa: BLE001 - config hatasında fail-closed
        return False


def _note_id(value: Any) -> tuple[int, dict | None]:
    if isinstance(value, bool):
        return 0, _error("note_id", "gecersiz_not_id", "Not numarası pozitif tam sayı olmalı.")
    try:
        kimlik = int(str(value).strip().lstrip("#"))
    except (TypeError, ValueError):
        return 0, _error("note_id", "gecersiz_not_id", "Not numarası pozitif tam sayı olmalı.")
    if kimlik <= 0:
        return 0, _error("note_id", "gecersiz_not_id", "Not numarası pozitif tam sayı olmalı.")
    return kimlik, None


def _note_map() -> dict[int, dict]:
    from bot import notes_service

    return {
        int(k["id"]): dict(k)
        for k in notes_service._defter().kayitlar()
        if k.get("id") is not None
    }


def _note_result(value: str) -> str | None:
    deger = str(value or "").strip().casefold()
    return {
        "oldu": "oldu", "yes": "oldu",
        "olmadi": "olmadi", "olmadı": "olmadi", "no": "olmadi",
    }.get(deger)


# ---------------------------------------------------------------------------
# Sınırlı, daemon tabanlı job yöneticisi
# ---------------------------------------------------------------------------

class _ActionManager:
    """Job'ları proses içi tutar; uzun işler ana MCP/uvicorn thread'ini bloke etmez."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._jobs: dict[str, dict] = {}
        self._generation = 0
        self._sem = threading.BoundedSemaphore(_worker_limit())

    def _current_locked(self, job: dict, generation: int) -> bool:
        return (
            self._generation == generation
            and self._jobs.get(job["job_id"]) is job
        )

    def _prune_locked(self) -> None:
        if len(self._jobs) <= _MAX_HISTORY:
            return
        tamamlanmis = [
            j for j in self._jobs.values()
            if j.get("_worker_done") and j.get("islem_durumu") in {"tamamlandi", "hata", "iptal"}
        ]
        tamamlanmis.sort(key=lambda j: j.get("_updated_mono", 0.0))
        for job in tamamlanmis[: max(0, len(self._jobs) - _MAX_HISTORY)]:
            self._jobs.pop(job["job_id"], None)

    def submit(self, action: str, handler: Callable[[str, dict], Any], params: dict) -> dict:
        with self._lock:
            if config.shutdown_requested():
                return _error(
                    action, "mcp_kapanis_istendi",
                    "MCP işlemi SIGTERM sonrası başlatılamaz.",
                )
            self._prune_locked()
            # Ana-döngüye teslim edilen job worker'ı serbest bıraksa da canlı
            # sayılır; aksi hâlde sonsuz bekleyen tarama/timer birikebilir.
            bekleyen = [
                j for j in self._jobs.values()
                if j.get("islem_durumu") in {"kuyrukta", "calisiyor", "ana_dongude_bekliyor"}
            ]
            if len(bekleyen) >= _queue_limit():
                raise RuntimeError("MCP işlem kuyruğu dolu; biraz sonra yeniden deneyin.")
            job_id = uuid.uuid4().hex[:12]
            while job_id in self._jobs:
                job_id = uuid.uuid4().hex[:12]
            simdi = _now()
            job = {
                "job_id": job_id,
                "action": action,
                "islem_durumu": "kuyrukta",
                "olusturuldu": simdi,
                "guncellendi": simdi,
                "sonuc": None,
                "aciklama": "İş kuyruğa alındı; get_action_status ile takip edin.",
                "scan": None,
                "_generation": self._generation,
                "_worker_done": False,
                "_updated_mono": 0.0,
                "_scan_request_ref": None,
                "_scan_request_id": None,
                "_scan_timer": None,
            }
            import time

            job["_updated_mono"] = time.monotonic()
            self._jobs[job_id] = job
            generation = self._generation
            sem = self._sem
            thread = threading.Thread(
                target=self._run,
                args=(generation, sem, job, handler, params),
                name=f"mcp-is-{action}",
                daemon=True,
            )
            thread.start()
            logger.info("MCP işlem kuyruğa alındı: %s (%s)", action, job_id)
            return self._snapshot_locked(job)

    def _run(self, generation: int, sem: threading.BoundedSemaphore,
             job: dict, handler: Callable[[str, dict], Any], params: dict) -> None:
        with sem:
            with self._lock:
                if not self._current_locked(job, generation):
                    return
                job["islem_durumu"] = "calisiyor"
                job["aciklama"] = "İşleniyor; uzun sağlayıcı/AI çağrısı MCP thread'ini bloke etmiyor."
                job["guncellendi"] = _now()
            if config.shutdown_requested():
                self._apply_result(
                    job, generation,
                    _error(job["action"], "mcp_kapanis_istendi",
                           "İşçi SIGTERM sonrasında yeni işlem başlatmadı."),
                )
                return
            try:
                sonuc = handler(job["job_id"], params)
            except BaseException as exc:  # noqa: BLE001 - SystemExit dahil job'u kilitleme
                self._apply_result(job, generation, _exception(job["action"], exc))
                return
            if sonuc is _PENDING:
                with self._lock:
                    if (self._current_locked(job, generation)
                            and job.get("islem_durumu") in {"kuyrukta", "calisiyor"}):
                        # Completion kancası context kurulmadan önce job'u
                        # terminal yapmış olabilir; onu geriye sarma.
                        job["islem_durumu"] = "ana_dongude_bekliyor"
                        job["aciklama"] = (job.get("scan") or {}).get("mesaj") or (
                            "İstek ana tarama döngüsüne alındı; tamamlanma kancası bekleniyor.")
                        job["guncellendi"] = _now()
                        job["_worker_done"] = True
                return
            if sonuc is None:
                sonuc = _error(
                    job["action"], "islem_sonuclanamadi",
                    "İşlem gövdesi sonuç üretmeden döndü; başarı varsayılmadı.")
            self._apply_result(job, generation, sonuc)

    def _apply_result(self, job: dict, generation: int, sonuc: Any) -> None:
        import time

        with self._lock:
            if not self._current_locked(job, generation):
                return
            timer = job.get("_scan_timer")
            if timer is not None:
                timer.cancel()
                job["_scan_timer"] = None
            temiz = _action_json(sonuc)
            if not isinstance(temiz, dict):
                temiz = {"durum": "var", "sonuc": temiz}
            job["sonuc"] = temiz
            job["guncellendi"] = _now()
            job["_updated_mono"] = time.monotonic()
            job["_worker_done"] = True
            job["_scan_request_ref"] = None
            job["_scan_request_id"] = None
            if temiz.get("durum") == "hata":
                job["islem_durumu"] = "hata"
                job["hata_tipi"] = temiz.get("hata_tipi") or "islem_hatasi"
                job["aciklama"] = _safe_text(temiz.get("aciklama") or "İşlem tamamlanamadı.")
                logger.warning("MCP işlem başarısız: %s (%s)", job["action"], job["job_id"])
            else:
                job["islem_durumu"] = "tamamlandi"
                job.pop("hata_tipi", None)
                job["aciklama"] = _safe_text(temiz.get("aciklama") or "İşlem tamamlandı.")
                logger.info("MCP işlem tamamlandı: %s (%s)", job["action"], job["job_id"])
            self._prune_locked()

    def set_scan_context(self, job_id: str, context: dict, request_ref: Any = None) -> None:
        with self._lock:
            if config.shutdown_requested():
                job = self._jobs.get(job_id)
                if job is not None:
                    self._apply_result(
                        job, job.get("_generation", self._generation),
                        _error("request_scan", "mcp_kapanis_istendi",
                               "Tarama isteği SIGTERM sonrası başlatılamadı."),
                    )
                return
            job = self._jobs.get(job_id)
            if job is None or job.get("islem_durumu") not in {
                    "kuyrukta", "calisiyor", "ana_dongude_bekliyor"}:
                return
            if request_ref is None:
                # İstek nesnesi yoksa sonuç kimliği kurulamaz; 35 dk beklemek yerine
                # hemen ve dürüstçe hata üret.
                self._apply_result(
                    job, job.get("_generation", self._generation),
                    _error("request_scan", "tarama_istegi_yakalanamadi",
                           "Tarama isteği ana döngüde yakalanamadı; sonuç doğrulanamadı."),
                )
                return
            job["_scan_request_id"] = context.get("request_id")
            job["scan"] = _action_json(
                {k: v for k, v in context.items() if k != "request_id"})
            job["_scan_request_ref"] = request_ref
            job["aciklama"] = _safe_text(
                context.get("mesaj") or "Ana tarama döngüsünde bekleniyor.")
            eski = job.get("_scan_timer")
            if eski is not None:
                eski.cancel()
            if config.shutdown_requested():
                self._apply_result(
                    job, job.get("_generation", self._generation),
                    _error("request_scan", "mcp_kapanis_istendi",
                           "Tarama zamanlayıcısı SIGTERM sonrasında başlatılamadı."),
                )
                return
            timer = threading.Timer(
                _SCAN_JOB_TIMEOUT_SN, self._expire_scan,
                args=(job_id, job.get("_generation", self._generation)))
            timer.daemon = True
            job["_scan_timer"] = timer
            timer.start()

    def _expire_scan(self, job_id: str, generation: int) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or not self._current_locked(job, generation):
                return
            if job.get("islem_durumu") not in {"kuyrukta", "calisiyor", "ana_dongude_bekliyor"}:
                return
            self._apply_result(
                job, generation,
                _error(
                    "request_scan", "tarama_zaman_asimi",
                    "Tarama 35 dakika içinde doğrulanmış sonuca ulaşamadı; job başarısız işaretlendi.",
                ),
            )

    def _request_job_locked(self, request: dict) -> dict | None:
        """Yalnız nesne kimliği veya açık job_id ile eşleşen job'ı döndür.

        Aynı sembol/argüman kombinasyonuyla tahmin yürütme YOKTUR: aksi hâlde
        aynı parametreli bir Telegram taraması MCP job'unu tamamlayabilirdi.
        """
        if not isinstance(request, dict):
            return None
        for job in self._jobs.values():
            if job.get("action") != "request_scan":
                continue
            if job.get("islem_durumu") not in {"kuyrukta", "calisiyor", "ana_dongude_bekliyor"}:
                continue
            if job.get("_scan_request_ref") is request:
                return job
            if (request.get("mcp_kaynak") == "mcp"
                    and request.get("mcp_job_id")
                    and request.get("mcp_job_id") == job.get("job_id")):
                return job
            if job.get("_scan_request_id") == id(request):
                return job
        return None

    def complete_scan(self, request: dict, result: dict) -> bool:
        with self._lock:
            job = self._request_job_locked(request)
            if job is None:
                return False
            temiz = _action_json(result if isinstance(result, dict) else {})
            context = job.get("scan") or {}
            beklenen = context.get("hisseler")
            if beklenen is None:
                beklenen = request.get("hisseler")
            beklenen_adet = len(beklenen) if isinstance(beklenen, (list, tuple)) else None
            sayilar_dogru = (
                beklenen_adet is not None
                and temiz.get("requested") == beklenen_adet
                and temiz.get("processed") == beklenen_adet
                and (temiz.get("failed") or 0) == 0
            )
            if temiz.get("status") == "tamamlandi" and sayilar_dogru:
                sonuc = {
                    "durum": "var",
                    "semboller": temiz.get("hisseler") or beklenen,
                    "scan": temiz,
                    "mesaj": "Tarama ana döngüde tamamlandı.",
                }
            else:
                sonuc = _error(
                    "request_scan", "tarama_basarisiz",
                    "Tarama ana döngüde doğrulanmış bir sonuç vermedi; boş sonuç olarak kaydedilmedi.",
                    scan=temiz,
                )
            self._apply_result(job, job.get("_generation", self._generation), sonuc)
            return True

    def scan_finished_without_result(self, request: dict) -> bool:
        with self._lock:
            job = self._request_job_locked(request)
            if job is None:
                return False
            self._apply_result(
                job,
                job.get("_generation", self._generation),
                _error(
                    "request_scan", "tarama_sonuclanamadi",
                    "Tarama isteği ana döngüden çıktı ancak doğrulanmış sonuç alınamadı.",
                ),
            )
            return True

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(str(job_id or "").strip())
            return self._snapshot_locked(job) if job is not None else None

    def list(self, action: str | None = None, limit: int = 50,
             include_completed: bool = True) -> list[dict]:
        with self._lock:
            kayitlar = list(self._jobs.values())
            if action:
                kayitlar = [j for j in kayitlar if j.get("action") == action]
            if not include_completed:
                kayitlar = [
                    j for j in kayitlar
                    if j.get("islem_durumu") in {"kuyrukta", "calisiyor", "ana_dongude_bekliyor"}
                ]
            kayitlar.sort(key=lambda j: j.get("_updated_mono", 0.0), reverse=True)
            return [self._snapshot_locked(j) for j in kayitlar[:limit]]

    def active_count(self) -> int:
        with self._lock:
            return sum(
                1 for j in self._jobs.values()
                if j.get("islem_durumu") in {"kuyrukta", "calisiyor", "ana_dongude_bekliyor"}
            )

    def shutdown(self) -> None:
        """Sunucu kapanışında eski job'ları sahte başarı olarak bırakma."""
        import time

        with self._lock:
            self._generation += 1
            for job in self._jobs.values():
                timer = job.get("_scan_timer")
                if timer is not None:
                    timer.cancel()
                    job["_scan_timer"] = None
                if job.get("islem_durumu") in {"kuyrukta", "calisiyor", "ana_dongude_bekliyor"}:
                    job["islem_durumu"] = "hata"
                    job["sonuc"] = _error(
                        job.get("action", "unknown"), "mcp_sunucusu_durduruldu",
                        "MCP sunucusu durduruldu; job sonucu restart sonrası iddia edilemez.",
                    )
                    job["hata_tipi"] = "mcp_sunucusu_durduruldu"
                    job["aciklama"] = "MCP sunucusu durduruldu."
                    job["guncellendi"] = _now()
                    job["_updated_mono"] = time.monotonic()
                    job["_worker_done"] = True
                    job["_scan_request_ref"] = None
                    job["_scan_request_id"] = None

    def reset_for_tests(self) -> None:
        self.shutdown()
        with self._lock:
            self._jobs.clear()
            self._sem = threading.BoundedSemaphore(_worker_limit())

    def _snapshot_locked(self, job: dict) -> dict:
        sonuc = {k: v for k, v in job.items() if not k.startswith("_")}
        durum = sonuc.get("islem_durumu")
        if durum == "hata":
            sonuc["durum"] = "hata"
        elif durum in {"kuyrukta", "calisiyor", "ana_dongude_bekliyor"}:
            sonuc["durum"] = "var"
        else:
            sonuc["durum"] = (sonuc.get("sonuc") or {}).get("durum", "var")
        return _action_json(sonuc)


_MANAGER = _ActionManager()


def _submit(action: str, handler: Callable[[str, dict], Any], params: dict) -> dict:
    kapali = _gate(action)
    if kapali:
        return kapali
    if config.shutdown_requested():
        return _error(action, "mcp_kapanis_istendi",
                      "MCP işlemi SIGTERM sonrası başlatılamaz.")
    try:
        return _MANAGER.submit(action, handler, params)
    except Exception as exc:  # noqa: BLE001
        return _exception(action, exc)


# ---------------------------------------------------------------------------
# Tarama: mevcut ana-döngü FIFO'su + tamamlanma kancaları
# ---------------------------------------------------------------------------

def _scan_requests(main: Any) -> list[dict]:
    lock = getattr(main, "_scan_request_lock", None)
    if lock is None:
        current = getattr(main, "_scan_job_request", None)
        queue = list(getattr(main, "_scan_job_queue", None) or [])
        return ([current] if current is not None else []) + queue
    with lock:
        current = getattr(main, "_scan_job_request", None)
        queue = list(getattr(main, "_scan_job_queue", None) or [])
        return ([current] if current is not None else []) + queue


def _scan_rejected(message: str) -> bool:
    metin = str(message or "").casefold()
    return any(parca in metin for parca in (
        "eklenmedi", "zaten", "bulunamadı", "bulunamadi", "kullanım:", "kullanim:",
    ))


def _scan_islemi(job_id: str, params: dict) -> Any:
    main = _main()
    try:
        oncekiler = _scan_requests(main)
        commands = importlib.import_module("bot.commands")
        mesaj = str(commands._manuel_tarama_istegi("tara", params["argument"]))
        sonrakiler = _scan_requests(main)
        yeni = [r for r in sonrakiler if all(r is not eski for eski in oncekiler)]
        request = yeni[-1] if yeni else None
        if request is None:
            if _scan_rejected(mesaj):
                return _error("request_scan", "tarama_istegi_reddedildi", mesaj)
            # last_run_stats, hangi isteğe ait olduğunu kanıtlamaz; otomatik veya
            # başka bir Telegram taramasıyla karışma riski olduğu için başarı sayılmaz.
            return _error(
                "request_scan", "tarama_istegi_yakalanamadi",
                "Tarama isteği ana döngüde yakalanamadı; sonuç doğrulanamadı.",
            )

        lock = getattr(main, "_scan_request_lock", None)
        if lock is not None:
            with lock:
                current = getattr(main, "_scan_job_request", None)
                queued = list(getattr(main, "_scan_job_queue", None) or [])
                if request is not current and all(request is not item for item in queued):
                    return _error(
                        "request_scan", "tarama_istegi_yakalanamadi",
                        "Tarama isteği ana döngüden çıktı; sonuç doğrulanamadı.",
                    )
                request["mcp_job_id"] = job_id
                request["mcp_kaynak"] = "mcp"
                request["hedef_sohbet"] = ""
                if params.get("exact_symbols"):
                    request["hisseler"] = list(params["symbols"])
        else:
            request["mcp_job_id"] = job_id
            request["mcp_kaynak"] = "mcp"
            request["hedef_sohbet"] = ""
            if params.get("exact_symbols"):
                request["hisseler"] = list(params["symbols"])

        context = {
            "argument": params["argument"],
            "hisseler": list(params["symbols"]),
            "mesaj": mesaj,
            "request_id": id(request),
            "istek_zamani": request.get("istek_zamani"),
            "hedef_sohbet": "",
        }
        _MANAGER.set_scan_context(job_id, context, request)
        return _PENDING
    except Exception as exc:  # noqa: BLE001
        return _exception("request_scan", exc)


def request_scan(symbols: list[str] | None = None) -> dict:
    """Tam evreni veya açık listedeki hisseleri ana tarama döngüsüne alır.

    ``symbols=None`` tam evren demektir. Liste boş verilemez; semboller evrenle
    birebir doğrulanır. Yanıt bir job döner; `get_action_status` ile sonuç alınır.
    """
    kapali = _gate("request_scan")
    if kapali:
        return kapali
    evren = _active_universe()
    if not evren:
        return {
            "durum": "hazir_degil", "arac": "request_scan",
            "aciklama": "Tarama evreni henüz hazır değil; ACTIVE_STOCKS boş.",
        }
    if symbols is None:
        secilen = sorted(evren)
        argument = ""
        exact = False
    else:
        if isinstance(symbols, (str, bytes)) or not isinstance(symbols, (list, tuple)):
            return _error("request_scan", "gecersiz_symbols", "symbols bir hisse listesi olmalı.")
        if not symbols or len(symbols) > 100:
            return _error("request_scan", "gecersiz_symbols", "symbols 1..100 hisse içermeli; tam evren için null verin.")
        secilen = []
        for ham in symbols:
            sym, hata = _symbol(ham)
            if hata:
                return hata
            if sym not in evren:
                return _error("request_scan", "evren_disi_sembol", f"{sym} tarama evreninde değil.")
            if sym not in secilen:
                secilen.append(sym)
        argument = ",".join(secilen)
        exact = True
    return _submit(
        "request_scan", _scan_islemi,
        {"argument": argument, "symbols": secilen, "exact_symbols": exact},
    )


def scan_tamamlandi(request: dict, result: dict) -> bool:
    """bot.commands facade'ından ana-döngü tarama sonucunu job'a iletir."""
    try:
        return bool(_MANAGER.complete_scan(request or {}, result or {}))
    except Exception as exc:  # noqa: BLE001 - Telegram akışını bozmasın
        logger.debug("MCP tarama tamamlama kancası hatası: %s", type(exc).__name__)
        return False


def scan_istegi_bitti(request: dict) -> bool:
    """Süresi dolan/çöken istek için job'u açıkça başarısız işaretler."""
    try:
        return bool(_MANAGER.scan_finished_without_result(request or {}))
    except Exception as exc:  # noqa: BLE001
        logger.debug("MCP tarama bitiş kancası hatası: %s", type(exc).__name__)
        return False


# ---------------------------------------------------------------------------
# Telegram'a gitmeyen notifier'lar: mevcut /ai, /grafik ve tarama gövdeleri
# ---------------------------------------------------------------------------

class _ScanNotifierProxy:
    """MCP isteğinde gerçek notifier'a hiçbir çağrı iletemez.

    Ana döngü FIFO'su bir isteği bitirdikten sonra sonraki isteğe geçebilir;
    bu yüzden karar her çağrıda güncel request'ten alınır. Telegram isteğinde
    gerçek notifier'ın var olan metodları/özellikleri aynen delegate edilir.
    """

    _ATTRIBUTES = {
        "enabled": False,
        "public_enabled": False,
        "token": "",
        "chat_id": "",
        "public_hedef_bilgi": None,
        "_son_engel": "",
    }
    _NONE_METHODS = {"send_with_prepare", "teslimleri_dene", "grafikleri_gonder"}
    _DICT_METHODS = {"kap_durumu", "gonderim_durumu", "kuyruk_durumu"}
    _NOOP_METHODS = {
        "send_text", "send_to_chat", "send", "send_to_public", "public_kuyruk",
        "public_bosalt", "son_alert_sifirla", "grafik_kopru_hatasi", "kuyrukta_mi",
    }

    def __init__(self, real_notifier: Any, request_provider: Callable[[], Any]):
        self._real_notifier = real_notifier
        self._request_provider = request_provider

    def _mcp_active(self) -> bool:
        request = self._request_provider()
        return isinstance(request, dict) and request.get("mcp_kaynak") == "mcp"

    def __getattr__(self, name: str) -> Any:
        if not self._mcp_active():
            return getattr(self._real_notifier, name)
        if name in self._ATTRIBUTES:
            return self._ATTRIBUTES[name]
        if name in self._NONE_METHODS:
            # Optional metod yokmuş gibi davran; caller kendi fallback'ini kullanır.
            return None
        if name in self._DICT_METHODS:
            return lambda *args, **kwargs: {}
        if name in self._NOOP_METHODS:
            def noop(*args, **kwargs):
                if name == "send_text":
                    return False, "mcp_scan_no_delivery"
                if name == "kuyrukta_mi":
                    return False
                return None
            return noop
        # Bilinmeyen bir metod/özellik gerçek notifier'a düşmesin.
        raise AttributeError(name)


def mcp_scan_notifier(real_notifier: Any, request_provider: Callable[[], Any]) -> _ScanNotifierProxy:
    return _ScanNotifierProxy(real_notifier, request_provider)


class _CaptureNotifier:
    enabled = True
    token = ""
    chat_id = ""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._messages: list[str] = []
        self._images: list[dict] = []
        self._paths: set[str] = set()
        self._image_bytes = 0

    def send_text(self, text: str, deneme: int = 2):
        with self._lock:
            self._messages.append(str(text or ""))
        return True, "mcp capture"

    def send_to_chat(self, text: str, chat_id=None, deneme: int = 1) -> bool:
        with self._lock:
            self._messages.append(str(text or ""))
        return True

    def _media(self, paketler) -> list[bool]:
        paketler = list(paketler or [])
        # Bütün yolları kayd et; sınırı aşan/okunamayan dosyalar da caller
        # finally bloğunda temizlensin.
        with self._lock:
            self._paths.update(str(yol) for yol, _caption in paketler if yol)
        sonuc = []
        for yol, caption in paketler:
            if not yol:
                sonuc.append(False)
                continue
            try:
                with self._lock:
                    if len(self._images) >= _MAX_IMAGES:
                        sonuc.append(False)
                        continue
                with open(yol, "rb") as fh:
                    data = fh.read(_MAX_IMAGE_BYTES + 1)
                if len(data) > _MAX_IMAGE_BYTES:
                    raise ValueError("görsel boyutu sınırı aşıldı")
                with self._lock:
                    if (len(self._images) >= _MAX_IMAGES
                            or self._image_bytes + len(data) > _MAX_IMAGE_TOTAL_BYTES):
                        sonuc.append(False)
                        continue
                    self._images.append({
                        "timeframe": None,
                        "caption": str(caption or ""),
                        "mime_type": "image/png",
                        "byte_size": len(data),
                        "base64": base64.b64encode(data).decode("ascii"),
                    })
                    self._image_bytes += len(data)
                sonuc.append(True)
            except Exception:  # noqa: BLE001 - mevcut chart gövdesi hata yolunu kullanır
                sonuc.append(False)
        return sonuc

    def grafik_toplu_gonder(self, paketler) -> list[bool]:
        return self._media(paketler)

    def grafik_sohbete_gonder(self, paketler, chat_id=None) -> list[bool]:
        return self._media(paketler)

    def messages(self) -> list[str]:
        with self._lock:
            return list(self._messages)

    def images(self) -> list[dict]:
        with self._lock:
            return [dict(k) for k in self._images]

    def paths(self) -> list[str]:
        with self._lock:
            return list(self._paths)


def _clear_active(lock: Any, active: dict, job_id: str) -> None:
    if lock is None:
        return
    with lock:
        if active.get("mcp_job_id") == job_id:
            active.clear()


def _remove_paths(paths: list[str]) -> None:
    for yol in paths:
        try:
            os.remove(yol)
        except OSError:
            pass


def _ai_islemi(job_id: str, params: dict) -> dict:
    from ai_prompt.service import is_ai_configured

    if not is_ai_configured():
        return {
            "durum": "hazir_degil", "arac": "run_ai_analysis",
            "hata_tipi": "ai_yapilandirilmamis",
            "aciklama": "AI sağlayıcısı yapılandırılmamış; analiz başlatılamadı.",
        }
    main = _main()
    lock = getattr(main, "_ai_is_kilidi", None)
    active = getattr(main, "_ai_aktif_is", None)
    calistir = getattr(main, "_ai_isi_calistir", None)
    if lock is None or active is None or not callable(calistir):
        return _error("run_ai_analysis", "bot_hazir_degil", "AI komut gövdesi henüz hazır değil.")
    with lock:
        if active:
            return _error(
                "run_ai_analysis", "ai_basynda_baska_is_var",
                f"{_safe_text(active.get('hisse') or '?', 30)} için AI analizi zaten sürüyor.",
            )
        active.update({"hisse": params["symbol"], "tf": params["timeframe"], "mcp_job_id": job_id})
    capture = _CaptureNotifier()
    try:
        calistir(
            {"hisse": params["symbol"], "tf": params["timeframe"]},
            capture,
            getattr(main, "_deque_manager_ref", None),
        )
    except Exception as exc:  # noqa: BLE001
        return _exception("run_ai_analysis", exc)
    finally:
        _clear_active(lock, active, job_id)
    messages = capture.messages()
    if not messages:
        return _error("run_ai_analysis", "ai_yanit_yok", "AI komut gövdesi sonuç metni üretmedi.")
    metin = messages[-1]
    if metin.startswith(("❌", "⚠️", "ℹ️")):
        return _error("run_ai_analysis", "ai_analizi_uretilemedi", metin)
    return {
        "durum": "var",
        "symbol": params["symbol"],
        "timeframe": params["timeframe"],
        "message": _safe_text(metin, limit=10000),
        "messages": _safe_messages(messages),
        "telegram_gonderildi": False,
        "teslim": "mcp_metin",
    }


def run_ai_analysis(symbol: str, timeframe: str = "4h") -> dict:
    """Gerçek çoklu-TF AI analizini arka planda çalıştırır ve metin döner."""
    kapali = _gate("run_ai_analysis")
    if kapali:
        return kapali
    sym, hata = _symbol(symbol)
    if hata:
        return hata
    if not _is_bist_stock(sym):
        return _error("run_ai_analysis", "hisse_disi", "AI analizi yalnız BIST hisselerinde çalışır.")
    tf, hata = _timeframe(timeframe)
    if hata:
        return hata
    return _submit("run_ai_analysis", _ai_islemi, {"symbol": sym, "timeframe": tf})


def _chart_islemi(job_id: str, params: dict) -> dict:
    main = _main()
    lock = getattr(main, "_grafik_is_kilidi", None)
    active = getattr(main, "_grafik_aktif_is", None)
    calistir = getattr(main, "_grafik_isi_calistir", None)
    if lock is None or active is None or not callable(calistir):
        return _error("generate_chart", "bot_hazir_degil", "Grafik komut gövdesi henüz hazır değil.")
    istek = {
        "hisse": params["symbol"],
        "tfler": (params["timeframe"],),
        "sade": not bool(params.get("detail", True)),
        "gorunum": params.get("zone_view"),
        "mobil": bool(params.get("mobile", False)),
        "hedef_sohbet": "",
    }
    with lock:
        if active:
            return _error(
                "generate_chart", "grafik_basynda_baska_is_var",
                "Başka bir grafik isteği hazırlanıyor; bitince yeniden deneyin.",
            )
        active.update(istek)
        active["mcp_job_id"] = job_id
    capture = _CaptureNotifier()
    try:
        calistir(istek, capture, getattr(main, "_deque_manager_ref", None))
    except Exception as exc:  # noqa: BLE001
        return _exception("generate_chart", exc)
    finally:
        _clear_active(lock, active, job_id)
        _remove_paths(capture.paths())
    images = capture.images()
    for image in images:
        image["timeframe"] = params["timeframe"]
    if not images:
        messages = capture.messages()
        return _error(
            "generate_chart", "grafik_uretilemedi",
            messages[-1] if messages else "Grafik komut gövdesi PNG üretmedi.",
            messages=_safe_messages(messages),
        )
    messages = capture.messages()
    return {
        "durum": "var",
        "symbol": params["symbol"],
        "timeframe": params["timeframe"],
        "images": images,
        "message": _safe_text(messages[-1] if messages else "Grafik üretildi.", limit=10000),
        "messages": _safe_messages(messages),
        "telegram_gonderildi": False,
        "teslim": "mcp_base64",
    }


def generate_chart(symbol: str, timeframe: str = "4h", detail: bool = True,
                   mobile: bool = False, zone_view: str | None = None) -> dict:
    """Tek TF PNG üretir; base64 olarak MCP yanıtına alır, Telegram'a göndermez.

    Mevcut ``/grafik`` gövdesi cache tazeliği, sınırlı yenileme ve domain
    işaretlerini kullanır. `detail=False` sade görünümdür; `zone_view` odak/baglam
    olabilir. Büyük görseller 2 MB ile sınırlıdır.
    """
    kapali = _gate("generate_chart")
    if kapali:
        return kapali
    sym, hata = _symbol(symbol)
    if hata:
        return hata
    tf, hata = _timeframe(timeframe)
    if hata:
        return hata
    if zone_view is not None:
        secim = str(zone_view).strip().casefold()
        if secim not in {"odak", "baglam", "bağlam"}:
            return _error("generate_chart", "gecersiz_zone_view", "zone_view odak veya baglam olmalı.")
        zone_view = "baglam" if secim in {"baglam", "bağlam"} else "odak"
    return _submit(
        "generate_chart", _chart_islemi,
        {
            "symbol": sym, "timeframe": tf, "detail": bool(detail),
            "mobile": bool(mobile), "zone_view": zone_view,
        },
    )


# ---------------------------------------------------------------------------
# Beklenti notları: aynı komut gövdeleri, yapılandırılmış kayıt doğrulaması
# ---------------------------------------------------------------------------

def _create_note_islemi(job_id: str, params: dict) -> dict:
    del job_id  # not gövdesi job kimliği gerektirmez
    try:
        with _NOT_KILIDI:
            onceki = _note_map()
            commands = importlib.import_module("bot.commands")
            mesaj = str(commands._komut_not(params["argument"]))
            sonra = _note_map()
        degisen = [
            kayit for kimlik, kayit in sonra.items()
            if kimlik not in onceki or onceki[kimlik] != kayit
        ]
        saklanan_metin = params.get("stored_text") or params["expectation"]
        adaylar = [
            k for k in degisen
            if str(k.get("sembol") or "").upper() == params["symbol"]
            and str(k.get("metin") or "") == saklanan_metin
        ]
        if len(adaylar) == 1 and adaylar[0].get("id") is not None:
            kayit = adaylar[0]
        else:
            kayit = None
        if not mesaj.lstrip().startswith("✍️ Kaydedildi"):
            return _error("create_note", "not_olusturulamadi", mesaj)
        if kayit is None:
            # Başarı metni tek başına yeterli değildir: sembol/metin eşleşen
            # tek bir structured kayıt olmadan MCP başarı iddia etmez.
            return _error(
                "create_note", "not_dogrulanamadi",
                "Not komutu başarı metni döndürdü ancak istenen structured kayıt doğrulanamadı.",
            )
        return {
            "durum": "var",
            "note": _action_json(kayit),
            "note_id": kayit["id"],
            "message": _safe_text(mesaj),
            "record_verified": True,
            "remote_mirror_enabled": bool(getattr(config, "NOT_UZAK_YAZMA", True)),
        }
    except Exception as exc:  # noqa: BLE001
        return _exception("create_note", exc)


def create_note(symbol: str, expectation: str, horizon: str = "3 gün") -> dict:
    """Beklenti notu oluşturur; kaydı mümkünse structured `note` ile doğrular."""
    kapali = _notes_gate("create_note")
    if kapali:
        return kapali
    sym, hata = _symbol(symbol)
    if hata:
        return hata
    if sym not in _active_universe() or not _is_bist_stock(sym):
        return _error("create_note", "evren_disi_sembol", f"{sym} tarama evrenindeki bir BIST hissesi değil.")
    metin = str(expectation or "").strip()
    if len(metin) < 3 or len(metin) > 300:
        return _error("create_note", "gecersiz_beklenti", "Beklenti metni 3..300 karakter olmalı.")
    ufuk = str(horizon or "3 gün").strip()
    if not ufuk or len(ufuk) > 80 or "\n" in ufuk or "\r" in ufuk:
        return _error("create_note", "gecersiz_ufuk", "Zaman ufku 1..80 karakter, tek satır olmalı.")
    argument = f"{sym} {ufuk} {metin}"
    # notes_service, Telegram ile aynı sözleşmeyi korur: ufuk metin içinde de
    # saklanır; structured karşılaştırma bu gerçek saklanan metni kullanır.
    saklanan_metin = f"{ufuk} {metin}"
    return _submit(
        "create_note", _create_note_islemi,
        {
            "argument": argument, "symbol": sym, "expectation": metin,
            "stored_text": saklanan_metin,
        },
    )


def _set_note_result_islemi(job_id: str, params: dict) -> dict:
    del job_id
    try:
        with _NOT_KILIDI:
            commands = importlib.import_module("bot.commands")
            mesaj = str(commands._komut_not_sonuc(f"{params['note_id']} {params['result']}"))
            kayit = _note_map().get(params["note_id"])
        if (not mesaj.lstrip().startswith("✍️")
                or kayit is None or kayit.get("durum") != params["result"]):
            return _error("set_note_result", "not_guncellenemedi", mesaj)
        return {"durum": "var", "note": _action_json(kayit), "message": _safe_text(mesaj)}
    except Exception as exc:  # noqa: BLE001
        return _exception("set_note_result", exc)


def set_note_result(note_id: int, result: str) -> dict:
    """Notu `oldu` veya `olmadı` olarak işaretler."""
    kapali = _notes_gate("set_note_result")
    if kapali:
        return kapali
    kimlik, hata = _note_id(note_id)
    if hata:
        return hata
    durum = _note_result(result)
    if durum is None:
        return _error("set_note_result", "gecersiz_sonuc", "Sonuç 'oldu' veya 'olmadı' olmalı.")
    try:
        mevcut = _note_map()
    except Exception as exc:  # noqa: BLE001
        return _exception("set_note_result", exc)
    if kimlik not in mevcut:
        return {"durum": "yok", "note_id": kimlik, "aciklama": f"#{kimlik} numaralı not yok."}
    return _submit(
        "set_note_result", _set_note_result_islemi,
        {"note_id": kimlik, "result": durum},
    )


def _delete_note_islemi(job_id: str, params: dict) -> dict:
    del job_id
    try:
        with _NOT_KILIDI:
            commands = importlib.import_module("bot.commands")
            mesaj = str(commands._komut_not_sil(str(params["note_id"])))
            kayit = _note_map().get(params["note_id"])
        if not mesaj.lstrip().startswith("🗑️") or kayit is not None:
            return _error("delete_note", "not_silinmedi", mesaj)
        return {"durum": "var", "deleted_note_id": params["note_id"], "message": _safe_text(mesaj)}
    except Exception as exc:  # noqa: BLE001
        return _exception("delete_note", exc)


def delete_note(note_id: int) -> dict:
    """Beklenti notunu kalıcı defterden siler."""
    kapali = _notes_gate("delete_note")
    if kapali:
        return kapali
    kimlik, hata = _note_id(note_id)
    if hata:
        return hata
    try:
        mevcut = _note_map()
    except Exception as exc:  # noqa: BLE001
        return _exception("delete_note", exc)
    if kimlik not in mevcut:
        return {"durum": "yok", "note_id": kimlik, "aciklama": f"#{kimlik} numaralı not yok."}
    return _submit("delete_note", _delete_note_islemi, {"note_id": kimlik})


def get_note(note_id: int) -> dict:
    """Tek beklenti notunun structured kaydını döner (salt okuma)."""
    kimlik, hata = _note_id(note_id)
    if hata:
        return hata
    try:
        kayit = _note_map().get(kimlik)
    except Exception as exc:  # noqa: BLE001
        return _exception("get_note", exc)
    if kayit is None:
        return {"durum": "yok", "note_id": kimlik, "aciklama": f"#{kimlik} numaralı not yok."}
    return {"durum": "var", "note": _action_json(kayit)}


# ---------------------------------------------------------------------------
# Job sorguları (salt okuma; işlem bayrağından bağımsız)
# ---------------------------------------------------------------------------

def get_action_status(job_id: str) -> dict:
    """Asenkron işlemin güncel durumunu ve sonucunu döner."""
    try:
        sonuc = _MANAGER.get(str(job_id or "").strip())
    except Exception as exc:  # noqa: BLE001
        return _exception("get_action_status", exc)
    if sonuc is None:
        return {"durum": "yok", "job_id": str(job_id or ""), "aciklama": "Bu job_id bulunamadı."}
    return sonuc


def list_action_jobs(action: str | None = None, limit: int = 50,
                     include_completed: bool = True) -> dict:
    """Bellekteki son işlem/job geçmişini listeler (proses restart'ıyla sıfırlanır)."""
    try:
        sinir = max(1, min(200, int(limit or 50)))
        kayitlar = _MANAGER.list(action=action, limit=sinir,
                                 include_completed=bool(include_completed))
    except Exception as exc:  # noqa: BLE001
        return _exception("list_action_jobs", exc)
    return {"durum": "var", "adet": len(kayitlar), "kayitlar": kayitlar}


def action_active_count() -> int:
    """/health ve bot_status için canlı MCP işlem job sayısı."""
    return _MANAGER.active_count()


def action_manager_shutdown() -> None:
    """MCP sunucusu durdurulduğunda canlı job iddia edilmesini önler."""
    _MANAGER.shutdown()


def reset_action_manager_for_tests() -> None:
    _MANAGER.reset_for_tests()
