"""Daily close commentary for XAUUSD, XAGUSD and XU100."""

from .formatting import format_daily_report_message, format_weekly_report_message
from .haber import format_haber_message, generate_haber_commentary
from .market_data import MARKET_SYMBOLS, build_market_snapshot, build_market_snapshots
from .news import ApiWrapperWebClient, search_market_news
from .runtime import (
    collect_market_data,
    create_repository,
    deliver_daily_report,
    deliver_weekly_report,
    generate_daily_from_runtime,
    generate_weekly_from_repository,
    run_scheduled_commentary_cycle,
)
from .service import (
    ensure_previous_weekly_context,
    generate_daily_commentary,
    generate_latest_weekly_commentary,
    generate_weekly_commentary,
)
from .store import MarketCommentaryOnlyWriter, MarketCommentaryRepository, iso_week_id

__all__ = [
    "MARKET_SYMBOLS",
    "MarketCommentaryOnlyWriter",
    "MarketCommentaryRepository",
    "ApiWrapperWebClient",
    "build_market_snapshot",
    "build_market_snapshots",
    "collect_market_data",
    "create_repository",
    "deliver_daily_report",
    "deliver_weekly_report",
    "ensure_previous_weekly_context",
    "format_daily_report_message",
    "format_haber_message",
    "format_weekly_report_message",
    "generate_daily_commentary",
    "generate_daily_from_runtime",
    "generate_haber_commentary",
    "generate_latest_weekly_commentary",
    "generate_weekly_commentary",
    "generate_weekly_from_repository",
    "iso_week_id",
    "run_scheduled_commentary_cycle",
    "search_market_news",
]
