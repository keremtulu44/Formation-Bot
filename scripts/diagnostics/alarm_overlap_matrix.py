#!/usr/bin/env python3
"""Build a read-only cross-path same-bar review matrix from redacted JSON.

Input is a JSON array of objects with `origin_path`, `payload`, and optional
`source_event_id`, `direction`, `direction_source`, and `evidence` fields.
No bot state, environment variables, network services, or databases are read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alarms.alarm_event_contract import adapt_alarm_event, cross_path_overlap_matrix  # noqa: E402


def build_report(records: Any) -> dict[str, Any]:
    if not isinstance(records, list):
        raise ValueError("input JSON must be an array of redacted route records")
    events = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"record {index} must be a JSON object")
        if "origin_path" not in record or "payload" not in record:
            raise ValueError(f"record {index} requires origin_path and payload")
        events.append(adapt_alarm_event(
            record["origin_path"],
            record["payload"],
            source_event_id=record.get("source_event_id"),
            direction=record.get("direction"),
            direction_source=record.get("direction_source"),
            evidence=record.get("evidence"),
        ))
    return {
        "schema_version": 1,
        "event_count": len(events),
        "events": [event.to_dict() for event in events],
        "overlap_matrix": cross_path_overlap_matrix(events),
        "interpretation": "same_bar_review_required is correlation only; no event is suppressed",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="redacted JSON file, or - to read stdin")
    args = parser.parse_args()
    try:
        text = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        report = build_report(json.loads(text))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
