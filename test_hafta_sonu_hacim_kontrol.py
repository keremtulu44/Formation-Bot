import pandas as pd
from research import hafta_sonu_hacim_kontrol as check


def test_first_candle_classification_and_partial_boundaries(monkeypatch):
    daily_dates = pd.to_datetime(['2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05', '2026-11-06']).tz_localize('Europe/Istanbul')
    hourly_dates = pd.to_datetime(['2026-11-02 09:30', '2026-11-03 09:30',
                                   '2026-11-04 10:30', '2026-11-05 09:30',
                                   '2026-11-06 09:30']).tz_localize('Europe/Istanbul')
    daily = pd.DataFrame({'volume': [100] * 5}, index=daily_dates)
    hourly = pd.DataFrame({'volume': [0, 0, 100, 55, 0]}, index=hourly_dates)
    monkeypatch.setattr(check, 'closed_archive', lambda _s, tf, _n: daily if tf == '1d' else hourly)
    r = check.inspect_symbol('AAA')
    assert r['sessions'] == 3
    assert (r['missing_0930'], r['zero_volume_0930'], r['positive_volume_0930']) == (1, 1, 1)
