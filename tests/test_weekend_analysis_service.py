import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import weekend_analysis.service as service


class Router:
    providers=['fake']
    def ask(self, *args, **kwargs):
        return SimpleNamespace(ok=True,text='TEKNİK: A.\nİTİRAZ: B.\nGÜNDEM: Haber yok değil, erişim yok.\nİZLEME: C.',provider='fake',model='fake')


def test_shadow_flow_no_send_and_missing_news(monkeypatch):
    packet=json.loads(Path('docs/arastirma/hafta_sonu/hafta_sonu_domain_ornekleri/thy_pgs/kanit.json').read_text())
    monkeypatch.setattr(service,'select_pairs',lambda *a,**k: {'packets':[packet],'excluded':{},'candidate_count':1})
    out=service.run_shadow({},as_of=datetime(2026,11,6,20,tzinfo=timezone.utc),router=Router(),
                           now=datetime(2026,11,6,20,tzinfo=timezone.utc))
    assert out['ok'] and out['mode']=='shadow' and not out['delivered']
    assert out['news']['status']=='not_configured' and out['kap']['status']=='disabled'
    assert out['draft']['review_required']


def test_no_candidate_means_no_ai(monkeypatch):
    monkeypatch.setattr(service,'select_pairs',lambda *a,**k: {'packets':[]})
    assert service.run_shadow({},as_of=datetime.now(timezone.utc))['reason']=='no_eligible_candidate'


def test_real_archive_through_shadow_pipeline():
    from zoneinfo import ZoneInfo
    from research.alarm_recall_study import closed_archive
    frames={s:closed_archive(s,'1d',480) for s in ('KCHOL','SAHOL')}
    when=datetime(2026,11,6,19,tzinfo=ZoneInfo('Europe/Istanbul'))
    out=service.run_shadow(frames,as_of=when,now=when,router=Router())
    assert out['ok'] and out['selection']['candidate_count']==1
    assert [s['symbol'] for s in out['decision_packet']['stocks']]==['KCHOL','SAHOL']
    assert not out['delivered']


def test_only_one_shadow_job_can_run(monkeypatch):
    assert service._LOCK.acquire(blocking=False)
    try:
        result=service.run_shadow({},as_of=datetime.now(timezone.utc))
        assert result['reason']=='already_running' and not result['delivered']
    finally:
        service._LOCK.release()
