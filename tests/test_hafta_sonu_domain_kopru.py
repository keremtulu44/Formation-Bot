from datetime import date

import pandas as pd
import pytest

from research import hafta_sonu_domain_kopru as bridge
from test_hafta_sonu_replay import _frame


def test_candidate_flags_ignore_old_ob_and_future_outcomes():
    domain = [{'reasons': ['BOS ↓', 'OB boğa bölge tepkisi', 'FVG ayı reaksiyon'],
               'outcome_12': {'first_touch': 'FAVORABLE_FIRST'}}]
    ob = [{'event_ob': ['OB ayı bölge tepkisi']}]
    flags = bridge.flags_for_window(domain, ob)
    assert flags['bos_asagi'] and flags['fvg_ayi_reaksiyon'] and flags['ob_ayi_tepki']
    assert not flags['bos_yukari'] and not flags['ob_boga_tepki']
    domain[0]['outcome_12'] = {'first_touch': 'ADVERSE_FIRST'}
    assert bridge.flags_for_window(domain, ob) == flags


def test_bar_open_timestamp_validated_and_dates_use_istanbul_close():
    frame = _frame().iloc[:61].copy()
    frame.index = pd.DatetimeIndex(frame.index).tz_localize('Europe/Istanbul').tz_convert('UTC')
    row = {'bar_index': 40, 'bar_time': frame.index[40].isoformat()}
    assert list(bridge.rows_by_closed_day(frame, [row])) == [frame.index[40].tz_convert('Europe/Istanbul').date()]
    row['bar_time'] = frame.index[41].isoformat()
    with pytest.raises(ValueError, match='etiketi'):
        bridge.rows_by_closed_day(frame, [row])


def test_future_change_does_not_change_decisions_and_missing_is_censored(monkeypatch):
    frame = _frame().copy()
    frame.index = pd.DatetimeIndex(frame.index).tz_localize('Europe/Istanbul').tz_convert('UTC')
    monkeypatch.setattr(bridge, 'closed_archive', lambda *_: frame.copy())
    manifest = {'symbols': ['AAA'], 'bars_per_series_max': 480}
    index = 64
    event = {'bar_index': index, 'bar_time': frame.index[index].isoformat(), 'reasons': ['BOS ↑']}
    before, outcomes, _ = bridge.build(manifest, {'AAA': [event]}, {})
    assert before.bos_yukari.any()
    anchor = date.fromisoformat(before.iloc[0].week)
    altered = frame.copy()
    local_dates = altered.index.tz_convert('Europe/Istanbul').date
    altered.loc[local_dates > anchor, ['open', 'high', 'low', 'close']] *= 1.1
    monkeypatch.setattr(bridge, 'closed_archive', lambda *_: altered.copy())
    after, _, _ = bridge.build(manifest, {'AAA': [event]}, {})
    pd.testing.assert_frame_equal(before[before.week == str(anchor)].reset_index(drop=True),
                                  after[after.week == str(anchor)].reset_index(drop=True))
    missing = next(d for d in local_dates if d > anchor)
    reduced = frame.loc[local_dates != missing]
    # No event rows in this subcase: changing the input invalidates stored positional indices.
    monkeypatch.setattr(bridge, 'closed_archive', lambda *_: reduced.copy())
    _, censored, _ = bridge.build(manifest, {}, {})
    assert not bool(censored[censored.week == str(anchor)].iloc[0].measurable)
    assert bool(outcomes[outcomes.week == str(anchor)].iloc[0].measurable)


def test_evidence_strips_future_and_historical_ob_reasons():
    row = {'bar_time': '2026-11-01T21:00:00Z',
           'reasons': ['BOS ↓', 'OB boğa bölge tepkisi', 'FVG boğa reaksiyon'],
           'outcome_12': {'first_touch': 'ADVERSE_FIRST'}}
    a, b = bridge.evidence_for_window([row], [])
    assert 'BOS' in a and 'FVG' in a
    assert 'OB' not in a and 'outcome' not in a and 'ADVERSE' not in a
    assert b == '[]'
