"""Hafta sonu mesaj fikirleri için günlük, nedensel ve çevrimdışı pilot.

Bu bir canlı motor/alarm paritesi veya işlem stratejisi değildir. Seçim, son
seans kapanışındaki 61 günlük OHLCV ile yapılır; sonraki 5 seans yalnız sonuç
ölçümünde kullanılır. Çıktılar araştırma içindir, Telegram'a gönderilmez.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from bist_calendar import SessionStatus, bist_session_for
from config import ACTIVE_STOCKS, sembol_turu
from research import arsiv

METHODS = ("sikisma", "hacim", "direnc", "goreli_guc",
           "destek", "goreli_zayiflik", "genisleme", "hacim_kuruma")
LOOKBACK = 61
HORIZON = 5
TOP = 3


def features(frame: pd.DataFrame) -> dict | None:
    """Sadece karar anında mevcut barları kabul eder; sıralama puanı yön değildir."""
    if len(frame) != LOOKBACK:
        return None
    a = frame[["open", "high", "low", "close", "volume"]].to_numpy(dtype=float)
    if not np.isfinite(a).all() or (a[:, :4] <= 0).any() or (a[:, 4] <= 0).any():
        return None
    o, h, l, c, v = a.T
    if ((h < np.maximum(o, c)) | (l > np.minimum(o, c)) | (h < l)).any():
        return None
    # Ham seride büyük ölçek kırılması: kurumsal işlem doğrulanamadığından dışla.
    if (np.abs(c[1:] / c[:-1] - 1) > .30).any():
        return None
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    atr = float(tr[-14:].mean())
    prior_volume = float(v[-21:-1].mean())
    high20 = float(h[-21:-1].max())
    low20 = float(l[-21:-1].min())
    if atr <= 0 or prior_volume <= 0 or high20 <= 0:
        return None
    # Sıkışma: son 5 günlük aralık, önceki 55 seansın tipik 5 günlük aralığına göre.
    ranges = np.array([h[i-4:i+1].max() / l[i-4:i+1].min() - 1 for i in range(4, 56)])
    recent_range = h[-5:].max() / l[-5:].min() - 1
    if np.median(ranges) <= 0:
        return None
    return {
        "close": float(c[-1]), "atr": atr,
        "sikisma": -float(recent_range / np.median(ranges)),
        "hacim": float(v[-1] / prior_volume),
        # Negatif mutlak mesafe: daha yakın olan üst sırada; direnç kırılımı iddiası değil.
        "direnc": -abs(float(c[-1] / high20 - 1)),
        # Kesit aynı olduğundan 20 seanslık getiri sıralaması, evren medyanına göre sıralamayla aynı.
        "goreli_guc": float(c[-1] / c[-21] - 1),
        "destek": -abs(float(c[-1] / low20 - 1)),
        "goreli_zayiflik": -float(c[-1] / c[-21] - 1),
        "genisleme": float(recent_range / np.median(ranges)),
        "hacim_kuruma": -float(v[-1] / prior_volume),
        "high20": high20, "low20": low20,
    }


def outcome(anchor: dict, forward: pd.DataFrame) -> dict | None:
    if len(forward) != HORIZON:
        return None
    x = forward[["open", "high", "low", "close", "volume"]].to_numpy(dtype=float)
    if not np.isfinite(x).all() or (x[:, :4] <= 0).any() or (x[:, 4] <= 0).any():
        return None
    o, h, l, c, _ = x.T
    if ((h < np.maximum(o, c)) | (l > np.minimum(o, c)) | (h < l)).any():
        return None
    if (np.abs(np.r_[c[0] / anchor["close"], c[1:] / c[:-1]] - 1) > .30).any():
        return None
    up = (h.max() - anchor["close"]) / anchor["atr"]
    down = (anchor["close"] - l.min()) / anchor["atr"]
    # Fiyatların hiç referansa dönmemesi durumunda yönlü uzanım negatif olabilir;
    # gerçekleşmiş uzanımın tabanı sıfırdır.
    first_barrier = "hicbiri"
    for high, low in zip(h, l):
        upper = high >= anchor["close"] + anchor["atr"]
        lower = low <= anchor["close"] - anchor["atr"]
        if upper or lower:
            first_barrier = "ayni_mum" if upper and lower else "yukari" if upper else "asagi"
            break
    return {"first_barrier": first_barrier, "up_atr": max(0., up), "down_atr": max(0., down),
            "close_pct": 100 * (c[-1] / anchor["close"] - 1),
            "move_1atr": bool(max(up, down) >= 1),
            "both_1atr": bool(up >= 1 and down >= 1)}


def run(frames: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame, Counter]:
    """Eksik tarihleri doldurmaz; seçim anında gelecek sonuç erişilebilirliğine bakmaz."""
    all_dates = sorted({d for frame in frames.values() for d in frame.index})
    if not all_dates:
        return pd.DataFrame(), pd.DataFrame(), Counter()
    start, end = all_dates[0], all_dates[-1]
    sessions = []
    day = start
    while day <= end:
        status = bist_session_for(day).status
        if status is SessionStatus.UNKNOWN:
            raise ValueError(f"Takvim bilinmiyor: {day}")
        if status is SessionStatus.TRADING:
            sessions.append(day)
        day += timedelta(days=1)
    # Ek güvenlik: kullanılabilir kümenin en son günü de dışarıda tutulur.
    sessions = [d for d in sessions if d < end]
    counts = Counter()
    chosen, bases = [], []
    for i in range(LOOKBACK - 1, len(sessions) - HORIZON):
        anchor_day = sessions[i]
        # Gerçek haftanın son seansı (cuma tatilse perşembe). Takvimden onaylı.
        if sessions[i + 1].isocalendar()[:2] == anchor_day.isocalendar()[:2]:
            continue
        history_dates = sessions[i - LOOKBACK + 1:i + 1]
        future_dates = sessions[i + 1:i + HORIZON + 1]
        candidates = []
        for symbol, frame in frames.items():
            if not set(history_dates).issubset(frame.index):
                counts["history_missing"] += 1
                continue
            feat = features(frame.loc[history_dates])
            if feat is None:
                counts["history_invalid"] += 1
                continue
            candidates.append((symbol, feat))
        if len(candidates) < TOP:
            counts["week_insufficient"] += 1
            continue
        counts["weeks"] += 1
        results = {}
        for symbol, feat in candidates:
            frame = frames[symbol]
            value = outcome(feat, frame.loc[future_dates]) if set(future_dates).issubset(frame.index) else None
            if value is None:
                counts["outcome_censored"] += 1
            results[symbol] = value
            if value is not None:
                bases.append({"week": str(anchor_day), "symbol": symbol, **value})
        for method in METHODS:
            for rank, (symbol, feat) in enumerate(sorted(candidates, key=lambda x: (-x[1][method], x[0]))[:TOP], 1):
                value = results[symbol]
                row = {"week": str(anchor_day), "method": method, "rank": rank,
                       "symbol": symbol, "eligible": len(candidates), **feat,
                       "measurable": value is not None}
                if value is not None:
                    row.update(value)
                chosen.append(row)
    return pd.DataFrame(chosen), pd.DataFrame(bases), counts


def load_frames(root: Path, symbols: list[str]) -> tuple[dict, list]:
    frames, rejected = {}, []
    for symbol in symbols:
        path = root / f"{symbol}_1d.csv.gz"
        if not path.exists():
            rejected.append(f"{symbol}: dosya yok")
            continue
        try:
            df = pd.read_csv(path)
            ts = pd.to_datetime(df.pop("bar_time"), utc=True).dt.tz_convert("Europe/Istanbul")
            df.index = pd.Index(ts.dt.date, name="day")
            if df.index.has_duplicates or not df.index.is_monotonic_increasing:
                raise ValueError("tekrar/sırasız gün")
            if not {"open", "high", "low", "close", "volume"}.issubset(df.columns):
                raise ValueError("eksik OHLCV")
            # Her dosyanın son günü arşiv alınırken tamamlanmamış olabilir;
            # farklı tarihte biten dosyalarda da aynı kuralı uygula.
            frames[symbol] = df.iloc[:-1].copy()
        except (ValueError, KeyError, OSError) as exc:
            rejected.append(f"{symbol}: {exc}")
    return frames, rejected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, default=arsiv.arsiv_koku())
    parser.add_argument("--output", type=Path, default=Path("var/hafta_sonu_replay"))
    args = parser.parse_args()
    # Yalnız mevcut aktif hisse sembollerinin arşiv kesişimi; bugünkü evren geçmişte bilinmiyordu.
    symbols = sorted(s for s in set(ACTIVE_STOCKS) & set(arsiv.arsiv_sembolleri(args.archive, native_only=False))
                     if sembol_turu(s) == "hisse")
    frames, rejected = load_frames(args.archive, symbols)
    chosen, base, counts = run(frames)
    args.output.mkdir(parents=True, exist_ok=True)
    chosen.to_csv(args.output / "secimler.csv", index=False)
    base.to_csv(args.output / "taban.csv", index=False)
    print(f"sembol={len(frames)} reddedilen={rejected} sayaç={dict(counts)}")
    if chosen.empty or base.empty:
        print("Ölçülebilir seçim yok")
        return
    good = chosen[chosen.measurable].copy()
    print(f"haftalar={chosen.week.min()}..{chosen.week.max()} seçilen={len(chosen)} ölçülen={len(good)}")
    for name, group in good.groupby("method"):
        print(f"{name}: n={len(group)} 1ATR={group.move_1atr.mean():.3f} iki_yon={group.both_1atr.mean():.3f} kapanış%={group.close_pct.median():+.2f} yukarıATR={group.up_atr.median():.2f} aşağıATR={group.down_atr.median():.2f}")
    print(f"taban: n={len(base)} 1ATR={base.move_1atr.mean():.3f} iki_yon={base.both_1atr.mean():.3f} kapanış%={base.close_pct.median():+.2f}")


if __name__ == "__main__":
    main()
