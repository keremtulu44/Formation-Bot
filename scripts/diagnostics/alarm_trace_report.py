#!/usr/bin/env python3
"""Summarize a redacted ordered alarm lifecycle trace; performs no writes."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alarms.alarm_lifecycle import summarize_alarm_trace  # noqa: E402


def build_report(records: Any) -> dict[str, Any]:
    if not isinstance(records, list):
        raise ValueError("input JSON must be an array of ordered trace records")
    return summarize_alarm_trace(records)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="redacted trace JSON file, or - to read stdin")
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
