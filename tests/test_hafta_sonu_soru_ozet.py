import json
import pandas as pd
from research.hafta_sonu_soru_ozet import different_domains_in_sequence, metrics


def test_daily_same_close_cannot_claim_order():
    domain = json.dumps([{'close_time':'2026-11-02T18:30:00+03:00','reasons':['BOS ↑']}])
    ob = json.dumps([{'close_time':'2026-11-02T18:30:00+03:00','reasons':['OB boğa bölge tepkisi']}])
    assert not different_domains_in_sequence(domain,ob)
    ob = json.dumps([{'close_time':'2026-11-03T18:30:00+03:00','reasons':['OB boğa bölge tepkisi']}])
    assert different_domains_in_sequence(domain,ob)


def test_metric_excludes_censored_and_controls_match_week():
    frame=pd.DataFrame({'week':['a','a','a','b'], 'measurable':[True,True,False,True],
                        'close_pct':[2.,-1.,None,10.], 'first_barrier':['yukari','asagi',None,'yukari'],
                        'both_1atr':[False,False,None,False]})
    result=metrics(frame,pd.Series([True,False,True,True]),pd.Series([True]*4))
    assert result['event_all']==3 and result['event_measured']==2 and result['event_censored']==1
    assert result['matched_week_count']==1 and result['weekly_mean_diff_pp']==3.
