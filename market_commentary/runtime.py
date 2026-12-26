"""Bot-runtime adapters: paced market fetches, repositories and private delivery."""
from __future__ import annotations

import logging
from contextlib import nullcontext
from datetime import datetime, timedelta
from typing import Any, Mapping

import config

from .formatting import format_daily_report_message, format_weekly_report_message
from .market_data import MARKET_SYMBOLS
from .service import generate_daily_commentary, generate_latest_weekly_commentary
from .store import MarketCommentaryOnlyWriter, MarketCommentaryRepository

logger = logging.getLogger(__name__)


def _request_slot(pacer: Any, label: str):
    if pacer is None:
        return nullcontext()
    request = getattr(pacer, "request", None)
    return request(label) if callable(request) else nullcontext()


def _request_context_for(pacer: Any, symbol: str, timeframe: str):
    def request_context(ticker: str):
        return _request_slot(pacer, f"market commentary {symbol} {timeframe} {ticker}")

    return request_context


def _cached_frame(manager: Any, symbol: str, timeframe: str):
    if manager is None:
        return None
    method_name = "to_gunluk_dataframe" if timeframe == "1d" else "to_dataframe"
    method = getattr(manager, method_name, None)
    if not callable(method):
        return None
    try:
        return method(symbol)
    except Exception as exc:  # noqa: BLE001 - bayat cache yalnız yedek veri kaynağıdır
        logger.debug("%s %s cache okunamadı (%s)", symbol, timeframe, type(exc).__name__)
        return None


def _frame_source(frame: Any, *, cached: bool = False) -> dict[str, Any]:
    attrs = getattr(frame, "attrs", {}) if frame is not None else {}
    attrs = attrs if isinstance(attrs, Mapping) else {}
    return {
        "provider": str(attrs.get("veri_kaynagi") or ("cache" if cached else "bilinmiyor")),
        "provider_symbol": str(attrs.get("provider_symbol") or "bilinmiyor"),
        "fallback": bool(attrs.get("provider_fallback", False)),
    }


