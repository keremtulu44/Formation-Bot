from types import SimpleNamespace
import pandas as pd
from research.hafta_sonu_yapi_kopru import decisions_for_week, process_symbol
from test_hafta_sonu_replay import _frame


def test_support_reclaim_does_not_count_line_falling_below_price():
    dates = list(pd.date_range('2026-11-02', periods=6).date)
    f = pd.DataFrame({'open':[99]*6, 'high':[101]*6, 'low':[98]*6,
                      'close':[99,99,99,99,99,100], 'volume':[100]*6})
    support = [SimpleNamespace(support_level=105., support_identity=(1,)) for _ in range(5)] + [SimpleNamespace(support_level=98., support_identity=(2,))]
    resist = [SimpleNamespace(support_level=-110.) for _ in range(6)]
    index={d:i for i,d in enumerate(dates)}
    result=decisions_for_week(f,support,resist,{},index,{},dates[1:])
    assert result['C04_cizgi'] and not result['C01'] and not result['C04_fiyat']
    support[-1].support_level=105.
    f.loc[5, 'close']=106.
    result=decisions_for_week(f,support,resist,{},index,{},dates[1:])
    assert result['C01'] and result['C04_fiyat'] and not result['C04_cizgi']


def test_support_and_formation_prefix_check_with_native_input():
    f=_frame()
    f.index=pd.DatetimeIndex(f.index).tz_localize('Europe/Istanbul').tz_convert('UTC')
    clean,support,resistance,_,_,_=process_symbol('AKBNK',f)
    assert len(clean)==len(support)==len(resistance)==len(f)
