"""Read-only lifecycle trace validator for alarm pipeline observability.

This module folds explicit trace events into per-event and per-target status.
It does not persist state, reserve sends, retry delivery, or infer delivery from
queue acceptance. It is a diagnostic contract, not an outbox replacement.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping


_GLOBAL_TRANSITIONS = {
    "candidate_created": {None},
    "rejected": {"candidate_created"},
    "accepted": {"candidate_created"},
    "ai_queued": {"accepted"},
    "ai_running": {"ai_queued"},
    "ai_ready": {"ai_queued", "ai_running"},
    "ai_failed": {"ai_queued", "ai_running"},
    "plain_ready": {"accepted", "ai_failed"},
}
_TARGET_TRANSITIONS = {
    "outbox_accepted": {None, "failed"},
    "delivery_succeeded": {"accepted", "review"},
    "delivery_failed": {"accepted", "review"},
    "delivery_uncertain": {"accepted"},
    "delivery_review": {"uncertain"},
}
_TARGET_RESULT = {
    "outbox_accepted": "accepted",
    "delivery_succeeded": "delivered",
    "delivery_failed": "failed",
    "delivery_uncertain": "uncertain",
    "delivery_review": "review",
}
_TARGET_EVENTS = frozenset(_TARGET_TRANSITIONS)


def summarize_alarm_trace(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate a redacted ordered trace without fabricating missing transitions.

    Each record requires `event_id` and `transition`. Target transitions also
    require `target` (for example `dm` or `public`). Order is input order; the
    producer should supply a deterministically ordered trace.
    """
    events: dict[str, dict[str, Any]] = {}
    issues: list[dict[str, Any]] = []
    count = 0

    def report(code: str, detail: str, *, event_id: str | None, target: str | None, index: int) -> None:
        issues.append({"code": code, "detail": detail, "event_id": event_id, "target": target, "record_index": index})

    for index, record in enumerate(records):
        count += 1
        if not isinstance(record, Mapping):
            report("invalid_record", "Trace record must be an object.", event_id=None, target=None, index=index)
            continue
        event_id_raw = record.get("event_id")
        event_id = str(event_id_raw).strip() if event_id_raw is not None else ""
        transition = str(record.get("transition") or "").strip().lower()
        target_raw = record.get("target")
        target = str(target_raw).strip().lower() if target_raw is not None else None
        if not event_id:
            report("missing_event_id", "Trace record has no event_id.", event_id=None, target=target, index=index)
            continue
        if not transition:
            report("missing_transition", "Trace record has no transition.", event_id=event_id, target=target, index=index)
            continue
        state = events.setdefault(event_id, {
            "event_id": event_id,
            "origin_path": str(record.get("origin_path") or "unknown"),
            "global_state": None,
            "targets": {},
            "issues": [],
        })

        if transition in _TARGET_EVENTS:
            if not target:
                report("missing_target", f"{transition} requires target.", event_id=event_id, target=None, index=index)
                continue
            previous = state["targets"].get(target)
            allowed = _TARGET_TRANSITIONS[transition]
            if transition == "outbox_accepted" and state["global_state"] not in {"plain_ready", "ai_ready"}:
                report("invalid_global_transition", "outbox_accepted requires plain_ready or ai_ready.",
                       event_id=event_id, target=target, index=index)
                continue
            if previous not in allowed:
                code = "duplicate_delivery" if transition == "delivery_succeeded" and previous == "delivered" else "invalid_target_transition"
                report(code, f"{transition} is not valid after target state {previous!r}.",
                       event_id=event_id, target=target, index=index)
                continue
            state["targets"][target] = _TARGET_RESULT[transition]
            continue

        if transition not in _GLOBAL_TRANSITIONS:
            report("unknown_transition", f"Unknown transition {transition!r}.", event_id=event_id, target=target, index=index)
            continue
        previous_global = state["global_state"]
        if previous_global not in _GLOBAL_TRANSITIONS[transition]:
            report("invalid_global_transition", f"{transition} is not valid after {previous_global!r}.",
                   event_id=event_id, target=target, index=index)
            continue
        state["global_state"] = transition

    for issue in issues:
        event_id = issue.get("event_id")
        if event_id in events:
            events[event_id]["issues"].append(issue["code"])
    event_rows = [events[key] for key in sorted(events)]
    return {
        "schema_version": 1,
        "record_count": count,
        "event_count": len(events),
        "events": event_rows,
        "issues": issues,
        "interpretation": "only explicit delivery_succeeded marks a target delivered; queue/outbox acceptance is not delivery",
    }
