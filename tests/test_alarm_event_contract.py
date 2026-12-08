from datetime import datetime, timezone

import pytest

from alarm_event_contract import (
    SCHEMA_VERSION,
    adapt_alarm_event,
    cross_path_overlap_matrix,
    normalize_direction,
)
from scripts.diagnostics.alarm_overlap_matrix import build_report


def test_formation_adapter_preserves_explicit_break_direction_and_source_id():
    event = adapt_alarm_event(
        "formation",
        {
            "stock_name": "alark",
            "timeframe": "2h",
            "pattern_name": "Yükselen Üçgen",
            "state": "KIRILIM_TEYITLI",
            "bar_time": datetime(2026, 12, 7, 12, tzinfo=timezone.utc),
            "bar_kapanis": "2026-12-07T14:00:00+02:00",
            "break_dir": "aşağı",
            "close_price": "118.25",
        },
        source_event_id="formation:abc",
    )

    assert event.schema_version == SCHEMA_VERSION
    assert event.symbol == "ALARK"
    assert event.direction == "down"
    assert event.direction_source == "formation.break_dir/direction"
    assert event.event_type == "Yükselen Üçgen"
    assert event.correlation_key == "ALARK|2h|2026-12-07T12:00:00+00:00"
    assert event.source_event_id == "formation:abc"
    assert event.missing_fields == ()


def test_domain_direction_is_unknown_even_when_pattern_name_suggests_a_direction():
    event = adapt_alarm_event(
        "domain",
        {
            "symbol": "TAVHL",
            "timeframe": "1h",
            "bar_open": "2026-12-07T10:00:00+03:00",
            "bar_close": "2026-12-07T11:00:00+03:00",
            "close_price": 250,
            "pattern_name": "Yükselen Üçgen",
            "reasons": ["Resistance rejection"],
        },
    )

    assert event.direction == "unknown"
    assert event.direction_source is None
    assert event.evidence == ("Resistance rejection",)


def test_stabil_candidate_contract_uses_reclaim_semantics_and_lists_missing_fields():
    event = adapt_alarm_event(
        "stabil",
        {
            "symbol": "BIMAS",
            "bar_open_ts": "2026-12-07T08:00:00+03:00",
            "bar_close_ts": "2026-12-07T12:00:00+03:00",
            "close_price": 500,
            "behavior": {"reclaim_kind": "multi_bar_recovery"},
            "card_lines": ["Kapanış destek üstünde"],
        },
    )

    assert event.timeframe == "4h"
    assert event.direction == "up"
    assert event.direction_source == "stabil.reclaim_kind"
    assert "timeframe" not in event.missing_fields
    assert "bar_open" not in event.missing_fields


def test_direction_normalization_is_fail_closed_and_does_not_guess():
    assert normalize_direction("↑") == "up"
    assert normalize_direction("DOWN") == "down"
    assert normalize_direction("aşağı") == "down"
    assert normalize_direction("yukarı") == "up"
    assert normalize_direction("Yükselen Üçgen") == "unknown"
    assert normalize_direction(None) == "unknown"


def test_overlap_matrix_reports_same_bar_for_review_but_never_suppresses():
    form = adapt_alarm_event(
        "formation",
        {"stock_name": "ALARK", "timeframe": "2h", "bar_time": "2026-12-07T12:00:00Z",
         "bar_kapanis": "2026-12-07T14:00:00Z", "break_dir": "down", "state": "BREAK"},
        source_event_id="f-1",
    )
    domain = adapt_alarm_event(
        "domain",
        {"symbol": "ALARK", "timeframe": "2h", "bar_open": "2026-12-07T15:00:00+03:00",
         "bar_close": "2026-12-07T17:00:00+03:00", "reasons": ["independent OB evidence"]},
        source_event_id="d-1",
    )
    stabil = adapt_alarm_event(
        "stabil",
        {"symbol": "ALARK", "timeframe": "2h", "bar_open_ts": "2026-12-07T12:00:00Z",
         "bar_close_ts": "2026-12-07T14:00:00Z"},
        source_event_id="s-1",
    )

    rows = cross_path_overlap_matrix([form, domain, stabil])
    assert len(rows) == 3
    assert {row["relation"] for row in rows} == {"same_bar_review_required"}
    assert {row["suppression_decision"] for row in rows} == {"none"}
    assert any(row["left_evidence"] or row["right_evidence"] for row in rows)


def test_redacted_json_report_builder_outputs_observation_without_suppressing():
    report = build_report([
        {"origin_path": "formation", "source_event_id": "f-1", "payload": {
            "stock_name": "TAVHL", "timeframe": "1h", "bar_time": "2026-12-07T09:00:00Z",
            "bar_kapanis": "2026-12-07T10:00:00Z", "break_dir": "down", "state": "BREAK",
        }},
        {"origin_path": "domain", "source_event_id": "d-1", "payload": {
            "symbol": "TAVHL", "timeframe": "1h", "bar_open": "2026-12-07T09:00:00Z",
            "bar_close": "2026-12-07T10:00:00Z", "reasons": ["BOS"]
        }},
    ])

    assert report["event_count"] == 2
    assert len(report["overlap_matrix"]) == 1
    assert report["overlap_matrix"][0]["suppression_decision"] == "none"


def test_report_builder_rejects_non_redacted_shape_contract():
    with pytest.raises(ValueError, match="requires origin_path and payload"):
        build_report([{"origin_path": "formation"}])


def test_invalid_route_is_rejected_and_bad_numeric_values_are_missing():
    with pytest.raises(ValueError, match="unsupported origin_path"):
        adapt_alarm_event("other", {})

    event = adapt_alarm_event(
        "domain",
        {"symbol": "TEST", "timeframe": "1h", "bar_open": "x", "bar_close": "y",
         "close_price": float("nan")},
    )
    assert event.close_price is None
    assert "close_price" in event.missing_fields