def collect_market_data(
    deque_manager: Any = None,
    *,
    pacer: Any = None,
    fetch_daily=None,
    fetch_hourly=None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    """Günlük tarihçe + son saatlik kesiti Yahoo pacer'ı üzerinden topla.

    Sağlayıcı başarısızsa cache yedeği kullanılabilir; cache'in gerçek ticker'ı
    bilinmiyorsa rapor bunu açıkça `bilinmiyor` olarak gösterir.
    """
    if config.shutdown_requested():
        return {}, {}, {}
    default_daily = fetch_daily is None
    default_hourly = fetch_hourly is None
    if default_daily or default_hourly:
        from data import fetch_yfinance_1d, fetch_yfinance_1h

        fetch_daily = fetch_daily or fetch_yfinance_1d
        fetch_hourly = fetch_hourly or fetch_yfinance_1h

    daily_frames: dict[str, Any] = {}
    hourly_frames: dict[str, Any] = {}
    sources: dict[str, dict[str, Any]] = {}
    for symbol in MARKET_SYMBOLS:
        cached_daily = _cached_frame(deque_manager, symbol, "1d")
        cached_hourly = _cached_frame(deque_manager, symbol, "1h")
        fresh_daily = None
        fresh_hourly = None
        try:
            if default_daily:
                request_context = _request_context_for(pacer, symbol, "1d")
                fresh_daily = fetch_daily(symbol, request_context=request_context)
            else:
                with _request_slot(pacer, f"market commentary {symbol} 1d"):
                    fresh_daily = fetch_daily(symbol)
        except Exception as exc:  # noqa: BLE001 - diğer seriler için toplamayı sürdür
            logger.warning("%s 1D piyasa yorumu fetch'i başarısız (%s)", symbol, type(exc).__name__)
        try:
            if default_hourly:
                request_context = _request_context_for(pacer, symbol, "1h")
                fresh_hourly = fetch_hourly(
                    symbol, period="5d", request_context=request_context
                )
            else:
                with _request_slot(pacer, f"market commentary {symbol} 1h"):
                    fresh_hourly = fetch_hourly(symbol, period="5d")
        except Exception as exc:  # noqa: BLE001
            logger.warning("%s 1H piyasa yorumu fetch'i başarısız (%s)", symbol, type(exc).__name__)

        daily_ok = fresh_daily is not None and not getattr(fresh_daily, "empty", True)
        hourly_ok = fresh_hourly is not None and not getattr(fresh_hourly, "empty", True)
        daily_frames[symbol] = fresh_daily if daily_ok else cached_daily
        hourly_frames[symbol] = fresh_hourly if hourly_ok else cached_hourly
        sources[symbol] = {
            "daily": _frame_source(fresh_daily if daily_ok else cached_daily, cached=not daily_ok),
            "hourly": _frame_source(fresh_hourly if hourly_ok else cached_hourly, cached=not hourly_ok),
        }
    return daily_frames, hourly_frames, sources


def create_repository(
    *,
    data_dir=None,
    remote_reader: Any = None,
    remote_writer: Any = None,
) -> MarketCommentaryRepository:
    """Uzak okuma opsiyonel; uzak yazma ayrı ve dar kapsamlı bir opt-in'dir."""
    writer = remote_writer
    reader = remote_reader
    if (not config.shutdown_requested()
            and writer is None and config.market_commentary_supabase_writes_enabled()):
        try:
            from supabase_store import SupabaseStore

            raw_writer = SupabaseStore.from_env(read_only=False)
            if raw_writer is not None and getattr(raw_writer, "writable", False):
                writer = MarketCommentaryOnlyWriter(raw_writer)
                if reader is None:
                    reader = writer
        except Exception as exc:  # noqa: BLE001 - Supabase yoksa yerel arşiv devam eder
            logger.warning("Piyasa yorum Supabase yazıcısı kurulamadı (%s)", type(exc).__name__)
    return MarketCommentaryRepository(
        data_dir,
        remote_reader=reader,
        remote_writer=writer,
    )


def generate_daily_from_runtime(
    *,
    as_of: datetime,
    deque_manager: Any = None,
    pacer: Any = None,
    repository: MarketCommentaryRepository,
    router: Any = None,
    searcher: Any = None,
    wrapper_api_key: str | None = None,
    wrapper_base_url: str | None = None,
    fetch_daily=None,
    fetch_hourly=None,
    clock=None,
) -> dict[str, Any]:
    if config.shutdown_requested():
        return {"ok": False, "reason": "shutdown_requested"}
    daily, hourly, sources = collect_market_data(
        deque_manager,
        pacer=pacer,
        fetch_daily=fetch_daily,
        fetch_hourly=fetch_hourly,
    )
    return generate_daily_commentary(
        daily,
        hourly,
        as_of=as_of,
        provider_info=sources,
        repository=repository,
        router=router,
        searcher=searcher,
        wrapper_api_key=wrapper_api_key,
        wrapper_base_url=wrapper_base_url,
        clock=clock,
    )


def _send_report(notifier: Any, text: str) -> tuple[bool, str]:
    if config.shutdown_requested():
        return False, "shutdown_requested"
    if notifier is None or not getattr(notifier, "enabled", False):
        return False, "dm_not_enabled"
    try:
        result = notifier.send_text(text)
    except Exception as exc:  # noqa: BLE001 - rapor arşivde kalır
        logger.warning("Piyasa yorum DM teslimi başarısız (%s)", type(exc).__name__)
        return False, type(exc).__name__
    if isinstance(result, tuple):
        ok = bool(result[0]) if result else False
        detail = str(result[1] or "")[:120] if len(result) > 1 else ""
    else:
        ok, detail = bool(result), ""
    return ok, detail


def _mark_daily_sent(report: Mapping[str, Any]) -> bool:
    from state.persistence import gonderim_durumu_kaydet

    as_of = str(report.get("as_of") or "")
    return bool(gonderim_durumu_kaydet({"market_commentary_daily_sent_at": as_of}))


def _mark_weekly_sent(report: Mapping[str, Any]) -> bool:
    from state.persistence import gonderim_durumu_kaydet

    return bool(gonderim_durumu_kaydet({
        "market_commentary_weekly_sent_week": str(report.get("week_id") or ""),
    }))


def deliver_daily_report(report: Mapping[str, Any], notifier: Any) -> tuple[bool, str]:
    """Raporu yalnız sahibi hedefleyen `send_text` kanalından gönder."""
    ok, detail = _send_report(notifier, format_daily_report_message(report))
    if ok:
        _mark_daily_sent(report)
    return ok, detail


def deliver_weekly_report(report: Mapping[str, Any], notifier: Any) -> tuple[bool, str]:
    ok, detail = _send_report(notifier, format_weekly_report_message(report))
    if ok:
        _mark_weekly_sent(report)
    return ok, detail


def _commentary_stamp(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = config.ISTANBUL_TZ.localize(stamp)
        return stamp.astimezone(config.ISTANBUL_TZ)
    except (TypeError, ValueError, OverflowError):
        return None


def run_scheduled_commentary_cycle(
    *,
    as_of: datetime,
    deque_manager: Any = None,
    pacer: Any = None,
    notifier: Any = None,
    remote_reader: Any = None,
    repository: MarketCommentaryRepository | None = None,
    wrapper_api_key: str | None = None,
    ai_ready: bool | None = None,
) -> dict[str, Any]:
    """Run one bounded evening cycle; call from a background thread, not the scan loop."""
    if config.shutdown_requested():
        return {"ok": False, "reason": "shutdown_requested"}
    from .service import _as_istanbul, generate_weekly_commentary
    from .store import iso_week_id

    cutoff = _as_istanbul(as_of)
    if not config.MARKET_COMMENTARY_ENABLED:
        return {"ok": False, "reason": "disabled"}
    repository = repository or create_repository(remote_reader=remote_reader)
    if ai_ready is None:
        try:
            from ai_prompt.service import is_ai_configured

            ai_ready = bool(is_ai_configured())
        except Exception as exc:  # noqa: BLE001 - a missing AI adapter only suppresses generation
            logger.warning("Piyasa yorumu AI hazırlık kontrolü başarısız (%s)", type(exc).__name__)
            ai_ready = False
    from ai_prompt.client import _clean_env_value
    web_key = _clean_env_value(config.AI_WRAPPER_API_KEY if wrapper_api_key is None else wrapper_api_key)

    daily_report = repository.load_daily(cutoff.date())
    daily_outcome: dict[str, Any] | None = None
    target_time = cutoff.replace(
        hour=config.MARKET_COMMENTARY_TIME.hour,
        minute=config.MARKET_COMMENTARY_TIME.minute,
        second=0,
        microsecond=0,
    )
    daily_as_of = _commentary_stamp(daily_report.get("as_of")) if daily_report else None
    if ai_ready and web_key and (daily_as_of is None or daily_as_of < target_time):
        try:
            daily_outcome = generate_daily_from_runtime(
                as_of=cutoff,
                deque_manager=deque_manager,
                pacer=pacer,
                repository=repository,
                wrapper_api_key=web_key,
            )
        except Exception as exc:  # noqa: BLE001 - the weekly archive path should still be attempted
            logger.warning("Akşam günlük piyasa raporu üretilemedi (%s)", type(exc).__name__)
            daily_outcome = {"ok": False, "reason": type(exc).__name__}
        if daily_outcome.get("ok"):
            daily_report = daily_outcome.get("report")
            logger.info(
                "AI piyasa günlük raporu arşivlendi (%s, kaynak=%s)",
                (daily_report or {}).get("date"),
                (daily_report or {}).get("ai", {}).get("provider"),
            )
        else:
            logger.warning(
                "AI piyasa günlük raporu üretilemedi (%s)",
                daily_outcome.get("reason", "unknown"),
            )
    elif not ai_ready:
        logger.info("AI piyasa yorumu bekletildi: AI sağlayıcısı yapılandırılmamış")
    elif not web_key:
        logger.info("AI piyasa yorumu bekletildi: ApiWrapper web anahtarı yok; yeni rapor üretilmedi")

    daily_delivered = False
    if daily_report and getattr(notifier, "enabled", False):
        from state.persistence import gonderim_durumu_yukle

        sent_state = gonderim_durumu_yukle() or {}
        sent_at = _commentary_stamp(sent_state.get("market_commentary_daily_sent_at"))
        report_as_of = _commentary_stamp(daily_report.get("as_of"))
        needs_delivery = (
            report_as_of is not None
            and report_as_of >= target_time
            and (sent_at is None or report_as_of > sent_at)
        )
        if needs_delivery:
            sent, detail = deliver_daily_report(daily_report, notifier)
            daily_delivered = bool(sent)
            if sent:
                logger.info("AI piyasa günlük raporu yalnızca sahip DM'ine gönderildi")
            else:
                logger.warning("AI piyasa günlük raporu DM teslim edilmedi (%s)", detail)

    weekly_outcome: dict[str, Any] | None = None
    weekly_delivered = False
    if cutoff.weekday() in (0, 4):
        if cutoff.weekday() == 4:
            week_monday = cutoff.date() - timedelta(days=4)
        else:
            week_monday = cutoff.date() - timedelta(days=7)
        week_sunday = week_monday + timedelta(days=6)
        week_id = iso_week_id(week_monday)
        weekly_report = repository.load_weekly(week_id)
        if weekly_report is None and ai_ready:
            weekly_reports = repository.list_daily_reports(week_monday, week_sunday)
            if weekly_reports:
                previous_week = repository.load_weekly(iso_week_id(week_monday - timedelta(days=7)))
                try:
                    weekly_outcome = generate_weekly_commentary(
                        weekly_reports,
                        week_id=week_id,
                        previous_week=previous_week,
                        as_of=cutoff,
                        repository=repository,
                    )
                except Exception as exc:  # noqa: BLE001 - keep the daily cycle isolated
                    logger.warning("AI haftalık piyasa sentezi üretilemedi (%s)", type(exc).__name__)
                    weekly_outcome = {"ok": False, "reason": type(exc).__name__}
                if weekly_outcome.get("ok"):
                    weekly_report = weekly_outcome.get("report")
                    logger.info("AI haftalık piyasa sentezi arşivlendi (%s)", week_id)
                else:
                    logger.warning(
                        "AI haftalık piyasa sentezi üretilemedi (%s)",
                        weekly_outcome.get("reason", "unknown"),
                    )
        if weekly_report and getattr(notifier, "enabled", False):
            from state.persistence import gonderim_durumu_yukle

            sent_state = gonderim_durumu_yukle() or {}
            weekly_sent = str(sent_state.get("market_commentary_weekly_sent_week") or "")
            if weekly_sent != week_id:
                sent, detail = deliver_weekly_report(weekly_report, notifier)
                weekly_delivered = bool(sent)
                if sent:
                    logger.info("AI haftalık piyasa sentezi yalnızca sahip DM'ine gönderildi")
                else:
                    logger.warning("AI haftalık piyasa sentezi DM teslim edilmedi (%s)", detail)

    return {
        "ok": True,
        "daily_generation": daily_outcome,
        "daily_delivered": daily_delivered,
        "weekly_generation": weekly_outcome,
        "weekly_delivered": weekly_delivered,
    }


def generate_weekly_from_repository(
    *,
    as_of: datetime,
    repository: MarketCommentaryRepository,
    router: Any = None,
    force: bool = False,
) -> dict[str, Any]:
    return generate_latest_weekly_commentary(
        as_of=as_of,
        repository=repository,
        router=router,
        force=force,
    )
