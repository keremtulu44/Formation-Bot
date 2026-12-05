import pandas as pd
import pytest
from research.hafta_sonu_hazirlik import raw_quality


def test_raw_quality_does_not_hide_duplicates_or_bad_ohlcv():
    frame = pd.DataFrame({'bar_time': ['2025-01-02T00:00Z', '2025-01-02T00:00Z'],
                          'open': [10., 10.], 'high': [11., 9.], 'low': [9., 9.],
                          'close': [10., 10.], 'volume': [0., 100.]})
    result = raw_quality(frame)
    assert result['duplicate_timestamps'] == 1
    assert result['invalid_ohlcv'] == 1
    assert result['zero_volume'] == 1


def test_raw_quality_rejects_unparseable_timestamps():
    frame = pd.DataFrame({'bar_time': ['not-a-time'], 'open': [10.], 'high': [11.],
                          'low': [9.], 'close': [10.], 'volume': [100.]})
    with pytest.raises(ValueError, match='zaman'):
        raw_quality(frame)
