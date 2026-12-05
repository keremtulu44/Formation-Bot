"""Önceden tanımlanmış son beş seans fiyat/hacim araştırma soruları.

Olay içi koşullar kapanışta hesaplanır; sonraki beş seans ayrı çıktıdadır.
Veriler ve eşikler keşif amaçlı, sonuçlar işlem önerisi değildir.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import pandas as pd

from bist_calendar import SessionStatus, bist_session_for
from config import ACTIVE_STOCKS, sembol_turu
from research import arsiv
from research.hafta_sonu_replay import LOOKBACK, HORIZON, features, load_frames, outcome

QUESTIONS = tuple([f'A{i:02d}' for i in range(1, 10)] + [f'B{i:02d}' for i in range(1, 11)])


def signals(frame):
    anchor = features(frame)
    if anchor is None:
        return None
    a = frame[['open', 'high', 'low', 'close', 'volume']].to_numpy(float)
    op, h, low, c, vol = a.T
    close = c[-1]
    start = c[-6]
    ret = close / start - 1
    hi, lo = h[-25:-5].max(), low[-25:-5].min()
    top, bottom = h[-5:].max(), low[-5:].min()
    vr = vol[-5:].mean() / vol[-25:-5].mean()
    rr = anchor['genisleme']
    diffs = np.diff(c[-6:])
    # Eski örneklemdeki 51 adet beş-günlük kapanış getirisi; son beş güne girmez.
    prev = np.array([c[i] / c[i-5] - 1 for i in range(5, 56)])
    # Kapanış kırılımı önce; test mutlaka farklı, sonraki günlük barda.
    retest = any(c[-5 + i] > hi and any(low[-5 + j] <= hi for j in range(i + 1, 5))
                 for i in range(4)) and close > hi
    gaps = op[-5:] / c[-6:-1] - 1
    states = {
        'A01': bottom <= start * .95 and close > start,
        'A02': top >= start * 1.05 and close < start,
        'A03': all(diffs[:3] < 0) and close > c[-3],
        'A04': all(diffs[:3] > 0) and close < c[-3],
        'A05': ret > np.quantile(prev, .8),
        'A06': ret < np.quantile(prev, .2),
        'A07': rr <= .75,
        'A08': rr >= 1.5,
        'A09': np.max(np.abs(gaps)) >= .01,
        'B01': close > hi,
        'B02': top >= hi and close < hi,
        'B03': close < lo,
        'B04': bottom <= lo and close > lo,
        'B05': top >= hi and bottom <= lo,
        'B06': retest,
        'B07': vr >= 1.5 and ret >= .03,
        'B08': vr >= 1.5 and ret <= -.03,
        'B09': vr >= 1.5 and abs(ret) <= .02,
        'B10': rr <= .75 and vr <= .65,
    }
    return {k: bool(v) for k, v in states.items()}, {
        'close': anchor['close'], 'atr': anchor['atr'], 'return_5_pct': float(ret*100),
        'prior_top': float(hi), 'prior_bottom': float(lo), 'week_top': float(top),
        'week_bottom': float(bottom), 'volume_ratio': float(vr), 'range_ratio': float(rr),
        'max_abs_gap_pct': float(np.max(np.abs(gaps))*100),
    }


def run(frames):
    days = sorted({day for f in frames.values() for day in f.index})
    if not days:
        raise ValueError('Boş arşiv')
    sessions=[]
    for day in pd.date_range(days[0], days[-1] - pd.Timedelta(days=1)):
        d=day.date(); status=bist_session_for(d).status
        if status is SessionStatus.UNKNOWN:
            raise ValueError(f'Bilinmeyen seans: {d}')
        if status is SessionStatus.TRADING:
            sessions.append(d)
    choices, results, counts = [], [], Counter()
    for i in range(LOOKBACK - 1, len(sessions) - 1):
        day=sessions[i]
        if day.isocalendar()[:2] == sessions[i+1].isocalendar()[:2]:
            continue
        hist=sessions[i-LOOKBACK+1:i+1]; fut=sessions[i+1:i+1+HORIZON]
        for sym, f in frames.items():
            if not set(hist).issubset(f.index):
                counts['missing_history'] += 1
                continue
            got=signals(f.loc[hist])
            if got is None:
                counts['invalid_history'] += 1
                continue
            flags, evidence=got
            choices.append({'week': str(day), 'symbol': sym, 'window_first': str(hist[-5]), **evidence, **flags})
            value=outcome(evidence, f.loc[fut]) if len(fut)==HORIZON and set(fut).issubset(f.index) else None
            if value is None:
                counts['censored'] += 1
            row={'week':str(day), 'symbol':sym, 'measurable':value is not None}
            if value:
                row.update(value)
            results.append(row)
    return pd.DataFrame(choices),pd.DataFrame(results),counts


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        p.error('Yeni boş çıktı dizini kullanın')
    symbols=sorted(s for s in ACTIVE_STOCKS if sembol_turu(s)=='hisse')
    frames,rejected=load_frames(arsiv.arsiv_koku(),symbols)
    if rejected or len(frames)!=len(symbols):
        raise ValueError(f'Eksik veri: {rejected}')
    choices,results,counts=run(frames)
    if choices.empty:
        raise ValueError('Uygun karar yok')
    args.output.mkdir(parents=True,exist_ok=True)
    choices.to_csv(args.output/'kararlar.csv',index=False)
    results.to_csv(args.output/'sonuclar.csv',index=False)
    manifest={'schema':'weekend-price-questions-v1','symbols':symbols,'questions':QUESTIONS,
              'first':choices.week.min(),'last':choices.week.max(),'weeks':choices.week.nunique(),
              'symbol_weeks':len(choices),'measurable':int(results.measurable.sum()),'counts':dict(counts),
              'thresholds':{'turning_point_pct':5,'extreme_percentile':80,'tight_range_ratio':.75,
                            'wide_range_ratio':1.5,'gap_pct':1,'high_volume_ratio':1.5,
                            'low_volume_ratio':.65,'direction_return_pct':3,'small_change_pct':2},
              'limitations':['exploratory pre-studied archive','current universe survivor bias',
                             'daily bars do not establish intrabar order', 'no live execution or trading']}
    (args.output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=='__main__':
    main()
