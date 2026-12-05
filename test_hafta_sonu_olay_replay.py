from datetime import date

import pandas as pd

from research.hafta_sonu_olay_replay import METHODS, events, replay
from test_hafta_sonu_replay import _frame


def test_16_methods_and_zero_event_never_forced():
    frame = _frame().iloc[:61].copy()
    # Yatay ve dar seri artış/düşüş/kırılım olayları üretmez.
    frame.loc[:, 'open'] = 100.0
    frame.loc[:, 'close'] = 100.0
    frame.loc[:, 'high'] = 101.0
    frame.loc[:, 'low'] = 99.0
    rules, _ = events(frame)
    assert len(METHODS) == len(rules) == 16
    assert not rules['uc_artis'] and not rules['uc_dusus']
    assert not rules['yukari_kapanis_kirilimi'] and not rules['asagi_kapanis_kirilimi']
    assert not rules['bes_gun_guclu'] and not rules['bes_gun_zayif']


def test_breakout_and_volume_rules_use_previous_20_before_last_five():
    frame = _frame().iloc[:61].copy()
    frame.loc[:, 'open'] = 100.0
    frame.loc[:, 'close'] = 100.0
    frame.loc[:, 'high'] = 101.0
    frame.loc[:, 'low'] = 99.0
    frame.loc[frame.index[-5:], 'volume'] = 2000.0
    frame.loc[frame.index[-1], ['open', 'high', 'low', 'close']] = [102, 105, 101, 104]
    rules, evidence = events(frame)
    assert rules['yukari_kapanis_kirilimi'] and rules['hacimli_esik_ustu']
    assert rules['yuksek_hacim_yukselen']
    assert evidence['prior_high20'] == 101
    assert evidence['volume_ratio'] == 2.0
    frame.loc[frame.index[-1], 'close'] = 100.0
    frame.loc[frame.index[-1], 'open'] = 100.0
    frame.loc[frame.index[-1], 'low'] = 99.0
    rules, _ = events(frame)
    assert rules['tepe_testi_tutunamama']
    assert not rules['yukari_kapanis_kirilimi']


def test_future_alteration_cannot_change_past_decisions_or_evidence():
    f = _frame()
    frames = {'A': f.copy(), 'B': f.copy()}
    original, _, _ = replay(frames)
    anchor = date.fromisoformat(original.week.min())
    altered = {symbol: frame.copy() for symbol, frame in frames.items()}
    for frame in altered.values():
        frame.loc[frame.index > anchor, ['open', 'high', 'low', 'close']] *= 1.1
    changed, _, _ = replay(altered)
    cols = ['week', 'symbol', 'method', 'close', 'atr', 'volume_ratio', 'range_ratio', 'week_return_pct']
    pd.testing.assert_frame_equal(original[original.week == str(anchor)][cols].reset_index(drop=True),
                                  changed[changed.week == str(anchor)][cols].reset_index(drop=True))


def test_missing_future_never_removes_an_event():
    f = _frame()
    original, _, _ = replay({'A': f})
    anchor = date.fromisoformat(original.week.min())
    missing = next(d for d in f.index if d > anchor)
    changed, _, _ = replay({'A': f.drop(missing)})
    old = original[original.week == str(anchor)]
    new = changed[changed.week == str(anchor)]
    assert list(old.method) == list(new.method)
    assert old.measurable.all() and not new.measurable.any()
