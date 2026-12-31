"""Kişisel DM için arşiv tabanlı, hafızada kalan tek soruluk Replay.

Bu modül canlı domain/formation state'ine ve hiçbir veri sağlayıcısına yazmaz.
Test kareleri `egitim_grafik.py` ile çizilir: her soru temiz (4 TF) + OB/FVG
analiz (4 TF, stabil yok) iki albüm, sonuç tek temiz albümdür.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import random
import re
import secrets
import sys
import tempfile
import threading
import time
import zipfile
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from config import DATA_DIR, sembol_turu
from data import mum_kapanis_anlari
from patterns.indicators import calculate_atr
from research.arsiv import arsiv_koku, arsiv_sembolleri, tf_frame

TFS = ("1h", "2h", "4h", "1d")
HORIZONS = (8, 10, 12)
MIN_HISTORY = 80
# Candidate selection stays chronological but prefers a real, measurable move
# among the first few valid windows for the requested class. This avoids a
# visually dead/accidental sample without fabricating any market state.
HAREKET_ADAY_PENCERESI = 6
YATAY_HAREKET_HEDEF_ATR = 0.75
log = logging.getLogger(__name__)


def _kapanis_istendi() -> bool:
    from config import shutdown_requested

    return shutdown_requested()


@dataclass
class Soru:
    sembol: str
    frames: dict
    closes: dict
    positions: dict
    code: str
    tf: str | None = None
    horizon: int | None = None
    snapshots: dict = field(default_factory=dict, repr=False)


def _bad(frame):
    o, h, l, c = (pd.to_numeric(frame[k], errors="coerce") for k in ("open", "high", "low", "close"))
    bad = (~np.isfinite(o) | ~np.isfinite(h) | ~np.isfinite(l) | ~np.isfinite(c) |
           (o <= 0) | (l <= 0) | (h < o) | (h < c) | (h < l) | (l > o) | (l > c))
    # Bölünme/ham fiyat sıçraması: karşılaştırılamayan pencereyi oyun yapma.
    volume = pd.to_numeric(frame["volume"], errors="coerce") if "volume" in frame else None
    if volume is not None:
        bad |= ~np.isfinite(volume) | (volume < 0)
    bad |= (c / c.shift(1) - 1).abs() > 0.30
    return np.asarray(bad, dtype=int)


HAVUZ_ADAY = 36  # tarama adımı: ~3000 tam tarama yerine ~36 doğrulanmış aday
KOTA_YONLERI = ("yukarı", "yukarı", "aşağı", "aşağı", "yatay", "yatay")
# Alarm çapası: geçmiş yapısal kırılım (BOS/CHoCH) barından kaç bar ÖNCEYE
# anchor konur ve formasyon bacağının karede (varsayılan 48 mum) görünmesi
# için kırılım öncesi salınımın en fazla/en az kaç bar geride olabileceği.
ALARM_KIRILIM_GERI_BAR = 8
ALARM_DESEN_MAX_BAR = 48
ALARM_DESEN_MIN_BAR = 6


class SecimDurumu:
    """Düzenli + dengeli pencere seçimi durumu (/test akışı, bkz. soru_sec).

    Politika:
    - **İlerleme**: bir sembolde sonraki soru bir öncekinin İLERİsındaki ilk
      uygun pencereye açılır — ardışık sorular aynı grafiğin kronolojik devamı
      gibidir; arşiv sonuna gelince başa sarılır.
    - **Denge (kota)**: her 6 soruluk döngüde 2×yukarı / 2×aşağı / 2×yatay
      (karışık sıra). Yön, `sonuc()` ile aynı 1,5×ATR(14) eşiğiyle referans
      1h serisinde sınıflandırılır.
    - **Ufuk rotasyonu**: 8→10→12→8→10→12…
    - **Hareket kalitesi**: hedef yönü korurken ilk birkaç geçerli aday içinde
      ATR'ye göre ölçülebilir hareketi tercih eder; seçim rastgele fiyat
      üretmez ve kronolojik ilerlemeyi korur.
    - **Alarm çapası**: havuza ızgara adaylarının yanında geçmiş yapısal
      kırılım (BOS/CHoCH) barının ``ALARM_KIRILIM_GERI_BAR`` bar öncesindeki
      anchorlar da girer (formasyon bacağı karede, kırılım henüz yokken).
      Bağlam uygunluğu eşitken alarm-çapalı aday tercih edilir; boş/ölü
      pencereler ancak çapasız aday kaldığında seçilir.
    - **Sembol rotasyonu** (otomatik seçim): her döngü bir sembolde kalır,
      döngü bitince sıradaki hisseye geçilir — döngü içi hareketler aynı
      grafikte ilerlediği için "devamında anlaşılır".
    - `rng` yalnız kota sırasını karıştırır; pencere seçimi deterministiktir
      (ilerleme + eşleme). Oturumlar arası süreklilik için durum modül
      genelinde yaşar; testler taze `SecimDurumu()` enjekte eder.
    """

    def __init__(self, rng=None):
        self.kilit = threading.RLock()
        self.rng = rng
        self.kota: list[str] = []
        self.ufuk_sira = 0
        self.sembol_sira = 0
        self.sembol_hedef: str | None = None
        self.son_ancor: dict[str, object] = {}
        # Yalnız modül-geneli `_SECIM` için: diskten durum bir kez yüklenir ve
        # her başarılı seçimde kalıcı yazılır (restart'ta rotasyon sıfırlanmasın).
        self._disk_yuklendi = False
        self._ilk_acilis_rastgele = False
        # Prepared OHLC/close/bad/ATR data and per-horizon candidate lists share
        # one bounded-in-practice session cache. Keys include a content digest;
        # a changed archive file can never reuse the old derived data.
        self.aday_cache: dict[tuple, Any] = {}

    def sifirla(self) -> None:
        with self.kilit:
            self.kota.clear()
            self.ufuk_sira = 0
            self.sembol_sira = 0
            self.sembol_hedef = None
            self.son_ancor.clear()
            self.aday_cache.clear()
            # `_disk_yuklendi` bilinçli korunur: sıfırlama sonrası diskten
            # eski durumun yeniden yüklenmesine izin verilmez.
            self._ilk_acilis_rastgele = False


_SECIM = SecimDurumu()


def _yon_siniflandir(hav, i: int, horizon: int, atr) -> str:
    """1h referansında `sonuc()` ile aynı 1,5×ATR(14) yön sınıflandırması."""
    if atr is None:
        return "yatay"
    try:
        t = float(atr.iat[i])
        if not math.isfinite(t) or t <= 0:
            return "yatay"
        fark = float(hav["close"].iat[i + horizon]) - float(hav["close"].iat[i])
    except (AttributeError, IndexError, ValueError, TypeError):  # yamalı/kısa serilerde yön belirsiz
        return "yatay"
    return "yukarı" if fark > 1.5 * t else "aşağı" if fark < -1.5 * t else "yatay"


def _frame_signature(frame) -> tuple[Any, ...]:
    """Return a content signature for the in-process derived-data cache.

    A last-close-only key could accidentally reuse stale quality scores when a
    historical candle is repaired in the middle of an archive. Hashing the
    complete frame is still inexpensive compared with parsing/making ATR and
    makes invalidation conservative and explicit.
    """
    if frame.empty:
        return (0, None, None, "")
    try:
        hashed = pd.util.hash_pandas_object(frame, index=True).to_numpy().tobytes()
        digest = hashlib.blake2b(hashed, digest_size=16).hexdigest()
    except (TypeError, ValueError):
        # The archive loader normally gives numeric OHLCV. Keep a deterministic
        # fallback for test doubles with an unusual column type.
        digest = hashlib.blake2b(
            repr(frame.to_dict(orient="split")).encode("utf-8"), digest_size=16,
        ).hexdigest()
    return (len(frame), str(frame.index[0]), str(frame.index[-1]), digest)


def _archive_source_signature(name: str, kok) -> tuple[Any, ...]:
    """Return a cheap archive-file version key for replay caches."""
    root = arsiv_koku(kok).resolve()
    paths = [root / "manifest.json"]
    for tf in TFS:
        paths.append(root / f"{name}_{tf}.csv.gz")
    # Legacy replay can derive 2h/4h from 1h. Include the fallback source too,
    # so adding/removing a native file invalidates the prepared data.
    paths.append(root / f"{name}_1h.csv.gz")
    signature = []
    for path in paths:
        try:
            stat = path.stat()
        except FileNotFoundError:
            signature.append((str(path), False, 0, 0))
        else:
            signature.append((str(path), True, stat.st_mtime_ns, stat.st_size))
    return tuple(signature)


def _kontekst_profili(frames: Mapping[str, Any], positions: Mapping[str, int],
                       atrlar: Mapping[str, Any]) -> tuple[str, float, float]:
    """Score the *causal* readability of a candidate window.

    This function deliberately stops at each anchor. It uses only candles that
    were already closed at that anchor: trend displacement, directional
    consistency, range/volatility regime and current position in the recent
    OHLC structure. The future candles are used separately only by
    ``_yon_siniflandir`` for the pre-existing direction quota.

    Returns ``(context_direction, context_strength, quality)``. The first two
    fields describe the 1h context; ``quality`` also rewards agreement across
    the available native timeframes.
    """
    profiles: dict[str, tuple[float, float, float, float]] = {}
    for tf in TFS:
        p = int(positions[tf])
        atr_series = atrlar.get(tf)
        try:
            atr = float(atr_series.iat[p]) if atr_series is not None else float("nan")
            close = pd.to_numeric(frames[tf]["close"], errors="coerce").to_numpy(dtype=float)
            high = pd.to_numeric(frames[tf]["high"], errors="coerce").to_numpy(dtype=float)
            low = pd.to_numeric(frames[tf]["low"], errors="coerce").to_numpy(dtype=float)
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if not (math.isfinite(atr) and atr > 0 and 0 <= p < len(close)
                and math.isfinite(close[p])):
            continue
        start = max(0, p - 23)
        recent_close = close[start:p + 1]
        recent_high = high[start:p + 1]
        recent_low = low[start:p + 1]
        finite_close = recent_close[np.isfinite(recent_close)]
        finite_high = recent_high[np.isfinite(recent_high)]
        finite_low = recent_low[np.isfinite(recent_low)]
        if len(finite_close) < 2 or not len(finite_high) or not len(finite_low):
            continue

        displacement = (float(close[p]) - float(finite_close[0])) / atr
        changes = np.diff(finite_close)
        signs = np.sign(changes[np.isfinite(changes)])
        signs = signs[signs != 0]
        consistency = abs(float(signs.mean())) if len(signs) else 0.0

        # A moderate, non-degenerate range is easier to read than a dead or
        # pathological candle sequence. All values are causal through p.
        observed_range = float(finite_high.max() - finite_low.min())
        range_strength = observed_range / atr if atr > 0 else 0.0
        volatility = float(np.nanmean(np.abs(np.diff(finite_close)))) / atr
        volatility_score = max(0.0, 1.0 - abs(math.log(max(volatility, 1e-6) / 0.55)))
        volatility_score = min(1.0, volatility_score)

        prior_high = float(finite_high[:-1].max()) if len(finite_high) > 1 else float(close[p])
        prior_low = float(finite_low[:-1].min()) if len(finite_low) > 1 else float(close[p])
        prior_range = max(prior_high - prior_low, atr * 1e-6)
        location = abs((float(close[p]) - (prior_high + prior_low) / 2) / prior_range * 2)
        structure_score = min(1.0, location)
        # Range expansion is a useful structure clue but is capped so a bad
        # spike cannot dominate the selection.
        structure_score = min(1.0, 0.55 * structure_score + 0.45 * min(range_strength / 6.0, 1.0))
        profiles[tf] = (displacement, consistency, volatility_score, structure_score)

    reference = profiles.get("1h")
    if reference is None:
        return "yatay", 0.0, 0.0
    displacement, consistency, volatility_score, structure_score = reference
    context_strength = abs(displacement)
    context_direction = (
        "yukarı" if displacement >= 0.35
        else "aşağı" if displacement <= -0.35
        else "yatay"
    )
    ref_sign = 1 if displacement > 0.35 else -1 if displacement < -0.35 else 0
    aligned = []
    for tf, profile in profiles.items():
        if tf == "1h":
            continue
        sign = 1 if profile[0] > 0.35 else -1 if profile[0] < -0.35 else 0
        aligned.append(1.0 if sign == ref_sign else 0.0)
    alignment = sum(aligned) / len(aligned) if aligned else 0.5
    quality = (
        0.30 * min(context_strength / 3.0, 1.0)
        + 0.22 * consistency
        + 0.18 * volatility_score
        + 0.18 * structure_score
        + 0.12 * alignment
    )
    return context_direction, context_strength, float(quality)


def _alarm_anchor_indeksleri(frame) -> list[int]:
    """1h çerçevede nedensel swing kırılımlarının geri bar öncesindeki anchorlar.

    Swing ekstremi 2 sol + 2 sağ komşuyla tanımlanır ve ancak +2 barda
    teyitli sayılır (gelecek sızıntısı yok). Kapanış teyitli salınımı
    kırdığında (BOS/CHoCH benzeri yapısal kırılım) anchor, kırılım barının
    ``ALARM_KIRILIM_GERI_BAR`` bar öncesine konur: soru, hareket
    netleşmeden ve kırılım gelmeden hemen önceki forming hâli gösterir.
    Salınım kökü anchor'a ``ALARM_DESEN_MIN_BAR``-``ALARM_DESEN_MAX_BAR``
    bar uzaklıkta olmalı; böylece formasyon bacağı karede görünür ama
    kırılımın kendisi henüz yaşanmamıştır. Dedektör üretim alarm motorunun
    sadeleştirilmiş karşılığıdır; adayların yön sınıfı ve bağlam skoru
    havuzdaki olağan dürüst etiketlerle ayrıca ölçülür.
    """
    try:
        high = pd.to_numeric(frame["high"], errors="coerce").to_numpy(dtype=float)
        low = pd.to_numeric(frame["low"], errors="coerce").to_numpy(dtype=float)
        close = pd.to_numeric(frame["close"], errors="coerce").to_numpy(dtype=float)
    except (KeyError, TypeError, ValueError):
        return []
    n = len(close)
    if n < 5:
        return []
    teyit_high: dict[int, tuple[float, int]] = {}
    teyit_low: dict[int, tuple[float, int]] = {}
    for j in range(2, n - 2):
        if high[j] > high[j - 2] and high[j] > high[j - 1] and high[j] > high[j + 1] and high[j] > high[j + 2]:
            teyit_high[j + 2] = (float(high[j]), j)
        if low[j] < low[j - 2] and low[j] < low[j - 1] and low[j] < low[j + 1] and low[j] < low[j + 2]:
            teyit_low[j + 2] = (float(low[j]), j)
    anchra: set[int] = set()

    def _ekle(kirilim_bari: int, swing_bari: int) -> None:
        anchor = kirilim_bari - ALARM_KIRILIM_GERI_BAR
        if ALARM_DESEN_MIN_BAR <= anchor - swing_bari <= ALARM_DESEN_MAX_BAR:
            anchra.add(anchor)

    son_high: tuple[float, int] | None = None
    son_low: tuple[float, int] | None = None
    for i in range(n):
        if i in teyit_high:
            son_high = teyit_high[i]
        if i in teyit_low:
            son_low = teyit_low[i]
        if not math.isfinite(float(close[i])):
            continue
        if son_high is not None and close[i] > son_high[0]:
            _ekle(i, son_high[1])
            son_high = None
        elif son_low is not None and close[i] < son_low[0]:
            _ekle(i, son_low[1])
            son_low = None
    return sorted(anchra)


def _aday_havuzu(name: str, kok, horizon: int, *, cache: dict[tuple, Any] | None = None):
    """Bir sembol için strided doğrulama taraması → (havuz, frames, closes).

    Havuz elemanı: ``(pos, anchor, direction, context_direction,
    context_strength, quality, alarm_mi)``. ``alarm_mi``, anchor'ın geçmiş
    yapısal kırılımın geri bar öncesinden geldiğini işaretler.
    ``direction`` gelecekte ölçülen sonuç yönüdür ve yalnız mevcut 1,5×ATR
    kota sınıflandırmasında kullanılır. ``context_strength`` ve ``quality``
    ise yalnız anchor öncesi/anchor anına kadar kapanmış OHLC'den türetilir.

    Prepared frames, kapanış zamanları, bozuk-bar prefix toplamları ve ATR
    serileri aynı arşiv içerik imzası için paylaşılır. Per-horizon candidate
    lists then reuse those derived arrays without weakening the future-boundary
    and progression checks.
    """
    archive_signature = _archive_source_signature(name, kok)
    # Provider identities are part of the key as well. Besides making test
    # doubles safe, this prevents a hot-reload/reconfiguration from borrowing
    # derived arrays made by a different frame or indicator implementation.
    provider_key = (id(tf_frame), id(mum_kapanis_anlari), id(_bad), id(calculate_atr))
    source_base = (
        str(arsiv_koku(kok).resolve()), str(name).upper(), archive_signature,
        tuple(HORIZONS), provider_key,
    )
    prepared_key = ("prepared",) + source_base
    prepared = cache.get(prepared_key) if cache is not None else None
    if prepared is None:
        frames = {tf: tf_frame(name, tf, kok).copy() for tf in TFS}
        closes = {tf: mum_kapanis_anlari(frames[tf].index, tf).tz_convert("UTC")
                  for tf in TFS}
        if any(not closes[tf].is_monotonic_increasing or closes[tf].has_duplicates
               for tf in TFS):
            return None
        frame_signatures = tuple((tf, _frame_signature(frames[tf])) for tf in TFS)
        bad = {tf: np.r_[0, np.cumsum(_bad(frames[tf]))] for tf in TFS}
        atrlar: dict[str, Any] = {}
        for tf in TFS:
            try:
                atrlar[tf] = calculate_atr(frames[tf], 14)
            except Exception:  # noqa: BLE001 - eksik ATR yalnız kaliteyi düşürür
                atrlar[tf] = None
        try:
            alarm_anchra = _alarm_anchor_indeksleri(frames["1h"])
        except Exception:  # noqa: BLE001 - çapa taraması opsiyoneldir; ızgara adayları sürer
            alarm_anchra = []
        prepared = {
            "frames": frames, "closes": closes,
            "bad": bad, "atrlar": atrlar, "frame_signatures": frame_signatures,
            "alarm_anchra": alarm_anchra,
        }
        if cache is not None:
            cache[prepared_key] = prepared
    # The cache owns its frames; callers receive copies so a chart or test
    # cannot mutate the shared preparation accidentally.
    frames = {tf: prepared["frames"][tf].copy(deep=True) for tf in TFS}
    closes = {tf: prepared["closes"][tf].copy() for tf in TFS}
    source_key = source_base + (prepared["frame_signatures"],)

    candidate_key = ("candidates",) + source_key + (int(horizon), tuple(HORIZONS))
    if cache is not None and candidate_key in cache:
        cached = cache[candidate_key]
        havuz = []
        for madde in cached:
            pos, anchor, yon, context_direction, context_strength, quality, *rest = madde
            havuz.append((dict(pos), anchor, yon, context_direction, context_strength, quality,
                          bool(rest[0]) if rest else False))
        return (havuz, frames, closes) if havuz else None

    bad = prepared["bad"]
    atrlar = prepared["atrlar"]
    start, stop = MIN_HISTORY - 1, len(frames["1h"]) - max(HORIZONS)
    if stop <= start:
        return None
    adim = max(1, (stop - start) // HAVUZ_ADAY)
    # Izgara adaylarına ek olarak alarm-çapalı anchorlar aynı doğrulama ve
    # etiketleme hattından geçer; yedinci alan çapayı işaretler.
    alarm_set = set(prepared.get("alarm_anchra") or [])
    indeksler = sorted({*range(start, stop, adim), *alarm_set})
    havuz = []
    for i in indeksler:
        anchor = closes["1h"][i]
        pos = {tf: int(closes[tf].searchsorted(anchor, side="right") - 1) for tf in TFS}
        if any(p < MIN_HISTORY - 1 or p + max(HORIZONS) >= len(frames[tf]) for tf, p in pos.items()):
            continue
        # Her TF'te en uzun yeni ufuk kadar gelecek veri doğrulanır.
        finish = max(closes[tf][p + max(HORIZONS)] for tf, p in pos.items())
        if any(closes[tf][-1] < finish for tf in TFS):
            continue
        ends = {tf: int(closes[tf].searchsorted(finish, side="right") - 1) for tf in TFS}
        if any(bad[tf][ends[tf] + 1] - bad[tf][p - MIN_HISTORY + 1]
               for tf, p in pos.items()):
            continue
        yon = _yon_siniflandir(frames["1h"], i, horizon, atrlar.get("1h"))
        context_direction, context_strength, quality = _kontekst_profili(
            frames, pos, atrlar,
        )
        # Keep the future label and the causal context separate. The former is
        # needed for the balanced quota; the latter is the only quality signal.
        havuz.append((pos, anchor, yon, context_direction, context_strength, quality,
                      i in alarm_set))
    if cache is not None:
        cache[candidate_key] = [
            (dict(pos), anchor, yon, context_direction, context_strength, quality, alarm_mi)
            for pos, anchor, yon, context_direction, context_strength, quality, alarm_mi in havuz
        ]
    return (havuz, frames, closes) if havuz else None


def _quota_path_exists(name: str, kok, *, after_anchor, horizon_index: int,
                       targets: list[str], cache: dict[tuple, Any],
                       memo: dict[tuple, bool] | None = None) -> bool:
    """Return whether the remaining quota has a strictly forward path.

    Direction labels are already the existing result-classification input to the
    quota. This helper does not score or inspect a candidate's future movement;
    it only avoids choosing a locally attractive anchor that makes the declared
    2/2/2 sequence impossible at the next horizon.
    """
    if not targets:
        return True
    if memo is None:
        memo = {}
    memo_key = (horizon_index % len(HORIZONS), str(after_anchor), tuple(targets))
    if memo_key in memo:
        return memo[memo_key]
    horizon = HORIZONS[horizon_index % len(HORIZONS)]
    pool = _aday_havuzu(name, kok, horizon, cache=cache)
    if not pool:
        memo[memo_key] = False
        return False
    for candidate in pool[0]:
        if candidate[1] <= after_anchor or candidate[2] != targets[0]:
            continue
        if _quota_path_exists(
            name, kok, after_anchor=candidate[1],
            horizon_index=horizon_index + 1, targets=targets[1:], cache=cache,
            memo=memo,
        ):
            memo[memo_key] = True
            return True
    memo[memo_key] = False
    return False


# --- `/test` seçim durumu kalıcılığı (rotasyon restart'ta sıfırlanmasın) ---
#
# `_SECIM` bellek-içi olduğu için Render uyku/restart'ında `sembol_sira=0`
# ve `sembol_hedef=None` ile yeniden başlıyordu; otomatik seçim her seferinde
# alfabetik ilk hisseye (AEFES) dönüyordu. Durum artık `FB_SECIM_DURUMU`
# (varsayılan DATA_DIR içi) JSON'ına yazılır; dosya yoksa ilk açılışta
# rastgele bir başlangıç sembolü seçilir. Enjekte edilmiş (test) durumlar
# diske dokunmaz.


_SECIM_DURUMU_ENV = "FB_SECIM_DURUMU"


def _secim_durumu_yolu() -> Path:
    return Path(os.environ.get(_SECIM_DURUMU_ENV, "") or DATA_DIR) / "egitim_secim_durumu.json"


def _secim_durumunu_diskten_yukle(durum: SecimDurumu) -> None:
    """Modül-geneli durumun diskteki kaydını bir kez işleğe al (idempotent).

    Dosya yoksa/kayıt bozuksa rastgele başlangıç sembolü işaretlenir.
    Enjekte durumlar (`durum is not _SECIM`) tamamen atlanır ki
    deterministik testler diske dokunmasın.
    """
    if durum is not _SECIM or durum._disk_yuklendi:
        return
    durum._disk_yuklendi = True
    yol = _secim_durumu_yolu()
    try:
        kayit = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        durum._ilk_acilis_rastgele = True
        return
    if not isinstance(kayit, dict):
        durum._ilk_acilis_rastgele = True
        return
    kota = kayit.get("kota")
    if isinstance(kota, list) and kota and all(
        isinstance(yon, str) and yon in KOTA_YONLERI
        for yon in kota
    ):
        durum.kota = list(kota)
    ufuk = kayit.get("ufuk_sira")
    if isinstance(ufuk, int) and not isinstance(ufuk, bool) and ufuk >= 0:
        durum.ufuk_sira = ufuk
    sira = kayit.get("sembol_sira")
    if isinstance(sira, int) and not isinstance(sira, bool) and sira >= 0:
        durum.sembol_sira = sira
    hedef = kayit.get("sembol_hedef")
    if isinstance(hedef, str) and hedef:
        durum.sembol_hedef = hedef.upper()
    son_ancor = kayit.get("son_ancor")
    if isinstance(son_ancor, dict):
        temiz: dict[str, object] = {}
        for sym, anc in son_ancor.items():
            if isinstance(anc, str):
                try:
                    temiz[str(sym).upper()] = pd.Timestamp(anc)
                except (ValueError, TypeError):
                    continue
            elif isinstance(anc, (int, float)) and not isinstance(anc, bool):
                temiz[str(sym).upper()] = pd.Timestamp(int(anc), unit="ns")
        durum.son_ancor = temiz


def _secim_durumunu_yazili_tut(durum: SecimDurumu) -> None:
    """Başarılı seçim sonrası durumu atomik (tmp+replace) JSON'a yazar."""
    if durum is not _SECIM:
        return
    kayit = {
        "kota": list(durum.kota),
        "ufuk_sira": int(durum.ufuk_sira),
        "sembol_sira": int(durum.sembol_sira),
        "sembol_hedef": durum.sembol_hedef,
        "son_ancor": {
            str(sym): (
                anc.isoformat() if hasattr(anc, "isoformat") else int(anc)
            )
            for sym, anc in durum.son_ancor.items()
        },
    }
    yol = _secim_durumu_yolu()
    try:
        yol.parent.mkdir(parents=True, exist_ok=True)
        gecici = yol.with_name(yol.name + ".tmp")
        gecici.write_text(
            json.dumps(kayit, sort_keys=True), encoding="utf-8"
        )
        gecici.replace(yol)
    except OSError as exc:  # disk yok/dolu: rotasyon en kötü ihtimalle sessizce sıfırlanır
        log.warning("Egitim secim durumu yazilamadi (%s): %s", yol, exc)


