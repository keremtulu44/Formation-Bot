from datetime import date, datetime, timezone
import pandas as pd
import pytest
from weekend_analysis.followup import evaluate, load_decision, save_decision


def card():
    return {'id':'2026-11-06:A','as_of':'2026-11-06','symbols':['AAA'], 'text':'Koşul takip edilecek.',
            'conditions':[{'symbol':'AAA','operator':'above','level':10.0,'anchor_close':9.5}]}


def test_immutable_and_idempotent(tmp_path):
    path=tmp_path/'state.sqlite'; original=card()
    first=save_decision(path,original)
    assert save_decision(path,original)==first and load_decision(path,original['id'])==original
    other={**original,'text':'Değiştirilmiş'}
    with pytest.raises(ValueError): save_decision(path,other)
    assert load_decision(path,original['id'])==original


def test_censored_or_complete_followup():
    c=card(); days=pd.to_datetime(['2026-11-09','2026-11-10','2026-11-11','2026-11-12','2026-11-13']).date
    frames={'AAA':pd.DataFrame({'close':[9.5,10.,10.1,9.9,10.2]},index=days)}
    assert evaluate(c,frames,through=date(2026,11,12),now=datetime(2026,11,13,19,tzinfo=timezone.utc))['status']=='incomplete_horizon'
    out=evaluate(c,frames,through=date(2026,11,13),now=datetime(2026,11,13,19,tzinfo=timezone.utc))
    assert out['conditions'][0]['first_date']=='2026-11-11'
    assert evaluate(c,{'AAA':frames['AAA'].iloc[:-1]},through=date(2026,11,13),now=datetime(2026,11,13,19,tzinfo=timezone.utc))['status']=='partial'
