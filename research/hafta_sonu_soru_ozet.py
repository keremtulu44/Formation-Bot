"""Hafta sonu soru karşılaştırması: gözlenen/olaysız, aynı hafta, günlük arşiv.

Kontroller salt aynı hafta ve uygunluk eşleşmesidir; neden-sonuç veya işlem başarısı değildir.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.hafta_sonu_fiyat_sorulari import QUESTIONS
from reporting.bolgeler import SEKTOR_HARITASI

DOMAIN_FLAGS = ('bos_yukari', 'bos_asagi', 'choch_yukari', 'choch_asagi',
                'fvg_boga_reaksiyon', 'fvg_ayi_reaksiyon', 'ob_boga_tepki', 'ob_ayi_tepki')


def metrics(frame, event, eligible):
    subset = frame[eligible].copy()
    event = event.reindex(subset.index).fillna(False).astype(bool)
    subset['event'] = event
    measured = subset[subset.measurable].copy()
    yes, no = measured[measured.event], measured[~measured.event]
    paired = (yes.groupby('week').close_pct.mean() - no.groupby('week').close_pct.mean()).dropna()
    return {'eligible_symbol_weeks': len(subset), 'event_all': int(event.sum()),
            'event_measured': len(yes), 'event_censored': int(event.sum()) - len(yes),
            'event_weeks': yes.week.nunique(), 'control_measured': len(no),
            'median_close_pct': float(yes.close_pct.median()) if len(yes) else None,
            'up_first_pct': float((yes.first_barrier == 'yukari').mean() * 100) if len(yes) else None,
            'down_first_pct': float((yes.first_barrier == 'asagi').mean() * 100) if len(yes) else None,
            'both_pct': float(yes.both_1atr.mean() * 100) if len(yes) else None,
            'matched_week_count': len(paired),
            'weekly_mean_diff_pp': float(paired.mean()) if len(paired) else None}


def different_domains_in_sequence(domain_str, ob_str):
    events = []
    for e in json.loads(domain_str):
        for reason in e['reasons']:
            typ = 'MS' if reason.startswith(('BOS ', 'CHoCH ')) else 'FVG'
            events.append((e['close_time'], typ))
    for e in json.loads(ob_str):
        if e['reasons']:
            events.append((e['close_time'], 'OB'))
    # Aynı günlük kapanışta iki kanalın sırası günlük veriden bilinmez.
    return any(t1 < t2 and a != b for t1, a in events for t2, b in events)


def calculate(price, price_outcome, dom, domain_outcome, structure, zones):
    p = price.merge(price_outcome, on=['week', 'symbol'], validate='one_to_one')
    d = dom.merge(domain_outcome, on=['week', 'symbol'], validate='one_to_one')
    d = d.merge(structure, on=['week', 'symbol'], validate='one_to_one')
    d = d.merge(zones, on=['week', 'symbol'], validate='one_to_one')
    common = d.merge(price[['week', 'symbol', 'return_5_pct', 'volume_ratio']],
                     on=['week', 'symbol'], validate='one_to_one')
    all_p = pd.Series(True, index=p.index)
    all_d = pd.Series(True, index=d.index)
    out = []
    def emit(code, name, frame, mask, eligible):
        out.append({'code': code, 'definition': name, **metrics(frame, mask, eligible)})
    for q in QUESTIONS:
        emit(q, 'Günlük fiyat/hacim kuralı; koşu manifestine bak', p, p[q], all_p)
    for col in ('C01','C02_1','C02_2','C02_3plus','C03','C04_fiyat','C04_cizgi','C05','C06'):
        eligibility = d.resistance_eligible if col == 'C05' else d.touch_eligible if col.startswith('C02') else d.support_eligible
        emit(col, 'Günlük Stabil gözlemi; ilk destek geçmişi belirsizse temas dışında', d, d[col], eligibility)
    for col in ('E01_aday','E01_teyit','E02','E03_basarili','E03_bekliyor','E04_sikisma','E04_kuruma'):
        eligible = ~d.e04_unknown if col.startswith('E04') else all_d
        emit(col, 'Günlük formasyon durum başlangıcı; E04 durum görünümü', d, d[col], eligible)
    for col in ('D02_first', 'D02_later', 'D04_first', 'D05_shallow', 'D05_deep'):
        eligible = d.D02_eligible.copy() if col.startswith('D02') else d.D04_eligible.copy()
        if col.startswith('D02'):
            eligible &= d.D02_first ^ d.D02_later
        if col.startswith('D05'):
            eligible &= d.D04_first & (d.D05_shallow ^ d.D05_deep)
        emit(col, 'Önce bilinen günlük bölge geometrik temas; motor takibindeki bantlar', d, d[col], eligible)
    for col in DOMAIN_FLAGS:
        emit('DOMAIN_'+col, 'Günlük domain görünümü; OB için güncel tepki', d, d[col], all_d)
    sequence = common.apply(lambda r: different_domains_in_sequence(r.domain_evidence, r.ob_evidence), axis=1)
    emit('E05', 'Farklı seans kapanışlarında en az iki farklı domain gerekçesi', common, sequence, pd.Series(True, index=common.index))
    up = common[['bos_yukari','choch_yukari','fvg_boga_reaksiyon','ob_boga_tepki']].any(axis=1)
    down = common[['bos_asagi','choch_asagi','fvg_ayi_reaksiyon','ob_ayi_tepki']].any(axis=1)
    emit('E06', 'Aynı beş seansta en az bir yukarı ve bir aşağı domain görünümü', common, up & down, pd.Series(True, index=common.index))
    ob = common.ob_boga_tepki | common.ob_ayi_tepki
    for name, mask in [('E07_yuksek', common.volume_ratio >= 1.5), ('E07_dusuk', common.volume_ratio <= .65)]:
        emit(name, 'OB tepkisi olanlar içinde beş gün ortalama hacim', common, mask, ob)
    # Çalışılan noktanın kendisini çoğunluk hesabından çıkar. 30 diğer hisse şartı.
    week = p.groupby('week').return_5_pct
    count = week.transform('count') - 1
    pos = p.return_5_pct > 0
    neg = p.return_5_pct < 0
    up_fraction = (pos.groupby(p.week).transform('sum') - pos.astype(int)) / count.replace(0, np.nan)
    down_fraction = (neg.groupby(p.week).transform('sum') - neg.astype(int)) / count.replace(0, np.nan)
    divergence = ((up_fraction >= .60) & neg) | ((down_fraction >= .60) & pos)
    emit('F01', 'Diğer en az 30 hissenin %60+ yönüne ters beş günlük kapanış', p, divergence, count >= 30)
    # Sabit güncel sektör haritası tarihsel üyelik değildir; raporda açıkça belirtilir.
    p['sector'] = p.symbol.map(SEKTOR_HARITASI)
    sector_size = p.groupby(['week', 'sector']).B01.transform('size')
    sector_events = p.groupby(['week', 'sector']).B01.transform('sum')
    emit('F02_proxy', 'Güncel sektör haritası: B01 olayının aynı sektörde ≥2 hissede olması',
         p, sector_events >= 2, p.sector.notna() & (sector_size >= 3) & p.B01)
    market = p[['week','symbol']].copy()
    market['breadth'] = np.select([up_fraction >= .60, down_fraction >= .60], ['up','down'], default='neutral')
    market['breadth_eligible'] = count >= 30
    common = common.merge(market, on=['week','symbol'], validate='one_to_one')
    # F03: olayın varlığına bağlı 3 ayrı rejim, farklı rejimler tek yüzdede birleştirilmez.
    has_domain = common[list(DOMAIN_FLAGS)].any(axis=1)
    for reg in ('up','down','neutral'):
        eligible=common.breadth_eligible & (common.breadth == reg)
        emit('F03_'+reg, 'Piyasa genişliği içinde en az bir günlük domain adayı', common, has_domain, eligible)
    move = common.return_5_pct.abs() >= 7
    emit('F05_proxy', 'Beş seans |kapanış| ≥%7 olanlarda seçili 8 domain görünümü yok',
         common, ~has_domain, move)
    return pd.DataFrame(out)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--price',type=Path,required=True)
    parser.add_argument('--domain',type=Path,required=True);parser.add_argument('--structure',type=Path,required=True)
    parser.add_argument('--zones',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True); args=parser.parse_args()
    if args.output.exists():
        parser.error('Yeni çıktı dosyası kullanın')
    result=calculate(pd.read_csv(args.price/'kararlar.csv'),pd.read_csv(args.price/'sonuclar.csv'),
                     pd.read_csv(args.domain/'kararlar.csv'),pd.read_csv(args.domain/'sonuclar.csv'),
                     pd.read_csv(args.structure/'yapi_kararlar.csv'),
                     pd.read_csv(args.zones/'bolge_kararlar.csv'))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    result.to_csv(args.output,index=False)
    print(f'{len(result)} ölçülen kategori: {args.output}')


if __name__=='__main__':
    main()