def soru_sec(sembol: str = "", *, rng=None, kok=None,
             durum: SecimDurumu | None = None) -> Soru:
    """Düzenli + dengeli pencere seçimi (politika: `SecimDurumu`).

    `durum` verilmezse modül genelindeki `_SECIM` kullanılır; testler taze
    durum enjekte ederek determinizmi doğrular. `rng` kota karışımı içindir.
    """
    durum = _SECIM if durum is None else durum
    with durum.kilit:
        return _soru_sec_kilitli(sembol, rng=rng, kok=kok, durum=durum)


def _soru_sec_kilitli(sembol: str, *, rng, kok, durum: SecimDurumu) -> Soru:
    _secim_durumunu_diskten_yukle(durum)
    karistir = rng or durum.rng or random.SystemRandom()
    semboller = [s for s in arsiv_sembolleri(kok) if sembol_turu(s) == "hisse"]
    if sembol:
        sembol = sembol.strip().upper()
        if sembol not in semboller:
            raise ValueError("Bu hisse arşivde yok; /test ASTOR gibi deneyin.")
    elif not semboller:
        raise ValueError("Yeterli ortak geçmiş ve gelecek içeren geçerli arşiv penceresi bulunamadı.")

    # --- döngü durumu: kota tazesi şimdi; ufuk/ancor/rotasyon yalnız başarıda ilerler.
    if not durum.kota:
        kota = list(KOTA_YONLERI)
        karistir.shuffle(kota)
        durum.kota = kota
        durum.sembol_hedef = None
    horizon = HORIZONS[durum.ufuk_sira % len(HORIZONS)]

    if sembol:
        adaylar = [(sembol, 0)]
        idx0 = 0
    else:
        if durum.sembol_hedef is None:
            # İlk açılış (kalıcı kayıt yok): alfabetik ilk hisse yerine
            # rastgele başlangıç; sıfırlanmış durumda bayrak kapalıdır.
            if durum._ilk_acilis_rastgele:
                durum.sembol_sira = karistir.randrange(len(semboller))
                durum._ilk_acilis_rastgele = False
            durum.sembol_hedef = semboller[durum.sembol_sira % len(semboller)]
        hedef = durum.sembol_hedef
        idx0 = durum.sembol_sira % len(semboller)
        rotasyon = [semboller[(idx0 + k) % len(semboller)] for k in range(len(semboller))]
        if rotasyon and rotasyon[0] != hedef:
            rotasyon = [hedef] + [s for s in rotasyon if s != hedef]
        adaylar = [(name, k) for k, name in enumerate(rotasyon)]

    for name, konum in adaylar:
        try:
            sonuc_havuz = _aday_havuzu(name, kok, horizon, cache=durum.aday_cache)
        except (ValueError, OSError, KeyError, TypeError):
            continue
        if not sonuc_havuz or not sonuc_havuz[0]:
            continue
        havuz, frames, closes = sonuc_havuz
        ancor = durum.son_ancor.get(name)
        ilerleme = [a for a in havuz if ancor is None or a[1] > ancor]
        hedef_yon = durum.kota[0]
        if ilerleme:
            # Never jump back merely because the next quota label is sparse.
            # The direction quota is preferred within the forward candidates;
            # chronological progression remains the hard boundary.
            uygun = [a for a in ilerleme if a[2] == hedef_yon]
            if not uygun:
                uygun = ilerleme
            elif len(durum.kota) > 1:
                # Prefer candidates for which the remaining quota still has a
                # strictly forward path. If several paths exist, quality is
                # evaluated only within the first few eligible candidates.
                path_memo: dict[tuple, bool] = {}
                feasible = [
                    a for a in uygun
                    if _quota_path_exists(
                        name, kok, after_anchor=a[1],
                        horizon_index=durum.ufuk_sira + 1,
                        targets=durum.kota[1:], cache=durum.aday_cache,
                        memo=path_memo,
                    )
                ]
                if feasible:
                    uygun = feasible
        else:
            # Only the end-of-archive wrap may use an older target window.
            uygun = [a for a in havuz if a[2] == hedef_yon] or havuz
        # Keep the chronological progression contract: quality may choose only
        # among the first few eligible windows, never from an unbounded/random
        # part of the archive. The score is causal context, not future result.
        uygun = uygun[:HAREKET_ADAY_PENCERESI] or uygun

        def secim_skoru(aday):
            # Keep a conservative fallback for old/private test doubles that
            # expose only the historic (positions, anchor, direction) tuple.
            context_direction = aday[3] if len(aday) > 3 else "yatay"
            context_strength = float(aday[4]) if len(aday) > 4 else 0.0
            quality = float(aday[5]) if len(aday) > 5 else 0.0
            # Alarm-anchored candidates win over grid candidates when the
            # context fit ties: a real formation has formed but the breakout
            # has not happened yet, so dead/empty windows stay behind.
            alarm_mi = bool(aday[6]) if len(aday) > 6 else False
            if hedef_yon == "yatay":
                # A quota-flat sample is most readable when its already-seen
                # context is range-like rather than a dead/no-data segment.
                context_fit = max(
                    0.0,
                    1.5 - abs(context_strength - YATAY_HAREKET_HEDEF_ATR),
                )
                return (context_fit, alarm_mi, quality, -int(aday[0]["1h"]))
            context_fit = (1.0 if context_direction == hedef_yon else 0.0)
            return (context_fit, alarm_mi, quality, context_strength, -int(aday[0]["1h"]))

        secim = max(uygun, key=secim_skoru)
        # --- durum taahhüdü (yalnız başarıda) ---
        durum.kota.pop(0)
        durum.ufuk_sira += 1
        durum.son_ancor[name] = secim[1]
        if not sembol:
            durum.sembol_sira = (idx0 + konum + 1) % len(semboller)
            durum.sembol_hedef = name
        _secim_durumunu_yazili_tut(durum)
        return Soru(name, frames, closes, secim[0],
                    secrets.token_hex(3).upper(), horizon=horizon)
    raise ValueError("Yeterli ortak geçmiş ve gelecek içeren geçerli arşiv penceresi bulunamadı.")


