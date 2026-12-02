"""Günlük piyasa yorumu için tamamlanmış OHLCV barlarından teknik özet üretimi.

XU100, BIST seans takvimiyle; XAUUSD/XAGUSD ise 24 saatlik piyasa mantığıyla
filtrelenir. Metal serilerinde BIST kapanış kuralı özellikle kullanılmaz.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

import pandas as pd

from config import PROVIDER_SYMBOL_FALLBACK, PROVIDER_SYMBOL_MAP

ISTANBUL = "Europe/Istanbul"
MARKET_SYMBOLS = ("XAUUSD", "XAGUSD", "XU100")
_METALS = frozenset({"XAUUSD", "XAGUSD"})


def _as_istanbul(value: Any) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        return stamp.tz_localize(ISTANBUL)
    return stamp.tz_convert(ISTANBUL)


def _clean_ohlcv(frame: pd.DataFrame | None) -> pd.DataFrame:
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame()
    out = frame.copy()
    if not isinstance(out.index, pd.DatetimeIndex):
        try:
            out.index = pd.to_datetime(out.index, utc=True)
        except (TypeError, ValueError, OverflowError):
            return pd.DataFrame()
    if out.index.tz is None:
        out.index = out.index.tz_localize(ISTANBUL)
    else:
        out.index = out.index.tz_convert(ISTANBUL)
    out.columns = [str(column).strip().lower() for column in out.columns]
    required = ("open", "high", "low", "close")
    if any(column not in out.columns for column in required):
        return pd.DataFrame()
    if "volume" not in out.columns:
        out["volume"] = 0.0
    for column in (*required, "volume"):
        out[column] = pd.to_numeric(out[column], errors="coerce")
    out = out.loc[~out.index.isna()].sort_index()
    out = out.loc[~out.index.duplicated(keep="last")].copy()
    valid = (
        out.loc[:, required].notna().all(axis=1)
        & out["volume"].notna()
        & (out.loc[:, required] > 0).all(axis=1)
        & (out["volume"] >= 0)
        & (out["high"] >= out[["open", "close", "low"]].max(axis=1))
        & (out["low"] <= out[["open", "close", "high"]].min(axis=1))
    )
    return out.loc[valid, [*required, "volume"]].copy()


def _completed_daily(frame: pd.DataFrame, symbol: str, cutoff: pd.Timestamp) -> pd.DataFrame:
    if frame.empty:
        return frame
    if symbol == "XU100":
        from data import tamamlanmis_mumlar

        return tamamlanmis_mumlar(frame, "1d", now=cutoff.to_pydatetime()).copy()
    # Yahoo günlük metal etiketleri seansın başlangıç/takvim tarihini gösterebilir.
    # Rapor tarihi içindeki barı, 24 saatlik seans tamamlandı varsayımı yapmadan dışarıda bırak.
    return frame.loc[frame.index.date < cutoff.date()].copy()


def _completed_hourly(frame: pd.DataFrame, symbol: str, cutoff: pd.Timestamp) -> pd.DataFrame:
    if frame.empty:
        return frame
    if symbol == "XU100":
        from data import tamamlanmis_mumlar

        return tamamlanmis_mumlar(frame, "1h", now=cutoff.to_pydatetime()).copy()
    # Metal barlarında etiket başlangıç zamanı kabul edilir. +1 saat sınırını
    # aşan barlar kullanılmaz; bilinmeyen etiket sözleşmesinde bu kural temkinlidir.
    completed_at = frame.index + pd.Timedelta(hours=1)
    return frame.loc[completed_at <= cutoff].copy()


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _percent(current: Any, reference: Any) -> float | None:
    a, b = _finite(current), _finite(reference)
    if a is None or b is None or b == 0:
        return None
    return (a / b - 1.0) * 100.0


def _ratio_percent(numerator: Any, denominator: Any) -> float | None:
    a, b = _finite(numerator), _finite(denominator)
    if a is None or b is None or b == 0:
        return None
    return a / b * 100.0


def _provider_metadata(
    frame: pd.DataFrame | None,
    supplied: Mapping[str, Any] | None,
) -> dict[str, Any]:
    meta = dict(supplied) if isinstance(supplied, Mapping) else {}
    attrs = getattr(frame, "attrs", {}) if frame is not None else {}
    if isinstance(attrs, Mapping):
        for key, attr_name in (
            ("provider", "veri_kaynagi"),
            ("provider_symbol", "provider_symbol"),
            ("fallback", "provider_fallback"),
        ):
            if meta.get(key) is None and attrs.get(attr_name) is not None:
                meta[key] = attrs.get(attr_name)
    meta["provider"] = str(meta.get("provider") or "bilinmiyor")
    meta["provider_symbol"] = str(meta.get("provider_symbol") or "bilinmiyor")
    meta["fallback"] = bool(meta.get("fallback", False))
    return meta


def _bar_dict(timestamp: pd.Timestamp, row: pd.Series) -> dict[str, Any]:
    return {
        "timestamp": timestamp.isoformat(),
        "open": _finite(row.get("open")),
        "high": _finite(row.get("high")),
        "low": _finite(row.get("low")),
        "close": _finite(row.get("close")),
        "volume": _finite(row.get("volume")),
    }


def _indicators(daily: pd.DataFrame) -> dict[str, Any]:
    if daily.empty:
        return {}
    close = daily["close"].astype(float)
    high = daily["high"].astype(float)
    low = daily["low"].astype(float)
    last_close = float(close.iloc[-1])
    previous_close = float(close.iloc[-2]) if len(close) >= 2 else None

    ema20_series = close.ewm(span=20, adjust=False, min_periods=20).mean()
    ema50_series = close.ewm(span=50, adjust=False, min_periods=50).mean()
    ema20 = _finite(ema20_series.iloc[-1]) if ema20_series.notna().any() else None
    ema50 = _finite(ema50_series.iloc[-1]) if ema50_series.notna().any() else None

    delta = close.diff()
    gains = delta.clip(lower=0.0)
    losses = -delta.clip(upper=0.0)
    avg_gain = gains.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    avg_loss = losses.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rsi14 = None
    if avg_gain.notna().any() and pd.notna(avg_gain.iloc[-1]) and pd.notna(avg_loss.iloc[-1]):
        gain, loss = float(avg_gain.iloc[-1]), float(avg_loss.iloc[-1])
        rsi14 = 100.0 if loss == 0 and gain > 0 else (50.0 if loss == 0 else 100.0 - 100.0 / (1 + gain / loss))

    previous = close.shift(1)
    true_range = pd.concat(
        [high - low, (high - previous).abs(), (low - previous).abs()], axis=1
    ).max(axis=1)
    atr14_series = true_range.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    atr14 = _finite(atr14_series.iloc[-1]) if atr14_series.notna().any() else None

    last20 = daily.tail(20)
    range_high = _finite(last20["high"].max())
    range_low = _finite(last20["low"].min())
    range_position = None
    if range_high is not None and range_low is not None and range_high > range_low:
        range_position = (last_close - range_low) / (range_high - range_low) * 100.0

    volume_ratio = None
    volume = daily["volume"].astype(float)
    if len(volume) >= 2:
        baseline = volume.iloc[-21:-1] if len(volume) >= 21 else volume.iloc[:-1]
        median_volume = _finite(baseline[baseline > 0].median()) if (baseline > 0).any() else None
        last_volume = _finite(volume.iloc[-1])
        if median_volume and median_volume > 0 and last_volume is not None and last_volume > 0:
            volume_ratio = last_volume / median_volume

    return {
        "last_daily_change_pct": _percent(last_close, previous_close),
        "five_session_change_pct": _percent(close.iloc[-1], close.iloc[-6]) if len(close) >= 6 else None,
        "twenty_session_change_pct": _percent(close.iloc[-1], close.iloc[-21]) if len(close) >= 21 else None,
        "ema20": ema20,
        "ema50": ema50,
        "close_vs_ema20_pct": _percent(last_close, ema20),
        "close_vs_ema50_pct": _percent(last_close, ema50),
        "ema20_vs_ema50_pct": _percent(ema20, ema50),
        "rsi14": rsi14,
        "atr14": atr14,
        "atr14_pct": _ratio_percent(atr14, last_close),
        "twenty_session_high": range_high,
        "twenty_session_low": range_low,
        "position_in_20_session_range_pct": range_position,
        "volume_vs_prior_median": volume_ratio,
    }


def _configured_series_note(symbol: str) -> str:
    primary = str(PROVIDER_SYMBOL_MAP.get(symbol) or symbol)
    fallback = PROVIDER_SYMBOL_FALLBACK.get(symbol)
    return f"beklenen eşleme {primary}" + (f"; yedek {fallback}" if fallback else "")


def build_market_snapshot(
    symbol: str,
    daily_frame: pd.DataFrame | None,
    hourly_frame: pd.DataFrame | None,
    *,
    as_of: Any,
    provider_info: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Tek sembol için yalnız tamamlanmış barlarla kullanılabilir piyasa paketi üret."""
    sym = str(symbol or "").strip().upper()
    if sym not in MARKET_SYMBOLS:
        raise ValueError(f"Desteklenmeyen piyasa sembolü: {sym}")
    cutoff = _as_istanbul(as_of)
    daily_raw = _clean_ohlcv(daily_frame)
    hourly_raw = _clean_ohlcv(hourly_frame)
    daily = _completed_daily(daily_raw, sym, cutoff)
    hourly = _completed_hourly(hourly_raw, sym, cutoff)

    info = provider_info if isinstance(provider_info, Mapping) else {}
    daily_source = _provider_metadata(daily_frame, info.get("daily"))
    hourly_source = _provider_metadata(hourly_frame, info.get("hourly"))
    d_ticker, h_ticker = daily_source["provider_symbol"], hourly_source["provider_symbol"]
    same_series: bool | None = None
    if d_ticker != "bilinmiyor" and h_ticker != "bilinmiyor":
        same_series = d_ticker == h_ticker

    warnings: list[str] = []
    if len(daily) < 2:
        warnings.append("Günlük değişim ve kısa trend için en az iki tamamlanmış günlük mum yok.")
    if daily.empty:
        warnings.append("Tamamlanmış günlük mum bulunamadı; yalnız saatlik kesit varsa ayrı gösterilir.")
    if daily_raw.empty:
        warnings.append("Günlük veri kaynağı boş veya geçersiz.")
    if hourly_raw.empty:
        warnings.append("Saatlik veri kaynağı boş veya geçersiz.")
    if same_series is False:
        warnings.append(
            "Günlük ve saatlik veri farklı sağlayıcı sembollerinden geldi; aralarındaki yüzde değişim birleştirilmedi."
        )
    elif same_series is None and not hourly.empty:
        warnings.append("Günlük/saatlik sağlayıcı sembolü eşleşmesi doğrulanamadı; çapraz yüzde değişim hesaplanmadı.")

    last_daily = None
    if not daily.empty:
        last_ts = pd.Timestamp(daily.index[-1])
        last_daily = _bar_dict(last_ts, daily.iloc[-1])
        last_daily["session_label"] = last_ts.date().isoformat()
    last_hourly = None
    if not hourly.empty:
        last_ts = pd.Timestamp(hourly.index[-1])
        last_hourly = _bar_dict(last_ts, hourly.iloc[-1])
        completed_at = last_ts + pd.Timedelta(hours=1)
        last_hourly["completed_at"] = completed_at.isoformat()
        if same_series is True and last_daily is not None and last_ts.date() > pd.Timestamp(daily.index[-1]).date():
            last_hourly["change_vs_last_daily_close_pct"] = _percent(
                last_hourly.get("close"), last_daily.get("close")
            )
        else:
            last_hourly["change_vs_last_daily_close_pct"] = None

    daily_count = len(daily)
    if daily_count:
        age_days = max(0, (cutoff.date() - pd.Timestamp(daily.index[-1]).date()).days)
        if age_days > 4:
            warnings.append(f"Son tamamlanmış günlük bar {age_days} takvim günü eski; tatil/sağlayıcı gecikmesi olabilir.")
    else:
        age_days = None

    if sym in _METALS:
        if sym == "XAUUSD":
            unit = "USD / troy ons"
            label = "Ons altın"
        else:
            unit = "USD / troy ons"
            label = "Ons gümüş"
        daily_basis = (
            "24 saatlik metal piyasası: rapor gününün günlük barı henüz kapanmış varsayılmadı; "
            "günlük göstergeler son önceki takvim gününe, gün içi kesit son tamamlanmış 1 saatlik bara dayanır."
        )
    else:
        unit = "XU100 endeks puanı"
        label = "BIST 100"
        daily_basis = "XU100 günlük barı BIST seans kapanış kuralı tamamlandıktan sonra kullanılır."

    daily_meta = {
        **daily_source,
        "configured_candidates": _configured_series_note(sym),
        "last_completed_bar": last_daily.get("timestamp") if last_daily else None,
        "closed_bar_count": daily_count,
        "calendar_age_days": age_days,
    }
    hourly_meta = {
        **hourly_source,
        "last_completed_bar_start": last_hourly.get("timestamp") if last_hourly else None,
        "last_completed_at": last_hourly.get("completed_at") if last_hourly else None,
        "closed_bar_count": len(hourly),
    }
    if daily.empty and hourly.empty:
        status = "unavailable"
    else:
        status = "available"

    return {
        "symbol": sym,
        "label": label,
        "unit": unit,
        "status": status,
        "as_of": cutoff.isoformat(),
        "daily_basis": daily_basis,
        "same_provider_series": same_series,
        "sources": {"daily": daily_meta, "hourly": hourly_meta},
        "last_completed_daily": last_daily,
        "last_completed_hourly": last_hourly,
        "recent_daily_candles": [
            _bar_dict(pd.Timestamp(ts), row) for ts, row in daily.tail(5).iterrows()
        ],
        "recent_hourly_candles": [
            _bar_dict(pd.Timestamp(ts), row) for ts, row in hourly.tail(3).iterrows()
        ],
        "indicators": _indicators(daily),
        "data_quality": {
            "daily_closed_bar_count": daily_count,
            "hourly_closed_bar_count": len(hourly),
            "warnings": warnings,
        },
    }


def build_market_snapshots(
    daily_frames: Mapping[str, pd.DataFrame | None],
    hourly_frames: Mapping[str, pd.DataFrame | None],
    *,
    as_of: Any,
    provider_info: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Üç hedef piyasa için aynı kesim zamanında snapshot üret."""
    sources = provider_info if isinstance(provider_info, Mapping) else {}
    return {
        symbol: build_market_snapshot(
            symbol,
            (daily_frames or {}).get(symbol),
            (hourly_frames or {}).get(symbol),
            as_of=as_of,
            provider_info=sources.get(symbol),
        )
        for symbol in MARKET_SYMBOLS
    }
