"""Nedensel günlük OB/FVG ilk temas ve derinlik gözlemleri.

Önceki bar sonunda bilinen bantlar; kapanmış gün geometrik kesişimi. Tüm karar
kayıtları gelecek sonuçtan ayrıdır. Kullanım araştırmadır, canlı alarm değildir.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import pandas as pd

from domain_engines.adapter import to_domain_frame
from domain_engines.order_block import OrderBlockEngine
from domain_engines.fvg import FvgEngulfingConfig, FvgEngulfingEngine, SensitivityProfile
from research.alarm_recall_study import closed_archive
from research.hafta_sonu_domain_kopru import sha


def collect(frame):
    ob = OrderBlockEngine()
    fvg = FvgEngulfingEngine(FvgEngulfingConfig(timeframe='1d', sensitivity=SensitivityProfile('Dengeli')))
    counts = defaultdict(int)
    touching = {}
    daily=[]
    for i, bar in enumerate(to_domain_frame(frame).to_dict('records')):
        prev_ob = ob.export
        prev_fvg = []
        for side, rec in [('bull', fvg.active_bullish_fvg), ('bear', fvg.active_bearish_fvg)]:
            if rec is not None and int(rec.state) in (3,4,5,6):
                prev_fvg.append({'side': side, 'idx': rec.formation_index,
                                 'lo': float(rec.lower_boundary), 'hi': float(rec.upper_boundary),
                                 'tested': bool(rec.tested)})
        ob.update(bar)
        fvg.update(bar)
        row={'bar_index':i, 'ob_ok':str(ob.last_data_quality)=='OK', 'fvg_ok':str(fvg.last_data_quality)=='OK',
             'ob_zone_available':False, 'fvg_unvisited_available':False,
             'ob_first':False, 'ob_later':False, 'fvg_first':False,
             'fvg_shallow':False, 'fvg_deep':False}
        if row['ob_ok']:
            present=set()
            for side in ('bull','bear'):
                zone=getattr(prev_ob,side)
                if zone.source_bar is None or zone.top is None or zone.bottom is None:
                    continue
                ident=(side,int(zone.source_bar));present.add(ident)
                row['ob_zone_available']=True
                hit=bar['low'] <= zone.top and bar['high'] >= zone.bottom
                if hit and not touching.get(ident,False):
                    counts[ident]+=1
                    # Bölge arşiv başlangıcından beri gözlenmiş olmalı.
                    if int(zone.source_bar)>=1:
                        row['ob_first' if counts[ident]==1 else 'ob_later']=True
                touching[ident]=hit
            for ident in list(touching):
                if ident not in present:
                    touching.pop(ident,None)
        if row['fvg_ok']:
            for zone in prev_fvg:
                if zone['tested'] or zone['hi'] <= zone['lo']:
                    continue
                row['fvg_unvisited_available']=True
                if bar['low'] <= zone['hi'] and bar['high'] >= zone['lo']:
                    ratio=((zone['hi']-bar['low']) if zone['side']=='bull' else (bar['high']-zone['lo']))/(zone['hi']-zone['lo'])
                    row['fvg_first']=True
                    row['fvg_shallow' if ratio <= .5 else 'fvg_deep']=True
        daily.append(row)
    return daily


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--base',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        parser.error('Yeni boş çıktı dizini gerekli')
    base=pd.read_csv(args.base/'kararlar.csv');man=json.loads((args.base/'manifest.json').read_text())
    result=[];tested=[]
    for symbol in man['symbols']:
        frame=closed_archive(symbol,'1d',480)
        full=collect(frame);cut=len(frame)*3//4
        if full[:cut] != collect(frame.iloc[:cut]):
            raise ValueError(f'Bölge önek farkı: {symbol}')
        days={t.date():i for i,t in enumerate(frame.index.tz_convert('Europe/Istanbul'))}
        for r in base[base.symbol==symbol].itertuples(index=False):
            day=pd.Timestamp(r.week).date()
            last=sorted(d for d in days if d<=day)[-5:]
            if len(last)!=5 or str(last[0]) != r.window_first:
                raise ValueError(f'Pencere eşleşmiyor: {symbol}/{day}')
            obs=[full[days[d]] for d in last]
            rec={'week':r.week,'symbol':symbol,
                 'D02_eligible':all(z['ob_ok'] for z in obs) and any(z['ob_zone_available'] for z in obs),
                 'D04_eligible':all(z['fvg_ok'] for z in obs) and any(z['fvg_unvisited_available'] for z in obs),
                 'D02_first':any(z['ob_first'] for z in obs),
                 'D02_later':any(z['ob_later'] for z in obs),
                 'D04_first':any(z['fvg_first'] for z in obs),
                 'D05_shallow':any(z['fvg_shallow'] for z in obs),
                 'D05_deep':any(z['fvg_deep'] for z in obs)}
            result.append(rec)
        tested.append(symbol)
        print(f'{len(tested)}/{len(man["symbols"])} {symbol} prefix=OK',flush=True)
    args.output.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(result).to_csv(args.output/'bolge_kararlar.csv',index=False)
    info={'symbols':man['symbols'],'prefix_verified':tested,'rows':len(result),'daily_only':True,
          'base_manifest_sha256':sha(args.base/'manifest.json'),
          'code_sha256':sha(Path('research/hafta_sonu_bolge_kopru.py')),
          'limitations':['nearest OB export only', 'OB visit counted as geometric consecutive-bar episode',
                         'FVG first means engine untested active zone and geometric intersection',
                         'pre-update bands', 'partial zone history fixed 480 bars',
                         'intrabar direction/order unknown', 'not delivery or live scan parity']}
    (args.output/'manifest.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
    print(f'Completed {len(result)} symbol/weeks',flush=True)


if __name__=='__main__':
    main()
