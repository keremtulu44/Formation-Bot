"""Günlük nedensel Stabil ve formasyon görünümünü hafta sonu kararlarına bağla.

Araştırma kapsamı 1d'dir. Gerçek alarm, canlı ekran/teslim veya native 4h paritesi değildir.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import pandas as pd

from domain_engines.stabil import (build_daily_support_observations,
                                   build_support_lifecycle_timeline, prepare_causal_ohlcv)
from research.alarm_recall_study import closed_archive
from research.causal_alarm_replay import formation_snapshots
from research.stabil_resistance_replay import reverse_ohlc
from research.hafta_sonu_replay import features
from research.hafta_sonu_domain_kopru import sha


STATES = ('KIRILIM_ADAYI', 'KIRILIM_TEYITLI', 'BASARISIZ_KIRILIM', 'RETEST_BASARILI',
          'RETEST_BEKLENIYOR', 'OLGUNLASIYOR')


def process_symbol(symbol: str, native: pd.DataFrame):
    clean, err = prepare_causal_ohlcv(native, symbol=symbol, timeframe='1d')
    if err or len(clean) != len(native):
        raise ValueError(f'{symbol}: günlük Stabil veri dönüşümü: {err}, {len(clean)}/{len(native)}')
    support = build_daily_support_observations(clean)
    resistance = build_daily_support_observations(reverse_ohlc(clean))
    cut = len(clean) * 3 // 4
    if support[:cut] != build_daily_support_observations(clean.iloc[:cut]):
        raise ValueError(f'{symbol}: destek önek farkı')
    if resistance[:cut] != build_daily_support_observations(reverse_ohlc(clean.iloc[:cut])):
        raise ValueError(f'{symbol}: direnç önek farkı')
    timeline = build_support_lifecycle_timeline(support, include_prefix_events=False)
    lifecycle_events = timeline[-1].events if timeline else ()
    forms = formation_snapshots(symbol, '1d', native)
    prefix = formation_snapshots(symbol, '1d', native.iloc[:cut])
    if {i:v for i,v in forms.items() if i < cut} != prefix:
        raise ValueError(f'{symbol}: formasyon önek farkı')
    dates = [pd.Timestamp(t).date() for t in clean.timestamp]
    daily = {day: i for i, day in enumerate(dates)}
    if len(daily) != len(native):
        raise ValueError(f'{symbol}: günlük indeks tekrarı')
    # Olaylar yalnız ilk gözlendikleri tarih ve kimliğe göre sayılır.
    tested_by_day = defaultdict(list)
    touch_counter = defaultdict(int)
    first_known_identity = next((s.support_identity for s in support if s.support_identity), None)
    date_index = {pd.Timestamp(t).date(): i for i, t in enumerate(clean.timestamp)}
    for event in lifecycle_events:
        if event.event_type.value != 'SUPPORT_TESTED':
            continue
        day = pd.Timestamp(event.available_at).date()
        idx = date_index[day]
        ident = support[idx].support_identity
        if ident is None:
            continue
        touch_counter[ident] += 1
        tested_by_day[day].append({'touch': touch_counter[ident], 'known': ident != first_known_identity})
    return clean, support, resistance, forms, daily, tested_by_day


def decisions_for_week(frame, support, resistance, forms, date_index, tests, days):
    indexes = [date_index[d] for d in days]
    if any(i <= 0 for i in indexes):
        return None
    # Desteğin önceki mumda bilinir olması ve pencere boyunca varlığı şart.
    support_eligible = all(support[i-1].support_level is not None and support[i].support_level is not None for i in indexes)
    resistance_eligible = all(resistance[i-1].support_level is not None for i in indexes)
    initial_identity = next((s.support_identity for s in support if s.support_identity), None)
    touch_eligible = support_eligible and all(support[i].support_identity != initial_identity for i in indexes)
    e04_unknown = False
    checks = {'C01': False, 'C02_1': False, 'C02_2': False, 'C02_3plus': False,
              'C03': False, 'C04_fiyat': False, 'C04_cizgi': False, 'C05': False, 'C06': False,
              'E01_aday': False, 'E01_teyit': False, 'E02': False, 'E03_basarili': False,
              'E03_bekliyor': False, 'E04_sikisma': False, 'E04_kuruma': False}
    old_breaks = []
    for i, day in zip(indexes, days):
        prev = support[i-1].support_level
        cur = support[i].support_level
        prev_close, close = float(frame.close.iloc[i-1]), float(frame.close.iloc[i])
        high, low = float(frame.high.iloc[i]), float(frame.low.iloc[i])
        if support_eligible:
            same = abs(cur-prev) < .01
            if same and prev_close < prev and close > cur:
                checks['C01'] = True
            for test in tests.get(day, []):
                if test['known']:
                    n = test['touch']
                    checks['C02_1' if n == 1 else 'C02_2' if n == 2 else 'C02_3plus'] = True
            # Önceki günlük kapanışta aşağı geçilen eski seviye, sonraki günde alttan test.
            for level in old_breaks:
                if high >= level and close < level:
                    checks['C03'] = True
            if prev_close >= prev and close < prev:
                old_breaks.append(prev)
            if prev_close <= prev and close > cur:
                if close > prev:
                    checks['C04_fiyat'] = True
                elif cur < prev:
                    checks['C04_cizgi'] = True
            if i >= 20 and all(support[j].support_level is not None
                               and abs(support[j].support_level - prev) < .01 for j in range(i-20, i)) and not same:
                checks['C06'] = True
        if resistance_eligible:
            level = -resistance[i-1].support_level
            if high >= level and close < level:
                checks['C05'] = True
        current, previous = forms.get(i), forms.get(i-1)
        if current:
            state = current['state']
            onset = previous is None or previous.get('formation_id') != current.get('formation_id') or previous.get('state') != state
            if onset:
                mapping={'KIRILIM_ADAYI':'E01_aday', 'KIRILIM_TEYITLI':'E01_teyit',
                         'BASARISIZ_KIRILIM':'E02', 'RETEST_BASARILI':'E03_basarili',
                         'RETEST_BEKLENIYOR':'E03_bekliyor'}
                if state in mapping:
                    checks[mapping[state]] = True
            if state == 'OLGUNLASIYOR':
                # O anın bitmiş barlarından bağlam: son beş, 61 barlık geçmiş.
                if i >= 60:
                    feat = features(frame.iloc[i-60:i+1])
                    if feat is None:
                        e04_unknown = True
                    if feat:
                        checks['E04_sikisma'] |= feat['genisleme'] <= .75
                        checks['E04_kuruma'] |= feat['hacim'] <= .65
    return {'support_eligible': support_eligible, 'resistance_eligible': resistance_eligible,
            'touch_eligible': touch_eligible, 'e04_unknown': e04_unknown, **checks}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--base',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        parser.error('Yeni boş çıktı dizini gerekli')
    base=pd.read_csv(args.base/'kararlar.csv')
    manifest=json.loads((args.base/'manifest.json').read_text())
    results=[]; prefix=[]
    for symbol in manifest['symbols']:
        native=closed_archive(symbol,'1d',480)
        frame,support,resistance,forms,di,tests=process_symbol(symbol,native)
        for row in base[base.symbol==symbol].itertuples(index=False):
            end=pd.Timestamp(row.week).date()
            recent=sorted([d for d in di if d <= end])[-5:]
            if len(recent)!=5 or recent[0].isoformat()!=row.window_first:
                raise ValueError(f'{symbol}/{end}: pencere eşleşmiyor')
            decision=decisions_for_week(frame,support,resistance,forms,di,tests,recent)
            if decision is None:
                continue
            results.append({'week':row.week, 'symbol':symbol, **decision})
        prefix.append(symbol)
        print(f'{len(prefix)}/{len(manifest["symbols"])} {symbol} prefix=OK',flush=True)
    args.output.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(results).to_csv(args.output/'yapi_kararlar.csv',index=False)
    info={'symbols':manifest['symbols'],'prefix_verified':prefix,'daily_only':True,
          'base_manifest_sha256':sha(args.base/'manifest.json'),
          'base_decisions_sha256':sha(args.base/'kararlar.csv'),
          'code_sha256':{p:sha(Path(p)) for p in ('research/hafta_sonu_yapi_kopru.py',
                         'research/causal_alarm_replay.py', 'domain_engines/stabil/stabil_support_lifecycle.py')},
          'rows':len(results),
          'limitations':['fixed-start 480 bars', 'observed support touches only; first identity unknown',
                         'formation state onset proxy, not live delivery', 'no intraday ordering',
                         'no cost or trade outcomes','not blind holdout']}
    (args.output/'manifest.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
    print(f"Completed {len(results)} symbol/weeks",flush=True)


if __name__=='__main__':
    main()
