"""Çevrimdışı hafta sonu replay'i için veri envanteri ve çalıştırma ön kontrolü.

Yalnız veri ve kodun yerel durumunu tespit eder; replay yürütmez, veri indirmez,
Telegram/Supabase çağırmaz ve araştırma sorularına cevap vermez.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import sys

import numpy as np
import pandas as pd

import config
from research import arsiv
from research.alarm_recall_study import closed_archive

TF = ("1h", "2h", "4h", "1d")
ROOT = Path(__file__).resolve().parents[1]
CODE_PATHS = ("research/hafta_sonu_olay_replay.py", "research/hafta_sonu_replay.py",
              "research/causal_alarm_replay.py", "research/alarm_recall_study.py",
              "research/ob_alarm_event_study.py", "bot/domain_alarm_service.py", "config.py")


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def raw_quality(frame: pd.DataFrame) -> dict:
    """Ham dosyadaki tekrarları, sırasızlığı ve bozuk OHLCV'yi gizlemeden say."""
    required = {"bar_time", "open", "high", "low", "close", "volume"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Eksik kolon: {sorted(required - set(frame.columns))}")
    stamps = pd.to_datetime(frame.bar_time, utc=True, errors="coerce")
    if stamps.isna().any():
        raise ValueError("Geçersiz zaman etiketi")
    values = frame[["open", "high", "low", "close", "volume"]].apply(pd.to_numeric, errors="coerce").to_numpy()
    o, h, low, c, v = values.T
    bad = (~np.isfinite(values).all(axis=1) | (low <= 0) | (o <= 0) | (c <= 0)
           | (h < np.maximum(o, c)) | (low > np.minimum(o, c)) | (h < low) | (v < 0))
    return {"rows": len(frame), "duplicate_timestamps": int(stamps.duplicated().sum()),
            "ordered": bool(stamps.is_monotonic_increasing), "invalid_ohlcv": int(bad.sum()),
            "zero_volume": int((v == 0).sum())}


def inspect_archive(symbols: list[str], *, root: Path | None = None) -> dict:
    """Varsayılan arşiv için mevcut kapanmış-mum yükleyicisini ve manifesti kullan."""
    root = Path(root or arsiv.arsiv_koku()).resolve()
    if root != arsiv.arsiv_koku().resolve():
        raise ValueError("Kök, araştırma yükleyicisinin arşiv köküyle aynı olmalı")
    meta = arsiv.manifest_oku(root)
    records, errors = [], []
    for symbol in symbols:
        for tf in TF:
            p = root / f"{symbol}_{tf}.csv.gz"
            try:
                raw = pd.read_csv(p)
                quality = raw_quality(raw)
                if quality["duplicate_timestamps"] or not quality["ordered"] or quality["invalid_ohlcv"]:
                    raise ValueError(f"Ham seri güvenli değil: {quality}")
                closed = closed_archive(symbol, tf, 0)
                if len(closed) < 100:
                    raise ValueError(f"Yetersiz kapanmış mum: {len(closed)}")
                records.append({"symbol": symbol, "timeframe": tf, "sha256": file_hash(p),
                                "first_closed": closed.index[0].isoformat(),
                                "last_closed": closed.index[-1].isoformat(),
                                "closed_bars": len(closed), **quality})
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append({"symbol": symbol, "timeframe": tf,
                               "error": f"{type(exc).__name__}: {exc}"})
            finally:
                arsiv._OBELLEK.clear()
    return {"mode": arsiv.arsiv_modu(root),
            "manifest_sha256": file_hash(root / "manifest.json") if (root / "manifest.json").exists() else None,
            "capture_end": meta.get("son_kosu"), "series": records, "errors": errors}


def preflight() -> dict:
    symbols = sorted({s for s in config.ACTIVE_STOCKS if config.sembol_turu(s) == "hisse"})
    archive = inspect_archive(symbols)
    quality_counts = Counter()
    for entry in archive["series"]:
        if entry["zero_volume"]:
            quality_counts["series_with_zero_volume"] += 1
            quality_counts["zero_volume_bars"] += entry["zero_volume"]
    return {
        "schema": "hafta-sonu-preflight-v1",
        "python": platform.python_version(), "executable": sys.executable,
        "symbols": symbols, "expected_series": len(symbols) * len(TF),
        "valid_series": len(archive["series"]), "quality_counts": dict(quality_counts),
        "archive": archive,
        "code_sha256": {p: file_hash(ROOT / p) for p in CODE_PATHS},
        "readiness": {
            "native_preflight": archive["mode"] == "native" and not archive["errors"] and len(archive["series"]) == len(symbols) * len(TF),
            "daily_16_event_replay": "implemented; separate output, not all 47 questions",
            "historical_v2_candidate_stream": "implemented; 12-bar outcomes, old OB, not live delivery",
            "current_ob_study": "implemented; requires matching raw v2 baseline",
            "all_weekend_questions": "NOT IMPLEMENTED: causal 5-session aggregation, controls and domain adapters still needed",
            "historical_v2_raw_available": all((ROOT / 'var/alarm_recall_v2_20261127' / f).is_file() for f in ('events.jsonl', 'decisions.jsonl', 'summary.json')),
        },
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("var/hafta_sonu_preflight/manifest.json"))
    args = p.parse_args()
    if args.output.exists():
        p.error("Çıktı zaten var; üzerine yazmamak için yeni dosya seçin")
    result = preflight()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"Hazır seri: {result['valid_series']}/{result['expected_series']}; hata: {len(result['archive']['errors'])}")
    print(f"Sıfır hacim: {result['quality_counts']}; rapor: {args.output}")
    return 0 if result["readiness"]["native_preflight"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