def sonuc(soru: Soru, tahmin: str):
    if soru.tf not in TFS or soru.horizon not in HORIZONS:
        raise ValueError("Önce zaman dilimi seçilmeli.")
    p, tf, n = soru.positions[soru.tf], soru.tf, soru.horizon
    frame = soru.frames[tf]
    history = frame.iloc[:p + 1]
    bad_positions = np.flatnonzero(_bad(history))
    if len(bad_positions):
        history = history.iloc[int(bad_positions[-1]) + 1:]
    if len(history) < 14:
        raise ValueError("Temiz ATR geçmişi yetersiz; yeni soru açın.")
    atr = float(calculate_atr(history, 14).iloc[-1])
    start, end = float(frame.close.iloc[p]), float(frame.close.iloc[p + n])
    if not math.isfinite(atr) or atr <= 0:
        raise ValueError("ATR hesaplanamadı; yeni soru açın.")
    diff = end - start
    direction = "yukarı" if diff > 1.5 * atr else "aşağı" if diff < -1.5 * atr else "yatay"
    finish = soru.closes[tf][p + n]
    return {"tf": tf, "horizon": n, "tahmin": tahmin, "direction": direction,
            "start": start, "end": end, "diff": diff, "atr": atr, "finish": finish}


def global_to_local_candle_index(global_index: int, *, chart_window_start: int,
                                 chart_candle_count: int) -> int:
    """Map a positional archive candle index into the visible chart window.

    ``chart_window_start`` is the positional archive index of the first candle
    in the same window used by ``_soru_goruntusu`` and the PNG/transform.  The
    result snapshot is contiguous: it keeps the visible causal window and
    appends measured future candles, so the same offset also maps the result
    candles.  Fail closed when a source index is outside the window instead of
    clamping it to an unrelated candle.
    """
    try:
        global_index = int(global_index)
        chart_window_start = int(chart_window_start)
        chart_candle_count = int(chart_candle_count)
    except (TypeError, ValueError):
        raise ValueError("candle index mapping requires integer values") from None
    if chart_candle_count < 1:
        raise ValueError("candle index mapping needs a non-empty chart window")
    local_index = global_index - chart_window_start
    if not 0 <= local_index < chart_candle_count:
        raise ValueError(
            "global candle index is outside the chart window: "
            f"global={global_index}, window_start={chart_window_start}, "
            f"count={chart_candle_count}"
        )
    return local_index


