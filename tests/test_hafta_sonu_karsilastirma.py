import json
import pandas as pd
import pytest

from research.hafta_sonu_karsilastirma import STRUCTURE, build_packet, build_prompt
from research.hafta_sonu_domain_kopru import METHODS


def frames():
    base={'week':'2026-11-06', 'symbol':'AAA', 'window_first':'2026-11-02', 'close':10.0}
    price=pd.DataFrame([{**base, 'return_5_pct':2.,'volume_ratio':1.1,'prior_top':11.,
                         'prior_bottom':9.,'week_top':10.5,'week_bottom':9.5},
                        {**base, 'symbol':'BBB','return_5_pct':3.,'volume_ratio':.8,'prior_top':11.,
                         'prior_bottom':9.,'week_top':10.5,'week_bottom':9.5}])
    evidence=json.dumps([{'close_time':'2026-11-06T18:30:00+03:00','reasons':['BOS ↓']}])
    domain=pd.DataFrame([{**base, 'domain_evidence':evidence,'ob_evidence':'[]',**dict.fromkeys(METHODS,False)},
                         {**base, 'symbol':'BBB','domain_evidence':'[]','ob_evidence':'[]',**dict.fromkeys(METHODS,False)}])
    structure=pd.DataFrame([{**base,'support_eligible':True,**dict.fromkeys(STRUCTURE,False)},
                            {**base,'symbol':'BBB','support_eligible':True,**dict.fromkeys(STRUCTURE,False)}])
    return price,domain,structure


def test_only_decision_fields_in_packet():
    p,d,s=frames(); p['future_return']=999
    packet=build_packet(p,d,s,week='2026-11-06',symbols=['AAA','BBB'])
    assert '999' not in build_prompt(packet)
    assert packet['news']['status']=='not_searched'


def test_future_domain_and_mismatch_rejected():
    p,d,s=frames();d.loc[0,'domain_evidence']='[{"close_time":"2026-11-07T18:30:00+03:00"}]'
    with pytest.raises(ValueError): build_packet(p,d,s,week='2026-11-06',symbols=['AAA','BBB'])
    p,d,s=frames();p.loc[0,'close']=20
    with pytest.raises(ValueError): build_packet(p,d,s,week='2026-11-06',symbols=['AAA','BBB'])


def test_no_duplicate_symbol_or_missing_row():
    p,d,s=frames()
    with pytest.raises(ValueError): build_packet(p,d,s,week='2026-11-06',symbols=['AAA','AAA'])
    with pytest.raises(ValueError): build_packet(p,d,s,week='2026-11-06',symbols=['AAA','CCC'])


def test_same_day_post_close_is_future():
    p,d,s=frames()
    d.loc[0,'domain_evidence']='[{"close_time":"2026-11-06T19:30:00+03:00"}]'
    with pytest.raises(ValueError):
        build_packet(p,d,s,week='2026-11-06',symbols=['AAA','BBB'])
