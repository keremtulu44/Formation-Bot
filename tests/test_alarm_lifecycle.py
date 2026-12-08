from alarm_lifecycle import summarize_alarm_trace
from scripts.diagnostics.alarm_trace_report import build_report


def _record(transition, target=None, event_id="e-1"):
    row = {"event_id": event_id, "origin_path": "formation", "transition": transition}
    if target is not None:
        row["target"] = target
    return row


def test_ai_queue_and_ready_are_not_misreported_as_delivery():
    report = summarize_alarm_trace([
        _record("candidate_created"),
        _record("accepted"),
        _record("ai_queued"),
        _record("ai_running"),
        _record("ai_ready"),
    ])

    event = report["events"][0]
    assert event["global_state"] == "ai_ready"
    assert event["targets"] == {}
    assert report["issues"] == []
    assert "only explicit delivery_succeeded" in report["interpretation"]


def test_dm_and_public_have_independent_delivery_status():
    report = summarize_alarm_trace([
        _record("candidate_created"),
        _record("accepted"),
        _record("plain_ready"),
        _record("outbox_accepted", "dm"),
        _record("delivery_succeeded", "dm"),
        _record("outbox_accepted", "public"),
        _record("delivery_uncertain", "public"),
        _record("delivery_review", "public"),
    ])

    event = report["events"][0]
    assert event["targets"] == {"dm": "delivered", "public": "review"}
    assert event["issues"] == []


def test_duplicate_delivery_and_invalid_global_transition_are_reported():
    report = summarize_alarm_trace([
        _record("candidate_created"),
        _record("accepted"),
        _record("outbox_accepted", "dm"),  # no ready state
        _record("plain_ready"),
        _record("outbox_accepted", "dm"),
        _record("delivery_succeeded", "dm"),
        _record("delivery_succeeded", "dm"),
    ])

    assert [issue["code"] for issue in report["issues"]] == [
        "invalid_global_transition", "duplicate_delivery"
    ]
    assert report["events"][0]["targets"]["dm"] == "delivered"


def test_missing_event_id_target_and_unknown_transition_are_visible():
    report = summarize_alarm_trace([
        {"transition": "candidate_created"},
        _record("candidate_created", event_id="e-2"),
        _record("accepted", event_id="e-2"),
        _record("plain_ready", event_id="e-2"),
        _record("delivery_succeeded", event_id="e-2"),
        _record("mystery", event_id="e-2"),
    ])

    assert [issue["code"] for issue in report["issues"]] == [
        "missing_event_id", "missing_target", "unknown_transition"
    ]


def test_json_report_wrapper_rejects_non_array():
    try:
        build_report({"event_id": "e-1"})
    except ValueError as exc:
        assert "array" in str(exc)
    else:
        raise AssertionError("non-array trace accepted")
