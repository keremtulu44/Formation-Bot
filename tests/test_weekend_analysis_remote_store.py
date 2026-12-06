import pytest
from weekend_analysis.remote_store import WeekendDecisionStore
from test_weekend_analysis_followup import card


class Response:
    def __init__(self,rows): self.rows=rows
    def json(self): return self.rows


class Store:
    writable=True
    def __init__(self): self.rows={}; self.fail=False
    def request_table(self,table,method,params=None,json=None,headers=None):
        assert table=='weekend_decisions'
        if self.fail: return None
        if method=='POST':
            assert headers['Prefer']=='resolution=ignore-duplicates,return=minimal'
            self.rows.setdefault(json['id'],dict(json));return Response([])
        k=params['id'][3:];return Response([self.rows[k]] if k in self.rows else [])


def test_insert_idempotent_and_conflicts_never_overwrite():
    backend=Store(); store=WeekendDecisionStore(backend); c=card()
    digest=store.insert(c)
    assert store.insert(c)==digest and store.read(c['id'])==c
    with pytest.raises(ValueError): store.insert({**c,'text':'Değiştirilmiş'})
    assert store.read(c['id'])==c


def test_fail_closed_and_readonly():
    backend=Store(); store=WeekendDecisionStore(backend); backend.writable=False
    with pytest.raises(PermissionError): store.insert(card())
    backend.writable=True; backend.fail=True
    with pytest.raises(OSError): store.insert(card())
    with pytest.raises(OSError): store.read(card()['id'])
