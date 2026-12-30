"""G01: deterministic, data-bound annotation and chart-transform layer.

This module is deliberately independent from Matplotlib.  It turns the same
OHLC snapshot used by :mod:`egitim_grafik` into a serialisable chart contract
that a video renderer can replay at any resolution.

The module never discovers objects from pixels and never invents prices or
metadata.  OB/FVG/BOS/CHoCH records are copied from the causal snapshot; the
optional support/resistance ranges are derived only from observed OHLC pivot
prices and are marked as such in ``data_check``.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

SCHEMA_VERSION = "g01.annotations.v1"
COORDINATE_SYSTEM = "normalized_top_left"

ANNOTATION_TYPES = frozenset({
    "order_block",
    "fair_value_gap",
    "break_of_structure",
    "change_of_character",
    "support_resistance_range",
    "trendline",
    "triangle",
    "wedge",
    "result_range",
})

# The palette is shared with egitim_grafik, but duplicated here intentionally:
# the JSON contract must remain usable without importing Matplotlib.
TEAL = "#26a69a"
CORAL = "#ef5350"
BLUE = "#4da3ff"
ORANGE = "#f5a05a"
ROYAL_BLUE = "#2962ff"
TEXT = "#d1d4dc"
CORRECT = TEAL
INCORRECT = CORAL

_REQUIRED_ANNOTATION_FIELDS = (
    "id", "type", "label", "start_candle", "end_candle", "upper_price",
    "lower_price", "color", "label_position", "reveal_at", "duration",
    "easing",
)


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _number(value: Any) -> float | None:
    return float(value) if _finite(value) else None


def _int_or_none(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number


def _json_value(value: Any) -> Any:
    """Convert pandas/numpy scalar-ish values without guessing missing data."""
    if value is None:
        return None
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (TypeError, ValueError):
            pass
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except (TypeError, ValueError):
            pass
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _stable_id(annotation_type: str, values: Mapping[str, Any]) -> str:
    payload = json.dumps(
        {"type": annotation_type, **values},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        default=_json_value,
    ).encode("utf-8")
    return f"g01-{annotation_type}-{hashlib.sha256(payload).hexdigest()[:12]}"


def _normalised(value: Any, default: float = 0.0) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, value)) if math.isfinite(value) else default


@dataclass(frozen=True)
class ChartTransform:
    """Stable data↔pixel mapping shared by clean, prediction and result.

    Coordinates in JSON use image-origin-at-top normalized values.  Pixel
    helpers accept the actual output size, so the same candle/fiyat point maps
    correctly to 1920×1080 and 1080×1920 without changing annotation data.
    """

    reference_width: int
    reference_height: int
    candle_count: int
    x_min: float
    x_max: float
    price_min: float
    price_max: float
    plot_left: float
    plot_top: float
    plot_width: float
    plot_height: float
    observed_price_min: float
    observed_price_max: float
    volume_enabled: bool = False

    def __post_init__(self) -> None:
        if self.reference_width <= 0 or self.reference_height <= 0:
            raise ValueError("chart transform reference size must be positive")
        if self.candle_count < 2 or not self.x_max > self.x_min:
            raise ValueError("chart transform needs at least two candle slots")
        if not self.price_max > self.price_min:
            raise ValueError("chart transform price range must be positive")
        if not (0 <= self.plot_left < 1 and 0 < self.plot_width <= 1):
            raise ValueError("invalid normalized plot x area")
        if not (0 <= self.plot_top < 1 and 0 < self.plot_height <= 1):
            raise ValueError("invalid normalized plot y area")

    @property
    def plot_right(self) -> float:
        return self.plot_left + self.plot_width

    @property
    def plot_bottom(self) -> float:
        return self.plot_top + self.plot_height

    def data_to_normalized(self, candle: Any, price: Any) -> dict[str, float]:
        if not (_finite(candle) and _finite(price)):
            raise ValueError("candle and price must be finite")
        x = self.plot_left + (
            (float(candle) - self.x_min) / (self.x_max - self.x_min)
        ) * self.plot_width
        y = self.plot_top + (
            (self.price_max - float(price)) / (self.price_max - self.price_min)
        ) * self.plot_height
        return {"x": round(x, 9), "y": round(y, 9)}

    def normalized_to_data(self, x: Any, y: Any) -> dict[str, float]:
        if not (_finite(x) and _finite(y)):
            raise ValueError("normalized x/y must be finite")
        candle = self.x_min + (
            (float(x) - self.plot_left) / self.plot_width
        ) * (self.x_max - self.x_min)
        price = self.price_max - (
            (float(y) - self.plot_top) / self.plot_height
        ) * (self.price_max - self.price_min)
        return {"candle": candle, "price": price}

    def data_to_pixel(self, candle: Any, price: Any, *, width: int | None = None,
                      height: int | None = None) -> dict[str, float]:
        point = self.data_to_normalized(candle, price)
        w = int(width or self.reference_width)
        h = int(height or self.reference_height)
        return {"x": round(point["x"] * w, 6), "y": round(point["y"] * h, 6)}

    def pixel_to_data(self, x: Any, y: Any, *, width: int | None = None,
                      height: int | None = None) -> dict[str, float]:
        w = int(width or self.reference_width)
        h = int(height or self.reference_height)
        if w <= 0 or h <= 0:
            raise ValueError("pixel canvas size must be positive")
        return self.normalized_to_data(float(x) / w, float(y) / h)

    def to_dict(self) -> dict[str, Any]:
        return {
            "coordinate_system": COORDINATE_SYSTEM,
            "reference_size": {
                "width": self.reference_width,
                "height": self.reference_height,
            },
            "candle_count": self.candle_count,
            "x": {"min": self.x_min, "max": self.x_max},
            "price": {
                "min": self.price_min,
                "max": self.price_max,
                "observed_min": self.observed_price_min,
                "observed_max": self.observed_price_max,
            },
            "plot_area": {
                "x": self.plot_left,
                "y": self.plot_top,
                "width": self.plot_width,
                "height": self.plot_height,
            },
            "volume_enabled": self.volume_enabled,
        }

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ChartTransform":
        ref = value.get("reference_size") or {}
        x = value.get("x") or {}
        price = value.get("price") or {}
        plot = value.get("plot_area") or {}
        def _field(group: Mapping[str, Any], nested: str, flat: str, default: Any = None) -> Any:
            if nested in group:
                return group[nested]
            if flat in value:
                return value[flat]
            return default

        return cls(
            reference_width=int(ref.get("width", value.get("reference_width", 1920))),
            reference_height=int(ref.get("height", value.get("reference_height", 1080))),
            candle_count=int(value["candle_count"]),
            x_min=float(_field(x, "min", "x_min")),
            x_max=float(_field(x, "max", "x_max")),
            price_min=float(_field(price, "min", "price_min")),
            price_max=float(_field(price, "max", "price_max")),
            plot_left=float(_field(plot, "x", "plot_left", 0.03)),
            plot_top=float(_field(plot, "y", "plot_top", 0.095)),
            plot_width=float(_field(plot, "width", "plot_width", 0.905)),
            plot_height=float(_field(plot, "height", "plot_height", 0.833)),
            observed_price_min=float(_field(price, "observed_min", "observed_price_min", _field(price, "min", "price_min"))),
            observed_price_max=float(_field(price, "observed_max", "observed_price_max", _field(price, "max", "price_max"))),
            volume_enabled=bool(value.get("volume_enabled", False)),
        )


def _extract_arrays(snapshot: Mapping[str, Any]) -> tuple[list[Any], ...]:
    return tuple(list(snapshot.get(name) or []) for name in (
        "acilis", "yuksek", "dusuk", "kapanis", "hacim", "zamanlar",
    ))


def _visible_count(snapshot: Mapping[str, Any]) -> int:
    arrays = _extract_arrays(snapshot)
    return min((len(arrays[0]), len(arrays[1]), len(arrays[2]), len(arrays[3]),
                len(arrays[5])), default=0)


def build_chart_transform(snapshot: Mapping[str, Any], *, width: int = 1920,
                          height: int = 1080, candle_count: int | None = None,
                          volume_enabled: bool = False) -> ChartTransform:
    """Build a transform from observed OHLC data; fail closed on missing data."""
    opens, highs, lows, closes, _volumes, _times = _extract_arrays(snapshot)
    n = min(len(opens), len(highs), len(lows), len(closes))
    if n < 2:
        raise ValueError("chart transform needs at least two complete candles")
    observed: list[float] = []
    for column in (opens, highs, lows, closes):
        for raw in column[:n]:
            if _finite(raw):
                observed.append(float(raw))
    if not observed:
        raise ValueError("chart transform has no valid observed price")
    observed_min, observed_max = min(observed), max(observed)
    observed_range = observed_max - observed_min
    # A flat observed series is not replaced with a fake price.  The minimal
    # epsilon is a plotting bound and is explicitly reported in chart.json.
    if observed_range <= 0:
        epsilon = max(abs(observed_min) * 0.001, 1e-9)
        price_min, price_max = observed_min - epsilon, observed_max + epsilon
    else:
        padding = observed_range * 0.08
        price_min, price_max = observed_min - padding, observed_max + padding
    total = max(n, int(candle_count or n))
    if total < 2:
        raise ValueError("chart transform candle_count must be at least two")
    plot_left = 0.03
    plot_top = 0.095
    plot_width = 1.0 - plot_left - 0.065
    bottom = 0.072 + (0.125 + 0.010 if volume_enabled else 0.0)
    plot_height = 1.0 - plot_top - bottom
    return ChartTransform(
        reference_width=int(width), reference_height=int(height), candle_count=total,
        x_min=-0.75, x_max=total - 0.25,
        price_min=price_min, price_max=price_max,
        plot_left=plot_left, plot_top=plot_top,
        plot_width=plot_width, plot_height=plot_height,
        observed_price_min=observed_min, observed_price_max=observed_max,
        volume_enabled=bool(volume_enabled),
    )


def _point(transform: ChartTransform, candle: int, price: float) -> dict[str, float]:
    return transform.data_to_normalized(candle, price)


def _annotation_record(*, annotation_type: str, label: str, start_candle: int,
                       end_candle: int, upper_price: float, lower_price: float,
                       color: str, transform: ChartTransform,
                       reveal_at: float, duration: float, easing: str,
                       source: str, layer: str = "annotation",
                       extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    if annotation_type not in ANNOTATION_TYPES:
        raise ValueError(f"unsupported annotation type: {annotation_type}")
    if not (_finite(upper_price) and _finite(lower_price)):
        raise ValueError("annotation prices must be finite")
    start = max(0, min(transform.candle_count - 1, int(start_candle)))
    end = max(start, min(transform.candle_count - 1, int(end_candle)))
    upper, lower = max(float(upper_price), float(lower_price)), min(float(upper_price), float(lower_price))
    label_position = _point(transform, end, upper)
    geometry = {
        "kind": "range" if upper != lower else "line",
        "data": {
            "start_candle": start, "end_candle": end,
            "upper_price": upper, "lower_price": lower,
        },
        "normalized": {
            "start": _point(transform, start, upper),
            "end": _point(transform, end, lower),
            "upper_left": _point(transform, start, upper),
            "lower_right": _point(transform, end, lower),
        },
    }
    values = {
        "start_candle": start, "end_candle": end,
        "upper_price": upper, "lower_price": lower,
        "source": source,
    }
    record: dict[str, Any] = {
        "id": _stable_id(annotation_type, values),
        "type": annotation_type,
        "label": str(label),
        "start_candle": start,
        "end_candle": end,
        "upper_price": upper,
        "lower_price": lower,
        "color": str(color),
        "label_position": label_position,
        "reveal_at": round(float(reveal_at), 3),
        "duration": round(float(duration), 3),
        "easing": str(easing),
        "layer": layer,
        "source": source,
        "geometry": geometry,
    }
    if extra:
        record.update(dict(extra))
    return record


def _record_bounds(raw: Mapping[str, Any], transform: ChartTransform) -> tuple[int, int, float, float] | None:
    start = _int_or_none(raw.get("start_candle", raw.get("x0", raw.get("bar", 0))))
    end = _int_or_none(raw.get("end_candle", raw.get("x1", raw.get("bar", start))))
    upper = _number(raw.get("upper_price", raw.get("ust", raw.get("top", raw.get("seviye")))))
    lower = _number(raw.get("lower_price", raw.get("alt", raw.get("bottom", raw.get("seviye")))))
    if start is None or end is None or upper is None or lower is None:
        return None
    if end < start:
        start, end = end, start
    if end < 0 or start > transform.candle_count - 1:
        return None
    return start, end, upper, lower


def _iter_records(value: Any) -> Iterable[Mapping[str, Any]]:
    if isinstance(value, Mapping):
        if isinstance(value.get("records"), Sequence) and not isinstance(value.get("records"), (str, bytes)):
            yield from (item for item in value["records"] if isinstance(item, Mapping))
        elif isinstance(value.get("cizilen"), Sequence) and not isinstance(value.get("cizilen"), (str, bytes)):
            yield from (item for item in value["cizilen"] if isinstance(item, Mapping))
        else:
            yield value
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        yield from (item for item in value if isinstance(item, Mapping))


def _observed_ranges(snapshot: Mapping[str, Any], transform: ChartTransform) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return two OHLC-derived ranges when the causal data has both sides."""
    explicit = snapshot.get("range_blocks") or snapshot.get("support_resistance")
    blocks: list[dict[str, Any]] = []
    if explicit:
        for raw in _iter_records(explicit):
            bounds = _record_bounds(raw, transform)
            if bounds is None:
                continue
            start, end, upper, lower = bounds
            role = str(raw.get("role") or raw.get("label") or "range").upper()
            color = BLUE if "SUPPORT" in role else ORANGE if "RESIST" in role else TEXT
            blocks.append(_annotation_record(
                annotation_type="support_resistance_range",
                label=str(raw.get("label") or role), start_candle=start, end_candle=end,
                upper_price=upper, lower_price=lower, color=color, transform=transform,
                reveal_at=0.55 + 0.12 * len(blocks), duration=0.75,
                easing="ease_out", source=str(raw.get("source") or "snapshot_range"),
                extra={"role": str(raw.get("role") or "range").lower()},
            ))
    else:
        opens, highs, lows, closes, _volumes, _times = _extract_arrays(snapshot)
        n = min(len(opens), len(highs), len(lows), len(closes), transform.candle_count)
        values = []
        for i in range(n):
            if _finite(highs[i]) and _finite(lows[i]) and _finite(closes[i]):
                values.append((i, float(highs[i]), float(lows[i]), float(closes[i])))
        if len(values) >= 7:
            final_price = values[-1][3]
            by_index = {row[0]: row for row in values}
            supports = [row for row in values[1:-1]
                        if row[0] - 1 in by_index and row[0] + 1 in by_index
                        and row[2] <= by_index[row[0] - 1][2]
                        and row[2] <= by_index[row[0] + 1][2]
                        and row[2] <= final_price]
            resistances = [row for row in values[1:-1]
                           if row[0] - 1 in by_index and row[0] + 1 in by_index
                           and row[1] >= by_index[row[0] - 1][1]
                           and row[1] >= by_index[row[0] + 1][1]
                           and row[1] >= final_price]
            if supports and resistances:
                support = max(supports, key=lambda row: (row[2], row[0]))
                resistance = min(resistances, key=lambda row: (row[1], -row[0]))
                def window_prices(row: tuple[int, float, float, float], key: int) -> list[float]:
                    left, right = max(0, row[0] - 1), min(n, row[0] + 2)
                    return [float(values[j][key]) for j in range(left, right) if _finite(values[j][key])]
                support_prices = window_prices(support, 2)
                resistance_prices = window_prices(resistance, 1)
                if support_prices and resistance_prices:
                    blocks = [
                        _annotation_record(
                            annotation_type="support_resistance_range", label="SUPPORT RANGE",
                            start_candle=max(0, support[0] - 1), end_candle=n - 1,
                            upper_price=max(support_prices), lower_price=min(support_prices),
                            color=BLUE, transform=transform, reveal_at=0.55, duration=0.75,
                            easing="ease_out", source="derived_from_ohlc_pivots",
                            extra={"role": "support"},
                        ),
                        _annotation_record(
                            annotation_type="support_resistance_range", label="RESISTANCE RANGE",
                            start_candle=max(0, resistance[0] - 1), end_candle=n - 1,
                            upper_price=max(resistance_prices), lower_price=min(resistance_prices),
                            color=ORANGE, transform=transform, reveal_at=0.67, duration=0.75,
                            easing="ease_out", source="derived_from_ohlc_pivots",
                            extra={"role": "resistance"},
                        ),
                    ]
    final_price = None
    closes = list(snapshot.get("kapanis") or [])
    if closes and _finite(closes[-1]):
        final_price = float(closes[-1])
    ordered = sorted(blocks, key=lambda item: (0 if item.get("role") == "support" else 1,
                                                item["lower_price"]))
    data_check: dict[str, Any] = {
        "status": "ok" if len(ordered) >= 2 else "insufficient_data",
        "source": "explicit_snapshot" if explicit else "derived_from_ohlc_pivots",
        "blocks": len(ordered),
        "final_price": final_price,
        "between_levels": False,
        "reason": None,
    }
    if final_price is None:
        data_check["reason"] = "final_close_missing"
    elif len(ordered) < 2:
        data_check["reason"] = "two_valid_range_blocks_not_available"
    else:
        lower_block, upper_block = ordered[0], ordered[1]
        lower_boundary = float(lower_block["upper_price"])
        upper_boundary = float(upper_block["lower_price"])
        data_check["boundary"] = {
            "lower": lower_boundary, "upper": upper_boundary,
        }
        inside = lower_boundary <= final_price <= upper_boundary
        data_check["between_levels"] = bool(inside)
        data_check["reason"] = "final_close_between_two_ranges" if inside else "final_close_outside_two_ranges"
    return ordered, data_check


