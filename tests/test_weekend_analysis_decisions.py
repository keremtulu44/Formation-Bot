from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import pytest
from research.alarm_recall_study import closed_archive
from weekend_analysis.decisions import _validated_frame, build_pair


TZ=ZoneInfo('Europe/Istanbul')


def test_actual_domain_packet_is_causal():
    frames={s:closed_archive(s,'1d',480) for s in ('THYAO','PGSUS')}
    cutoff=datetime(2026,11,6,19,tzinfo=TZ)
    packet=build_pair(frames,['THYAO','PGSUS'],as_of=cutoff)
    assert packet['as_of']=='2026-11-06'
    assert 'choch_yukari' in packet['stocks'][0]['domain_flags']
    mutated={s:f.copy() for s,f in frames.items()}
    for frame in mutated.values():
        future=frame.index.tz_convert('Europe/Istanbul').date > cutoff.date()
        frame.loc[future,['open','high','low','close']] *= 2
    assert build_pair(mutated,['THYAO','PGSUS'],as_of=cutoff)==packet


def test_reject_stale_and_incomplete():
    f=closed_archive('THYAO','1d',480)
    with pytest.raises(ValueError,match='bayat'):
        _validated_frame(f,datetime(2026,11,21,20,tzinfo=TZ))
    with pytest.raises(ValueError):
        _validated_frame(f.iloc[:-1].iloc[-20:],datetime(2026,11,6,20,tzinfo=TZ))
    with pytest.raises(ValueError,match='saat dilimli'):
        build_pair({'THYAO':f,'PGSUS':f},['THYAO','PGSUS'],as_of=datetime(2026,11,6,20))