def _soru_goruntusu(soru: Soru, tf: str, *, kare_mum: int | None = None,
                    formasyon_tara: bool = True,
                    stabil: bool = True, motorlar: bool = True) -> dict:
    """Normal grafik hattını yalnız kesitte kapanmış mumlarla çalıştır.

    Sonuç karesi bu görüntünün kopyasına sadece açılan mumları ekler; hiçbir
    analiz motoru geleceği görmez ve canlı domain kayıtları değiştirilmez.

    Test modu bu fonksiyonu `formasyon_tara=False, stabil=False` ile çağırır:
    eğitim karesinde formasyon etiketi ve stabil destek/direnç katmanı
    İSTENMEZ (öznel yönlü ipucu); OB/FVG/yapı motorları aynı nedensel kesimle
    koşmaya devam eder. Varsayılan bayraklar ESKİDİR — araştırma betikleri ve
    normal hattla eşitlik testleri aynı çıktıyı alır.

    `motorlar=False`: temiz soru albümü için hızlı yol — motorlar koşmaz,
    zone katmanı oluşmaz (`anlik_goruntu(sonuclar=None)` ile), önbelleğe
    yazılmaz. OB/FVG katmanlı albüm ve sonuç karesi tam motordur.
    """
    if motorlar and tf in soru.snapshots:
        return deepcopy(soru.snapshots[tf])
    import chart_experience
    import grafik
    import grafik_uret
    from domain_engines.runner import run_domain_engines, run_stabil_domain
    from grafik.core import _ortam_sayi

    p = soru.positions[tf]
    cutoff = soru.closes[tf][p]
    history_start = max(0, p + 1 - 900)
    history = soru.frames[tf].iloc[history_start:p + 1].copy(deep=True)
    candidate, state, warning = None, None, []
    if formasyon_tara:
        candidate, state, warning = grafik_uret._formasyon_tara_ayrintili(history, tf)
    domains = run_domain_engines(soru.sembol, tf, history, isolated=True) if motorlar else None
    if stabil and motorlar:
        try:
            # `kare_uret(stabil_frames=...)` ile aynı nedensel kesim yardımcı
            # fonksiyonu kullanılır; replay ve normal grafik yolu ayrışmasın.
            daily_history, h4_history, stabil_kesim = grafik_uret.stabil_baglami_arsivden(
                soru.frames, cutoff
            )
            domains["stabil"] = run_stabil_domain(
                soru.sembol,
                tf,
                history,
                daily_frame=daily_history,
                h4_frame=h4_history,
                as_of_close=cutoff,
                isolated=True,
            )
            # Canlı `/grafik` yolu (grafik_uret) İKİ katmanı da hesaplıyor; replay
            # yolu yalnız desteği hesapladığı için eğitim/soru karelerinde direnç
            # katmanı hiç görünmüyordu (2026-11-08, §8.1'in kalan izi). Aynı
            # `resistance_for_chart` köprüsü ve aynı nedensel kesim kullanılır.
            # Direnç hatası destek katmanını ve kareyi düşürmez.
            try:
                from domain_engines.stabil.chart_bridge import resistance_for_chart

                domains["stabil_direnc"] = resistance_for_chart(
                    soru.sembol,
                    tf,
                    history,
                    daily_frame=daily_history,
                    hourly_frame=h4_history,
                    as_of_close=stabil_kesim,
                )
            except Exception:  # noqa: BLE001 - direnç hatası eğitim karesini düşürmez
                log.warning(
                    "Eğitim direnç katmanı hesaplanamadı (%s %s)",
                    soru.sembol, tf, exc_info=True,
                )
        except Exception:  # noqa: BLE001 - Stabil hatası eğitim karesini düşürmez
            # Sessizce yutulan bir motor hatası replay/normal karşılaştırmasını
            # yanıltıcı biçimde "eşit" gösterebilir; en azından traceback görünsün.
            log.warning(
                "Eğitim Stabil katmanı hesaplanamadı (%s %s)",
                soru.sembol, tf, exc_info=True,
            )
    snapshot = grafik.anlik_goruntu(
        candidate, tf, history, sonuclar=domains, sembol=soru.sembol,
        simdi=soru.closes[tf][p].to_pydatetime(), veri_kaynagi="arşiv", tarihsel=True,
        etiket_detay=False, kare_mum=kare_mum,
    )
    if state and snapshot.get("formasyon"):
        snapshot["formasyon"]["state"] = state
    if warning:
        snapshot["uyarilar"] = list(snapshot.get("uyarilar") or []) + list(warning)
    # Aynı mod ve eşik normal ciz() ile birebir. Sonuç karesinde aynı
    # bölgelerin/olayların kalması için görünüm geçmiş fiyata göre seçilir.
    mode = str(os.environ.get("GRAFIK_GORUNUM", "odak")).strip().lower()
    snapshot = chart_experience.prepare_view(
        snapshot, mode, max_distance_atr=max(.1, _ortam_sayi("GRAFIK_ODAK_MESAFE_ATR", 3.0)),
    )
    # Bağlam modundaki bölge künyelerinden de gerçek tarih sızmasın.
    for key in ("tum", "cizilen"):
        for zone in (snapshot.get("zone") or {}).get(key) or []:
            zone.pop("zaman", None)
    snapshot["guven"]["kaynak"] = "yerel arşiv"
    # ``anlik_goruntu`` returns ``sol`` relative to the history slice above;
    # keep the corresponding positional archive offset beside the snapshot so
    # result annotations can use the exact same window as the PNG/transform.
    chart_window_start = history_start + int(snapshot.get("sol") or 0)
    visible_count = len(snapshot.get("zamanlar") or [])
    snapshot["replay"] = {"asama": "soru", "hazir_gorunum": True,
                          "kesit": visible_count - 1,
                          "global_window_start": chart_window_start,
                          "global_window_end": chart_window_start + visible_count - 1,
                          "formasyon_etiketi": ("formasyon hesaplanamadı"
                              if any(str(w).startswith("tarama hatası") for w in warning)
                              else "kullanılabilir formasyon yok")}
    if motorlar:
        soru.snapshots[tf] = deepcopy(snapshot)
    return deepcopy(snapshot)