def _custom_annotations(snapshot: Mapping[str, Any], transform: ChartTransform) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    sources: list[Mapping[str, Any]] = list(_iter_records(snapshot.get("animation_annotations")))
    for key in ("trendline", "trendlines", "triangle", "triangles", "wedge", "wedges"):
        for raw in _iter_records(snapshot.get(key)):
            if isinstance(raw, Mapping):
                sources.append({"type": key.rstrip("s"), **raw})
    for raw in sources:
        annotation_type = str(raw.get("type") or "")
        bounds = _record_bounds(raw, transform)
        if annotation_type not in ANNOTATION_TYPES or bounds is None:
            continue
        start, end, upper, lower = bounds
        record = _annotation_record(
            annotation_type=annotation_type, label=str(raw.get("label") or annotation_type.upper()),
            start_candle=start, end_candle=end, upper_price=upper, lower_price=lower,
            color=str(raw.get("color") or TEXT), transform=transform,
            reveal_at=float(raw.get("reveal_at", 0.7)), duration=float(raw.get("duration", 0.8)),
            easing=str(raw.get("easing") or "ease_out"), source="snapshot_animation",
        )
        raw_points = raw.get("points")
        if isinstance(raw_points, Sequence) and not isinstance(raw_points, (str, bytes)):
            points, normalized_points = [], []
            for point in raw_points:
                if not isinstance(point, Mapping):
                    continue
                candle = _int_or_none(point.get("candle", point.get("bar")))
                price = _number(point.get("price"))
                if candle is None or price is None:
                    continue
                points.append({"candle": candle, "price": price})
                normalized_points.append(_point(transform, candle, price))
            if len(points) >= 2:
                record["geometry"]["data"]["points"] = points
                record["geometry"]["normalized"]["points"] = normalized_points
        result.append(record)
    return result


