from contextlib import nullcontext
from types import SimpleNamespace

import pandas as pd

from bot import scan
from data.quality import missing_intraday_hourly_labels


def _frame(*labels):
    return pd.DataFrame({"Close": range(len(labels))}, index=pd.to_datetime(list(labels)))


def test_missing_labels_stay_within_known_session_and_one_grid():
    now = "2026-12-07 17:00"
    frame = _frame("2026-12-04 16:30", "2026-12-04 17:30", "2026-12-05 10:30",
                   "2026-12-05 12:30", "2026-12-07 10:30", "2026-12-07 12:30")
    assert missing_intraday_hourly_labels(frame, now).strftime("%m-%d %H:%M").tolist() == ["12-07 11:30"]
    mixed = _frame("2026-12-07 10:30", "2026-12-07 12:00")
    assert missing_intraday_hourly_labels(mixed, now).empty


def test_inline_repair_writes_only_exact_missing_rows_and_respects_cooldown(monkeypatch):
    frame = _frame("2026-12-04 10:30", "2026-12-04 12:30")
    fetched = _frame("2026-12-04 10:30", "2026-12-04 11:30", "2026-12-04 12:30")
    calls, written, attempts = [], [], []
    def fetch(*args, **kwargs):
        calls.append(kwargs["period"])
        return fetched, False, ""
    def append(_, rows):
        written.extend(rows.index)
        return True
    monkeypatch.setattr(scan._pkg, "fetch_yfinance_1h", fetch)
    monkeypatch.setattr(scan._pkg, "_shutdown_requested", False)
    manager = SimpleNamespace(bosluk_tamir_uygun_mu=lambda *args: not attempts,
                              bosluk_tamir_kaydet=lambda *args: attempts.append(args),
                              append_dataframe=append, to_dataframe=lambda _: fetched)
    pacer = SimpleNamespace(request=lambda _: nullcontext())
    args = ("ASELS", frame, manager, pacer, pd.Timestamp("2026-12-04 13:00"), scan.ROUTINE_1H_FETCH_PERIOD)
    assert scan._repair_intraday_1h(*args) is fetched
    assert scan._repair_intraday_1h(*args) is frame
    assert written == [pd.Timestamp("2026-12-04 11:30")]
    assert calls == [scan.FULL_1H_FETCH_PERIOD]


def test_alarm_coverage_counts_an_incomplete_aggregate_only_after_close():
    from data.quality import alarm_intraday_coverage

    # Arefe: 13:00 close, not a full trading day. 11:30 is missing; 12:30
    # stays unclosed at 12:45 and cannot count as missing until 13:00.
    frame = _frame("2026-10-28 09:30", "2026-10-28 10:30", "2026-10-28 13:30")
    def counts(at):
        return alarm_intraday_coverage("ASELS", frame, at)["counts"]
    assert counts("2026-10-28 12:45") == {"1h": 1, "2h": 0, "4h": 0}
    assert counts("2026-10-28 13:00") == {"1h": 2, "2h": 1, "4h": 1}
    assert counts("2026-10-29 14:00") == {"1h": 2, "2h": 1, "4h": 1}


def test_alarm_coverage_native_hour_and_unknown_mixed_grid():
    from data.quality import alarm_intraday_coverage

    frame = _frame("2026-12-04 10:00", "2026-12-04 11:00", "2026-12-04 13:00")
    result = alarm_intraday_coverage("ASELS", frame, "2026-12-04 14:05")
    assert result["counts"] == {"1h": 1, "2h": 1, "4h": 1}
    mixed = _frame("2026-12-04 10:00", "2026-12-04 11:30")
    assert alarm_intraday_coverage("ASELS", mixed, "2026-12-04 12:00") is None