def _sonuc_goruntusu(soru: Soru, tf: str, end: int, *,
                     kare_mum: int | None = None,
                     formasyon_tara: bool = True,
                     stabil: bool = True) -> dict:
    """Soru kadrajını ve katmanları koru; yalnız kapanmış sonuç mumlarını ekle."""
    snapshot = _soru_goruntusu(soru, tf, kare_mum=kare_mum,
                               formasyon_tara=formasyon_tara, stabil=stabil)
    p = soru.positions[tf]
    if end < p or end >= len(soru.frames[tf]):
        raise ValueError("Sonuç mumlarının sınırı geçersiz.")
    future = soru.frames[tf].iloc[p + 1:end + 1]
    for target, column in (("acilis", "open"), ("yuksek", "high"),
                           ("dusuk", "low"), ("kapanis", "close"), ("hacim", "volume")):
        values = future[column].tolist() if column in future else [None] * len(future)
        snapshot[target] = list(snapshot.get(target) or []) + values
    snapshot["zamanlar"] = list(snapshot["zamanlar"]) + list(future.index.to_pydatetime())
    # Dipnot görünür pencereyi tarif eder; yeni mumların hacimsizlikleri de
    # sayılmalı. RVOL/diğer analizler ise soru anında sabit kalır.
    volumes = pd.to_numeric(pd.Series(snapshot["hacim"]), errors="coerce")
    snapshot["hacimsiz_bar"] = int((volumes.isna() | ~np.isfinite(volumes) | (volumes <= 0)).sum())
    # RVOL ve yapı yalnız soru anında hesaplandı; geleceğe ait ölçüm uydurma.
    snapshot["son_kapanis"] = snapshot["kapanis"][-1]
    snapshot["son_bar_ts"] = snapshot["zamanlar"][-1]
    snapshot["bar_sayisi"] = int(snapshot.get("bar_sayisi") or 0) + len(future)
    snapshot["replay"]["asama"] = "sonuc"
    if snapshot["replay"].get("global_window_start") is not None:
        snapshot["replay"]["global_window_end"] = (
            int(snapshot["replay"]["global_window_start"]) + len(snapshot["zamanlar"]) - 1
        )
    return snapshot


def _draw(soru: Soru, tf: str, end: int, path: str, *, result: bool = False,
          answer: dict | None = None, domain: bool = False,
          motorlar: bool = True):
    """Test modu karesi — premium İngilizce çizici (`egitim_grafik`) ile.

    Soru karesi yalnız mumlar (domain=False) veya aynı kadraj + nesnel OB/FVG
    katmanı (domain=True) çizilir; sonuç karesi soru mumlarını aynen koruyup
    gelecek mumları ekler. Stabil destek/direnç ve formasyon taraması test
    karesinde hiç koşmaz (bayraklar aşağıda sabittir). `motorlar=False` yalnız
    temiz soru karesinde kullanılır (hızlı katmansız yol).
    """
    import egitim_grafik

    ortak = {"kare_mum": egitim_grafik.mum_sayisi(),
             "formasyon_tara": False, "stabil": False}
    if result:
        snapshot = _sonuc_goruntusu(soru, tf, end, **ortak)
        asama, domain = "sonuc", False
    else:
        snapshot = _soru_goruntusu(soru, tf, motorlar=motorlar, **ortak)
        asama = "soru"
    yol, meta = egitim_grafik.kare_ciz(
        snapshot, tf, cikti=path, asama=asama, domain=domain, answer=answer)
    if not yol:
        raise RuntimeError("Eğitim grafiği üretilemedi.")
    return meta


def g01_bundle_hazirla(soru: Soru, tf: str, answer: dict, tmp: str | Path) -> dict:
    """Create the three-state, animation-ready G01 bundle for one selected TF.

    The existing four-TF quiz albums continue to use :func:`album_hazirla`.
    This opt-in bundle is produced only after the user answers, so it can carry
    the full selected-TF data while the prediction PNG itself still contains no
    future candles or result label.
    """
    if tf not in TFS:
        raise ValueError(f"G01 için geçersiz zaman dilimi: {tf}")
    if not isinstance(answer, dict):
        raise ValueError("G01 gerçek sonuç sözlüğü olmadan üretilemez")
    p = int(soru.positions[tf])
    end = int(soru.closes[tf].searchsorted(answer["finish"], side="right") - 1)
    if end <= p or end >= len(soru.frames[tf]):
        raise ValueError("G01 sonuç penceresi geçersiz veya gelecek veri eksik")

    import egitim_annotations as annotations
    import egitim_grafik

    common = {
        "kare_mum": egitim_grafik.mum_sayisi(),
        "formasyon_tara": False,
        "stabil": False,
    }
    # One causal snapshot is shared by all three states. The result snapshot
    # adds only measured closed future candles and is used solely to size the
    # common transform; clean/prediction still render only the base candles.
    base = _soru_goruntusu(soru, tf, motorlar=True, **common)
    result_snapshot = _sonuc_goruntusu(soru, tf, end, **common)
    width, height = egitim_grafik._boyut()
    volume_enabled = egitim_grafik._bayrak("EGITIM_GRAFIK_HACIM", False)
    base_candle_count = len(base.get("zamanlar") or [])
    result_candle_count = len(result_snapshot.get("zamanlar") or [])
    base_replay = base.get("replay") or {}
    result_replay = result_snapshot.get("replay") or {}
    chart_window_start = base_replay.get("global_window_start")
    result_window_start = result_replay.get("global_window_start")
    if chart_window_start is None or result_window_start is None:
        raise ValueError("G01 chart window global offset is missing")
    if int(chart_window_start) != int(result_window_start):
        raise ValueError("G01 clean/result chart windows have different global offsets")
    local_start = global_to_local_candle_index(
        p, chart_window_start=int(chart_window_start),
        chart_candle_count=base_candle_count,
    )
    local_end = global_to_local_candle_index(
        end, chart_window_start=int(chart_window_start),
        chart_candle_count=result_candle_count,
    )
    if local_start != base_candle_count - 1:
        raise ValueError("G01 prediction cutoff is not the last local base candle")
    if local_end != result_candle_count - 1:
        raise ValueError("G01 result end is not the last local result candle")

    transform = annotations.build_chart_transform(
        result_snapshot, width=width, height=height,
        candle_count=result_candle_count,
        volume_enabled=volume_enabled,
    )
    prediction_records, prediction_context = annotations.build_annotations(
        base, transform, stage="prediction", derive_ranges=True,
    )
    answer_for_layer = dict(answer)
    answer_for_layer.update({"start_candle": local_start, "end_candle": local_end})
    result_records, result_context = annotations.build_annotations(
        base, transform, stage="result", answer=answer_for_layer,
        start_candle=local_start, end_candle=local_end, derive_ranges=True,
    )

    target = Path(tmp)
    target.mkdir(parents=True, exist_ok=True)
    clean_path = target / "clean.png"
    prediction_path = target / "prediction.png"
    result_path = target / "result.png"
    chart_path = target / "chart.json"
    annotation_path = target / "annotations.json"

    egitim_grafik.kare_ciz(
        base, tf, cikti=str(clean_path), asama="soru", domain=False,
        transform=transform, annotations=[],
    )
    egitim_grafik.kare_ciz(
        base, tf, cikti=str(prediction_path), asama="soru", domain=False,
        transform=transform, annotations=prediction_records,
    )
    egitim_grafik.kare_ciz(
        result_snapshot, tf, cikti=str(result_path), asama="sonuc", answer=answer,
        transform=transform, annotations=prediction_records,
        result_annotations=[item for item in result_records if item.get("layer") == "result"],
        render_result_layer=True,
    )

    chart_document = annotations.build_chart_document(
        result_snapshot, symbol=soru.sembol, timeframe=tf, transform=transform,
        states={
            "clean": {"candle_count": len(base.get("zamanlar") or []),
                      "annotation_layer": False, "result_layer": False},
            "prediction": {"candle_count": len(base.get("zamanlar") or []),
                           "annotation_layer": True, "result_layer": False},
            "result": {"candle_count": len(result_snapshot.get("zamanlar") or []),
                       "annotation_layer": True, "result_layer": True},
        },
        # /test keeps the quiz's historical date-hiding policy. Candle OHLCV
        # remains real and complete; the data reference states why timestamps
        # are absent from this user-facing bundle.
        include_timestamps=False,
    )
    result_info = {
        "prediction": answer.get("tahmin"),
        "actual": answer.get("direction"),
        "correct": bool(answer.get("tahmin") == answer.get("direction")),
        "start_candle": local_start,
        "end_candle": local_end,
        "result_visible_only_in": "result",
    }
    annotation_document = annotations.build_annotations_document(
        symbol=soru.sembol, timeframe=tf, transform=transform,
        prediction=prediction_records, prediction_context=prediction_context,
        result=result_records, result_context=result_context,
        result_info=result_info,
    )
    annotations.write_json(chart_path, chart_document)
    annotations.write_json(annotation_path, annotation_document)

    # G01 intentionally has no manifest sidecar. The two JSON contracts are
    # self-describing and the ZIP is kept to the five files consumed by the
    # renderer/editor.
    bundle_files = (
        "clean.png", "prediction.png", "result.png", "chart.json", "annotations.json",
    )
    zip_path = target / f"G01_{soru.sembol}_{tf}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in bundle_files:
            archive.write(target / name, arcname=name)
    return {
        "zip": str(zip_path),
        "clean": str(clean_path),
        "prediction": str(prediction_path),
        "result": str(result_path),
        "chart": str(chart_path),
        "annotations": str(annotation_path),
        "files": list(bundle_files),
        "market_state": prediction_context.get("market_state"),
        "setup_status": prediction_context.get("setup_status"),
        "education_text": prediction_context.get("education_text"),
        "data_check": prediction_context.get("data_check"),
    }


_PARALEL_KILIT = threading.Lock()
_HAVUZ_IS_KILIT = threading.RLock()
_HAVUZ_FUTURES_LOCK = threading.Lock()
_HAVUZ_FUTURES: dict[int, set] = {}
_HAVUZ = None  # süreç havuzu (EGITIM_PARALEL=surec veya otomatik-açık)
_MOD: str | None = None  # süreç başına bir kez çözülen otomatik mod
# Süreç havuzu bekleme sınırları: askıda kalan bir işçi (spawn/import/CPU
# kilidi) soruyu sessizce sonsuza dek bekletmesin. Albüm karesi sınır aşarsa
# aynı kare seriden üretilir; motor ön hesabı sınır aşarsa loglanır ve
# domain albümü seriden hesaplar. Normal sürede TF karesi saniyeler sürer;
# sınırlar yalnız felaket durumunda devreye girer.
ALBUM_TF_SUREC_SINIRI_SN = 180
MOTOR_ON_SUREC_SINIRI_SN = 180


def _bos_bellek() -> int:
    try:
        return int(os.sysconf("SC_PAGE_SIZE")) * int(os.sysconf("SC_AVPHYS_PAGES"))
    except (AttributeError, ValueError, OSError):
        return 0


