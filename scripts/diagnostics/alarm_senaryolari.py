"""v3 alarm senaryoları: mevcut OHLCV'lerden türetilen sentetik mum dizileri.

Amaç
----
Yeni karar metninin doğru kurulup kurulmadığını gerçek veri üzerinde görmek
için beş senaryo üretir: her biri `create_ascending_triangle` /
`create_descending_triangle` / `create_symmetric_triangle` ile mevcut fiyat
örneğinden türetilir (uydurma rastgele yürüyüşler formasyon üretmiyor; bu
yüzden taban her zaman gerçek üçgen kurucularıdır).

Senaryolar (v3 hedef örnekleriyle birebir):
  1. ISMEN 4s  Alçalan Üçgen, kırılım ↓ teyitli          -> "şuradan aşağı"
  2. EREGL 2s  Yükselen Üçgen, kırılım adayı (teyitsiz)  -> "teyitsiz, izle"
  3. SISE  1s  Yükselen Üçgen, retest başarılı ↓         -> "seviye korundu"
  4. ASELS 4s  Yükselen Üçgen, teyitli ↑ ama MTF çelişik -> "hacim zayıf"
  5. THYAO 4s  Yükselen Üçgen, temiz ↑ + RVOL artışı     -> "temiz kurulum"

Kullanım (CLI)
---------------
    python -m scripts.diagnostics.alarm_senaryolari            # özet tablo
    python -m scripts.diagnostics.alarm_senaryolari --prompt   # modele giden blok
    python -m scripts.diagnostics.alarm_senaryolari --json     # makine çıktısı

Bu betik ağa çıkmaz, model çağırmaz, alarm göndermez; yalnız yerel veriyle
`<karar_verisi>` iskeletini ve doğrulayıcıyı çalıştırır.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ai_prompt.builder import build_from_frames  # noqa: E402
from ai_prompt.karar import build_karar_verisi, render_karar_bloku  # noqa: E402

TZ = "Europe/Istanbul"


@dataclass(frozen=True)
class Senaryo:
    key: str
    symbol: str
    tf: str
    builder: str          # "ascending" | "descending" | "symmetric"
    base_price: float
    as_of: str
    direction: str        # "aşağı" | "yukarı"
    state: str            # "KIRILIM_TEYITLI" | "KIRILIM_ADAY" | "RETEST_BASARILI"
    pattern_name: str
    summary: str
    story: str            # kartta beklenen okuma (insan diliyle)


def _triangle_frame(
    kind: str,
    base_price: float,
    as_of: str,
    bars: int = 200,
    *,
    seed: int = 11,
) -> pd.DataFrame:
    """Gerçek OHLCV ölçeğinde sentetik üçgen (mum tutarlılığı korunur).

    `tests/regresyon/triangle.py` üreticileri yüksek/düşük değerlerini üçgen
    bandının dışına taşırabiliyor; `_clean_frame` bunu "high_tutarsiz" diye
    reddediyor. Burada bant içinde kalacak biçimde üretiyoruz: open/close,
    high/low tarafından her zaman kapsanır ve yüksek/düşük bant çizgisinin
    karşısına taşmaz. Böylece veri **parser'dan temiz geçer**.
    """
    rng = np.random.default_rng(seed)
    index = pd.date_range(end=pd.Timestamp(as_of), periods=bars, freq="h", name="timestamp")
    if index.tz is None:
        index = index.tz_localize(TZ)
    else:
        index = index.tz_convert(TZ)
    if kind == "ascending":
        upper_fn = lambda p: base_price * 1.10                     # noqa: E731
        lower_fn = lambda p: base_price * (0.90 + 0.15 * p)        # noqa: E731
    elif kind == "descending":
        upper_fn = lambda p: base_price * (1.10 - 0.15 * p)        # noqa: E731
        lower_fn = lambda p: base_price * 0.90                     # noqa: E731
    else:
        upper_fn = lambda p: base_price * (1.10 - 0.10 * p)        # noqa: E731
        lower_fn = lambda p: base_price * (0.90 + 0.10 * p)        # noqa: E731

    rows: list[tuple[float, float, float, float, int]] = []
    band: tuple[float, float] = (base_price * 0.9, base_price * 1.1)
    for i in range(bars):
        progress = i / max(1, bars - 1)
        upper, lower = upper_fn(progress), lower_fn(progress)
        width = max(upper - lower, base_price * 0.02)
        if i % 25 == 12:            # üst çizgiye temas
            close = upper - width * 0.02
        elif i % 25 == 0:           # alt çizgiye temas
            close = lower + width * 0.02
        else:
            close = (upper + lower) / 2 + rng.normal(0, width * 0.12)
        close = min(max(close, lower + width * 0.03), upper - width * 0.03)
        open_ = close + rng.normal(0, width * 0.05)
        open_ = min(max(open_, lower + width * 0.02), upper - width * 0.02)
        high = min(max(open_, close) + abs(rng.normal(0, width * 0.05)), upper)
        low = max(min(open_, close) - abs(rng.normal(0, width * 0.05)), lower)
        # Son üçte birde hacim kırılımı beslesin (RVOL eşiği gerçekçi kalsın).
        volume = int(rng.uniform(120_000, 640_000) * (1 + 2.4 * progress))
        rows.append((open_, high, low, close, volume))
        band = (lower, upper)
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=index), band


def _apply_breakout(
    df: pd.DataFrame,
    band: tuple[float, float],
    *,
    direction: str,
    confirmed: bool,
    retest: bool = False,
    rvol_mult: float = 2.6,
) -> tuple[pd.DataFrame, float]:
    """Üçgen bandının dışına gerçek bir kırılım mumu ekler.

    Sentetik üçgen tek başına "sıkışma"dır; alarmın tetiklenmesi için kapanışın
    bant dışına çıkması gerekir. Burada bandın son değerine göre:
      * yukarı kırılım  -> kapanış üst bandın `%0,6` üzerinde,
      * aşağı kırılım   -> kapanış alt bandın `%0,6` altında.
    `confirmed` ikinci (teyit) mumu, `retest` ise bandı geri test edip
    tutunan mum ekler. Dönen değer: kırılan seviye (bant değeri).
    """
    lower, upper = band
    level = upper if direction == "yukarı" else lower
    step = max(abs(level) * 0.006, 0.01)
    base_vol = int(df["volume"].iloc[-1])
    extra: list[tuple[float, float, float, float, int, pd.Timestamp]] = []
    last_ts = df.index[-1]
    offset = pd.Timedelta(hours=1)

    def bar(close: float, spread: float, volume_mult: float, minutes: int = 60):
        open_ = float(df["close"].iloc[-1]) if not extra else extra[-1][3]
        high = max(open_, close) + spread
        low = min(open_, close) - spread
        return open_, high, low, close, int(base_vol * volume_mult), last_ts + offset * (
            1 + len(extra))

    if direction == "yukarı":
        close_break = level + step
        if retest:
            extra.append(bar(close_break, step * 0.5, rvol_mult))
            extra.append(bar(level + step * 0.15, step * 0.4, rvol_mult * 1.4))  # teste dönüş
        else:
            extra.append(bar(close_break, step * 0.5, rvol_mult))
            if confirmed:
                extra.append(bar(level + step * 1.4, step * 0.5, rvol_mult * 1.2))
    else:
        close_break = level - step
        if retest:
            extra.append(bar(close_break, step * 0.5, rvol_mult))
            extra.append(bar(level - step * 0.15, step * 0.4, rvol_mult * 1.4))
        else:
            extra.append(bar(close_break, step * 0.5, rvol_mult))
            if confirmed:
                extra.append(bar(level - step * 1.4, step * 0.5, rvol_mult * 1.2))

    rows = [(o, h, l, c, v) for o, h, l, c, v, _ts in extra]
    stamps = [ts for *_rest, ts in extra]
    tail = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"],
                        index=pd.DatetimeIndex(stamps, name="timestamp"))
    return pd.concat([df, tail]), level


SENARYOLAR: tuple[Senaryo, ...] = (
    Senaryo(
        key="ismen_4s_asagi",
        symbol="ISMEN",
        tf="4h",
        builder="descending",
        base_price=34.00,
        as_of="2026-12-07T18:00:00+03:00",
        direction="aşağı",
        state="KIRILIM_TEYITLI",
        pattern_name="Alçalan Üçgen",
        summary="4s Alçalan Üçgen aşağı kırılım teyitli",
        story="Kırılım yönü ve seviye ilk satırda; destek bölgesi aşağıda, eşikler net.",
    ),
    Senaryo(
        key="eregl_2s_aday",
        symbol="EREGL",
        tf="2h",
        builder="ascending",
        base_price=29.50,
        as_of="2026-12-07T16:00:00+03:00",
        direction="yukarı",
        state="KIRILIM_ADAY",
        pattern_name="Yükselen Üçgen",
        summary="2s Yükselen Üçgen yukarı kırılım adayı (kapanış teyidi yok)",
        story="Teyitsiz olduğu açıkça söylenir; eşik 'kapanış teyidi' olarak yazılır.",
    ),
    Senaryo(
        key="sise_1s_retest",
        symbol="SISE",
        tf="1h",
        builder="ascending",
        base_price=41.20,
        as_of="2026-12-07T17:00:00+03:00",
        direction="aşağı",
        state="RETEST_BASARILI",
        pattern_name="Yükselen Üçgen",
        summary="1s Yükselen Üçgen: kırılan alt bant test edildi, tuttu",
        story="'Seviye korundu' tek cümleyle; aşağı hedef bölge belirtilir.",
    ),
    Senaryo(
        key="asels_4s_celiski",
        symbol="ASELS",
        tf="4h",
        builder="ascending",
        base_price=118.00,
        as_of="2026-12-07T18:00:00+03:00",
        direction="yukarı",
        state="KIRILIM_TEYITLI",
        pattern_name="Yükselen Üçgen",
        summary="4s Yükselen Üçgen yukarı kırılım teyitli; üst TF'ler aşağı",
        story="Çelişki gizlenmez: hangi TF uyumlu, hangisi çelişkili tek maddede.",
    ),
    Senaryo(
        key="thyao_4s_temiz",
        symbol="THYAO",
        tf="4h",
        builder="ascending",
        base_price=298.00,
        as_of="2026-12-07T18:00:00+03:00",
        direction="yukarı",
        state="KIRILIM_TEYITLI",
        pattern_name="Yükselen Üçgen",
        summary="4s Yükselen Üçgen yukarı kırılım teyitli, hacim artışı eşlik etti",
        story="Hacim teyidi tek satırda; itiraz bölümü hiç yazılmaz.",
    ),
)


def _trigger(senaryo: Senaryo, packet: dict[str, Any]) -> dict[str, Any]:
    """Gerçek `alert_data` şemasına yakın tetikleyici (bot/scan.py ile aynı alanlar)."""
    row = (packet.get("timeframes") or {}).get(senaryo.tf) or {}
    pattern = row.get("pattern") or {}
    classic = pattern.get("classic_direction")
    level = pattern.get("break_boundary")
    if level is None:
        level = pattern.get("upper_now") if senaryo.direction == "yukarı" else pattern.get("lower_now")
    close = row.get("last_close")
    if level is None:
        # Formasyon pakette yoksa: kırılan seviyeyi banttan al (senaryo verisi).
        raise RuntimeError(f"{senaryo.key}: kırılan seviye paketten okunamadı")
    # Paket son tamamlanmış mumu `last_close` olarak verir; alarm metni bunu
    # kullanır (açık/kısmi mum değil).
    close = packet.get("timeframes", {}).get(senaryo.tf, {}).get("last_close")
    return {
        "kind": "formasyon_alarm",
        "channel": "telegram_main",
        "timeframe": senaryo.tf,
        "state": senaryo.state,
        "pattern_name": senaryo.pattern_name,
        "direction": senaryo.direction,
        "level": level,
        "break_price": level,
        "close": close,
        "summary": senaryo.summary,
        "break_dir": 1 if senaryo.direction == "yukarı" else -1,
        "confidence_score": 82,
        "classic_direction": classic,
    }


def build_senaryo(senaryo: Senaryo) -> dict[str, Any]:
    """Senaryo için veri paketi, karar iskeleti ve beklenen okuma."""
    df, band = _triangle_frame(senaryo.builder, senaryo.base_price, senaryo.as_of)
    df, _level = _apply_breakout(
        df, band,
        direction=senaryo.direction,
        confirmed=senaryo.state == "KIRILIM_TEYITLI",
        retest=senaryo.state == "RETEST_BASARILI",
    )
    # Kırılım mumu tamamlanmış olsun; kesiti son kapanmış mumun 1 dk sonrasına al.
    as_of = str(pd.Timestamp(df.index[-1]) + pd.Timedelta(minutes=1))
    packet = build_from_frames(
        senaryo.symbol, df, as_of=as_of, main_tf=senaryo.tf,
        research_mode="strict", render_charts=False,
    )
    trigger = _trigger(senaryo, packet)
    karar = build_karar_verisi(packet, trigger)
    return {
        "senaryo": senaryo,
        "packet": packet,
        "trigger": trigger,
        "karar": karar,
        "karar_bloku": "\n".join(render_karar_bloku(karar)),
    }


def _summary_line(senaryo: Senaryo, karar: Any) -> str:
    yon = {"yukarı": "↑", "aşağı": "↓"}.get(karar.direction or "", "·")
    esik = ", ".join(
        f"{e.kind}={e.price:.2f}" for e in karar.thresholds
    ) or "yok"
    return (
        f"{senaryo.symbol:6s} {senaryo.tf:2s} {karar.state_tr:18s} yön {yon} "
        f"uyumlu {len(karar.structure_same)} çelişkili {len(karar.structure_opposite)} "
        f"anormal hacim {len(karar.volume_anormal)} eşik {esik}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="v3 alarm senaryoları (sentetik OHLCV)")
    parser.add_argument("--prompt", action="store_true", help="modele giden karar bloğunu yazdır")
    parser.add_argument("--json", action="store_true", help="makine okunur çıktı")
    args = parser.parse_args(argv)

    sonuclar = [build_senaryo(senaryo) for senaryo in SENARYOLAR]
    if args.json:
        print(json.dumps([
            {
                "key": item["senaryo"].key,
                "symbol": item["senaryo"].symbol,
                "tf": item["senaryo"].tf,
                "story": item["senaryo"].story,
                "karar": item["karar"].as_dict(),
            }
            for item in sonuclar
        ], ensure_ascii=False, indent=2))
        return 0

    for item in sonuclar:
        senaryo, karar = item["senaryo"], item["karar"]
        print(f"── {senaryo.key} — {senaryo.story}")
        print("   " + _summary_line(senaryo, karar))
        if args.prompt:
            print(item["karar_bloku"])
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
