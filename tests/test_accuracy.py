"""
Doğruluk testi - Sentetik + Random + Shuffle
Manuel olmadan sistem ne kadar doğru?

1. Sentetik üçgenler (ground truth belli) - detection rate
   a) "son barda canlı" — radar şu an ne görüyor?
   b) "seride herhangi bir bar" — formasyon kuruldu mu? (lifecycle kırılımı başarıdır)
2. Random walk - false positive rate ("şu an canlı formasyon" oranı; Pine'da da pivot
   çizgili üçgenler rastgele yürüyüşte doğal olarak oluşur, kullanıcı bunu bilir)
3. Shuffle - zaman sırası bozulunca pattern KALMAMALI (Pine-birebir S1 taramasının testi)
"""

# This exploratory script reads a local test cache only when run directly. It is
# not a deterministic unit test and must not touch bot_data during pytest collection.
if __name__ != "__main__":
    import pytest
    pytest.skip("manual exploratory script; run with FORMATION_BOT_EXPLORATORY_DATA_DIR", allow_module_level=True)

import os
import sys
from pathlib import Path
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _exploratory_data_dir():
    raw = os.environ.get("FORMATION_BOT_EXPLORATORY_DATA_DIR", "").strip()
    if not raw:
        raise SystemExit("Set FORMATION_BOT_EXPLORATORY_DATA_DIR to an existing disposable test-cache directory.")
    target = Path(raw).expanduser().resolve()
    real_cache = (Path(__file__).resolve().parent.parent / "bot_data").resolve()
    if target == real_cache or real_cache in target.parents:
        raise SystemExit("Refusing to read the repository's real bot_data cache.")
    if not target.is_dir():
        raise SystemExit("The explicit exploratory test-cache directory must already exist.")
    return str(target)


import pandas as pd
import numpy as np
from patterns import (find_best_triangle_candidate, find_best_flag_candidate, calculate_atr,
                      find_pivots, scan_for_first_detection, ArgentEngine)
from config import get_profile_params
import random

EXPLORATORY_DATA_DIR = _exploratory_data_dir()

# Test_triangle'daki fonksiyonları kopyala (import edemiyoruz çünkü orada random seed var)
def create_perfect_symmetrical_triangle(n_bars=250, noise_level=0.0):
    """Simetrik üçgen + gürültü seviyesi"""
    np.random.seed(None)
    dates = pd.date_range(end=pd.Timestamp.now(), periods=n_bars, freq='h')
    close = []
    for i in range(n_bars):
        # Daralan üçgen: üst aşağı, alt yukarı
        progress = i / n_bars
        upper_line = 110 - progress * 15  # 110 -> 95
        lower_line = 90 + progress * 10   # 90 -> 100
        mid = (upper_line + lower_line) / 2
        # Gürültü
        c = mid + np.random.randn() * noise_level
        # Sınırlar içinde tut
        c = max(lower_line + 0.5, min(upper_line - 0.5, c))
        # Pivotlar için net noktalar
        if i % 30 == 15:
            c = upper_line - 0.2
        elif i % 30 == 0:
            c = lower_line + 0.2
        close.append(c)
    
    high = [c + abs(np.random.randn()*0.1)+0.1 for c in close]
    low = [c - abs(np.random.randn()*0.1)-0.1 for c in close]
    open_ = [c + np.random.randn()*0.05 for c in close]
    df = pd.DataFrame({'open': open_, 'high': high, 'low': low, 'close': close, 'volume': np.random.randint(1000000, 4000000, n_bars)}, index=dates)
    return df

def create_ascending_triangle(n_bars=250, noise_level=0.0):
    np.random.seed(None)
    dates = pd.date_range(end=pd.Timestamp.now(), periods=n_bars, freq='h')
    close = []
    for i in range(n_bars):
        progress = i / n_bars
        upper_line = 105  # Yatay
        lower_line = 90 + progress * 12  # Yukarı
        mid = (upper_line + lower_line) / 2
        c = mid + np.random.randn() * noise_level
        c = max(lower_line + 0.5, min(upper_line - 0.5, c))
        if i % 25 == 12:
            c = upper_line - 0.2
        elif i % 25 == 0:
            c = lower_line + 0.2
        close.append(c)
    high = [c + abs(np.random.randn()*0.1)+0.1 for c in close]
    low = [c - abs(np.random.randn()*0.1)-0.1 for c in close]
    open_ = [c + np.random.randn()*0.05 for c in close]
    df = pd.DataFrame({'open': open_, 'high': high, 'low': low, 'close': close, 'volume': np.random.randint(1000000, 4000000, n_bars)}, index=dates)
    return df

def create_random_walk(n_bars=250):
    np.random.seed(None)
    dates = pd.date_range(end=pd.Timestamp.now(), periods=n_bars, freq='h')
    close = 100 + np.cumsum(np.random.randn(n_bars) * 0.5)
    high = close + np.abs(np.random.randn(n_bars) * 0.2)
    low = close - np.abs(np.random.randn(n_bars) * 0.2)
    open_ = close + np.random.randn(n_bars) * 0.1
    df = pd.DataFrame({'open': open_, 'high': high, 'low': low, 'close': close, 'volume': np.random.randint(1000000, 4000000, n_bars)}, index=dates)
    return df

print("=== DOĞRULUK TESTİ ===\n")