def _paralel_mod() -> str:
    """EGITIM_PARALEL: surec | iplik | yok | (boş bırakılmışsa otomatik).

    Otomatik kural: süreç başına bir kez bellek ölçülür — ≥1 GiB boş bellek
    varsa ``surec`` (GIL'siz hız, ~2-4×), yoksa ``yok`` (Render Free gibi
    dar kutularda işçi belleği OOM'a düşmesin). Açık değer her zaman kazanır.
    """
    global _MOD
    v = str(os.environ.get("EGITIM_PARALEL", "")).strip().lower()
    if v in ("iplik", "surec", "yok"):
        return v
    if _MOD is None:
        with _PARALEL_KILIT:
            if _MOD is None:
                bos = _bos_bellek()
                _MOD = "surec" if bos >= 1024 ** 3 else "yok"
                log.info("EGITIM_PARALEL otomatik: %s (boş bellek %.2f GiB)",
                         _MOD, bos / 1024 ** 3)
    return _MOD


def _havuz_isci_sayisi() -> int:
    """Boş belleğe göre havuz işçi sayısı (1-4).

    Her spawn işçisi pandas/matplotlib/domain yığınını ayrıca import eder;
    1-2 GiB'lik kutuda 4 işçi ana süreçle birlikte OOM'a yürüyebilir
    (Render'da restart = o anki /test işinin sessiz kaybı). Ölçüm
    yapılamıyorsa (0) tam kadro varsayılır — yerel geliştirme yolu.
    """
    bos = _bos_bellek()
    if bos <= 0 or bos >= 2 * 1024 ** 3:
        return len(TFS)
    if bos >= 512 * 1024 ** 2:
        return 2
    return 1


def _havuz():
    """Tembel süreç havuzu (spawn); kapanışta yeni havuz oluşturmaz."""
    global _HAVUZ
    if _kapanis_istendi():
        return None
    # submit/teardown ile aynı kilidi kullanmak, pool değiştirme yarışını da
    # kapatır. Test runtime sıfırlandığında yeni bir pool oluşturulabilir.
    with _HAVUZ_IS_KILIT:
        if _kapanis_istendi():
            return None
        with _PARALEL_KILIT:
            if _HAVUZ is None:
                import multiprocessing as mp
                from concurrent.futures import ProcessPoolExecutor

                isci_sayisi = _havuz_isci_sayisi()
                _HAVUZ = ProcessPoolExecutor(max_workers=isci_sayisi,
                                             mp_context=mp.get_context("spawn"))
                log.info(
                    "Eğitim süreç havuzu: %d işçi (boş bellek %.2f GiB)",
                    isci_sayisi, _bos_bellek() / 1024 ** 3,
                )
            return _HAVUZ


def _havuz_future_tamam(pool_id: int, future) -> None:
    """Tamamlanan future'ı yalnızca kendi havuzunun registry'sinden çıkarır."""
    with _HAVUZ_FUTURES_LOCK:
        futures = _HAVUZ_FUTURES.get(pool_id)
        if futures is None:
            return
        futures.discard(future)
        if not futures:
            _HAVUZ_FUTURES.pop(pool_id, None)


def _submit_havuz(havuz, islev, *args):
    """Pool submit'i kapanışla atomik kapılar; closed-pool race'ini yutmaz."""
    if havuz is None or _kapanis_istendi():
        return None
    with _HAVUZ_IS_KILIT:
        # Teardown havuzu global referanstan ayırabilir; eski referansla yeni
        # iş gönderilmesine izin verme.
        if havuz is not _HAVUZ or _kapanis_istendi():
            return None
        try:
            future = havuz.submit(islev, *args)
        except RuntimeError as exc:
            # ProcessPoolExecutor.shutdown() ile submit arasındaki yarışı
            # kapatır; başka RuntimeError'ları sessizce yutmayız.
            if _kapanis_istendi() or "cannot schedule new futures after shutdown" in str(exc):
                return None
            raise
        pool_id = id(havuz)
        with _HAVUZ_FUTURES_LOCK:
            _HAVUZ_FUTURES.setdefault(pool_id, set()).add(future)
        add_done_callback = getattr(future, "add_done_callback", None)
        if callable(add_done_callback):
            add_done_callback(
                lambda done, pool_id=pool_id: _havuz_future_tamam(pool_id, done)
            )
        return future


def _havuz_calisan_isci_leri_durdur(havuz) -> None:
    """Python 3.11 executor kilit döngüsünde kalan çalışanları sonlandırır.

    Normal kapanışta `Future.cancel()` ve `shutdown(wait=False)` kullanılır.
    Yalnız running durumdaki bir future yüzünden executor manager kilidi
    çözülemediğinde, ProcessPoolExecutor'ın public API'si çalışanları zorla
    durdurmadığı için process handle'ları kullanılır.
    """
    processes = getattr(havuz, "_processes", None)
    if processes is None:
        return
    try:
        candidates = list(processes.values())
    except AttributeError:
        candidates = list(processes)
    for process in candidates:
        try:
            if process.is_alive():
                process.terminate()
        except (AttributeError, OSError, RuntimeError) as exc:
            log.debug("Replay işçi terminate edilemedi: %s", exc)
    for process in candidates:
        try:
            process.join(timeout=0.2)
            if process.is_alive() and hasattr(process, "kill"):
                process.kill()
                process.join(timeout=0.2)
        except (AttributeError, OSError, RuntimeError) as exc:
            log.debug("Replay işçi beklenemedi: %s", exc)


def havuz_kapat() -> None:
    """Replay havuzunu idempotent ve submit'lerle yarışmayacak şekilde kapatır."""
    global _HAVUZ
    with _HAVUZ_IS_KILIT:
        with _PARALEL_KILIT:
            havuz = _HAVUZ
            _HAVUZ = None
    if havuz is None:
        return

    # Executor'ın iç _shutdown_lock'ını beklemeden önce kuyudaki işleri
    # açıkça iptal et. Özellikle havuz ısıtma thread'i future.result() beklerken
    # shutdown'a girmek, executor manager thread'i ile kilit döngüsü oluşturur.
    pool_id = id(havuz)
    with _HAVUZ_FUTURES_LOCK:
        futures = tuple(_HAVUZ_FUTURES.pop(pool_id, ()))
    for future in futures:
        try:
            future.cancel()
        except Exception as exc:  # noqa: BLE001 - teardown diğer işlere devam etsin
            log.debug("Replay future iptali başarısız: %s", exc)
    # Havuz artık global referanstan ayrıldı; kalan çalışanları durdurmak,
    # running durumuna rağmen kuyuda asılı kalan future'ların manager kilidini
    # tutmasını önler.
    _havuz_calisan_isci_leri_durdur(havuz)

    # Executor'ın kendi shutdown kilidi bazı Python 3.11 süreç havuzu
    # durumlarında manager thread'i ile kilitlenebilir. Ana bot döngüsünü
    # sonsuza dek bloke etmemek için kapatmayı kısa süreli bir daemon thread'e
    # ver; normal durumda zaten hemen tamamlanır.
    def _shutdown() -> None:
        try:
            havuz.shutdown(wait=False, cancel_futures=True)
        except RuntimeError:
            log.debug("Replay havuzu zaten kapatılmış", exc_info=True)
        except Exception as exc:  # noqa: BLE001 - kapanış diğer adımları engellemesin
            log.debug("Replay havuzu kapatılamadı: %s", exc)

    closer = threading.Thread(
        target=_shutdown, name="replay-havuz-kapatma", daemon=True,
    )
    closer.start()
    closer.join(timeout=1.0)
    if closer.is_alive():
        log.warning("Replay havuzu kapatma zaman aşımında; çalışanlar durduruldu")


def _isit_isci() -> str:
    """İşçiyi modül + motor + matplotlib (font önbelleği) ile ısıtır."""
    import chart_experience  # noqa: F401 - işçi importunu önceden öde
    import egitim_grafik
    import grafik  # noqa: F401
    import grafik_uret  # noqa: F401
    from domain_engines.runner import run_domain_engines  # noqa: F401

    egitim_grafik._matplotlib_hazirla()
    return "hazir"


def havuz_baslat() -> None:
    """Süreç havuzunu arka planda ısıt — ilk /test hazır worker bulsun."""
    if _kapanis_istendi() or _paralel_mod() != "surec":
        return

    def _isit():
        try:
            h = _havuz()
            if h is None:
                return
            for _ in range(len(TFS)):
                if _kapanis_istendi():
                    break
                gelecek = _submit_havuz(h, _isit_isci)
                if gelecek is None:
                    break
                gelecek.result(timeout=180)
            log.info("Eğitim süreç havuzu ısıtıldı (%d işçi).", len(TFS))
        except Exception:  # noqa: BLE001 - ısınma botu düşürmesin
            log.warning("Eğitim süreç havuzu ısıtılamadı", exc_info=True)

    threading.Thread(target=_isit, daemon=True, name="replay-havuz-isitma").start()


def _motor_isci(soru: Soru, tf: str):
    """Süreç işçisi: tek TF tam motor görüntüsü; ``(tf, snapshot)`` taşır."""
    try:
        import egitim_grafik
        _soru_goruntusu(soru, tf, kare_mum=egitim_grafik.mum_sayisi(),
                        formasyon_tara=False, stabil=False)
        return tf, soru.snapshots.get(tf)
    except Exception:  # noqa: BLE001 - ön hesap hatası domain albümünü düşürmesin
        log.warning("Ön motor hesabı başarısız (%s)", tf, exc_info=True)
        return tf, None


def _motor_on_basla(soru: Soru):
    """Motor hesabını arka planda başlat; dönen çağrıdan beklenir.

    Süreç modunda iş havuza verilir (GIL'siz, temiz albüm çizimiyle eşzamanlı);
    seri modda arka plan iş parçacığında koşar. Telegram gönderimi GIL'i
    bıraktığı için motorlar gönderim I/O'suyla örtüşür. Dönen nesne
    ``katil()`` — hataları loglar, domain albümü eksik snapshot'ı kendi yolundan
    yeniden hesaplar.
    """
    if _kapanis_istendi():
        return lambda: None
    if _paralel_mod() == "surec":
        h = _havuz()
        if h is None:
            return lambda: None
        gelecek = []
        for tf in TFS:
            future = _submit_havuz(h, _motor_isci, soru, tf)
            if future is None:
                break
            gelecek.append(future)

        def katil():
            if _kapanis_istendi():
                return
            for g in gelecek:
                try:
                    tf, snap = g.result(timeout=MOTOR_ON_SUREC_SINIRI_SN)
                except TimeoutError:
                    # Ön hesap yalnız ısıtmadır: askıda işçi soruyu bekletmesin,
                    # eksik snapshot domain albümünde seriden hesaplanır.
                    log.warning(
                        "Ön motor hesabı %.0f sn içinde dönmedi; domain albümü seriden hesaplayacak",
                        MOTOR_ON_SUREC_SINIRI_SN,
                    )
                    continue
                except Exception:  # noqa: BLE001
                    log.warning("Ön motor hesabı havuzdan dönmedi", exc_info=True)
                    continue
                if snap is not None and tf not in soru.snapshots:
                    soru.snapshots[tf] = snap  # worker kopyası ana sürece taşınır
        return katil

    t = threading.Thread(target=_motor_on_hesap, args=(soru,),
                         daemon=True, name="replay-motor-on")
    t.start()

    def katil():
        # Sınırsız join, askıda motor hesabında soruyu sonsuza bekletmesin:
        # süre aşılırsa domain albümü eksik snapshot'ı seriden hesaplar.
        t.join(timeout=MOTOR_ON_SUREC_SINIRI_SN)
        if t.is_alive():
            log.warning(
                "Ön motor hesabı %.0f sn içinde dönmedi; domain albümü seriden hesaplayacak",
                MOTOR_ON_SUREC_SINIRI_SN,
            )

    return katil


