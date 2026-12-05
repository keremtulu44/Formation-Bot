"""1h arşivinde 09:30 etiketli mum ve hacmini günlük seanslarla karşılaştır.

Yalnız gözlem: sıfır hacmin nedenini belirlemez, mum eklemez/değiştirmez.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from bist_calendar import SessionStatus, bist_session_for
import config
from research.alarm_recall_study import closed_archive


def inspect_symbol(symbol: str) -> dict:
    daily = closed_archive(symbol, "1d", 0)
    hourly = closed_archive(symbol, "1h", 0).copy()
    hourly.index = hourly.index.tz_convert("Europe/Istanbul")
    if daily.empty or hourly.empty:
        raise ValueError(f"Boş günlük/saatlik seri: {symbol}")
    # Sınır günlerinde arşivin kısmi başlaması veya bitmesi yanlış 'eksik' üretmesin.
    start, end = hourly.index[0].date(), hourly.index[-1].date()
    labels = hourly[(hourly.index.hour == 9) & (hourly.index.minute == 30)]
    mapping = {ts.date(): float(vol) for ts, vol in zip(labels.index, labels.volume)}
    counts = Counter()
    for ts in daily.index.tz_convert("Europe/Istanbul"):
        day = ts.date()
        if not start < day < end:
            continue
        status = bist_session_for(day).status
        if status is SessionStatus.UNKNOWN:
            raise ValueError(f"Takvim belirsiz: {day}")
        if status is not SessionStatus.TRADING:
            continue
        counts["sessions"] += 1
        if day not in mapping:
            counts["missing_0930"] += 1
        elif mapping[day] == 0:
            counts["zero_volume_0930"] += 1
        elif mapping[day] > 0:
            counts["positive_volume_0930"] += 1
        else:
            counts["invalid_volume_0930"] += 1
    return {"symbol": symbol, **{k: counts[k] for k in
            ("sessions", "missing_0930", "zero_volume_0930", "positive_volume_0930", "invalid_volume_0930")}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=Path('var/hafta_sonu_hacim_kontrol.json'))
    args = p.parse_args()
    if args.output.exists():
        p.error('Yeni çıktı dosyası gerekli')
    symbols = sorted({s for s in config.ACTIVE_STOCKS if config.sembol_turu(s) == 'hisse'})
    records = [inspect_symbol(s) for s in symbols]
    fields = ('sessions', 'missing_0930', 'zero_volume_0930', 'positive_volume_0930', 'invalid_volume_0930')
    result = {'symbol_count': len(symbols), 'total': {k: sum(row[k] for row in records) for k in fields},
              'records': records, 'source': 'native 1h and closed 1d archives',
              'caution': 'Counts are observations, not proof of provider cause or true trading volume.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({k: result[k] for k in ('symbol_count', 'total')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
