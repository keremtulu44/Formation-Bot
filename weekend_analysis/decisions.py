"""Sadece tamamlanmış günlük çerçeveden yayınsız domain karar paketi üretir.

Canlı tarama/parite iddiası yoktur. Sağlayıcı ve OHLC düzeltmeleri ayrıca doğrulanır.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json

import pandas as pd

from bist_calendar import SessionStatus, bist_session_for
from data import mum_kapanis_anlari
from domain_engines.adapter import to_domain_frame
from domain_engines.order_block import OrderBlockEngine
from research.causal_alarm_replay import decision_snapshots
from research.hafta_sonu_domain_kopru import evidence_for_window, flags_for_window
from research.hafta_sonu_fiyat_sorulari import signals
from research.hafta_sonu_karsilastirma import STRUCTURE, build_packet
from research.hafta_sonu_yapi_kopru import decisions_for_week, process_symbol
from research.ob_alarm_event_study import reaction


def _validated_frame(frame, cutoff):
    if (not isinstance(frame, pd.DataFrame) or not isinstance(frame.index, pd.DatetimeIndex)
            or frame.index.tz is None or frame.index.has_duplicates or not frame.index.is_monotonic_increasing):
        raise ValueError('Saat dilimli, sıralı ve benzersiz mum dizini gerekli')
    close_times = mum_kapanis_anlari(frame.index, '1d')
    frame = frame.loc[close_times <= cutoff].copy().tail(480)
    if frame.empty:
        raise ValueError('Tamamlanmış günlük veri yok')
    local_dates = frame.index.tz_convert('Europe/Istanbul').date
    if len(set(local_dates)) != len(local_dates):
        raise ValueError('Tekrarlanan günlük mum')
    last = local_dates[-1]
    expected=[]
    day=last
    while len(expected)<61:
        status=bist_session_for(day).status
        if status is SessionStatus.UNKNOWN:
            raise ValueError('Seans takvimi belirsiz')
        if status is SessionStatus.TRADING:
            expected.append(day)
        day -= timedelta(days=1)
    if list(local_dates[-61:]) != list(reversed(expected)):
        raise ValueError('Son 61 seans eksik veya bayat')
    # Kesit zamanına kadar daha yeni tamamlanmış seans varsa seri bayattır.
    current = pd.Timestamp(cutoff).tz_convert('Europe/Istanbul').date()
    check=last+timedelta(days=1)
    while check <= current:
        session=bist_session_for(check)
        if session.status is SessionStatus.UNKNOWN:
            raise ValueError('Seans takvimi belirsiz')
        if session.status is SessionStatus.TRADING:
            stamp=mum_kapanis_anlari(pd.DatetimeIndex([pd.Timestamp(check, tz='Europe/Istanbul')]),'1d')[0]
            if stamp <= cutoff:
                raise ValueError('Seri bayat')
        check += timedelta(days=1)
    if signals(frame.iloc[-61:]) is None:
        raise ValueError('OHLCV veya hacim kalitesi uygun değil')
    return frame


def _symbol_row(symbol, raw, cutoff):
    frame=_validated_frame(raw,cutoff)
    days=list(frame.index.tz_convert('Europe/Istanbul').date[-5:])
    end=days[-1].isoformat()
    _, feat=signals(frame.iloc[-61:])
    snaps, errors=decision_snapshots(symbol,'1d',frame)
    if errors:
        raise ValueError(f'{symbol}: domain hesaplama hatası')
    rows=[r for r in snaps if pd.Timestamp(r['bar_time']).tz_convert('Europe/Istanbul').date() in days]
    # OB önceden bilinen bant ve güncel motor yaşam döngüsüyle hesaplanır.
    ob=OrderBlockEngine(); observations=[]
    for i, bar in enumerate(to_domain_frame(frame).to_dict('records')):
        previous=ob.export; ob.update(bar)
        if i >= len(frame)-5:
            active={(r.source_index, 1 if r.bullish else -1) for r in ob.active_records}
            reasons, obs=reaction(previous,active,bar)
            if reasons:
                observations.append({'bar_time':frame.index[i].isoformat(), 'event_ob':reasons, 'observations':obs})
    domain_evidence,ob_evidence=evidence_for_window(rows,observations)
    dom={'week':end,'symbol':symbol,'window_first':str(days[0]),'close':feat['close'],
         'domain_evidence':domain_evidence,'ob_evidence':ob_evidence,**flags_for_window(rows,observations)}
    clean,support,resistance,forms,di,tests=process_symbol(symbol,frame)
    structure=decisions_for_week(clean,support,resistance,forms,di,tests,days)
    if structure is None:
        raise ValueError('Yapı veri geçmişi yetersiz')
    return {'week':end,'symbol':symbol,'window_first':str(days[0]),**feat}, dom, {'week':end,'symbol':symbol,**structure}


def build_pair(frames, symbols, *, as_of: datetime):
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError('Karar zamanı saat dilimli olmalı')
    if len(symbols)!=2 or len(set(symbols))!=2:
        raise ValueError('İki farklı hisse gerekli')
    rows=[_symbol_row(s,frames[s],as_of) for s in symbols]
    return _assemble_pair(rows, symbols)


def _assemble_pair(rows, symbols):
    if rows[0][0]['week'] != rows[1][0]['week']:
        raise ValueError('İki hissenin karar seansı farklı')
    if rows[0][0]['window_first'] != rows[1][0]['window_first']:
        raise ValueError('İki hissenin seans penceresi farklı')
    last = pd.Timestamp(rows[0][0]['week']).date()
    for offset in range(1, 8):
        following = last + timedelta(days=offset)
        status = bist_session_for(following).status
        if status is SessionStatus.UNKNOWN:
            raise ValueError('Sonraki seans bilinmiyor')
        if status is SessionStatus.TRADING:
            if last.isocalendar()[:2] == following.isocalendar()[:2]:
                raise ValueError('Haftanın son seansı henüz tamamlanmadı')
            break
    else:
        raise ValueError('Sonraki seans doğrulanamadı')
    # Olay yoksa zorunlu kart yok: en az bir gerçek seçili domain/yapı bayrağı.
    meaningful=any(any(r[1][k] for k in ('bos_yukari','bos_asagi','choch_yukari','choch_asagi',
                            'fvg_boga_reaksiyon','fvg_ayi_reaksiyon','ob_boga_tepki','ob_ayi_tepki'))
                   or any(r[2].get(key, False) for key in STRUCTURE) for r in rows)
    if not meaningful:
        return None
    packet=build_packet(*(pd.DataFrame([r[i] for r in rows]) for i in range(3)),
                        week=rows[0][0]['week'],symbols=symbols)
    packet['limits'].append('Canlı pencere paritesi doğrulanmadı; yalnız gölge kullanım')
    # Plain JSON assertions protect downstream prompt serialization.
    json.dumps(packet,allow_nan=False)
    return packet