def _motor_on_hesap(soru: Soru) -> None:
    """4 TF tam görüntüyü seri arka planda hesaplar (gönderim I/O'suyla örtüşür)."""
    import egitim_grafik

    for tf in TFS:
        if _kapanis_istendi():
            return
        try:
            _soru_goruntusu(soru, tf, kare_mum=egitim_grafik.mum_sayisi(),
                            formasyon_tara=False, stabil=False)
        except Exception:  # noqa: BLE001 - ön hesap hatası domain albümünü düşürmesin
            log.warning("Ön motor hesabı başarısız (%s)", tf, exc_info=True)


def _album_isci(paket):
    """Süreç işçisi: tek TF motor+render; önbelleğe yazılan snapshot'ı geri taşır."""
    soru, tf, end, path, result, answer, domain, motorlar = paket
    _draw(soru, tf, end, path, result=result, answer=answer, domain=domain,
          motorlar=motorlar)
    return tf, end, path, soru.snapshots.get(tf)


def album_hazirla(soru: Soru, tmp, *, answer=None, domain: bool = False,
                  motorlar: bool | None = None):
    """4 TF karesi üretir — TF başına ayrı iş, sonuç TFS düzeninde.

    `domain=False` (soru): temiz, yalnız mumlar — ilk gönderilen albüm.
    `domain=True` (soru): aynı kadraj + nesnel OB/FVG/BOS-CHoCH katmanı —
    ikinci gönderilen albüm; stabil destek/direnç bu katmanda da YOKTUR.
    `answer` (sonuç): soru mumlarını koruyup gelecek mumları ekler, temiz stil.
    `motorlar`: None = otomatik; temiz soru albümü motor komütasyonu yapmaz
    (katmansız hızlı kare — zone katmanı `domain` albümünde hesaplanır),
    diğer albümler tam motordur. Paralellik `EGITIM_PARALEL` ile seçilir.
    """
    if _kapanis_istendi():
        return [], []
    if motorlar is None:
        motorlar = not (answer is None and not domain)
    isler = []
    for tf in TFS:
        p = soru.positions[tf]
        end = p if answer is None else int(soru.closes[tf].searchsorted(answer["finish"], side="right") - 1)
        sonek = "-analiz" if (domain and answer is None) else ""
        path = str(Path(tmp) / (tf + sonek + ".png"))
        isler.append((tf, end, path))

    def _tek(is_):
        tf, end, path = is_
        meta = _draw(soru, tf, end, path, result=answer is not None, answer=answer,
                     domain=domain and answer is None, motorlar=motorlar)
        return tf, end, path, meta, None

    mod = _paralel_mod()
    if mod == "yok" or len(isler) < 2:
        sonuclar = [_tek(is_) for is_ in isler]
    elif mod == "surec":
        paketler = [(soru, tf, end, path, answer is not None, answer,
                     domain and answer is None, motorlar)
                    for tf, end, path in isler]
        h = _havuz()
        if h is None:
            return [], []
        futures = []
        for paket in paketler:
            future = _submit_havuz(h, _album_isci, paket)
            if future is None:
                return [], []
            futures.append(future)
        sonuclar = []
        for idx, future in enumerate(futures):
            if _kapanis_istendi():
                return [], []
            try:
                tf, end, path, snap = future.result(timeout=ALBUM_TF_SUREC_SINIRI_SN)
            except TimeoutError:
                # İşçi askıda: bu kareyi havuza sonsuza dek bekleme, seriden
                # üret. İptal denenir ama çalışan işçi zorla durdurulamaz;
                # havuz kapanışı mevcut yolundan sorumludur.
                tf_kayip, end_kayip, path_kayip = isler[idx]
                log.warning(
                    "Eğitim karesi süreç havuzunda %.0f sn içinde dönmedi (%s); seri üretiliyor",
                    ALBUM_TF_SUREC_SINIRI_SN, tf_kayip,
                )
                try:
                    future.cancel()
                except Exception:  # noqa: BLE001 - iptal denemesi akışı düşürmesin
                    log.debug("Zaman aşımına uğrayan future iptal edilemedi", exc_info=True)
                sonuclar.append(_tek((tf_kayip, end_kayip, path_kayip)))
                continue
            if snap is not None and tf not in soru.snapshots:
                soru.snapshots[tf] = snap  # işçi önbelleği ana sürece taşınır
            sonuclar.append((tf, end, path, None, snap))
    else:
        if _kapanis_istendi():
            return [], []
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(isler)) as executor:
            sonuclar = list(executor.map(_tek, isler))

    paths, captions = [], []
    for tf, end, path, meta, _snap in sonuclar:
        paths.append(path)
        label = {"1h": "1s", "2h": "2s", "4h": "4s", "1d": "1g"}[tf]
        if answer is None:
            asama = "Analiz" if domain else "Soru"
            captions.append(f"{soru.sembol} · {label} · {asama}")
        else:
            p = soru.positions[tf]
            ek = " · bu sürede yeni mum kapanmadı" if end == p else f" · {end - p} yeni mum"
            captions.append(f"{soru.sembol} · {label} · Sonuç{ek}")
    return paths, captions


def _album_gonder(paths, captions, notifier, halen_gecerli) -> int | None:
    """Kesin ret dışında tekil tekrar yapma; belirsiz teslimde None döndür."""
    from transport.telegram import foto_gonder, medya_grubu_gonder, medya_kesin_reddedildi

    if _kapanis_istendi() or not halen_gecerli():
        return 0
    if len(paths) >= 2:
        try:
            ok, reason = medya_grubu_gonder(paths, captions=captions, notifier=notifier)
        except Exception:  # noqa: BLE001 - API kabul edip yanıtı kaybetmiş olabilir
            log.warning("Eğitim albümünün teslimi belirsiz; tekil tekrar yapılmadı.")
            return None
        if ok:
            return len(paths)
        if not medya_kesin_reddedildi(reason):
            log.warning("Eğitim albümünün teslimi belirsiz; tekil tekrar yapılmadı.")
            return None
    sent = 0
    for path, caption in zip(paths, captions):
        if not halen_gecerli():
            break
        try:
            ok, _ = foto_gonder(path, notifier=notifier, caption=caption)
            sent += int(bool(ok))
        except Exception:  # noqa: BLE001 - kalan karelerin teslimini engelleme
            log.warning("Eğitim karesi gönderilemedi.")
    return sent


def _sonuc_metni(result: dict, delivered: int | None, *,
                 bundle_delivered: bool | None = None,
                 bundle_info: Mapping[str, Any] | None = None) -> str:
    from reporting.format import sayi, tf_kisa

    def signed(value, decimals):
        return ("+" if value >= 0 else "−") + sayi(abs(value), decimals)

    correct = result["tahmin"] == result["direction"]
    percent = result["diff"] / result["start"] * 100
    lines = [f"{'✅' if correct else '❌'} Tahmin: {result['tahmin']} · Sonuç: {result['direction']}",
             f"{tf_kisa(result['tf'])} · {result['horizon']} kapanmış mum",
             f"Kapanış: {sayi(result['start'], 4)} → {sayi(result['end'], 4)}",
             f"Değişim: {signed(result['diff'], 4)} ({signed(percent, 2)}%)",
             f"ATR: {sayi(result['atr'], 4)} · yatay sınır: ±{sayi(1.5 * result['atr'], 4)}"]
    if delivered is None:
        lines.append("⚠️ Sonuç albümünün teslimi belirsiz; çift gönderimi önlemek için tekrar denenmedi.")
    elif delivered < len(TFS):
        lines.append(f"⚠️ Sonuç görsellerinden {delivered}/{len(TFS)} tanesinin teslimi doğrulandı.")
    if bundle_delivered is True:
        lines.append("🎬 G01 video paketi gönderildi: clean/prediction/result PNG + chart.json + annotations.json.")
    elif bundle_delivered is False:
        lines.append("⚠️ G01 video paketi oluşturulamadı veya Telegram'a teslim edilemedi; sonuç albümü gönderildi.")
    if bundle_info and bundle_info.get("education_text"):
        lines.append("")
        lines.append(str(bundle_info["education_text"]))
        lines.append("Educational chart reading only; not a personal trading recommendation.")
    lines.append("Yeni soru: /test")
    return "\n".join(lines)


