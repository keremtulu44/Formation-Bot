"""Session-aware fetch validation. A nonempty HTTP response is not fresh data.

No network, no synthetic candles, and no fixed wall-clock age across weekends.
Only explicit live callers opt in; historical/research fetches stay unchanged.
"""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

import config


def hourly_fetch_validator(symbol, observed_at):
    """Freeze the expected close once per request, allowing provider publication lag."""
    if config.sembol_turu(symbol) == "makro":
        return None
    from bist_calendar import SessionStatus, bist_session_for
    from data import beklenen_son_kapanis_ani, mum_kapanis_anlari, seans_sonu_saati

    observed = pd.Timestamp(observed_at)
    observed = (observed.tz_localize(config.ISTANBUL_TZ) if observed.tzinfo is None
                else observed.tz_convert(config.ISTANBUL_TZ))
    # During the configured publication grace, the previous close is still valid.
    cutoff = observed - timedelta(minutes=config.SCAN_DELAY_AFTER_CLOSE_MIN)
    session = bist_session_for(observed.to_pydatetime())
    expected = (None if session.status is SessionStatus.UNKNOWN else
                beklenen_son_kapanis_ani("1h", cutoff.to_pydatetime()))

    def validate(frame):
        if expected is None:
            return False, "XIST beklenen kapanış doğrulanamadı"
        if not isinstance(frame, pd.DataFrame) or frame.empty or not isinstance(frame.index, pd.DatetimeIndex):
            return False, "geçersiz saatlik veri"
        index = frame.index
        index = (index.tz_localize(config.ISTANBUL_TZ) if index.tz is None
                 else index.tz_convert(config.ISTANBUL_TZ))
        required = expected
        # Yahoo :30 and native TV :00 are different hourly grids. Never demand
        # a nonexistent :30 candle from a consistently whole-hour provider.
        if set(index.minute) == {0}:
            required = expected.floor("h")
            if expected.date() == cutoff.date():
                end = seans_sonu_saati(cutoff.to_pydatetime())
                session_end = cutoff.normalize() + pd.Timedelta(hours=end.hour, minutes=end.minute)
                required = min(cutoff.floor("h"), session_end)
            if required.date() == observed.date() and required.hour < 11:
                required = beklenen_son_kapanis_ani(
                    "1h", observed.normalize().to_pydatetime())
        if required is None:
            return False, "XIST beklenen kapanış doğrulanamadı"
        closes = mum_kapanis_anlari(index, "1h")
        completed = closes[closes <= observed]
        if len(completed) == 0 or completed.max() < required:
            actual = completed.max().isoformat() if len(completed) else "yok"
            # Classified as transient: one bounded retry, not an infinite backfill.
            return False, f"veri gecikmesi: beklenen kapanış {required.isoformat()}, gelen {actual}"
        return True, ""

    return validate


def missing_intraday_hourly_labels(frame, observed_at):
    """Find proven interior gaps on one hourly grid, not overnight gaps."""
    if frame is None or not isinstance(frame.index, pd.DatetimeIndex):
        return pd.DatetimeIndex([])
    from bist_calendar import SessionStatus, bist_session_for

    index = frame.index.dropna().unique().sort_values()
    index = (index.tz_localize(config.ISTANBUL_TZ) if index.tz is None
             else index.tz_convert(config.ISTANBUL_TZ))
    observed = pd.Timestamp(observed_at)
    observed = (observed.tz_localize(config.ISTANBUL_TZ) if observed.tzinfo is None
                else observed.tz_convert(config.ISTANBUL_TZ))
    index = index[(index <= observed) & (index >= observed - pd.Timedelta(days=config.FULL_1H_FETCH_WINDOW_DAYS))]
    if len(set(index.minute)) != 1 or index[0].minute not in (0, 30):
        return index[:0]
    gaps = []
    hour = pd.Timedelta(hours=1)
    for left, right in zip(index[:-1], index[1:]):
        if left.date() != right.date() or right - left <= hour:
            continue
        session = bist_session_for(left.to_pydatetime())
        if session.status is not SessionStatus.TRADING or not (session.open_time <= left.time() < right.time() < session.close_time):
            continue
        gaps.extend(pd.date_range(left + hour, right, freq=hour, inclusive="left"))
    return pd.DatetimeIndex(gaps, tz=index.tz)


def alarm_intraday_coverage(symbol, frame, as_of):
    """Count missing closed hourly inputs and affected derived candles in one session.

    This is a coverage check, not a price-data repair. An aggregate made from
    even one missing component is incomplete, including if no aggregate exists.
    """
    from bist_calendar import SessionStatus, bist_session_for
    from data import mum_kapanis_anlari, seans_sonu_saati
    from data.replay import _seans_bar_deseni

    if config.sembol_turu(symbol) == "makro":
        return None
    if not isinstance(frame, pd.DataFrame) or not isinstance(frame.index, pd.DatetimeIndex):
        return None
    cutoff = pd.Timestamp(as_of)
    if pd.isna(cutoff):
        return None
    cutoff = (cutoff.tz_localize(config.ISTANBUL_TZ) if cutoff.tzinfo is None
              else cutoff.tz_convert(config.ISTANBUL_TZ))
    index = frame.index.dropna()
    index = (index.tz_localize(config.ISTANBUL_TZ) if index.tz is None
             else index.tz_convert(config.ISTANBUL_TZ))
    index = index[index <= cutoff]
    for back in range(14):
        day = cutoff.normalize() - pd.Timedelta(days=back)
        session = bist_session_for(day.date())
        if session.status is SessionStatus.UNKNOWN:
            return None
        if session.status is not SessionStatus.TRADING:
            continue
        end = seans_sonu_saati(day.date())
        end_at = day + pd.Timedelta(hours=end.hour, minutes=end.minute)
        observed = index[(index.normalize() == day) & (index < end_at)]
        minutes = set((observed if len(observed) else index[-20:]).minute)
        if minutes not in ({0}, {30}):
            return None
        # Same native whole-hour phase supported by the fetch validator.
        starts = [day + pd.Timedelta(hours=h, minutes=m) for h, m in _seans_bar_deseni("1h")]
        if minutes == {0}:
            starts = [stamp.ceil("h") for stamp in starts]
        hourly = pd.DatetimeIndex([stamp for stamp in starts if stamp < end_at])
        if hourly.empty:
            continue
        closed = hourly[mum_kapanis_anlari(hourly, "1h") <= cutoff]
        if closed.empty:
            continue
        missing = closed.difference(observed)
        counts = {"1h": len(missing)}
        for tf in ("2h", "4h"):
            buckets = pd.DatetimeIndex([day + pd.Timedelta(hours=h, minutes=m)
                                        for h, m in _seans_bar_deseni(tf)])
            buckets = buckets[buckets < end_at]
            closed_buckets = buckets[mum_kapanis_anlari(buckets, tf) <= cutoff]
            touched = {buckets[int(buckets.searchsorted(stamp, side="right")) - 1]
                       for stamp in missing}
            counts[tf] = len(set(closed_buckets) & touched)
        return {"session": day.strftime("%d.%m.%Y"), "counts": counts}
    return None
