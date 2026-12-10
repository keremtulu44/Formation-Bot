"""Canlı alarm, DM `/ai` ve Telegram `/sohbet` için AI orkestrasyon katmanı.

Sorumluluklar:
  - Varsayılan zincir ApiWrapper `/v1/ask` -> Gemini #1 -> Gemini #2 -> alarm
    yorumunda normal kart yedeğidir; `fleet` varsayılan sanal modeldir.
  - Ana API hata verdiğinde paylaşımlı canlı router üzerinde soğuma
    (varsayılan 600 sn) aktif kalır ve istekler doğrudan Gemini'ye geçer.
  - Canlı çağrılarda geçici Matplotlib PNG çizimi yapılmaz (`render_charts=False`).
  - Hem canlı alarmlarda hem manuel `/ai` komutunda v3 karar standardını
    (`🧭 KARAR` / `📊 KANIT` / isteğe bağlı `⚖️ İTİRAZ` / `📌 Eşikler`,
    60–110 kelime, kesin üst sınır 140) uygular. Eşikler yalnız veriden gelir;
    model uydurduğu seviyeyle metin üretirse kart düz karta düşer.
  - AI asla alarm tetiklemesini engellemez veya filtrelemez; herhangi bir hata,
    zaman aşımı veya doğrulama başarısızlığında arayan katman kesintisiz düz kartı gönderir.
"""
from __future__ import annotations

import logging
import math
import os
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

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
from .commentary import format_telegram_ai_body, format_alarm_commentary
from .compact import _time

logger = logging.getLogger(__name__)
_AI_ALARM_LOCK = threading.Lock()
_AI_ALARM_COUNTS: Counter[str] = Counter()

_LIVE_ROUTER_LOCK = threading.Lock()
_LIVE_ROUTER_CACHE: tuple[tuple[Any, ...], AIClientRouter] | None = None


def _note_alarm_outcome(outcome: Mapping[str, Any]) -> None:
    reason = "ok" if outcome.get("ok") else str(outcome.get("reason") or "other")
    if reason not in {
        "ok",
        "stale_or_unknown_data",
        "all_providers_failed",
        "validation_failed",
        "packet_error",
        "client_error",
        "prompt_error",
        "no_providers",
        "insufficient_1h",
        "disabled",
        "no_target",
        "not_configured",
        "format_error",
    }:
        reason = "other"
    with _AI_ALARM_LOCK:
        _AI_ALARM_COUNTS[reason] += 1


