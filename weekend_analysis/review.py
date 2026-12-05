"""İncelenmiş kartın sabitlenmesi ve sonraki kapanışların ayrı raporu."""
from __future__ import annotations

from datetime import date, datetime

from weekend_analysis.followup import evaluate
from weekend_analysis.plan import reviewed_decision


def record_reviewed(packet, text, *, reviewed, store):
    """Yalnız açık insan incelemesiyle, uzak kayıt doğrulanınca başarılı sayılır."""
    card=reviewed_decision(packet,text,reviewed=reviewed)
    digest=store.insert(card)
    return {'card_id':card['id'],'digest':digest,'card':card,'delivered':False}


def followup_report(card_id, *, store, frames, through: date, now: datetime):
    """Önceki kartı yalnızca bu raporda kullan; yeni karar paketine taşıma."""
    card=store.read(card_id)
    if card is None:
        return {'ok':False,'reason':'decision_not_found'}
    result=evaluate(card,frames,through=through,now=now)
    if result['status'] != 'complete':
        return {'ok':False,'reason':result['status'],'result':result}
    lines=[f"Takip · {card['as_of']} tarihli izleme planı"]
    for cond in result['conditions']:
        level=f"{cond['level']:.4f}".rstrip('0').rstrip('.')
        direction='üzerinde' if cond['operator']=='above' else 'altında'
        state=(f"ilk {cond['first_date']} kapanışında görüldü" if cond['status']=='observed'
               else 'beş seansta kapanışla görülmedi')
        lines.append(f"{cond['symbol']}: {level} TL {direction} kapanış {state}.")
    lines.append('Bu yalnız önceden belirlenmiş koşulların sonucudur; haber nedeni veya işlem getirisi değildir.')
    return {'ok':True,'text':'\n'.join(lines),'result':result,'delivered':False}
