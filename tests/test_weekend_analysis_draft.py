import json
from pathlib import Path
from types import SimpleNamespace

from weekend_analysis.draft import generate_draft


class Router:
    providers = ('test',)
    def __init__(self,text): self.text=text; self.call=None
    def ask(self,prompt,**kw):
        self.call=(prompt,kw)
        return SimpleNamespace(ok=True,text=self.text,provider='mock',model='mock')


def test_draft_no_live_call_and_review_gate():
    p=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    r=Router('TEKNİK: Görünüm.\nİTİRAZ: Bölge.\nGÜNDEM: Haber araştırılamadı.\nİZLEME: Kapanış.')
    out=generate_draft(p,{'status':'not_configured','results':[]},router=r)
    assert out['ok'] and out['review_required'] and not out['delivered']
    assert r.call[1]['max_total_seconds']==420 and 'CHoCH' in r.call[0]
    assert p['news']['status']=='not_searched'


def test_unknown_citation_rejected():
    p=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    r=Router('TEKNİK: Görünüm.\nİTİRAZ: Bölge.\nGÜNDEM: Haber [N9].\nİZLEME: Kapanış.')
    assert generate_draft(p,{'status':'not_configured','results':[]},router=r)['reason']=='invalid_draft'


def test_future_news_not_used():
    import pytest
    p=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    news={'status':'available','as_of':'2026-11-07T18:30:00+03:00',
          'results':[{'source_id':'N1','url':'https://example.com/a','published_at':'2026-11-07T10:00:00+03:00'}]}
    with pytest.raises(ValueError):
        generate_draft(p,news,router=Router(''))


def test_kap_citation_resolved_and_wrong_symbol_rejected():
    import pytest
    p=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    kap={'status':'available','results':[{'symbol':'THYAO','status':'available',
          'published_at':'2026-11-06T10:00:00+03:00','url':'https://www.kap.org.tr/tr/Bildirim/1',
          'title':'Açıklama','snippet':'Metin'}]}
    r=Router('TEKNİK: Görünüm.\nİTİRAZ: Bölge.\nGÜNDEM: Açıklama [K1].\nİZLEME: Kapanış.')
    out=generate_draft(p,{'status':'not_configured','results':[]},kap=kap,router=r)
    assert out['ok'] and out['sources'][0]['source_id']=='K1'
    kap['results'][0]['symbol']='GARAN'
    with pytest.raises(ValueError): generate_draft(p,{'status':'not_configured','results':[]},kap=kap,router=r)


def test_weekend_news_allowed_only_when_analysis_cutoff_includes_it():
    p=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    p['analysis_as_of']='2026-11-08T12:00:00+03:00'
    news={'status':'available','as_of':'2026-11-08T12:00:00+03:00',
          'results':[{'source_id':'N1','url':'https://example.com/a','published_at':'2026-11-07T10:00:00+03:00',
                      'title':'Gündem', 'snippet':'Kaynak alıntısı'}]}
    r=Router('TEKNİK: Görünüm.\nİTİRAZ: Bölge.\nGÜNDEM: Haber [N1].\nİZLEME: Kapanış.')
    assert generate_draft(p,news,router=r)['ok']


def test_ai_cannot_invent_numeric_values():
    p=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    r=Router('TEKNİK: 999 lira.\nİTİRAZ: Bölge.\nGÜNDEM: Erişim yok.\nİZLEME: Kapanış.')
    assert generate_draft(p,{'status':'not_configured','results':[]},router=r)['reason']=='invalid_draft'
