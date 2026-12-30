"""DM `/ai` ve Telegram `/sohbet` için AI orkestrasyon katmanı.

Sorumluluklar:
  - Varsayılan zincir ApiWrapper `/v1/ask` -> Gemini #1 -> Gemini #2;
    `fleet` varsayılan sanal modeldir.
  - Ana API hata verdiğinde paylaşımlı canlı router üzerinde soğuma
    (varsayılan 600 sn) aktif kalır ve istekler doğrudan Gemini'ye geçer.
  - Canlı çağrılarda geçici Matplotlib PNG çizimi yapılmaz (`render_charts=False`).
  - Manuel `/ai` komutu v3 karar standardını
    (`🧭 KARAR` / `📊 KANIT` / isteğe bağlı `⚖️ İTİRAZ` / `📌 Eşikler`,
    60–110 kelime, kesin üst sınır 140) uygular. Eşikler yalnız veriden gelir;
    model uydurduğu seviyeyle metin üretirse yanıt reddedilir.
  - Alarm kartları AI ile üretilmez: otomatik kartlar daima düz teknik
    karttır ve AI hatası/zaman aşımı alarm akışını hiç etkilemez.
"""
from __future__ import annotations

import logging
import math
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

import httpx
import pandas as pd

import config
from secrets_redaction import redact_sensitive_text

from .api_messages import build_api_prompt
from .budget import utf16_len
from .builder import build_from_frames, build_from_local_cache
from .client import (
    AIAskResult,
    AIAttemptRecord,
    AIClientRouter,
    ApiWrapperClient,
    ChatCompletionsClient,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_WRAPPER_COOLDOWN_S,
    GeminiFreeClient,
    ModelCatalogError,
    _clean_env_value,
)
from .chat_state import AIModelOption
from .commentary import format_telegram_ai_body
from .compact import _time

logger = logging.getLogger(__name__)
_LIVE_ROUTER_LOCK = threading.Lock()
_LIVE_ROUTER_CACHE: tuple[tuple[Any, ...], AIClientRouter] | None = None


