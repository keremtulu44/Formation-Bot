"""Hafta sonu gölge koşusu. Ağ çağrıları yalnız açık çağrıda yapılır; yayın yok."""
from __future__ import annotations

from datetime import datetime
import threading

import pandas as pd
from data import mum_kapanis_ani
from weekend_analysis.candidates import select_pairs
from weekend_analysis.draft import generate_draft
from weekend_analysis.kap_context import collect_kap
from weekend_analysis.news import search_bist_news
from weekend_analysis.plan import watch_plan


_LOCK = threading.Lock()


def run_shadow(frames, *, as_of: datetime, wrapper_api_key=None, wrapper_base_url=None, searcher=None,
               router=None, kap_enabled=False, kap_archive=None, now=None):
    if not _LOCK.acquire(blocking=False):
        return {'ok':False, 'reason':'already_running', 'mode':'shadow', 'delivered':False}
    try:
        return _run_shadow(frames, as_of=as_of, wrapper_api_key=wrapper_api_key,
                           wrapper_base_url=wrapper_base_url, searcher=searcher, router=router, kap_enabled=kap_enabled, kap_archive=kap_archive, now=now)
    finally:
        _LOCK.release()


def _run_shadow(frames, *, as_of, wrapper_api_key, wrapper_base_url, searcher, router, kap_enabled, kap_archive, now):
    """Tek adayda en fazla bir AI isteği; başarısızlıkta teslim yapılmaz."""
    chosen=select_pairs(frames,as_of=as_of,max_pairs=1)
    if not chosen['packets']:
        return {'ok':False, 'reason':'no_eligible_candidate', 'selection':chosen}
    packet=chosen['packets'][0]
    cutoff=mum_kapanis_ani(pd.Timestamp(packet['as_of'],tz='Europe/Istanbul'),'1d')
    if cutoff is None:
        return {'ok':False,'reason':'unknown_close_time'}
    if as_of.tzinfo is None or as_of.utcoffset() is None or as_of < cutoff:
        raise ValueError('Analiz zamanı kapanıştan önce veya saat dilimsiz')
    actual_now = now or datetime.now(as_of.tzinfo)
    if actual_now.tzinfo is None or as_of > actual_now:
        raise ValueError('Analiz zamanı gelecekte olamaz')
    packet['analysis_as_of'] = as_of.isoformat()
    packet['watch_plan'] = watch_plan(packet)
    news=search_bist_news(as_of,wrapper_api_key=wrapper_api_key,wrapper_base_url=wrapper_base_url,
                          searcher=searcher,now=actual_now)
    symbols=[item['symbol'] for item in packet['stocks']]
    kap=collect_kap(symbols,as_of=as_of,archive=kap_archive,enabled=kap_enabled)
    draft=generate_draft(packet,news,kap=kap,router=router)
    return {'ok':draft['ok'], 'reason':draft.get('reason'), 'decision_packet':packet,
            'news':news, 'kap':kap, 'draft':draft,
            'selection':{k:v for k,v in chosen.items() if k!='packets'},
            'mode':'shadow', 'delivered':False}
