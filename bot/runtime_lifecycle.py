"""Süreç içi main-loop sahipliği; dağıtık lease veya çoklu süreç kilidi değildir."""
from functools import wraps
import threading

from config import reset_shutdown, request_shutdown, shutdown_requested

__all__ = (
    "MAIN_RUNTIME", "RuntimeGate", "cleanup_failed_start",
    "request_shutdown", "reset_shutdown", "shutdown_requested",
)


class RuntimeGate:
    """İkinci kurulumu reddet; yarım başlangıçtan sonra süreç restart'ı iste."""

    def __init__(self):
        self._lock = threading.Lock()
        self._failed = False

    def owns(self, context):
        def decorate(function):
            @wraps(function)
            def run(*args, **kwargs):
                if not self._lock.acquire(blocking=False):
                    raise RuntimeError("Ana döngü zaten bu süreçte çalışıyor")
                try:
                    if self._failed:
                        raise RuntimeError("Önceki yaşam döngüsü güvenle kapanmadı; süreç restart gerekli")
                    try:
                        return function(*args, **kwargs)
                    except BaseException:
                        self._failed = True
                        cleanup_failed_start(context())
                        raise
                    finally:
                        setattr(context(), "_startup_ready", False)
                        kap = getattr(context(), "_kap_runner_ref", None)
                        if kap is not None and getattr(kap, "is_running", False):
                            self._failed = True
                finally:
                    self._lock.release()
            return run
        return decorate


def cleanup_failed_start(context):
    """Kurulmuş referansları best-effort durdur; başarısız stop referansını koru.

    Hata sonrası gate fail-closed kalır. Bu işlem yarım başlangıcın tüm yan
    etkilerini geri aldığını veya çalışan işçileri zorla öldürdüğünü iddia etmez.
    """
    setattr(context, "_startup_ready", False)
    for name in ("_telegram_listener_ref", "_kap_runner_ref"):
        resource = getattr(context, name, None)
        if resource is None:
            continue
        try:
            if resource.stop() is False:
                context.logger.error("Başlangıç temizliği tamamlanmadı: %s", name)
                continue
        except Exception as exc:  # noqa: BLE001 - diğer kaynaklar yine denenmeli
            context.logger.error("Başlangıç temizliği başarısız (%s): %s", name, type(exc).__name__)
        else:
            setattr(context, name, None)
    setattr(context, "_telegram_update_processor_ref", None)


MAIN_RUNTIME = RuntimeGate()
