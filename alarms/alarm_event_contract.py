"""Read-only alarm event adapter and cross-path overlap diagnostics.

This module deliberately does not participate in live routing, cooldown, or
outbox decisions. It provides a versioned, loss-aware view of existing route
payloads so Phase 1/2 comparisons can be tested without changing delivery.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping
import unicodedata


SCHEMA_VERSION = 1
_ORIGIN_PATHS = {"formation", "stabil", "domain"}


@dataclass(frozen=True, slots=True)
class AlarmEvent:
    schema_version: int
    origin_path: str
    source_event_id: str | None
    symbol: str
    timeframe: str
    bar_open: str | None
    bar_close: str | None
    close_price: float | None
    event_type: str | None
    lifecycle_state: str | None
    direction: str
    direction_source: str | None
    evidence: tuple[str, ...]
    missing_fields: tuple[str, ...]
    correlation_key: str | None

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly immutable contract representation."""
        return asdict(self)


def _get(obj: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        if isinstance(obj, Mapping) and name in obj:
            value = obj[name]
        else:
            value = getattr(obj, name, None)
        if value is not None and value != "":
            return value
    return default


def _iso(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, datetime):
        text = value.isoformat()
    else:
        # pandas.Timestamp and similar datetime objects expose isoformat().
        isoformat = getattr(value, "isoformat", None)
        if callable(isoformat):
            try:
                text = str(isoformat())
            except (TypeError, ValueError, OverflowError):
                return None
        else:
            text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        return text
    if parsed.tzinfo is not None:
        return parsed.astimezone(timezone.utc).isoformat()
    return parsed.isoformat()


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    # NaN and infinities are not valid event facts.
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def normalize_direction(value: Any) -> str:
    """Normalize an explicitly supplied direction; never infer from pattern names."""
    token = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    token = "".join(char for char in token if not unicodedata.combining(char)).replace("ı", "i")
    if token in {"up", "bullish", "long", "yukari", "↑", "1"}:
        return "up"
    if token in {"down", "bearish", "short", "asagi", "↓", "-1"}:
        return "down"
    return "unknown"


def adapt_alarm_event(
    origin_path: str,
    payload: Any,
    *,
    source_event_id: str | None = None,
    direction: Any = None,
    direction_source: str | None = None,
    evidence: Iterable[Any] | None = None,
) -> AlarmEvent:
    """Adapt an existing route payload without changing its source semantics.

    For `formation`, direction is read only from explicit break-direction
    fields. Stabil's event kind has an explicit upward-reclaim meaning. Domain
    candidates intentionally remain direction=unknown unless a caller supplies
    an explicit direction fact.
    """
    origin = str(origin_path or "").strip().lower()
    if origin not in _ORIGIN_PATHS:
        raise ValueError(f"unsupported origin_path: {origin_path!r}")

    if origin == "formation":
        symbol = _get(payload, "stock_name", "symbol")
        timeframe = _get(payload, "timeframe", "tf")
        bar_open = _get(payload, "bar_time", "timestamp", "bar_open")
        bar_close = _get(payload, "bar_kapanis", "bar_close")
        close_price = _get(payload, "close_price", "candle_close_price")
        state = _get(payload, "state", "lifecycle_state")
        event_type = _get(payload, "pattern_name", "event_type")
        raw_direction = direction if direction is not None else _get(payload, "break_dir", "direction")
        if direction_source is None and raw_direction is not None:
            direction_source = "formation.break_dir/direction"
        raw_evidence = evidence
    elif origin == "stabil":
        symbol = _get(payload, "symbol", "stock_name")
        timeframe = _get(payload, "timeframe", default="4h")
        bar_open = _get(payload, "bar_open_ts", "bar_open")
        bar_close = _get(payload, "bar_close_ts", "bar_close")
        close_price = _get(payload, "close_price")
        state = _get(payload, "state", "lifecycle_state", default="STABIL_GERI_ALIM")
        behavior = _get(payload, "behavior")
        event_type = _get(behavior, "reclaim_kind", default="STABIL_GERI_ALIM")
        # The candidate is created only for confirmed upward-reclaim behavior.
        raw_direction = direction if direction is not None else "up"
        if direction_source is None:
            direction_source = "stabil.reclaim_kind"
        raw_evidence = evidence if evidence is not None else _get(payload, "card_lines", default=())
    else:  # domain
        symbol = _get(payload, "symbol", "stock_name")
        timeframe = _get(payload, "timeframe", "tf")
        bar_open = _get(payload, "bar_open")
        bar_close = _get(payload, "bar_close")
        close_price = _get(payload, "close_price")
        state = _get(payload, "state", "lifecycle_state", default="YENI_DOMAIN")
        event_type = _get(payload, "event_type", default="YENI_DOMAIN")
        raw_direction = direction
        if direction_source is None and direction is not None:
            direction_source = "explicit caller fact"
        raw_evidence = evidence if evidence is not None else _get(payload, "reasons", default=())

    symbol_text = str(symbol or "").strip().upper()
    timeframe_text = str(timeframe or "").strip().lower()
    open_text, close_text = _iso(bar_open), _iso(bar_close)
    normalized_direction = normalize_direction(raw_direction)
    close_number = _number(close_price)
    if isinstance(raw_evidence, (str, bytes)):
        evidence_items = (raw_evidence,)
    else:
        evidence_items = raw_evidence or ()
    evidence_tuple = tuple(str(item).strip() for item in evidence_items if str(item).strip())
    missing = tuple(
        name for name, value in (
            ("symbol", symbol_text), ("timeframe", timeframe_text), ("bar_open", open_text),
            ("bar_close", close_text), ("close_price", close_number),
        ) if value is None or value == ""
    )

    # This is a candidate correlation handle only, not a deduplication key.
    correlation_key = None
    if symbol_text and timeframe_text and open_text:
        correlation_key = "|".join((symbol_text, timeframe_text, open_text))

    return AlarmEvent(
        schema_version=SCHEMA_VERSION,
        origin_path=origin,
        source_event_id=str(source_event_id) if source_event_id else None,
        symbol=symbol_text,
        timeframe=timeframe_text,
        bar_open=open_text,
        bar_close=close_text,
        close_price=close_number,
        event_type=str(event_type).strip() if event_type is not None else None,
        lifecycle_state=str(state).strip() if state is not None else None,
        direction=normalized_direction,
        direction_source=direction_source if normalized_direction != "unknown" else None,
        evidence=evidence_tuple,
        missing_fields=missing,
        correlation_key=correlation_key,
    )


def cross_path_overlap_matrix(events: Iterable[AlarmEvent]) -> list[dict[str, Any]]:
    """Return same-bar cross-route pairs for review; never labels or suppresses duplicates.

    Coincident bars are only correlation candidates. A caller must inspect event
    state and evidence before any product/dedup decision.
    """
    groups: dict[str, list[AlarmEvent]] = {}
    for event in events:
        if event.correlation_key:
            groups.setdefault(event.correlation_key, []).append(event)
    rows: list[dict[str, Any]] = []
    for key in sorted(groups):
        group = groups[key]
        for index, left in enumerate(group):
            for right in group[index + 1:]:
                if left.origin_path == right.origin_path:
                    continue
                rows.append({
                    "correlation_key": key,
                    "left_path": left.origin_path,
                    "right_path": right.origin_path,
                    "left_state": left.lifecycle_state,
                    "right_state": right.lifecycle_state,
                    "left_event_type": left.event_type,
                    "right_event_type": right.event_type,
                    "left_direction": left.direction,
                    "right_direction": right.direction,
                    "left_evidence": left.evidence,
                    "right_evidence": right.evidence,
                    "relation": "same_bar_review_required",
                    "suppression_decision": "none",
                })
    return rows