_TF_TR = {"1h": "1s", "2h": "2s", "4h": "4s", "1d": "1g"}
_TF_LONG_TR = {"1h": "1 saat", "2h": "2 saat", "4h": "4 saat", "1d": "Günlük"}
_STATE_TR = {
    "KIRILIM_TEYITLI": "Kırılım Teyitli",
    "KIRILIM_ADAY": "Kırılım Adayı",
    "KIRILIM_ADAYI": "Kırılım Adayı",
    "RETEST_BASARILI": "Retest Başarılı",
    "RETEST_BEKLENIYOR": "Retest Bekleniyor",
    "KIRILIM_GECERSIZLESTI": "Kırılım Geçersizleşti",
    "STABIL_GERI_ALIM": "Stabil Geri Alım",
    "YENI_DOMAIN": "Teknik Tetikleme",
}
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
    """Canlı alarmlar, `/ai` ve `/sohbet` arasında istemci havuzu/cooldown paylaşır."""
    global _LIVE_ROUTER_CACHE
    sig = _env_router_signature(os.environ)
    with _LIVE_ROUTER_LOCK:
        if _LIVE_ROUTER_CACHE is not None and _LIVE_ROUTER_CACHE[0] == sig:
            return _LIVE_ROUTER_CACHE[1]
        old_router = _LIVE_ROUTER_CACHE[1] if _LIVE_ROUTER_CACHE is not None else None
        new_router = AIClientRouter.from_env(os.environ)
        _LIVE_ROUTER_CACHE = (sig, new_router)
    if old_router is not None:
        for prov in old_router.providers:
            close_fn = getattr(prov, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Eski AI istemcisi kapatılamadı: %s", exc)
    return new_router


def reset_shared_live_router() -> None:
    """Testler için paylaşımlı router ve soğuma durumunu sıfırlar."""
    global _LIVE_ROUTER_CACHE
    with _LIVE_ROUTER_LOCK:
        old = _LIVE_ROUTER_CACHE[1] if _LIVE_ROUTER_CACHE is not None else None
        _LIVE_ROUTER_CACHE = None
    if old is not None:
        old.reset_cooldowns()
        for prov in old.providers:
            close_fn = getattr(prov, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception as exc:  # noqa: BLE001
                    logger.debug("AI istemcisi sıfırlanırken kapatılamadı: %s", exc)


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
    """En az bir AI sağlayıcısı (ApiWrapper veya Gemini #1/#2) yapılandırılmış mı?"""
    try:
        router = get_shared_live_router() if env is None else AIClientRouter.from_env(env)
        return len(router.providers) > 0
    except Exception:  # noqa: BLE001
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
    """`/health` için sıfır ağ / sıfır sır AI istemci durumu özeti."""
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

    with _AI_ALARM_LOCK:
        alarm_counts = dict(_AI_ALARM_COUNTS)
    aktif = bool(config.ai_yorum_enabled())
    wrapper_rem = float(cooldown_map.get("api_wrapper", 0.0))
    return {
        "aktif": aktif,
        "dm_aktif": bool(config.ai_yorum_dm_enabled()),
        "public_aktif": bool(config.ai_yorum_public_enabled()),
        "saglayicilar": providers,
        "gemini_model": gemini_model,
        "wrapper_soguma_suresi_sn": int(round(cooldown_cfg)),
        "wrapper_sogumada": wrapper_rem > 0,
        "wrapper_kalan_soguma_sn": wrapper_rem,
        "hazir": bool(aktif and providers),
        "alarm_sonuclari_oturum": alarm_counts,
        "alarm_toplam_butce_sn": config.AI_ALARM_TOPLAM_BUTCE_SN,
        "alarm_saglayici_butce_sn": config.AI_ALARM_SAGLAYICI_BUTCE_SN,
        "alarm_okuma_sn": int(config.ai_alarm_okuma_sn()),
        "alarm_is_butce_sn": int(config.ai_alarm_is_butce_sn()),
        "alarm_senkron_toplam_sn": int(config.ai_alarm_senkron_toplam_sn()),
        "alarm_senkron_saglayici_sn": int(config.ai_alarm_senkron_saglayici_sn()),
        "alarm_kuyruk_aktif": bool(getattr(config, "AI_ALARM_KUYRUK_AKTIF", True)),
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


def _normalize_direction_label(raw: Any) -> str | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        if raw > 0:
            return "yukarı"
        if raw < 0:
            return "aşağı"
        return None
    text = str(raw).strip()
    if text in {"1", "+1", "up", "bullish", "yukari", "yukarı"}:
        return "yukarı"
    if text in {"-1", "down", "bearish", "asagi", "aşağı"}:
        return "aşağı"
    return text or None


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


def format_ai_alarm_message(
    alert_data: Mapping[str, Any],
    visible_text: str,
    *,
    data_note: str | None = None,
    alarm_focus: bool = False,
) -> str:
    """Ana alarm kartının YERİNE gidecek başlıklı, sade Telegram AI bildirimini biçimlendirir.

    v3: gövde `🧭 KARAR / 📊 KANIT / ⚖️ İTİRAZ? / 📌 Eşikler` sırasıyla gelir;
    KANIT ve Eşikler maddeleri `• ` ile satır satır yazılır (telefonda taranır).
    """
    stock = str(alert_data.get("stock_name") or "").strip().upper()
    tf = str(alert_data.get("timeframe") or "").strip().lower()
    tf_tr = _TF_LONG_TR.get(tf, tf or "4 saat")
    pattern = str(alert_data.get("pattern_name") or "").strip()
    state = str(alert_data.get("state") or "").strip().upper()
    state_tr = _STATE_TR.get(state, state.replace("_", " ").title() if state else "")

    title_parts = [p for p in (stock, tf_tr, pattern) if p]
    header = "🤖 " + " · ".join(title_parts)
    if state_tr:
        direction = _normalize_direction_label(alert_data.get("direction") or alert_data.get("break_dir"))
        arrow = {"yukarı": "↑", "aşağı": "↓"}.get(direction)
        header += f" ({state_tr}{f' {arrow}' if arrow else ''})"

    close_val = alert_data.get("candle_close_price")
    if close_val is None:
        close_val = alert_data.get("close_price")
    price_str = _tr_price(close_val)
    bar_metni = str(alert_data.get("bar_metni") or "").strip()

    meta_parts = []
    if price_str:
        meta_parts.append(f"Kapanış: {price_str} TL")
    if bar_metni:
        meta_parts.append(bar_metni)

    lines = [header]
    if meta_parts:
        lines.append(" · ".join(meta_parts))
    lines.append("")
    lines.append(format_alarm_commentary(visible_text) if alarm_focus else _format_ai_body(visible_text))
    lines.append("")
    lines.append("📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir")

    if data_note:
        lines.extend(("", "📡 " + data_note))
    text = "\n".join(lines).strip()
    if utf16_len(text) > _TELEGRAM_SAFE_MAX:
        raise ValueError("AI alarm mesajı Telegram güvenli uzunluk sınırını aştı")
    return text


def generate_ai_commentary_for_frames(
    symbol: str,
    df_1h: pd.DataFrame,
    *,
    as_of: Any,
    main_tf: str = "4h",
    df_1d: pd.DataFrame | None = None,
    source_kind: str = "alarm",
    trigger_kind: str | None = None,
    trigger: Mapping[str, Any] | None = None,
    router: AIClientRouter | None = None,
    kap_arsiv_yolu: str | None = None,
    senkron_yedek: bool = False,
) -> dict[str, Any]:
    """OHLCV çerçevelerinden sıfır-PNG veri paketi + KAP bağlamı kurup AI zincirini çalıştırır."""
    del trigger_kind  # tetikleyici bilgisi doğrudan `trigger` içinde taşınır
    sym = str(symbol or "").strip().upper()
    tf = str(main_tf or "4h").strip().lower()
    if config.sembol_turu(sym) != "hisse":
        return {"ok": False, "reason": "non_equity", "fallback_to_plain_card": True}

    active_router = router if router is not None else get_shared_live_router()
    if not active_router.providers:
        return {"ok": False, "reason": "no_providers", "fallback_to_plain_card": True}

    hourly = _ensure_tz_frame(df_1h)
    if hourly is None or len(hourly) < 5:
        return {"ok": False, "reason": "insufficient_1h", "fallback_to_plain_card": True}
    daily = _ensure_tz_frame(df_1d)

    try:
        packet = build_from_frames(
            sym,
            hourly,
            as_of=as_of,
            main_tf=tf,
            daily=daily,
            research_mode="strict",
            source=(
                f"{'canlı tarama' if source_kind == 'alarm' else 'manuel önbellek'}; "
                f"1H kaynak={hourly.attrs.get('veri_kaynagi', 'bilinmiyor')}"
            ),
            render_charts=False,
        )
        if source_kind == "alarm" and tf == "1h":
            from data.quality import hourly_fetch_validator

            validate = hourly_fetch_validator(sym, as_of)
            if validate is not None and validate(hourly)[0]:
                packet["timeframes"]["1h"]["expected_delay_minutes"] = 0
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI veri paketi kurulamadı (%s %s): %s", sym, tf, exc)
        return {"ok": False, "reason": "packet_error", "fallback_to_plain_card": True}

    if source_kind == "alarm":
        from data.quality import alarm_intraday_coverage

        try:
            packet["alarm_coverage"] = alarm_intraday_coverage(sym, hourly, as_of)
        except (ValueError, TypeError, OverflowError) as exc:
            logger.warning("AI alarm mum kapsamı ölçülemedi (%s %s): %s", sym, tf, type(exc).__name__)
            packet["alarm_coverage"] = None

    return _generate_ai_commentary_for_packet(
        packet,
        router=active_router,
        source_kind=source_kind,
        trigger=trigger,
        kap_arsiv_yolu=kap_arsiv_yolu,
        senkron_yedek=senkron_yedek,
    )


def _generate_ai_commentary_for_packet(
    packet: Mapping[str, Any],
    *,
    router: AIClientRouter,
    source_kind: str,
    trigger: Mapping[str, Any] | None = None,
    kap_arsiv_yolu: str | None = None,
    senkron_yedek: bool = False,
) -> dict[str, Any]:
    """Canlı ve yerel veri aynı hata, taze veri ve doğrulama kapılarından geçer."""
    sym, tf = str(packet["symbol"]), str(packet["main_tf"])
    main_data = (packet.get("timeframes") or {}).get(tf, {})
    delay = main_data.get("expected_delay_minutes")
    try:
        fresh_main = (
            main_data.get("status") == "available"
            and math.isfinite(float(delay))
            and float(delay) == 0
        )
    except (TypeError, ValueError):
        fresh_main = False
    data_note = None
    if source_kind == "alarm":
        coverage = packet.get("alarm_coverage")
        counts = (coverage or {}).get("counts", {})
        labels = {"1h": "1 saatlik", "2h": "2 saatlik", "4h": "4 saatlik"}
        missing = [f"{labels[key]} {counts[key]}" for key in labels if counts.get(key)]
        notes = []
        if missing:
            notes.append(f"{coverage['session']} seansı: " + ", ".join(missing)
                         + " kapanmış mum eksik veya eksik bileşenli.")
        if not fresh_main:
            if main_data.get("status") == "available" and isinstance(delay, (int, float)) and math.isfinite(delay) and delay > 0:
                notes.append(f"Ana zaman dilimi ({tf}) son beklenen kapanışın {delay:g} dk gerisinde.")
            else:
                notes.append(f"Ana zaman dilimi ({tf}) kapanış tazeliği doğrulanamadı.")
        if "alarm_coverage" in packet and coverage is None:
            notes.append("Seansın eksik mum sayısı doğrulanamadı.")
        if notes:
            data_note = "Veri durumu (otomatik): " + " ".join(notes)
            trigger = {**(trigger or {}), "data_quality": data_note + (
                " Yalnız eldeki kapanmış veriyi koşullu yorumla; eksik veya güncelliği "
                "bilinmeyen mumdan yeni teyit çıkarma. Teknik notu yanıtta tekrar etme."
            )}
            logger.info("AI alarm kısmi veriyle işleniyor: %s %s · %s", sym, tf, data_note)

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
            compact_context=(source_kind == "alarm"),
            include_itiraz=bool(getattr(config, "AI_ITIRAZ", True)),
            alarm_focus=(source_kind == "alarm"),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI prompt derlenemedi (%s %s): %s", sym, tf, exc)
        return {"ok": False, "reason": "prompt_error", "data_note": data_note, "fallback_to_plain_card": True}

    max_wall = config.ai_yorum_max_bekleme_sn()
    budget_args: dict[str, Any] = {}
    if source_kind == "alarm":
        if senkron_yedek:
            # Kuyruk yok/kapalı: tarama da AI yanıtını bekler.
            max_wall = config.ai_alarm_senkron_saglayici_sn()
            budget_args["max_total_seconds"] = config.ai_alarm_senkron_toplam_sn()
            budget_args["read_timeout"] = config.ai_alarm_senkron_saglayici_sn()
        else:
            # Alarm bütçesi ayrıdır ve varsayılanı en az 7 dakikadır: zincir ve
            # sağlayıcı üst bütçesi AI'a gerçekten çalışma süresi verir. Manuel
            # `/ai` için konan isteğe bağlı üst sınır alarmı kısaltmaz.
            # Wrapper SSE sessizliği istemcide en fazla 45 sn ile sınırlanır.
            max_wall = config.ai_alarm_saglayici_butce_sn()
            budget_args["max_total_seconds"] = config.ai_alarm_toplam_butce_sn()
            budget_args["read_timeout"] = config.ai_alarm_okuma_sn()

    elif source_kind == "manuel":
        # Manuel analiz de sessiz çalışan sağlayıcıyı erken kesmemeli.
        max_wall = max_wall or config.ai_alarm_saglayici_butce_sn()
        budget_args["read_timeout"] = max_wall

    # Karmaşık çoklu zaman dilimi yorumlarında görev profili; kullanıcı
    # sohbetinde seçilen modelden bağımsızdır. Operatör fleet'e döndürebilir.
    if isinstance(router, AIClientRouter):
        budget_args["task_model"] = os.getenv("AI_TECHNICAL_TASK_MODEL", "deep").strip() or "deep"
        # Alarm özel formatı yapısız yanıtı reddeder; chat/manual esnekliği
        # alarmın teslim kapısına sızmamalı.
        if source_kind != "alarm":
            budget_args["accept_unstructured"] = True
    try:
        asked = router.ask_bundle(
            bundle,
            parse_response=True,
            itiraz_izinli=bool(getattr(config, "AI_ITIRAZ", True)),
            max_wall_seconds_per_provider=max_wall,
            alarm_output=(source_kind == "alarm"),
            **budget_args,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "AI istemci zinciri hatası (%s %s): %s",
            sym,
            tf,
            redact_sensitive_text(str(exc), *_current_secret_values())[:160],
        )
        return {"ok": False, "reason": "client_error", "data_note": data_note, "fallback_to_plain_card": True}

    result = asked["result"]
    parsed = asked["parsed"]
    if not result.ok or not result.text or not isinstance(parsed, Mapping):
        ozet = ", ".join(
            f"{a.provider}:{a.outcome}" + (f"(HTTP {a.http_status})" if a.http_status else "")
            for a in result.attempts
        )
        has_val_fail = any(a.outcome == "validation_failed" for a in result.attempts)
        reason_code = "validation_failed" if has_val_fail else "all_providers_failed"
        logger.warning("AI sağlayıcı zinciri tamamlanamadı (%s %s) [%s] -> düz kart yedeği", sym, tf, ozet)
        return {
            "ok": False,
            "reason": reason_code,
            "result": result,
            "parsed": parsed,
            "data_note": data_note,
            "fallback_to_plain_card": True,
        }

    visible = str(parsed.get("visible_text") or "").strip()
    if not parsed.get("ok_for_telegram") or not visible:
        validation = parsed.get("validation") or {}
        err = validation.get("error") or ", ".join(validation.get("warnings") or []) or "doğrulama geçemedi"
        logger.warning(
            "AI yanıtı Telegram doğrulamasından geçemedi (%s %s, %s: %s) -> düz kart yedeği",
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
            "data_note": data_note,
            "fallback_to_plain_card": True,
        }

    return {
        "ok": True,
        "visible_text": visible,
        "data_note": data_note,
        "packet": packet,
        "result": result,
        "parsed": parsed,
        "response_contract": bundle.get("response_contract", "commentary_v3"),
        "fallback_to_plain_card": False,
    }


def enrich_alarm_with_ai(
    alert_data: dict[str, Any],
    *,
    df_1h: pd.DataFrame | None,
    df_1d: pd.DataFrame | None = None,
    as_of: Any = None,
    router: AIClientRouter | None = None,
    kap_arsiv_yolu: str | None = None,
    senkron_yedek: bool = False,
) -> bool:
    """Alarm sözlüğüne AI yorum mesajını ekler; hata hâlinde dokunmaz (alarmı asla engellemez).

    `senkron_yedek=True`: olay kalıcı kuyruğa alınamadı ve tarama AI'ı bekliyor;
    varsayılan olarak yedi dakika beklenir; bu sırada tarama bloklanır.
    """
    if not isinstance(alert_data, dict):
        return False
    if not config.ai_yorum_enabled():
        _note_alarm_outcome({"reason": "disabled"})
        return False
    if not (config.ai_yorum_dm_enabled() or config.ai_yorum_public_enabled()):
        _note_alarm_outcome({"reason": "no_target"})
        return False
    if router is None and not is_ai_configured():
        _note_alarm_outcome({"reason": "not_configured"})
        return False
    if df_1h is None or not isinstance(df_1h, pd.DataFrame) or df_1h.empty:
        _note_alarm_outcome({"reason": "insufficient_1h"})
        return False

    stock = str(alert_data.get("stock_name") or "").strip().upper()
    tf = str(alert_data.get("timeframe") or "4h").strip().lower()
    state = str(alert_data.get("state") or "").strip().upper()
    cutoff = (
        as_of
        or alert_data.get("bar_kapanis")
        or alert_data.get("timestamp")
        or datetime.now(config.ISTANBUL_TZ)
    )

    trigger_dict: dict[str, Any] = {
        "kind": alert_data.get("trigger_kind") or "formasyon_alarm",
        "timeframe": tf,
        "state": state,
        "pattern_name": alert_data.get("pattern_name"),
        "direction": _normalize_direction_label(alert_data.get("direction") or alert_data.get("break_dir")),
        "level": alert_data.get("critical_price_level"),
        "support_level": alert_data.get("support_level"),
        "break_price": alert_data.get("break_price"),
        "upper_now": alert_data.get("upper_now"),
        "lower_now": alert_data.get("lower_now"),
        "reclaim_kind": alert_data.get("reclaim_kind"),
        "regime": alert_data.get("regime"),
        "relation": alert_data.get("relation"),
        "invalid_reason": alert_data.get("invalid_reason"),
        "bar_open": alert_data.get("bar_time"),
        "bar_close": alert_data.get("bar_kapanis"),
        "summary": alert_data.get("trigger_summary"),
        "reasons": alert_data.get("trigger_reasons"),
        "counter_evidence": alert_data.get("domain_karsi"),
    }

    outcome = generate_ai_commentary_for_frames(
        stock,
        df_1h,
        as_of=cutoff,
        main_tf=tf,
        df_1d=df_1d,
        source_kind="alarm",
        trigger_kind=state or None,
        trigger=trigger_dict,
        router=router,
        kap_arsiv_yolu=kap_arsiv_yolu,
        senkron_yedek=senkron_yedek,
    )
    alert_data["ai_yorum_durum"] = "ok" if outcome.get("ok") else outcome.get("reason", "hata")
    if outcome.get("data_note"):
        alert_data["ai_veri_notu"] = outcome["data_note"]
    if not outcome.get("ok"):
        _note_alarm_outcome(outcome)
        logger.info("AI alarm düz kart: %s %s %s (%s)", stock, tf, state, alert_data["ai_yorum_durum"])
        return False

    try:
        message = format_ai_alarm_message(
            alert_data,
            outcome["visible_text"],
            data_note=outcome.get("data_note"),
            alarm_focus=outcome.get("response_contract") == "alarm_focus_v1",
        )
    except ValueError as exc:
        alert_data["ai_yorum_durum"] = "format_error"
        _note_alarm_outcome({"reason": "format_error"})
        logger.warning("AI alarm biçimlenemedi (%s %s): %s -> düz kart", stock, tf, exc)
        return False
    _note_alarm_outcome(outcome)
    alert_data["ai_yorum_mesaji"] = message
    res = outcome.get("result")
    if res is not None:
        alert_data["ai_yorum_saglayici"] = res.provider
    logger.info(
        "🤖 AI alarm yorumu hazır: %s %s %s (%s, %.1fs)",
        stock,
        tf,
        state,
        getattr(res, "provider", "?"),
        float(getattr(res, "total_elapsed_s", 0.0)),
    )
    return True


def build_ai_replacement_text_for_signal(
    *,
    symbol: str,
    timeframe: str,
    pattern_name: str,
    state: str,
    close_price: float | None,
    bar_metni: str = "",
    df_1h: pd.DataFrame | None,
    df_1d: pd.DataFrame | None = None,
    as_of: Any = None,
    direction: Any = None,
    support_level: float | None = None,
    reclaim_kind: str | None = None,
    regime: str | None = None,
    relation: str | None = None,
    bar_open: str | None = None,
    bar_close: str | None = None,
    reasons: Sequence[str] | None = None,
    summary: str | None = None,
    router: AIClientRouter | None = None,
    kap_arsiv_yolu: str | None = None,
    senkron_yedek: bool = False,
) -> str | None:
    """Stabil 4s ve Yeni Domain tekil kartları için AI yorum metni üretir (hata -> None)."""
    payload: dict[str, Any] = {
        "stock_name": symbol,
        "timeframe": timeframe,
        "pattern_name": pattern_name,
        "state": state,
        "trigger_kind": state.lower() if state else "sinyal",
        "candle_close_price": close_price,
        "close_price": close_price,
        "bar_metni": bar_metni,
        "direction": direction,
        "support_level": support_level,
        "reclaim_kind": reclaim_kind,
        "regime": regime,
        "relation": relation,
        "bar_time": bar_open,
        "bar_kapanis": bar_close,
        "trigger_reasons": list(reasons) if reasons else None,
        "trigger_summary": summary,
    }
    if not enrich_alarm_with_ai(
        payload,
        df_1h=df_1h,
        df_1d=df_1d,
        as_of=as_of,
        router=router,
        kap_arsiv_yolu=kap_arsiv_yolu,
        senkron_yedek=senkron_yedek,
    ):
        return None
    return payload.get("ai_yorum_mesaji")


def run_manual_ai_analysis(
    symbol: str,
    tf: str = "4h",
    *,
    deque_manager: Any = None,
    now: datetime | None = None,
    router: AIClientRouter | None = None,
    kap_arsiv_yolu: str | None = None,
) -> str:
    """DM `/ai <SEMBOL> [TF]` komutu için canlı alarmla birebir aynı formatta analiz döndürür."""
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
            source_kind="manuel",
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
            source_kind="manuel",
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
            f"{denemeler}\nCanlı alarmlarda bu durumda otomatik olarak düz teknik kart gönderilir."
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