class _ShutdownTransport(httpx.BaseTransport):
    """Paylaşımlı canlı router için ağ kapısı.

    Provider'lar aynı transport'u kullandığından, router içindeki yedek
    sağlayıcıya geçişte de SIGTERM kapısı uygulanır. `httpx.Client` her istek
    sonunda bu nesneyi kapatır; paylaşılan delegate'i o yüzden burada
    kapatmıyoruz. Router ömrü sona erince `shutdown()` ile delegate kapatılır.
    """

    def __init__(self, delegate: httpx.BaseTransport | None = None) -> None:
        self._delegate = delegate if delegate is not None else httpx.HTTPTransport()
        self._closed = False
        self._lock = threading.Lock()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            if self._closed or config.shutdown_requested():
                raise httpx.ConnectError("shutdown_requested", request=request)
            delegate = self._delegate
        return delegate.handle_request(request)

    def close(self) -> None:
        # Provider istemcileri bu transport'u istek başına kapatır. Shared
        # delegate, paylaşımlı router'ın explicit shutdown'unda kapatılır.
        return None

    def shutdown(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            delegate = self._delegate
        delegate.close()


def _close_live_router(router: AIClientRouter) -> None:
    """Router ve onun paylaşımlı ağ transport'unu birlikte kapatır."""
    transport = getattr(router, "_shutdown_transport", None)
    if transport is not None:
        transport.shutdown()
    for provider in router.providers:
        close_fn = getattr(provider, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception as exc:  # noqa: BLE001
                logger.debug("AI istemcisi kapatılamadı: %s", exc)


def _shutdown_chat_result() -> AIAskResult:
    record = AIAttemptRecord(
        provider="api_wrapper", model=None, ok=False, outcome="shutdown_requested",
        http_status=None, wait_events=0, elapsed_s=0.0,
        detail="SIGTERM sonrası yeni AI sohbet isteği başlatılmadı",
    )
    return AIAskResult(False, None, None, None, False, 0.0, (record,))


_TF_TR = {"1h": "1s", "2h": "2s", "4h": "4s", "1d": "1g"}
_TF_LONG_TR = {"1h": "1 saat", "2h": "2 saat", "4h": "4 saat", "1d": "Günlük"}
_PROVIDER_LABEL = {
    "api_wrapper": "ApiWrapper",
    "gemini_free_1": "Gemini #1",
    "gemini_free_2": "Gemini #2",
}
_TELEGRAM_SAFE_MAX = 4000
_AI_CHAT_SYSTEM = (
    "Sen Formation-Bot içindeki Telegram sohbet yardımcısısın. Kullanıcı hangi dilde yazıyorsa "
    "o dilde açık ve yararlı yanıt ver. Güncel piyasa verisine eriştiğini iddia etme; "
    "yatırım kararlarında kesin al/sat talimatı verme ve gizli anahtarları asla tekrar etme."
)


def _env_router_signature(env: Mapping[str, str]) -> tuple[str, ...]:
    return (
        _clean_env_value(env.get("AI_WRAPPER_BASE_URL")),
        _clean_env_value(env.get("AI_WRAPPER_API_KEY")),
        _clean_env_value(env.get("AI_WRAPPER_COOLDOWN_SN")),
        _clean_env_value(env.get("AI_WRAPPER_PROTOCOL")),
        _clean_env_value(env.get("AI_WRAPPER_MODEL")),
        _clean_env_value(env.get("GEMINI_API_KEY_1") or env.get("GEMINI_API_KEY")),
        _clean_env_value(env.get("GEMINI_API_KEY_2")),
        _clean_env_value(env.get("GEMINI_MODEL")),
        _clean_env_value(env.get("GEMINI_BASE_URL")),
    )


def get_shared_live_router() -> AIClientRouter:
    """`/ai` ve `/sohbet` komutları arasında istemci havuzu/cooldown paylaşır."""
    global _LIVE_ROUTER_CACHE
    sig = _env_router_signature(os.environ)
    with _LIVE_ROUTER_LOCK:
        if _LIVE_ROUTER_CACHE is not None and _LIVE_ROUTER_CACHE[0] == sig:
            return _LIVE_ROUTER_CACHE[1]
        old_router = _LIVE_ROUTER_CACHE[1] if _LIVE_ROUTER_CACHE is not None else None
        transport = _ShutdownTransport()
        try:
            new_router = AIClientRouter.from_env(os.environ, transport=transport)
        except Exception:
            transport.shutdown()
            raise
        # Router sınıfları/altyapısı AST sözleşmesi altındadır; transport
        # bağlantısını burada, servis yaşam döngüsü üzerinde tutuyoruz.
        new_router._shutdown_transport = transport
        _LIVE_ROUTER_CACHE = (sig, new_router)
    if old_router is not None:
        _close_live_router(old_router)
    return new_router


def reset_shared_live_router() -> None:
    """Testler için paylaşımlı router ve soğuma durumunu sıfırlar."""
    global _LIVE_ROUTER_CACHE
    with _LIVE_ROUTER_LOCK:
        old = _LIVE_ROUTER_CACHE[1] if _LIVE_ROUTER_CACHE is not None else None
        _LIVE_ROUTER_CACHE = None
    if old is not None:
        old.reset_cooldowns()
        _close_live_router(old)


def _current_secret_values(env: Mapping[str, str] | None = None) -> tuple[str, ...]:
    src = env if env is not None else os.environ
    vals = []
    for key in (
        "AI_WRAPPER_API_KEY",
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY",
        "GEMINI_API_KEY_2",
        "EXA_API_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_WEBHOOK_SECRET",
        "TELEGRAM_TEST_KEY",
    ):
        v = str(src.get(key) or "").strip()
        if v:
            vals.append(v)
    return tuple(vals)


def is_ai_configured(env: Mapping[str, str] | None = None) -> bool:
    """En az bir AI sağlayıcısı (ApiWrapper veya Gemini #1/#2) yapılandırılmış mı?

    Bu, yalnızca konfigürasyon kapısıdır; paylaşımlı HTTP transport'unu kurmak
    veya canlı router'ın cooldown durumunu değiştirmek işi değildir. Önceki
    sürüm `env=None` durumunda :func:`get_shared_live_router` çağırıyordu.
    Böylece `/ai` komutunun "hazır mı?" kontrolü, transport kurulumu geçici
    olarak başarısız olduğunda (ör. açılış/kapanış yarışında) yanlış biçimde
    "anahtar yok" diyebiliyordu. Aynı `from_env` fabrikası sağlayıcı sözleşmesi
    ve model/protokol doğrulamasını ağ açmadan uygular; gerçek paylaşımlı router
    arka plan işi başlarken kurulur.
    """
    try:
        source = os.environ if env is None else env
        router = AIClientRouter.from_env(source)
        return bool(router.providers)
    except Exception as exc:  # noqa: BLE001 - sağlık kapısı fail-closed kalır
        logger.debug("AI konfigürasyonu doğrulanamadı: %s", type(exc).__name__)
        return False


def _chat_api_client(
    router: AIClientRouter | None = None,
) -> ChatCompletionsClient | ApiWrapperClient | None:
    active_router = router if router is not None else get_shared_live_router()
    return next(
        (provider for provider in active_router.providers
         if isinstance(provider, (ApiWrapperClient, ChatCompletionsClient))),
        None,
    )


def get_ai_chat_models(
    *,
    force_refresh: bool = False,
    router: AIClientRouter | None = None,
) -> tuple[AIModelOption, ...]:
    """Chat API kataloğunu veya ApiWrapper public sanal-model listesini döndürür."""
    if config.shutdown_requested():
        raise ModelCatalogError("shutdown_requested")
    client = _chat_api_client(router)
    if client is None:
        raise ModelCatalogError("chat_api_not_configured")
    return client.fetch_models(force_refresh=force_refresh, max_wall_seconds=15.0)


def selected_ai_chat_model(router: AIClientRouter | None = None) -> str | None:
    client = _chat_api_client(router)
    return client.model_state.selected_model() if client is not None else None


def ai_chat_model_revision(router: AIClientRouter | None = None) -> int:
    client = _chat_api_client(router)
    return client.model_state.models_revision() if client is not None else 0


def select_ai_chat_model_index(
    index: int,
    revision: int,
    *,
    router: AIClientRouter | None = None,
) -> str:
    client = _chat_api_client(router)
    if client is None:
        raise ModelCatalogError("chat_api_not_configured")
    option = client.model_state.model_at(index, revision)
    return client.model_state.select_model(option.id, require_catalog=True)


def select_ai_chat_model(
    model_id: str,
    *,
    require_catalog: bool = False,
    router: AIClientRouter | None = None,
) -> str:
    client = _chat_api_client(router)
    if client is None:
        raise ModelCatalogError("chat_api_not_configured")
    if isinstance(client, ApiWrapperClient):
        from .client import _validate_api_wrapper_model
        try:
            model_id = _validate_api_wrapper_model(model_id)
        except ValueError as exc:
            raise ValueError("Bu model mevcut model listesinde bulunmuyor; listeyi yenileyin.") from exc
    return client.model_state.select_model(
        model_id,
        require_catalog=require_catalog or isinstance(client, ApiWrapperClient),
    )


def start_ai_chat(chat_id: str, *, router: AIClientRouter | None = None) -> tuple[AIModelOption, ...]:
    if config.shutdown_requested():
        raise ModelCatalogError("shutdown_requested")
    client = _chat_api_client(router)
    if client is None:
        raise ModelCatalogError("chat_api_not_configured")
    models = client.fetch_models(force_refresh=True, max_wall_seconds=15.0)
    client.model_state.start(chat_id)
    return models


def stop_ai_chat(chat_id: str, *, router: AIClientRouter | None = None) -> None:
    client = _chat_api_client(router)
    if client is not None:
        client.model_state.stop(chat_id)


def ai_chat_is_active(chat_id: str, *, router: AIClientRouter | None = None) -> bool:
    client = _chat_api_client(router)
    return bool(client and client.model_state.is_active(chat_id))


def clear_ai_chat_history(chat_id: str, *, router: AIClientRouter | None = None) -> None:
    client = _chat_api_client(router)
    if client is not None:
        client.model_state.clear_history(chat_id)


def run_ai_chat_turn(
    chat_id: str,
    user_text: str,
    *,
    on_delta=None,
    router: AIClientRouter | None = None,
) -> AIAskResult:
    """Telegram sohbeti için seçili modelle akış açar; ana uç hatasında Gemini'yi dener."""
    if config.shutdown_requested():
        return _shutdown_chat_result()
    active_router = router if router is not None else get_shared_live_router()
    client = _chat_api_client(active_router)
    if client is None:
        record = AIAttemptRecord(
            provider="api_wrapper", model=None, ok=False, outcome="chat_api_not_configured",
            http_status=None, wait_events=0, elapsed_s=0.0, detail=None,
        )
        return AIAskResult(False, None, None, None, True, 0.0, (record,))

    state = client.model_state
    model = state.selected_model()
    if not model:
        try:
            models = client.fetch_models(max_wall_seconds=15.0)
        except ModelCatalogError as exc:
            record = AIAttemptRecord(
                provider="api_wrapper", model=None, ok=False, outcome=exc.outcome,
                http_status=exc.http_status, wait_events=0, elapsed_s=0.0, detail=None,
            )
            return AIAskResult(False, None, None, None, True, 0.0, (record,))
        model = state.selected_model() or (models[0].id if models else None)
    if not model:
        record = AIAttemptRecord(
            provider="api_wrapper", model=None, ok=False, outcome="models_empty",
            http_status=None, wait_events=0, elapsed_s=0.0, detail=None,
        )
        return AIAskResult(False, None, None, None, True, 0.0, (record,))

    conversation = state.conversation(chat_id)
    # Aynı DM'de iki eşzamanlı webhook turu geçmişi karıştırmasın. Kilit yalnızca
    # bu kullanıcıya aittir; hiçbir tarama/alarm kuyruğunu tutmaz.
    with conversation.lock:
        if config.shutdown_requested():
            return _shutdown_chat_result()
        messages = state.messages_for_turn(chat_id, user_text, system=_AI_CHAT_SYSTEM)
        result = active_router.chat(
            messages,
            model=model,
            on_delta=on_delta,
            max_tokens=2_048,
            max_wall_seconds_per_provider=75.0,
            max_total_seconds=120.0,
        )
        if result.ok and result.text:
            state.commit_turn(chat_id, user_text, result.text)
        return result


def ai_health_summary(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """`/health` için sıfır ağ / sıfır sır AI istemci durumu özeti (manuel komutlar)."""
    cooldown_map: dict[str, float] = {}
    gemini_model = DEFAULT_GEMINI_MODEL
    cooldown_cfg = DEFAULT_WRAPPER_COOLDOWN_S
    try:
        router = get_shared_live_router() if env is None else AIClientRouter.from_env(env)
        providers = list(router.provider_names())
        cooldown_map = router.cooldown_status()
        cooldown_cfg = router.wrapper_cooldown_seconds
        for prov in router.providers:
            if isinstance(prov, GeminiFreeClient):
                gemini_model = str(prov.model)
                break
    except Exception:  # noqa: BLE001
        providers = []

    hazir = bool(providers)
    wrapper_rem = float(cooldown_map.get("api_wrapper", 0.0))
    return {
        "aktif": hazir,
        "hazir": hazir,
        "saglayicilar": providers,
        "gemini_model": gemini_model,
        "wrapper_soguma_suresi_sn": int(round(cooldown_cfg)),
        "wrapper_sogumada": wrapper_rem > 0,
        "wrapper_kalan_soguma_sn": wrapper_rem,
    }


def _ensure_tz_frame(frame: pd.DataFrame | None) -> pd.DataFrame | None:
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return None
    out = frame.copy()
    if isinstance(out.index, pd.DatetimeIndex):
        if out.index.tz is None:
            out.index = out.index.tz_localize("Europe/Istanbul")
    return out


def _tr_price(value: Any) -> str:
    try:
        num = float(value)
        if isinstance(value, bool) or not math.isfinite(num) or num <= 0:
            return ""
        return f"{num:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    except (TypeError, ValueError):
        return ""


def _resolve_kap_archive_path(explicit_path: str | None = None) -> Path | None:
    if explicit_path and str(explicit_path).strip():
        return Path(str(explicit_path).strip())
    try:
        from kap.runtime import kap_arsiv_yolu

        return Path(kap_arsiv_yolu())
    except Exception:  # noqa: BLE001
        raw = str(getattr(config, "KAP_ARSIV_YOLU", "") or "").strip()
        if raw:
            return Path(raw)
        return None


def _read_live_kap_context(
    symbol: str,
    as_of: Any,
    *,
    kap_arsiv_yolu: str | None = None,
    origin: str = "kap_arsiv",
) -> dict[str, Any] | None:
    if not config.kap_baglam_enabled() and not kap_arsiv_yolu:
        return None
    archive = _resolve_kap_archive_path(kap_arsiv_yolu)
    if archive is None or not archive.is_file():
        return None
    try:
        from kap import alarm_kap_baglami_oku

        stamp = pd.Timestamp(as_of)
        if stamp.tzinfo is None:
            stamp = stamp.tz_localize("Europe/Istanbul")
        return alarm_kap_baglami_oku(
            symbol,
            stamp.to_pydatetime(),
            arsiv_yolu=str(archive),
            max_age_gun=int(getattr(config, "KAP_MAX_YAS_GUN", 7) or 7),
            origin=origin,  # type: ignore[arg-type]
            force=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug("KAP bağlamı okunamadı (%s): %s", symbol, type(exc).__name__)
        return None


def _format_ai_body(text: str) -> str:
    """Başlıkları düzenle; farklı biçimdeki gerçek yorumu kaybetme."""
    try:
        return format_telegram_ai_body(text)
    except ValueError:
        return text.strip()


def generate_ai_commentary_for_frames(
    symbol: str,
    df_1h: pd.DataFrame,
    *,
    as_of: Any,
    main_tf: str = "4h",
    df_1d: pd.DataFrame | None = None,
    trigger: Mapping[str, Any] | None = None,
    router: AIClientRouter | None = None,
    kap_arsiv_yolu: str | None = None,
) -> dict[str, Any]:
    """OHLCV çerçevelerinden sıfır-PNG veri paketi + KAP bağlamı kurup AI zincirini çalıştırır (manuel `/ai`)."""
    if config.shutdown_requested():
        return {"ok": False, "reason": "shutdown_requested"}
    sym = str(symbol or "").strip().upper()
    tf = str(main_tf or "4h").strip().lower()
    if config.sembol_turu(sym) != "hisse":
        return {"ok": False, "reason": "non_equity"}

    active_router = router if router is not None else get_shared_live_router()
    if not active_router.providers:
        return {"ok": False, "reason": "no_providers"}

    hourly = _ensure_tz_frame(df_1h)
    if hourly is None or len(hourly) < 5:
        return {"ok": False, "reason": "insufficient_1h"}
    daily = _ensure_tz_frame(df_1d)

    try:
        packet = build_from_frames(
            sym,
            hourly,
            as_of=as_of,
            main_tf=tf,
            daily=daily,
            research_mode="strict",
            source=f"manuel /ai; 1H kaynak={hourly.attrs.get('veri_kaynagi', 'bilinmiyor')}",
            render_charts=False,
        )
        if tf == "1h":
            # Builder gecikmeyi :30 kapanış gridine göre hesaplar; bütün-saat
            # (:00) native gridde son bar taze sayılır. Eksik barı gizlemez:
            # doğrulayıcı yalnız beklenen kapanış gerçekten varsa düzeltir.
            try:
                from data.quality import hourly_fetch_validator

                validate = hourly_fetch_validator(sym, as_of)
                if validate is not None and validate(hourly)[0]:
                    tf1h = (packet.get("timeframes") or {}).get("1h")
                    if isinstance(tf1h, dict):
                        tf1h["expected_delay_minutes"] = 0
            except Exception as exc:  # noqa: BLE001 - düzeltme paketi bozmasın
                logger.debug("1s tazelik düzeltmesi atlandı (%s %s): %s", sym, tf, type(exc).__name__)
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI veri paketi kurulamadı (%s %s): %s", sym, tf, exc)
        return {"ok": False, "reason": "packet_error"}

    return _generate_ai_commentary_for_packet(
        packet,
        router=active_router,
        trigger=trigger,
        kap_arsiv_yolu=kap_arsiv_yolu,
    )


def _generate_ai_commentary_for_packet(
    packet: Mapping[str, Any],
    *,
    router: AIClientRouter,
    trigger: Mapping[str, Any] | None = None,
    kap_arsiv_yolu: str | None = None,
) -> dict[str, Any]:
    """Manuel analiz paketi hata, doğrulama ve bütçe kapılarından geçer."""
    if config.shutdown_requested():
        return {"ok": False, "reason": "shutdown_requested"}
    sym, tf = str(packet["symbol"]), str(packet["main_tf"])

    kap_ctx = _read_live_kap_context(sym, packet["as_of"], kap_arsiv_yolu=kap_arsiv_yolu)
    try:
        from dataclasses import replace
        from .budget import API_STANDARD_BUDGET

        # UTF-16 üst sınırı Unicode karakter sınırından daha ihtiyatlıdır;
        # yapılandırılmış bağlamı istemcinin ortasından kesmek yerine aşamalı sıkıştır.
        wrapper_budget = replace(API_STANDARD_BUDGET, total_hard_max=7_500)
        bundle = build_api_prompt(
            packet,
            budget=wrapper_budget,
            modality="text_only",
            kap_context=kap_ctx,
            trigger=trigger,
            compact_context=False,
            include_itiraz=bool(getattr(config, "AI_ITIRAZ", True)),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI prompt derlenemedi (%s %s): %s", sym, tf, exc)
        return {"ok": False, "reason": "prompt_error"}

    max_wall = config.ai_yorum_max_bekleme_sn()
    if max_wall is None:
        # Manuel analizde sessiz çalışan sağlayıcıyı erken kesme. 420 sn,
        # eski alarm bütçesinin karşılığıdır; operatör AI_YORUM_MAX_BEKLEME_SN
        # ile sağlayıcı başına üst sınır koyabilir.
        max_wall = 420.0
    budget_args: dict[str, Any] = {
        "read_timeout": max_wall,
        "accept_unstructured": True,
    }
    # Karmaşık çoklu zaman dilimi yorumlarında görev profili; kullanıcı
    # sohbetinde seçilen modelden bağımsızdır. Operatör fleet'e döndürebilir.
    if isinstance(router, AIClientRouter):
        budget_args["task_model"] = os.getenv("AI_TECHNICAL_TASK_MODEL", "deep").strip() or "deep"
    try:
        asked = router.ask_bundle(
            bundle,
            parse_response=True,
            itiraz_izinli=bool(getattr(config, "AI_ITIRAZ", True)),
            max_wall_seconds_per_provider=max_wall,
            **budget_args,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "AI istemci zinciri hatası (%s %s): %s",
            sym,
            tf,
            redact_sensitive_text(str(exc), *_current_secret_values())[:160],
        )
        return {"ok": False, "reason": "client_error"}

    result = asked["result"]
    parsed = asked["parsed"]
    if not result.ok or not result.text or not isinstance(parsed, Mapping):
        ozet = ", ".join(
            f"{a.provider}:{a.outcome}" + (f"(HTTP {a.http_status})" if a.http_status else "")
            for a in result.attempts
        )
        has_val_fail = any(a.outcome == "validation_failed" for a in result.attempts)
        reason_code = "validation_failed" if has_val_fail else "all_providers_failed"
        logger.warning("AI sağlayıcı zinciri tamamlanamadı (%s %s) [%s]", sym, tf, ozet)
        return {
            "ok": False,
            "reason": reason_code,
            "result": result,
            "parsed": parsed,
        }

    visible = str(parsed.get("visible_text") or "").strip()
    if not parsed.get("ok_for_telegram") or not visible:
        validation = parsed.get("validation") or {}
        err = validation.get("error") or ", ".join(validation.get("warnings") or []) or "doğrulama geçemedi"
        logger.warning(
            "AI yanıtı Telegram doğrulamasından geçemedi (%s %s, %s: %s)",
            sym,
            tf,
            result.provider,
            err,
        )
        return {
            "ok": False,
            "reason": "validation_failed",
            "result": result,
            "parsed": parsed,
        }

    return {
        "ok": True,
        "visible_text": visible,
        "packet": packet,
        "result": result,
        "parsed": parsed,
        "response_contract": bundle.get("response_contract", "commentary_v3"),
    }


def run_manual_ai_analysis(
    symbol: str,
    tf: str = "4h",
    *,
    deque_manager: Any = None,
    now: datetime | None = None,
    router: AIClientRouter | None = None,
    kap_arsiv_yolu: str | None = None,
) -> str:
    """DM `/ai <SEMBOL> [TF]` komutu için çoklu zaman dilimi AI analizi döndürür."""
    if config.shutdown_requested():
        return "⚠️ BOT kapanıyor; yeni AI analizi başlatılamadı."
    sym = str(symbol or "").strip().upper()
    tf_norm = str(tf or "4h").strip().lower()
    tf_tr = _TF_TR.get(tf_norm, tf_norm)
    tf_long = _TF_LONG_TR.get(tf_norm, tf_tr)
    if config.sembol_turu(sym) != "hisse":
        return f"ℹ️ {sym} BIST hissesi değil; `/ai` yalnızca BIST hisselerinde çalışır."

    active_router = router if router is not None else get_shared_live_router()
    if not active_router.providers:
        return (
            "⚠️ Hiçbir AI sağlayıcısı yapılandırılmamış.\n"
            "Render Environment (veya .env) içine AI_WRAPPER_API_KEY "
            "ve/veya GEMINI_API_KEY_1 / GEMINI_API_KEY_2 ekleyin. ApiWrapper URL'si sabittir."
        )

    simdi = now or datetime.now(config.ISTANBUL_TZ)
    df_1h = None
    df_1d = None
    if deque_manager is not None:
        try:
            df_1h = deque_manager.to_dataframe(sym)
        except Exception:  # noqa: BLE001
            df_1h = None
        try:
            df_1d = deque_manager.to_gunluk_dataframe(sym)
        except Exception:  # noqa: BLE001
            df_1d = None

    if df_1h is not None and len(df_1h) >= 5:
        outcome = generate_ai_commentary_for_frames(
            sym,
            df_1h,
            as_of=simdi,
            main_tf=tf_norm,
            df_1d=df_1d,
            router=active_router,
            kap_arsiv_yolu=kap_arsiv_yolu,
        )
    else:
        try:
            packet = build_from_local_cache(
                sym,
                as_of=simdi,
                main_tf=tf_norm,
                render_charts=False,
            )
        except Exception as exc:  # noqa: BLE001
            return f"⚠️ {sym} ({tf_tr}) için önbellekte yeterli veri bulunamadı ({type(exc).__name__})."
        outcome = _generate_ai_commentary_for_packet(
            packet,
            router=active_router,
            kap_arsiv_yolu=kap_arsiv_yolu,
        )

    res = outcome.get("result")
    if not outcome.get("ok"):
        denemeler = ""
        if res is not None and getattr(res, "attempts", None):
            denemeler = "\nDenemeler: " + ", ".join(
                f"{_PROVIDER_LABEL.get(a.provider, a.provider)}={a.outcome}"
                + (f" (HTTP {a.http_status})" if getattr(a, "http_status", None) else "")
                for a in res.attempts
            )
        return (
            f"❌ {sym} · {tf_tr} AI analizi alınamadı ({outcome.get('reason', 'hata')})."
            f"{denemeler}\nBir süre sonra tekrar deneyin."
        )

    provider_tr = _PROVIDER_LABEL.get(getattr(res, "provider", "") or "", getattr(res, "provider", "AI"))
    elapsed = float(getattr(res, "total_elapsed_s", 0.0))

    pkt = outcome.get("packet")
    main_row = ((pkt.get("timeframes") or {}).get(tf_norm) or {}) if isinstance(pkt, Mapping) else {}
    price_str = _tr_price(main_row.get("last_close"))
    last_close_ts = main_row.get("last_close_time") or (pkt.get("as_of") if isinstance(pkt, Mapping) else None)
    meta_parts: list[str] = []
    if price_str:
        meta_parts.append(f"Kapanış: {price_str} TL")
    if last_close_ts:
        year = pd.Timestamp(simdi).year
        rendered_ts = _time(last_close_ts, year)
        if rendered_ts and rendered_ts != "bilinmiyor":
            meta_parts.append(f"Son kapanış: {rendered_ts}")

    lines = [
        f"🤖 {sym} · Ana odak: {tf_long} · AI çoklu zaman dilimi analizi ({provider_tr} · {elapsed:.1f}s)",
    ]
    if meta_parts:
        lines.append(" · ".join(meta_parts))
    lines.append("")
    lines.append(_format_ai_body(str(outcome.get("visible_text") or "")))
    lines.append("")
    lines.append("📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir")
    text = "\n".join(lines).strip()
    if utf16_len(text) > _TELEGRAM_SAFE_MAX:
        return f"⚠️ {sym} · {tf_tr} AI yanıtı güvenli mesaj sınırını aştı; yorum kesilerek gösterilmedi."
    return text
