from datetime import date, timedelta

import numpy as np
import pandas as pd

from bist_calendar import SessionStatus, bist_session_for
from research.hafta_sonu_replay import HORIZON, LOOKBACK, features, outcome, run


def _frame():
    days, day = [], date(2025, 1, 2)
    while len(days) < 100:
        if bist_session_for(day).status is SessionStatus.TRADING:
            days.append(day)
        day += timedelta(days=1)
    close = np.linspace(100, 115, len(days))
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1,
                         "close": close, "volume": np.full(len(days), 1000.)}, index=days)


def test_selections_do_not_use_future_outcomes():
    frame = _frame()
    frames = {s: frame.copy() for s in ["A", "B", "C", "D"]}
    before, _, _ = run(frames)
    anchor = date.fromisoformat(before.week.min())
    altered = {s: f.copy() for s, f in frames.items()}
    for f in altered.values():
        future = f.index > anchor
        f.loc[future, ["open", "high", "low", "close"]] *= 1.1
    after, _, _ = run(altered)
    columns = ["week", "method", "symbol", "rank", "close", "atr", "hacim", "sikisma", "direnc", "goreli_guc"]
    pd.testing.assert_frame_equal(before[before.week == str(anchor)][columns].reset_index(drop=True),
                                  after[after.week == str(anchor)][columns].reset_index(drop=True))


def test_missing_future_is_censored_not_removed_from_selection():
    frame = _frame()
    frames = {s: frame.copy() for s in ["A", "B", "C", "D"]}
    before, _, _ = run(frames)
    anchor = date.fromisoformat(before.week.min())
    next_date = next(d for d in frame.index if d > anchor)
    frames["A"] = frames["A"].drop(next_date)
    after, _, _ = run(frames)
    selected = after[(after.week == str(anchor)) & (after.symbol == "A")]
    assert not selected.empty and not selected.measurable.any()
    assert before[(before.week == str(anchor)) & (before.symbol == "A")].measurable.all()


def test_invalid_history_and_outcomes_fail_closed():
    frame = _frame()
    anchor = features(frame.iloc[:LOOKBACK])
    assert anchor is not None
    assert outcome(anchor, frame.iloc[LOOKBACK:LOOKBACK + HORIZON]) is not None
    bad = frame.iloc[:LOOKBACK].copy()
    bad.iloc[-1, bad.columns.get_loc("volume")] = 0
    assert features(bad) is None
    future = frame.iloc[LOOKBACK:LOOKBACK + HORIZON].copy()
    future.iloc[1, future.columns.get_loc("high")] = 0
    assert outcome(anchor, future) is None
    assert outcome(anchor, future.iloc[:-1]) is None


def test_first_barrier_same_candle_is_ambiguous_and_no_anchor_bar_leak():
    frame = _frame()
    anchor = features(frame.iloc[:LOOKBACK])
    assert anchor is not None
    close, atr = anchor['close'], anchor['atr']
    future = pd.DataFrame({'open': [close] * HORIZON, 'high': [close + 0.5 * atr] * HORIZON,
                           'low': [close - 0.5 * atr] * HORIZON,
                           'close': [close] * HORIZON, 'volume': [1000.] * HORIZON})
    assert outcome(anchor, future)['first_barrier'] == 'hicbiri'
    future.loc[0, ['high', 'low']] = [close + 1.1 * atr, close - 1.1 * atr]
    assert outcome(anchor, future)['first_barrier'] == 'ayni_mum'
    future.loc[0, 'low'] = close - 0.5 * atr
    future.loc[1, 'low'] = close - 1.1 * atr
    assert outcome(anchor, future)['first_barrier'] == 'yukari'
