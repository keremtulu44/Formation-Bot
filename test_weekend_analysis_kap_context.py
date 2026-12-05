from datetime import datetime, timezone
import weekend_analysis.kap_context as module


def test_kap_unavailable_is_not_no_news(tmp_path):
    now=datetime(2026,11,6,18,tzinfo=timezone.utc)
    assert module.collect_kap(['THYAO','PGSUS'],as_of=now,archive=tmp_path/'missing',enabled=True)['status']=='unavailable'
    assert module.collect_kap(['THYAO','PGSUS'],as_of=now,enabled=False)['status']=='disabled'


def test_company_filter_and_future_kap_rejected(tmp_path,monkeypatch):
    path=tmp_path/'kap.db';path.touch()
    def fake(symbol,*args,**kwargs):
        return {'durum':'var','baglam':{'yayin_zamani':'2026-11-07T12:00:00+00:00',
                                        'kaynak':'https://www.kap.org.tr/tr/Bildirim/123','olay':'a'}}
    monkeypatch.setattr(module,'alarm_kap_baglami_oku',fake)
    result=module.collect_kap(['THYAO','PGSUS'],as_of=datetime(2026,11,6,18,tzinfo=timezone.utc),archive=path,enabled=True)
    assert result['status']=='partial' and result['results']==[]
