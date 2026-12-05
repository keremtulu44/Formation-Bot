"""Son 5 seansta gerçekleşen 16 olaya yönelik hafta sonu keşif replay'i.

Gerçekleşen olaylar kapanışta seçilir; sonraki beş seans yalnız sonuçtur.
Araştırma aracıdır; gerçek sinyal, AI, emir, maliyet veya Telegram simülatörü değildir.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from bist_calendar import SessionStatus, bist_session_for
from config import ACTIVE_STOCKS, sembol_turu
from research import arsiv
from research.hafta_sonu_replay import LOOKBACK, HORIZON, features, load_frames, outcome

# Tüm eşikler keşif amaçlı, koşu öncesi sabit. Negatif/pozitif yön varsayımı yok.
METHODS = {
    "yukari_kapanis_kirilimi": "Son 5 seansta önceki 20 seansın tepesinin üstünde kapanış; son kapanış hâlâ üstünde",
    "asagi_kapanis_kirilimi": "Son 5 seansta önceki 20 seansın dibinin altında kapanış; son kapanış hâlâ altında",
    "tepe_testi_tutunamama": "Son 5 seansta önceki 20 seans tepesi görüldü, son kapanış tepenin altında",
    "dip_testi_toparlanma": "Son 5 seansta önceki 20 seans dibi görüldü, son kapanış dibin üzerinde",
    "yuksek_hacim_yukselen": "5 seans ortalama hacmi önceki 20 seansın ≥1,5 katı; 5 seans getirisi ≥%3",
    "yuksek_hacim_dusen": "5 seans ortalama hacmi önceki 20 seansın ≥1,5 katı; 5 seans getirisi ≤−%3",
    "hacim_kuruma": "5 seans ortalama hacmi önceki 20 seansın ≤0,65 katı",
    "dar_aralik": "5 seans aralığı, önceki 52 adet 5-seans aralık medyanının ≤0,75 katı",
    "genis_aralik": "5 seans aralığı, önceki 52 adet 5-seans aralık medyanının ≥1,5 katı",
    "bes_gun_guclu": "Son 5 seans kapanış getirisi ≥%7",
    "bes_gun_zayif": "Son 5 seans kapanış getirisi ≤−%7",
    "toparlanma": "5 seans içi düşük önceki kapanıştan ≥%5 aşağıda ve son kapanış önceki kapanışın üstünde",
    "zirveden_geri": "5 seans içi yüksek önceki kapanıştan ≥%5 yukarıda ve son kapanış önceki kapanışın altında",
    "uc_artis": "Son 5 seansta art arda en az üç günlük kapanış artışı ve haftalık getiri pozitif",
    "uc_dusus": "Son 5 seansta art arda en az üç günlük kapanış düşüşü ve haftalık getiri negatif",
    "hacimli_esik_ustu": "Son 5 seansta önceki 20 seans tepesinin üstünde kapanış, son kapanış üstünde ve ortalama hacim ≥1,5 kat",
}


def events(frame: pd.DataFrame) -> tuple[dict, dict] | None:
    """Yalnız 61 kapanmış seanstan olayları ve ölçülebilir kanıtı hesapla."""
    anchor = features(frame)
    if anchor is None:
        return None
    h = frame.high.to_numpy(dtype=float)
    low = frame.low.to_numpy(dtype=float)
    c = frame.close.to_numpy(dtype=float)
    vol = frame.volume.to_numpy(dtype=float)
    high20, low20 = float(h[-25:-5].max()), float(low[-25:-5].min())
    vol_ratio = float(vol[-5:].mean() / vol[-25:-5].mean())
    week_return = float(c[-1] / c[-6] - 1)
    week_high, week_low = float(h[-5:].max()), float(low[-5:].min())
    closes = c[-5:]
    changes = c[-5:] - c[-6:-1]
    up3 = any(np.all(changes[i:i + 3] > 0) for i in range(3))
    down3 = any(np.all(changes[i:i + 3] < 0) for i in range(3))
    range_ratio = anchor["genisleme"]
    rules = {
        "yukari_kapanis_kirilimi": bool((closes > high20).any() and c[-1] > high20),
        "asagi_kapanis_kirilimi": bool((closes < low20).any() and c[-1] < low20),
        "tepe_testi_tutunamama": bool(week_high >= high20 and c[-1] < high20),
        "dip_testi_toparlanma": bool(week_low <= low20 and c[-1] > low20),
        "yuksek_hacim_yukselen": vol_ratio >= 1.5 and week_return >= .03,
        "yuksek_hacim_dusen": vol_ratio >= 1.5 and week_return <= -.03,
        "hacim_kuruma": vol_ratio <= .65,
        "dar_aralik": range_ratio <= .75,
        "genis_aralik": range_ratio >= 1.5,
        "bes_gun_guclu": week_return >= .07,
        "bes_gun_zayif": week_return <= -.07,
        "toparlanma": week_low <= c[-6] * .95 and c[-1] > c[-6],
        "zirveden_geri": week_high >= c[-6] * 1.05 and c[-1] < c[-6],
        "uc_artis": up3 and week_return > 0,
        "uc_dusus": down3 and week_return < 0,
        "hacimli_esik_ustu": bool((closes > high20).any() and c[-1] > high20 and vol_ratio >= 1.5),
    }
    evidence = {"close": anchor["close"], "atr": anchor["atr"], "week_return_pct": 100 * week_return,
                "volume_ratio": vol_ratio, "range_ratio": range_ratio,
                "prior_high20": high20, "prior_low20": low20,
                "week_high": week_high, "week_low": week_low}
    return rules, evidence


def replay(frames: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame, Counter]:
    dates = sorted({d for frame in frames.values() for d in frame.index})
    if not dates:
        return pd.DataFrame(), pd.DataFrame(), Counter()
    day, end = dates[0], dates[-1]
    sessions = []
    while day < end:
        status = bist_session_for(day).status
        if status is SessionStatus.UNKNOWN:
            raise ValueError(f"Bilinmeyen seans: {day}")
        if status is SessionStatus.TRADING:
            sessions.append(day)
        day += timedelta(days=1)
    records, baseline, counts = [], [], Counter()
    for i in range(LOOKBACK - 1, len(sessions) - HORIZON):
        anchor = sessions[i]
        if anchor.isocalendar()[:2] == sessions[i + 1].isocalendar()[:2]:
            continue
        hist = sessions[i - LOOKBACK + 1:i + 1]
        future = sessions[i + 1:i + HORIZON + 1]
        counts["weeks"] += 1
        for symbol, frame in frames.items():
            if not set(hist).issubset(frame.index):
                counts["missing_history"] += 1
                continue
            result = events(frame.loc[hist])
            if result is None:
                counts["invalid_history"] += 1
                continue
            rules, evidence = result
            # Olay kararı tamamlandıktan sonra gelecek ayrı hesaplanır.
            future_result = outcome(evidence, frame.loc[future]) if set(future).issubset(frame.index) else None
            base_row = {"week": str(anchor), "symbol": symbol, "measurable": future_result is not None}
            if future_result:
                base_row.update(future_result)
            else:
                counts["censored_symbol_week"] += 1
            baseline.append(base_row)
            for name, hit in rules.items():
                if hit:
                    row = {"week": str(anchor), "symbol": symbol, "method": name,
                           **evidence, "measurable": future_result is not None}
                    if future_result:
                        row.update(future_result)
                    records.append(row)
    return pd.DataFrame(records), pd.DataFrame(baseline), counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, default=arsiv.arsiv_koku())
    parser.add_argument("--output", type=Path, default=Path("var/hafta_sonu_olay_replay"))
    args = parser.parse_args()
    symbols = sorted(s for s in set(ACTIVE_STOCKS) if sembol_turu(s) == "hisse")
    frames, rejected = load_frames(args.archive, symbols)
    selected, baseline, counts = replay(frames)
    args.output.mkdir(parents=True, exist_ok=True)
    selected.to_csv(args.output / "olaylar.csv", index=False)
    baseline.to_csv(args.output / "taban.csv", index=False)
    print(f"Hisse: {len(frames)}; okunamayan: {rejected}; sayaç: {dict(counts)}")
    if selected.empty or baseline.empty:
        print("Olay veya taban yok")
        return
    print(f"Olay: {len(selected)}, ölçülen: {selected.measurable.sum()}, hafta: {selected.week.min()}..{selected.week.max()}")
    b = baseline[baseline.measurable]
    for method in METHODS:
        g = selected[(selected.method == method) & selected.measurable]
        if g.empty:
            print(f"{method}: sonuç yok")
            continue
        # Eşit hafta ağırlıklı; taban aynı haftalar için, olay satırları da tabana dahildir.
        a_w = g.groupby("week").close_pct.mean()
        b_w = b.groupby("week").close_pct.mean().reindex(a_w.index)
        print(f"{method}: n={len(g)} hafta={g.week.nunique()} kapanış medyan={g.close_pct.median():+.2f}% "
              f"hafta ağırlıklı ort. fark={((a_w - b_w).mean()):+.2f} pp "
              f"ilk yukarı={(g.first_barrier == 'yukari').mean():.1%} ilk aşağı={(g.first_barrier == 'asagi').mean():.1%}")


if __name__ == "__main__":
    main()
