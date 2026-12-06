import pandas as pd
from research.hafta_sonu_fiyat_sorulari import QUESTIONS, signals, run
from test_hafta_sonu_replay import _frame


def test_all_19_are_boolean_and_no_forced_event():
    f=_frame().iloc[:61].copy()
    f['open']=100.;f['high']=101.;f['low']=99.;f['close']=100.;f['volume']=1000.
    flags,_=signals(f)
    assert set(flags)==set(QUESTIONS)
    assert not flags['B01'] and not flags['B03'] and not flags['B07']
    assert not flags['A01'] and not flags['A02']


def test_ordered_breakout_then_later_day_retest():
    f=_frame().iloc[:61].copy()
    f['open']=100.;f['high']=101.;f['low']=99.;f['close']=100.;f['volume']=1000.
    f.iloc[-2,f.columns.get_loc('close')]=102
    f.iloc[-2,f.columns.get_loc('high')]=103
    f.iloc[-1,f.columns.get_loc('close')]=102
    f.iloc[-1,f.columns.get_loc('high')]=103
    flags,_=signals(f)
    assert flags['B06']
    f.iloc[-1,f.columns.get_loc('low')]=101.5
    f.iloc[-1,f.columns.get_loc('open')]=102
    flags,_=signals(f)
    assert not flags['B06']


def test_future_changes_do_not_change_decisions():
    f=_frame();before,_,_=run({'A':f});week=before.week.min();changed=f.copy()
    changed.loc[changed.index > pd.Timestamp(week).date(), ['open','high','low','close']] *= 1.1
    after,_,_=run({'A':changed})
    pd.testing.assert_frame_equal(before[before.week==week].reset_index(drop=True),after[after.week==week].reset_index(drop=True))
