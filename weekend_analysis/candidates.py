"""Önceden tanımlı dar eşleştirme; zorunlu aday ve tahmin üretmez."""
from __future__ import annotations

from itertools import combinations

from reporting.bolgeler import SEKTOR_HARITASI
from weekend_analysis.decisions import _assemble_pair, _symbol_row


def select_pairs(frames, *, as_of, max_pairs=3):
    """Aynı sektör ve benzer getiri içinde hacim/domain/formasyon ayrışması.

    Seçim araştırma hipotezidir; performans sıralaması değildir. Hatalı seri
    neden tipiyle dışlanır; veri hatası olay-yok sayılmaz.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError('Saat dilimli kesit gerekli')
    if not 1 <= max_pairs <= 10:
        raise ValueError('Çift sınırı 1–10 olmalı')
    rows={}; excluded={}
    for symbol in sorted(frames):
        if symbol not in SEKTOR_HARITASI:
            excluded[symbol]='sector_unknown'; continue
        try:
            rows[symbol]=_symbol_row(symbol,frames[symbol],as_of)
        except (ValueError, KeyError, TypeError):
            excluded[symbol]='invalid_or_incomplete_data'
    candidates=[]
    for a,b in combinations(sorted(rows),2):
        if SEKTOR_HARITASI[a] != SEKTOR_HARITASI[b]:
            continue
        x,y=rows[a][0],rows[b][0]
        if abs(x['return_5_pct']-y['return_5_pct'])>3:
            continue
        if x['return_5_pct'] * y['return_5_pct'] < 0:
            continue
        reasons=[]
        gap=abs(x['volume_ratio']-y['volume_ratio'])
        if gap >= .5:
            reasons.append('benzer getiri, farklı ortalama hacim')
        bull=('bos_yukari','choch_yukari','fvg_boga_reaksiyon','ob_boga_tepki')
        bear=('bos_asagi','choch_asagi','fvg_ayi_reaksiyon','ob_ayi_tepki')
        left, right = rows[a][1], rows[b][1]
        if ((any(left.get(k,False) for k in bull) and any(right.get(k,False) for k in bear))
                or (any(left.get(k,False) for k in bear) and any(right.get(k,False) for k in bull))):
            reasons.append('benzer getiri, zıt yönlü domain görünümü')
        left_f=bool(rows[a][2].get('E01_aday') or rows[a][2].get('E01_teyit'))
        right_f=bool(rows[b][2].get('E01_aday') or rows[b][2].get('E01_teyit'))
        if left_f != right_f:
            reasons.append('benzer getiri, farklı formasyon durum başlangıcı')
        if not reasons:
            continue
        try:
            packet=_assemble_pair([rows[a],rows[b]],[a,b])
        except ValueError:
            continue
        if packet is not None:
            packet['selection_reasons']=reasons
            candidates.append((len(reasons),gap,a,b,packet))
    candidates.sort(key=lambda row:(-row[0],-row[1],row[2],row[3]))
    return {'packets':[r[4] for r in candidates[:max_pairs]], 'candidate_count':len(candidates),
            'eligible_symbols':len(rows),'excluded':excluded,
            'limitations':['Güncel sabit sektör sınıflaması; tarihsel üyelik değil',
                           'Eşikler keşif amaçlı; canlı parite doğrulanmadı']}