# 1. Sentetik üçgen - gürültü seviyesine göre detection rate
print("1. Sentetik Üçgen Detection Rate (ground truth belli)\n")
for noise in [0.0, 0.1, 0.3, 0.6, 1.0]:
    found_last = 0
    found_any = 0
    total = 20
    qualities = []
    for _ in range(total):
        # Rastgele tip seç
        typ = random.choice(['sym', 'asc'])
        if typ == 'sym':
            df = create_perfect_symmetrical_triangle(250, noise_level=noise)
        else:
            df = create_ascending_triangle(250, noise_level=noise)
        cand, _ = find_best_triangle_candidate(df, profile="Dengeli", verbose=False)
        if cand and cand.valid:
            found_last += 1
            qualities.append(cand.raw_quality)
        hit, _snap = scan_for_first_detection(df, families=("Üçgen", "Kama"))
        if hit:
            found_any += 1
    avg_q = sum(qualities)/len(qualities) if qualities else 0
    print(f"  Gürültü {noise:.1f}: son barda canlı {found_last}/{total} ({found_last/total*100:.0f}%) | "
          f"seride tespit {found_any}/{total} ({found_any/total*100:.0f}%) ort kalite {avg_q:.0f}")

# 2. Random walk false positive
print("\n2. Random Walk False Positive (olmaması lazım)\n")
found_random = 0
total_random = 50
for _ in range(total_random):
    df = create_random_walk(250)
    cand, _ = find_best_triangle_candidate(df, profile="Dengeli", verbose=False)
    if cand and cand.valid:
        found_random += 1
print(f"  Random {total_random} denemede {found_random} pattern bulundu ({found_random/total_random*100:.1f}%)")
print(f"  Beklenen: <%5, ideal <%2 (şu anki sistem {found_random/total_random*100:.1f}%)")

# 3. Shuffle test - yalnızca açıkça verilen test-cache frame'ini karıştır
print("\n3. Shuffle Test (açıkça verilen cache frame'inde pattern kalmamalı)\n")
from data import StockDequeManager
mgr = StockDequeManager(data_dir=EXPLORATORY_DATA_DIR)
df_cache = mgr.to_dataframe("THYAO")
if df_cache is not None:
    # Shuffle close fiyatlarını karıştır ama OHLC yapısını koru?
    # Basit: close'u karıştır, high/low ona göre ayarla
    for trial in range(5):
        df_shuffled = df_cache.copy()
        shuffled_close = df_shuffled['close'].values.copy()
        np.random.shuffle(shuffled_close)
        df_shuffled['close'] = shuffled_close
        df_shuffled['high'] = shuffled_close + np.abs(np.random.randn(len(shuffled_close))*0.5)
        df_shuffled['low'] = shuffled_close - np.abs(np.random.randn(len(shuffled_close))*0.5)
        cand, _ = find_best_triangle_candidate(df_shuffled, profile="Dengeli", verbose=False)
        status = f"Pattern var: {cand.pattern_type} q{cand.raw_quality:.0f}" if cand and cand.valid else "Yok (beklendiği gibi)"
        print(f"  Shuffle {trial+1}: {status}")
else:
    print("  THYAO data yok, atlanıyor")

# 4. Stabilite testi - 360 vs 350 bar
print("\n4. Stabilite Testi (360 vs 350 bar aynı pattern'i bulmalı)\n")
if df_cache is not None and len(df_cache) >= 360:
    df_360 = df_cache.iloc[-360:]
    df_350 = df_cache.iloc[-350:]
    cand_360, _ = find_best_triangle_candidate(df_360, profile="Dengeli", verbose=False)
    cand_350, _ = find_best_triangle_candidate(df_350, profile="Dengeli", verbose=False)
    if cand_360 and cand_350:
        same_type = cand_360.pattern_type == cand_350.pattern_type
        upper_diff = abs(cand_360.upper_now - cand_350.upper_now) if cand_360.upper_now and cand_350.upper_now else 999
        print(f"  360 bar: {cand_360.pattern_type} q{cand_360.raw_quality:.0f} üst {cand_360.upper_now:.2f}")
        print(f"  350 bar: {cand_350.pattern_type} q{cand_350.raw_quality:.0f} üst {cand_350.upper_now:.2f}")
        print(f"  Aynı tip mi? {same_type}, Üst fark {upper_diff:.2f} (<%2 ise stabil)")
        print(f"  Stabil mi? {'EVET' if same_type and upper_diff < 2.0 else 'HAYIR - hassas'}")
    else:
        # Canlı formasyon yoksa motor statelerini karşılaştır (10 bar fark state'i değiştirebilir -
        # kırılım/timeout gerçek olaylardır, kararsızlık değildir)
        s360 = ArgentEngine(profile="Dengeli").process(df_360)
        s350 = ArgentEngine(profile="Dengeli").process(df_350)
        print(f"  360: state {s360.state} | 350: state {s350.state}")
        same = s360.state == s350.state
        print(f"  Her ikisinde de canlı formasyon yok (terminal/olay sonrası) -> "
              f"{'TUTARLI (aynı state)' if same else 'farklı evrelerde - 10 bar içinde olay yaşanmış olabilir'}")

print("\n=== SONUÇ ===")
print("Bu testler manuel olmadan sistemin sağlamlığını gösterir:")
print("- Sentetik detection rate yüksek olmalı, gürültü artınca düşmeli")
print("- Random false positive düşük olmalı <%5")
print("- Shuffle'da pattern kalmamalı")
print("- Stabilite aynı tip bulmalı")
