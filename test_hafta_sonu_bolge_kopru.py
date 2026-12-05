import pandas as pd
from research.hafta_sonu_bolge_kopru import collect
from test_hafta_sonu_replay import _frame


def test_zone_observations_unchanged_by_future_bars():
    frame=_frame()
    frame.index=pd.DatetimeIndex(frame.index).tz_localize('Europe/Istanbul').tz_convert('UTC')
    first=collect(frame)
    changed=frame.copy()
    changed.iloc[75:, :4] *= 1.1
    second=collect(changed)
    assert first[:75]==second[:75]
    assert collect(frame.iloc[:75]) == first[:75]