def build_annotations(snapshot: Mapping[str, Any], transform: ChartTransform, *,
                      stage: str = "prediction", answer: Mapping[str, Any] | None = None,
                      start_candle: int | None = None, end_candle: int | None = None,
                      derive_ranges: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build deterministic vector records and range/compression QA metadata."""
    if stage not in {"clean", "prediction", "result"}:
        raise ValueError("stage must be clean, prediction or result")
    records: list[dict[str, Any]] = []
    context = {
        "market_state": None,
        "setup_status": None,
        "education_text": None,
        "data_check": {"status": "not_requested", "blocks": 0, "between_levels": False},
    }
    if stage == "clean":
        return records, context

    for index, raw in enumerate(_iter_records((snapshot.get("zone") or {}).get("cizilen"))):
        bounds = _record_bounds(raw, transform)
        if bounds is None:
            continue
        start, end, upper, lower = bounds
        is_fvg = str(raw.get("tip") or "").lower() == "fvg"
        direction = int(raw.get("yon") or 1) >= 0
        records.append(_annotation_record(
            annotation_type="fair_value_gap" if is_fvg else "order_block",
            label="FVG" if is_fvg else "OB", start_candle=start, end_candle=end,
            upper_price=upper, lower_price=lower, color=TEAL if direction else CORAL,
            transform=transform, reveal_at=0.70 + index * 0.08, duration=0.75,
            easing="ease_out", source="causal_domain_snapshot",
            extra={"direction": "bullish" if direction else "bearish"},
        ))

    for index, raw in enumerate(_iter_records((snapshot.get("olay") or {}).get("olaylar"))):
        bounds = _record_bounds(raw, transform)
        if bounds is None:
            continue
        start, end, upper, lower = bounds
        is_choch = str(raw.get("tur") or "").upper().startswith("CHOCH")
        records.append(_annotation_record(
            annotation_type="change_of_character" if is_choch else "break_of_structure",
            label="CHoCH" if is_choch else "BOS", start_candle=start, end_candle=end,
            upper_price=upper, lower_price=lower,
            color=TEAL if str(raw.get("yon") or "ust") == "ust" else CORAL,
            transform=transform, reveal_at=1.15 + index * 0.08, duration=0.65,
            easing="ease_out", source="causal_structure_snapshot",
        ))

    records.extend(_custom_annotations(snapshot, transform))
    if derive_ranges:
        ranges, data_check = _observed_ranges(snapshot, transform)
        records.extend(ranges)
        context["data_check"] = data_check
        if data_check.get("between_levels"):
            context.update({
                "market_state": "compression_range",
                "setup_status": "no_clear_setup",
                "education_text": (
                    "Price is compressing between two levels. A squeeze is not a signal by itself; "
                    "wait for structure and confirmation."
                ),
            })
    if stage == "result":
        if answer is None:
            raise ValueError("result annotations require a measured answer")
        start = _int_or_none(start_candle if start_candle is not None else answer.get("start_candle"))
        end = _int_or_none(end_candle if end_candle is not None else answer.get("end_candle"))
        start_price = _number(answer.get("start"))
        end_price = _number(answer.get("end"))
        if start is None or end is None or start_price is None or end_price is None:
            raise ValueError("result annotation needs real start/end candle and prices")
        correct = str(answer.get("tahmin")) == str(answer.get("direction"))
        records.append(_annotation_record(
            annotation_type="result_range", label="CORRECT" if correct else "INCORRECT",
            start_candle=start, end_candle=end, upper_price=max(start_price, end_price),
            lower_price=min(start_price, end_price), color=CORRECT if correct else INCORRECT,
            transform=transform, reveal_at=0.0, duration=0.9, easing="ease_out",
            source="measured_result", layer="result",
            extra={"correct": bool(correct), "prediction": answer.get("tahmin"),
                   "actual": answer.get("direction")},
        ))
    return records, context


def candle_records(snapshot: Mapping[str, Any], *, include_timestamps: bool = False) -> list[dict[str, Any]]:
    opens, highs, lows, closes, volumes, times = _extract_arrays(snapshot)
    n = min(len(opens), len(highs), len(lows), len(closes), len(times))
    candles = []
    for index in range(n):
        item: dict[str, Any] = {
            "index": index,
            "open": _json_value(opens[index]), "high": _json_value(highs[index]),
            "low": _json_value(lows[index]), "close": _json_value(closes[index]),
            "volume": _json_value(volumes[index]) if index < len(volumes) else None,
        }
        if include_timestamps:
            item["timestamp"] = _json_value(times[index])
        candles.append(item)
    return candles


def build_chart_document(snapshot: Mapping[str, Any], *, symbol: str, timeframe: str,
                         transform: ChartTransform, states: Mapping[str, Mapping[str, Any]],
                         include_timestamps: bool = False) -> dict[str, Any]:
    candles = candle_records(snapshot, include_timestamps=include_timestamps)
    valid_prices = [item[key] for item in candles for key in ("open", "high", "low", "close")
                    if _finite(item.get(key))]
    return {
        "schema_version": SCHEMA_VERSION,
        "symbol": str(symbol).upper(),
        "timeframe": str(timeframe),
        "data_reference": {
            "source": str(snapshot.get("guven", {}).get("kaynak") or "local_archive"),
            "series": str(symbol).upper(),
            "timeframe": str(timeframe),
            "candle_count": len(candles),
            "timestamp_policy": "included" if include_timestamps else "redacted_for_quiz",
            "causal_cutoff_index": (snapshot.get("replay") or {}).get("kesit"),
            "price_values_observed": bool(valid_prices),
        },
        "transform": transform.to_dict(),
        "candles": candles,
        "states": {
            name: {"candle_count": int(info.get("candle_count", 0)),
                   "annotation_layer": bool(info.get("annotation_layer", False)),
                   "result_layer": bool(info.get("result_layer", False))}
            for name, info in states.items()
        },
    }


def build_annotations_document(*, symbol: str, timeframe: str, transform: ChartTransform,
                               prediction: Sequence[Mapping[str, Any]],
                               prediction_context: Mapping[str, Any],
                               result: Sequence[Mapping[str, Any]],
                               result_context: Mapping[str, Any],
                               result_info: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Create the root annotations.json contract; prediction contains no result."""
    return {
        "schema_version": SCHEMA_VERSION,
        "symbol": str(symbol).upper(),
        "timeframe": str(timeframe),
        "coordinate_system": COORDINATE_SYSTEM,
        "transform": transform.to_dict(),
        "annotations": [dict(item) for item in prediction],
        "prediction": {
            "annotations": [dict(item) for item in prediction],
            "result_hidden": True,
            "market_state": prediction_context.get("market_state"),
            "setup_status": prediction_context.get("setup_status"),
            "education_text": prediction_context.get("education_text"),
            "data_check": dict(prediction_context.get("data_check") or {}),
        },
        "result": {
            "annotations": [dict(item) for item in result],
            "result_hidden": False,
            "market_state": result_context.get("market_state"),
            "setup_status": result_context.get("setup_status"),
            "education_text": result_context.get("education_text"),
            "data_check": dict(result_context.get("data_check") or {}),
            "info": dict(result_info or {}),
        },
    }


def validate_annotations_document(document: Mapping[str, Any]) -> bool:
    """Validate the runtime JSON contract without trusting a third-party schema."""
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported annotation schema version")
    if document.get("coordinate_system") != COORDINATE_SYSTEM:
        raise ValueError("annotation coordinate system is not normalized_top_left")
    transform = ChartTransform.from_mapping(document["transform"])
    if not isinstance(document.get("prediction", {}).get("annotations"), list):
        raise ValueError("prediction.annotations must be a list")
    for state in ("prediction", "result"):
        records = document.get(state, {}).get("annotations")
        if not isinstance(records, list):
            raise ValueError(f"{state}.annotations must be a list")
        for record in records:
            missing = [name for name in _REQUIRED_ANNOTATION_FIELDS if name not in record]
            if missing:
                raise ValueError(f"annotation missing fields: {missing}")
            if record["type"] not in ANNOTATION_TYPES:
                raise ValueError(f"unsupported annotation type: {record['type']}")
            if not isinstance(record["label_position"], Mapping):
                raise ValueError("label_position must be normalized x/y")
            if not (0 <= _normalised(record["label_position"].get("x"), -1) <= 1
                    and 0 <= _normalised(record["label_position"].get("y"), -1) <= 1):
                raise ValueError("label_position is outside normalized canvas")
            if float(record["duration"]) < 0 or float(record["reveal_at"]) < 0:
                raise ValueError("animation timing cannot be negative")
            if int(record["start_candle"]) < 0 or int(record["end_candle"]) >= transform.candle_count:
                raise ValueError("annotation candle index outside transform")
    if any(record.get("type") == "result_range"
           for record in document.get("prediction", {}).get("annotations", [])):
        raise ValueError("prediction must not contain result_range")
    return True


def write_json(path: str | Path, document: Mapping[str, Any]) -> str:
    validate_annotations_document(document) if "prediction" in document else None
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2, default=_json_value) + "\n",
                      encoding="utf-8")
    return str(target)


