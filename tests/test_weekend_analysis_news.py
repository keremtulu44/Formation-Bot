from datetime import datetime, timezone
from weekend_analysis.news import search_bist_news


class Search:
    def __init__(self, rows): self.rows=rows
    def search(self, *args, **kwargs): return self.rows


def test_source_times_verified_deduplicated_and_bounded():
    cutoff=datetime(2026,11,6,18,30,tzinfo=timezone.utc)
    good={'url':'https://example.com/a','title':'BIST gündem','snippet':'Haber', 'published_at':'2026-11-06T16:00:00Z'}
    future={**good,'url':'https://example.com/b','published_at':'2026-11-07T00:00:00Z'}
    unknown={**good,'url':'https://example.com/c','published_at':None}
    r=search_bist_news(cutoff,searcher=Search([good,good,future,unknown]),now=cutoff)
    assert r['status']=='unverified' and len(r['results'])==1
    assert r['search_verified'] is False
    assert r['results'][0]['publication_time_verified'] is False
    assert r['results'][0]['content_verified'] is False
    assert r['results'][0]['source_id']=='N1'


def test_old_retrieval_cannot_be_historical_evidence():
    cutoff=datetime(2026,10,1,tzinfo=timezone.utc)
    now=datetime(2026,11,6,tzinfo=timezone.utc)
    assert search_bist_news(cutoff,searcher=Search([]),now=now)['status']=='historical_search_not_verified'


def test_missing_or_bad_search_not_news_absence():
    now=datetime(2026,11,6,tzinfo=timezone.utc)
    assert search_bist_news(now,wrapper_api_key='',now=now)['status']=='not_configured'
    class Broken:
        def search(self,*a,**kw): raise RuntimeError('secret')
    result=search_bist_news(now,searcher=Broken(),now=now)
    assert result['status']=='search_failed' and 'secret' not in str(result)