class Session:
    """Tek DM ve en fazla bir açık soru; kod eski gecikmiş yanıtları reddeder."""
    def __init__(self):
        self.lock = threading.RLock()
        self.current = None
        self.generation = 0
        self.busy = False
        self.pending = None

    def _schedule(self, job, generation):
        if _kapanis_istendi():
            return
        with self.lock:
            if _kapanis_istendi() or generation != self.generation:
                return
            if self.busy:
                self.pending = (job, generation)
                return
            self.busy = True
            threading.Thread(target=job, daemon=True, name="replay-egitim").start()

    def _finished(self):
        with self.lock:
            self.busy = False
            pending, self.pending = self.pending, None
            if pending:
                self._schedule(*pending)

    def yeni(self, arg, notifier):
        if _kapanis_istendi():
            return None
        from telegram_commands import ArkaPlanYaniti
        symbol = str(arg or "").strip().upper()
        if symbol and not re.fullmatch(r"[A-Z0-9]{1,12}", symbol):
            return "Kullanım: /test veya /test ASTOR"
        with self.lock:
            self.generation += 1
            generation = self.generation
            self.current = None
            self.pending = None
        def gecerli():
            with self.lock:
                return generation == self.generation

        def job():
            # Aşama logları: Render'da "⏳ geldi, görsel gelmedi" vakasında
            # sürenin hangi aşamada kaldığı logdan okunabilsin; sessizlik
            # artık hangi adımın yavaşladığını gizlemez.
            baslangic = time.monotonic()
            try:
                try:
                    question = soru_sec(symbol)
                except ValueError as error:
                    if gecerli():
                        notifier.send_to_chat(f"❌ {error}", notifier.chat_id)
                    return
                log.info(
                    "Eğitim sorusu seçildi (%s, %.1f sn)",
                    getattr(question, "sembol", "?"), time.monotonic() - baslangic,
                )
                with tempfile.TemporaryDirectory(prefix="replay_egitim_") as tmp:
                    paths, captions = album_hazirla(question, tmp)
                    log.info(
                        "Eğitim temiz albümü hazır (%d kare, %.1f sn); gönderiliyor",
                        len(paths), time.monotonic() - baslangic,
                    )
                    # Motorlar temiz albüm çizimiyle VE gönderim I/O'suyla
                    # eşzamanlı koşar; domain albümü hazır snapshot bulur.
                    katil = _motor_on_basla(question)
                    sent_count = _album_gonder(paths, captions, notifier, gecerli)
                    log.info(
                        "Eğitim temiz albümü gönderildi (%s/%d, %.1f sn); motor ön hesabı bekleniyor",
                        sent_count, len(TFS), time.monotonic() - baslangic,
                    )
                    katil()
                    log.info(
                        "Eğitim motor ön hesabı bitti (%.1f sn); analiz albümü hazırlanıyor",
                        time.monotonic() - baslangic,
                    )
                    if not gecerli():
                        return
                    if sent_count is None:
                        notifier.send_to_chat(
                            "⚠️ Soru albümünün teslimi belirsiz; çift gönderimi önlemek için "
                            "tekrar denenmedi ve soru iptal edildi. Yeniden denemek için /test yazın.",
                            notifier.chat_id)
                        return
                    if sent_count != len(TFS):
                        notifier.send_to_chat(
                            f"⚠️ Soru görsellerinden {sent_count}/{len(TFS)} tanesinin teslimi doğrulandı; "
                            "soru iptal edildi. Yeniden denemek için /test yazın.", notifier.chat_id)
                        return
                    # İkinci albüm: aynı kadrajın OB/FVG analizli hâli. Temiz
                    # albüm zaten teslim edildiyse bu adım BEST-EFFORT'tur:
                    # belirsiz/eksik teslimde soru İPTAL EDİLMEZ, uyarılır.
                    d_paths, d_captions = album_hazirla(question, tmp, domain=True)
                    log.info(
                        "Eğitim analiz albümü hazır (%d kare, %.1f sn); gönderiliyor",
                        len(d_paths), time.monotonic() - baslangic,
                    )
                    d_count = _album_gonder(d_paths, d_captions, notifier, gecerli)
                    log.info(
                        "Eğitim analiz albümü gönderildi (%s/%d, %.1f sn)",
                        d_count, len(TFS), time.monotonic() - baslangic,
                    )
                    if gecerli() and d_count != len(TFS):
                        notifier.send_to_chat(
                            "⚠️ Analiz katmanlı görsellerin gönderimi tamamlanamadı; "
                            "soru açık kalıyor, temiz grafiklerle tahmin yapabilirsiniz.",
                            notifier.chat_id)
                    with self.lock:
                        if generation != self.generation:
                            return
                        if getattr(question, "horizon", None) not in HORIZONS:
                            question.horizon = random.SystemRandom().choice(HORIZONS)
                        self.current = question
                    log.info(
                        "Eğitim sorusu tamamlandı (%s, %.1f sn); soru metni gönderiliyor",
                        getattr(question, "sembol", "?"), time.monotonic() - baslangic,
                    )
                    sent = notifier.send_to_chat(
                        f"{question.sembol} · 8 kare aynı ana kadar kapanan mumları gösterir: "
                        "önce 4 temiz grafik, ardından aynı anın OB/FVG analizli hâli.\n"
                        f"Tahmin ufku: seçtiğiniz zaman diliminde {question.horizon} kapanmış mum "
                        "(yatay: ±1,5 ATR).\n"
                        "Zaman dilimi ve yönü birlikte yazabilirsiniz: ör. 1s aşağı "
                        f"(veya yalnız TF: 4s {question.code})", notifier.chat_id)
                    if not sent:
                        with self.lock:
                            if generation == self.generation and self.current is question:
                                self.current = None
            except Exception:  # noqa: BLE001 - eğitim hatası komut işleyicisini durdurmasın
                log.exception("Eğitim sorusu hazırlanamadı")
                with self.lock:
                    current = generation == self.generation
                    if current:
                        self.current = None
                if current:
                    notifier.send_to_chat("Eğitim sorusu hazırlanamadı; arşiv ve grafik bağımlılıklarını kontrol edin.", notifier.chat_id)
            finally:
                self._finished()
        return ArkaPlanYaniti("⏳ Geçmiş soru hazırlanıyor; önceki açık soru iptal edildi.",
                              lambda: self._schedule(job, generation))

    def cevap(self, text, notifier):
        if _kapanis_istendi():
            return None
        from telegram_commands import ArkaPlanYaniti
        raw_parts = str(text or "").strip().split()
        if not raw_parts:
            return None
        tf_aliases = {"1h": "1h", "1s": "1h", "2h": "2h", "2s": "2h",
                      "4h": "4h", "4s": "4h", "1d": "1d", "1g": "1d"}
        yon_aliases = {"yukarı": "yukarı", "yukari": "yukarı",
                       "aşağı": "aşağı", "asagi": "aşağı", "yatay": "yatay"}
        with self.lock:
            q = self.current
            if q is None:
                return None
            tokens = [tok.lower() for tok in raw_parts]
            # Soru kodu zorunlu değildir; ancak kullanıcı açıkça kod yazdıysa
            # eski/yanlış soru kodu gecikmiş yanıt olarak reddedilir.
            if len(tokens) >= 2:
                last_upper = raw_parts[-1].upper()
                if last_upper == str(q.code).upper():
                    tokens = tokens[:-1]
                elif (
                    last_upper.lower() not in tf_aliases
                    and last_upper.lower() not in yon_aliases
                    and re.fullmatch(r"[A-Z0-9]{4,10}", last_upper)
                ):
                    return (
                        "Eski veya hatalı soru kodu; kod yazmadan doğrudan "
                        "ör. 1s aşağı şeklinde yanıtlayabilirsiniz."
                    )

            secilen_tf = None
            secilen_yon = None
            taninmayan = []
            for tok in tokens:
                if secilen_tf is None and tok in tf_aliases:
                    secilen_tf = tf_aliases[tok]
                elif secilen_yon is None and tok in yon_aliases:
                    secilen_yon = yon_aliases[tok]
                else:
                    taninmayan.append(tok)

            if taninmayan or (secilen_tf is None and secilen_yon is None):
                if q.tf is None:
                    return (
                        f"Zaman dilimi ve yön yazın (ör. 1s aşağı) veya "
                        f"önce zaman dilimi seçin: 1s, 2s, 4s, 1g."
                    )
                return "Yukarı, yatay veya aşağı yazın (ör. aşağı veya 1s aşağı)."

            if secilen_tf is not None:
                q.tf = secilen_tf
            if getattr(q, "horizon", None) not in HORIZONS:
                q.horizon = random.SystemRandom().choice(HORIZONS)

            if secilen_yon is None:
                from reporting.format import tf_kisa
                return (
                    f"{tf_kisa(q.tf)} · {q.horizon} kapanmış mum sonra yön?\n"
                    "Yukarı, yatay veya aşağı yazın. Yatay: başlangıç kapanışına "
                    "göre ±1,5 ATR aralığı (sınırlar dahil)."
                )

            if q.tf is None:
                return "Zaman dilimini de belirtin: ör. 1s aşağı (1s, 2s, 4s veya 1g)."

            yon = secilen_yon
            try:
                result = sonuc(q, yon)
            except ValueError as error:
                self.current = None
                return f"❌ {error}"
            self.current = None
            generation = self.generation
        def gecerli():
            with self.lock:
                return generation == self.generation

        def job():
            baslangic = time.monotonic()
            sent_count = 0
            bundle_delivered: bool | None = None
            bundle_info: dict[str, Any] | None = None
            try:
                with tempfile.TemporaryDirectory(prefix="replay_egitim_") as tmp:
                    paths, captions = album_hazirla(q, tmp, answer=result)
                    log.info(
                        "Eğitim sonuç albümü hazır (%d kare, %.1f sn); gönderiliyor",
                        len(paths), time.monotonic() - baslangic,
                    )
                    sent_count = _album_gonder(paths, captions, notifier, gecerli)
                    log.info(
                        "Eğitim sonuç albümü gönderildi (%s/%d, %.1f sn)",
                        sent_count, len(TFS), time.monotonic() - baslangic,
                    )
                    # The legacy four-TF result album is unchanged. G01 is an
                    # additional selected-TF ZIP document, sent only after the
                    # measured result exists; no result can leak into prediction.
                    if gecerli():
                        try:
                            bundle_info = g01_bundle_hazirla(q, result["tf"], result, tmp)
                            from transport.telegram import belge_gonder

                            ok, detail = belge_gonder(
                                bundle_info["zip"], notifier=notifier,
                                caption=(
                                    f"G01 video package · {q.sembol} · "
                                    f"{result['tf'].upper()} · clean/prediction/result + JSON"
                                ),
                            )
                            bundle_delivered = bool(ok)
                            if not ok:
                                log.warning("G01 paketi Telegram'a gönderilemedi: %s", detail)
                        except Exception:  # noqa: BLE001 - bundle is additive to the result
                            bundle_delivered = False
                            log.exception("G01 video paketi hazırlanamadı")
            except Exception:  # noqa: BLE001 - sayısal sonucu grafik hatası gizlemesin
                log.exception("Eğitim sonuç grafikleri hazırlanamadı")
            finally:
                try:
                    if gecerli():
                        notifier.send_to_chat(
                            _sonuc_metni(
                                result, sent_count,
                                bundle_delivered=bundle_delivered,
                                bundle_info=bundle_info,
                            ),
                            notifier.chat_id,
                        )
                except Exception:  # noqa: BLE001 - ağ hatası sonraki işi kilitlemesin
                    log.warning("Eğitim sonuç metni gönderilemedi.")
                finally:
                    self._finished()
        return ArkaPlanYaniti("⏳ Sonuç hazırlanıyor.", lambda: self._schedule(job, generation))


        return ArkaPlanYaniti("⏳ Sonuç hazırlanıyor.", lambda: self._schedule(job, generation))


session = Session()