# A compact JSON Schema is exported for tools that want formal validation.  The
# runtime validator above additionally checks transform/index relationships.
ANNOTATIONS_JSON_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "formation-bot://g01/annotations.schema.json",
    "type": "object",
    "required": ["schema_version", "symbol", "timeframe", "coordinate_system",
                 "transform", "annotations", "prediction", "result"],
    "properties": {
        "schema_version": {"const": SCHEMA_VERSION},
        "symbol": {"type": "string", "minLength": 1},
        "timeframe": {"type": "string", "enum": ["1h", "2h", "4h", "1d"]},
        "coordinate_system": {"const": COORDINATE_SYSTEM},
        "transform": {"$ref": "#/$defs/transform"},
        "annotations": {"type": "array", "items": {"$ref": "#/$defs/annotation"}},
        "prediction": {"$ref": "#/$defs/state"},
        "result": {"$ref": "#/$defs/state"},
    },
    "$defs": {
        "transform": {
            "type": "object",
            "required": ["coordinate_system", "reference_size", "candle_count",
                         "x", "price", "plot_area"],
            "properties": {
                "coordinate_system": {"const": COORDINATE_SYSTEM},
                "reference_size": {"type": "object", "required": ["width", "height"]},
                "candle_count": {"type": "integer", "minimum": 2},
                "x": {"type": "object", "required": ["min", "max"]},
                "price": {"type": "object", "required": ["min", "max"]},
                "plot_area": {"type": "object", "required": ["x", "y", "width", "height"]},
            },
        },
        "state": {
            "type": "object",
            "required": ["annotations", "result_hidden"],
            "properties": {
                "annotations": {"type": "array", "items": {"$ref": "#/$defs/annotation"}},
                "result_hidden": {"type": "boolean"},
            },
        },
        "annotation": {
            "type": "object",
            "required": list(_REQUIRED_ANNOTATION_FIELDS),
            "properties": {
                "id": {"type": "string"},
                "type": {"enum": sorted(ANNOTATION_TYPES)},
                "label": {"type": "string"},
                "start_candle": {"type": "integer", "minimum": 0},
                "end_candle": {"type": "integer", "minimum": 0},
                "upper_price": {"type": "number"},
                "lower_price": {"type": "number"},
                "color": {"type": "string"},
                "label_position": {
                    "type": "object", "required": ["x", "y"],
                    "properties": {"x": {"type": "number", "minimum": 0, "maximum": 1},
                                   "y": {"type": "number", "minimum": 0, "maximum": 1}},
                },
                "reveal_at": {"type": "number", "minimum": 0},
                "duration": {"type": "number", "minimum": 0},
                "easing": {"type": "string", "minLength": 1},
            },
        },
    },
}
