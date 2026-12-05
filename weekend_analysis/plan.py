"""Doğrulanabilir önceden belirlenmiş seviye ve kapanış koşulları."""
from __future__ import annotations

import hashlib
import math


def watch_plan(packet: dict) -> list[dict]:
    plan=[]
    for stock in packet['stocks']:
        close=float(stock['close']); top=float(stock['prior_20_top']); bottom=float(stock['prior_20_bottom'])
        if not all(math.isfinite(x) and x > 0 for x in (close,top,bottom)) or top <= bottom:
            raise ValueError('İzleme seviyeleri geçersiz')
        choices=[]
        for event in stock['ob_observations']:
            for ob in event.get('observations', []):
                if ob.get('touched') is True and ob.get('closed_back_outside') is True:
                    lo,hi=float(ob['bottom_before']),float(ob['top_before'])
                    if math.isfinite(lo) and math.isfinite(hi) and 0 < lo < hi:
                        choices.append((event['close_time'],lo,hi))
        if choices:
            timestamp, bottom, top=max(choices,key=lambda x:x[0])
            basis={'type':'observed_prior_ob','event_close_time':timestamp}
        else:
            basis={'type':'prior_20_session_range'}
        # Koşul karar anında zaten doğruysa yeni gelişme gibi değerlendirilmez.
        for operator,level in [('above',top),('below',bottom)]:
            condition_basis = basis
            if (operator == 'above' and level < close) or (operator == 'below' and level > close):
                level = close
                condition_basis = {'type': 'decision_close_reference'}
            level = round(level, 4)
            plan.append({'symbol':stock['symbol'], 'operator':operator, 'level':level,
                         'anchor_close':close,'basis':condition_basis})
    return plan


def reviewed_decision(packet: dict, text: str, *, reviewed: bool) -> dict:
    """İnsan incelemesi açıkça verilmiş kart için değişmez koşulları hazırlar."""
    if reviewed is not True:
        raise ValueError('İnsan incelemesi gerekli')
    symbols=[stock['symbol'] for stock in packet['stocks']]
    identity='|'.join([packet['as_of'],*sorted(symbols)])
    digest=hashlib.sha256(identity.encode()).hexdigest()[:24]
    conditions=[{k:row[k] for k in ('symbol','operator','level','anchor_close')}
                for row in watch_plan(packet)]
    return {'id':f"weekend:{packet['as_of']}:{digest}",'as_of':packet['as_of'],
            'symbols':symbols,'text':text,'conditions':conditions}
