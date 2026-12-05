"""Nedensel domain günlük snapshot -> hafta sonu kararı -> beş seans sonucu.

Araştırma prototipidir: v2 BOS/CHoCH ve FVG aday görünürlüğü ile ayrı güncel
OB tepki çalışmasını kullanır. Telegram teslimi veya canlı sistem paritesi değil.
Karar ve sonuç CSV'leri ayrıdır. İntraday serileri burada KULLANILMAZ.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import timedelta
import hashlib
import json
from pathlib import Path

import pandas as pd

from bist_calendar import SessionStatus, bist_session_for
from data import mum_kapanis_anlari, mum_kapanis_ani
from research import arsiv
from research.alarm_recall_study import closed_archive
from research.hafta_sonu_replay import HORIZON, LOOKBACK, features, outcome

METHODS = ("bos_yukari", "bos_asagi", "choch_yukari", "choch_asagi",
           "fvg_boga_reaksiyon", "fvg_ayi_reaksiyon", "ob_boga_tepki", "ob_ayi_tepki")


def flags_for_window(domain_rows: list[dict], ob_rows: list[dict]) -> dict[str, bool]:
    """Mevcut 5 günlük karar satırları; sonuç veya gelecek sütunu okumaz."""
    reasons = {s for row in domain_rows for s in row.get("reasons", [])}
    ob = {s for row in ob_rows for s in row.get("event_ob", [])}
    return {"bos_yukari": "BOS ↑" in reasons, "bos_asagi": "BOS ↓" in reasons,
            "choch_yukari": "CHoCH ↑" in reasons, "choch_asagi": "CHoCH ↓" in reasons,
            "fvg_boga_reaksiyon": "FVG boğa reaksiyon" in reasons,
            "fvg_ayi_reaksiyon": "FVG ayı reaksiyon" in reasons,
            "ob_boga_tepki": "OB boğa bölge tepkisi" in ob,
            "ob_ayi_tepki": "OB ayı bölge tepkisi" in ob}


def evidence_for_window(domain_rows: list[dict], ob_rows: list[dict]) -> tuple[str, str]:
    """Karar anında bilineni dışa aktar; hiçbir gelecek etiketi taşıma."""
    domain_evidence = []
    for row in domain_rows:
        reasons = [r for r in row.get("reasons", []) if r.startswith(("BOS ", "CHoCH "))
                   or r in {"FVG boğa reaksiyon", "FVG ayı reaksiyon"}]
        if reasons:
            domain_evidence.append({"close_time": mum_kapanis_ani(row["bar_time"], "1d").isoformat(),
                                    "reasons": reasons})
    ob_evidence = []
    for row in ob_rows:
        ob_evidence.append({"close_time": mum_kapanis_ani(row["bar_time"], "1d").isoformat(),
                            "reasons": row["event_ob"], "observations": row.get("observations", [])})
    return (json.dumps(domain_evidence, ensure_ascii=False, separators=(",", ":")),
            json.dumps(ob_evidence, ensure_ascii=False, separators=(",", ":")))


def sessions_for_dates(start, end):
    sessions, day = [], start
    while day <= end:
        status = bist_session_for(day).status
        if status is SessionStatus.UNKNOWN:
            raise ValueError(f"Takvim belirsiz: {day}")
        if status is SessionStatus.TRADING:
            sessions.append(day)
        day += timedelta(days=1)
    return sessions


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_inputs(baseline: Path, ob: Path):
    manifest = json.loads((baseline / "summary.json").read_text())["manifest"]
    proof = json.loads((ob / "summary.json").read_text())
    if manifest.get("schema") != "causal-alarm-channels-v2":
        raise ValueError("Beklenmeyen aday sürümü")
    if manifest.get("domain_errors") != 0 or not manifest.get("prefix_probes") or not all(p["prefix_equal"] for p in manifest["prefix_probes"]):
        raise ValueError("Aday önek kontrolü veya domain hatası")
    expected = len(manifest["symbols"]) * 4
    if manifest.get("series") != expected or len(manifest["prefix_probes"]) != expected:
        raise ValueError("Eksik v2 seri/önek")
    if len(proof.get("prefix_probes", [])) != expected or not all(p["prefix_equal"] for p in proof["prefix_probes"]):
        raise ValueError("Eksik veya başarısız OB önek kontrolü")
    if proof.get("baseline_sha256") != sha(baseline / "events.jsonl"):
        raise ValueError("OB tabanı eşleşmiyor")
    if proof.get("archive_hashes") != manifest.get("archive_hashes"):
        raise ValueError("OB ve aday arşivleri eşleşmiyor")
    for sym in manifest["symbols"]:
        filename = f"{sym}_1d.csv.gz"
        if sha(arsiv.arsiv_koku() / filename) != manifest["archive_hashes"].get(filename):
            raise ValueError(f"Günlük arşiv değişmiş: {filename}")
    domain, ob_rows = defaultdict(list), defaultdict(list)
    for line in (baseline / "events.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        if row["timeframe"] == "1d":
            domain[row["symbol"]].append(row)
    for line in (ob / "rows.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        if row["timeframe"] == "1d" and row["event_ob"]:
            ob_rows[row["symbol"]].append(row)
    return manifest, domain, ob_rows


def rows_by_closed_day(frame: pd.DataFrame, rows: list[dict]) -> dict:
    """Açılış etiketini kapanışa çevir; indeksin kaynak çerçeveye eşitliğini doğrula."""
    closes = mum_kapanis_anlari(frame.index, "1d")
    days = defaultdict(list)
    for row in rows:
        idx = row["bar_index"]
        if not isinstance(idx, int) or idx < 0 or idx >= len(frame):
            raise ValueError("Olay indeks aralık dışında")
        if pd.Timestamp(row["bar_time"]) != frame.index[idx]:
            raise ValueError("Olay bar etiketi kaynakla eşleşmiyor")
        days[closes[idx].date()].append(row)
    return days


def build(manifest: dict, domain: dict, ob: dict):
    decisions, outcomes = [], []
    counts = Counter()
    for symbol in manifest["symbols"]:
        native = closed_archive(symbol, "1d", manifest["bars_per_series_max"])
        dates = native.index.tz_convert("Europe/Istanbul").date
        frame = native.copy()
        frame.index = pd.Index(dates, name="day")
        if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
            raise ValueError(f"Tekrar/sırasız gün: {symbol}")
        sessions = sessions_for_dates(frame.index[0], frame.index[-1])
        if not set(frame.index).issubset(sessions):
            raise ValueError(f"Kapalı seans günlük motor girdisinde: {symbol}")
        domain_days = rows_by_closed_day(native, domain.get(symbol, []))
        ob_days = rows_by_closed_day(native, ob.get(symbol, []))
        for i in range(LOOKBACK - 1, len(sessions)):
            anchor_day = sessions[i]
            # Gerçek haftanın son işlem günü yalnız ertesi seans biliniyorsa seçilir.
            if i + 1 == len(sessions):
                break
            if sessions[i + 1].isocalendar()[:2] == anchor_day.isocalendar()[:2]:
                continue
            hist = sessions[i - LOOKBACK + 1:i + 1]
            if not set(hist).issubset(frame.index):
                counts["missing_history"] += 1
                continue
            prior = frame.loc[hist]
            anchor = features(prior)
            if anchor is None:
                counts["invalid_history"] += 1
                continue
            first_index = int(frame.index.get_loc(hist[-5]))
            if first_index < 29:
                counts["engine_warmup"] += 1
                continue
            # Son 5 seans kapanmış karar kayıtlarını birleştir; sonuçlara erişme.
            days = hist[-5:]
            dom = [row for d in days for row in domain_days.get(d, [])]
            obs = [row for d in days for row in ob_days.get(d, [])]
            flags = flags_for_window(dom, obs)
            domain_evidence, ob_evidence = evidence_for_window(dom, obs)
            decisions.append({"week": str(anchor_day), "symbol": symbol,
                              "window_first": str(days[0]), "window_last": str(days[-1]),
                              "close": anchor["close"], "atr": anchor["atr"],
                              "domain_rows": len(dom), "ob_rows": len(obs),
                              "domain_evidence": domain_evidence, "ob_evidence": ob_evidence, **flags})
            next_dates = sessions[i + 1:i + 1 + HORIZON]
            result = (outcome(anchor, frame.loc[next_dates])
                      if len(next_dates) == HORIZON and set(next_dates).issubset(frame.index) else None)
            row = {"week": str(anchor_day), "symbol": symbol, "measurable": result is not None}
            if result is not None:
                row.update(result)
            else:
                counts["outcome_censored"] += 1
            outcomes.append(row)
    return pd.DataFrame(decisions), pd.DataFrame(outcomes), counts


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--ob", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        p.error("Yeni boş çıktı dizini gerekli")
    manifest, domain, ob = read_inputs(args.baseline, args.ob)
    decisions, outcomes, counts = build(manifest, domain, ob)
    if decisions.empty:
        raise ValueError("Hiç uygun sembol/hafta yok")
    args.output.mkdir(parents=True, exist_ok=True)
    decisions.to_csv(args.output / "kararlar.csv", index=False)
    outcomes.to_csv(args.output / "sonuclar.csv", index=False)
    result = {"version": "weekend-domain-daily-v1", "symbols": manifest["symbols"],
              "baseline_sha256": sha(args.baseline / "events.jsonl"), "ob_sha256": sha(args.ob / "rows.jsonl"),
              "baseline_summary_sha256": sha(args.baseline / "summary.json"),
              "ob_summary_sha256": sha(args.ob / "summary.json"),
              "archive_hashes": manifest["archive_hashes"],
              "code_sha256": {p: sha(Path(p)) for p in ("research/hafta_sonu_domain_kopru.py",
                                  "research/hafta_sonu_replay.py", "research/alarm_recall_study.py", "config.py")},
              "first": decisions.week.min(), "last": decisions.week.max(), "counts": dict(counts),
              "total_symbol_weeks": len(decisions), "measurable": int(outcomes.measurable.sum()),
              "limitations": ["1d only", "fixed-start 480 bars", "v2 BOS/CHoCH candidate visibility not unique events",
                              "current OB reaction study, not delivery", "no live state or messaging", "not blind holdout"]}
    (args.output / "manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
