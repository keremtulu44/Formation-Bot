"""
CANLI FORMASYON TARAMASI — TradingView çapraz doğrulama
Ne yapar:
  Aktif evrendeki 48 hisse x 4 TF (1h/2h/4h/1d) taranır; canlı formasyonlar listelenir.
  Her formasyon için: tip, state, kalite, üst/alt çizgi seviyeleri, pivot zamanları.
Kullanım:
  python canli_tarama.py            -> yfinance'den TAZE veri çeker (başarısızsa cache)
  python canli_tarama.py --cache    -> internet yok; bot_data cache'i ile tarar
Karşılaştırma:
  TradingView'de kendi argent Pine'ınızı (v0.4.6, ayarlar VARSAYILAN) ilgili hisse +
  periyotta açın. Çizgi seviyelerini ve state etiketini bu çıktıyla karşılaştırın.
  DİKKAT: Pine ekranında TAMAMLANDI/BASARISIZ eski formasyonlar da ÇİZİLİ kalabilir —
  bunlar "canlı" DEĞİLDİR. Bu listedekiler canlı olanlardır (SIKISMA, OLGUNLASIYOR vb.).
"""

import sys
import pandas as pd

from config import (ACTIVE_STOCKS, ISTANBUL_TZ, SCAN_REQUEST_BATCH_SIZE,
                    SCAN_REQUEST_DELAY_MIN_SEC, SCAN_REQUEST_DELAY_MAX_SEC,
                    SCAN_BATCH_PAUSE_MIN_SEC, SCAN_BATCH_PAUSE_MAX_SEC, shutdown_requested)
from data import (StockDequeManager, resample_all_timeframes, fetch_yfinance_1h,
                  fetch_yfinance_1d, tamamlanmis_mumlar)
from scan_pacer import YahooRequestPacer
from patterns import PatternLifecycleManager
from patterns.detect import _usable_active, LIVE_STATES, TRIANGLE_FAMILIES, SPECIALIZED_FAMILIES

TUM_AILELER = TRIANGLE_FAMILIES + SPECIALIZED_FAMILIES
TFLER = ["1h", "2h", "4h", "1d"]


def taze_veri_cek(stock: str) -> pd.DataFrame:
    """Ortak 1H fetch katmanını kullanır (ham fiyat, timezone normalizasyonu)."""
    df = fetch_yfinance_1h(stock)
    if df is None or df.empty:
        raise ValueError("veri alınamadı")
    return df


def cache_veri_al(manager: StockDequeManager, stock: str) -> pd.DataFrame:
    df = manager.to_dataframe(stock)
    if df is None or df.empty:
        raise ValueError("cache bos")
    return df


def _taze_framei_ekle_ve_cache_sec(manager: StockDequeManager, stock: str,
                                   frame: pd.DataFrame):
    """Return only a cache-backed frame; rejected provider data never escapes.

    `append_dataframe` is the OHLCV validation boundary. Its False result means
    the raw frame is not eligible for resampling, formation detection, or any
    other analysis path; an existing validated cache may still be used.
    """
    if not manager.append_dataframe(stock, frame):
        return cache_veri_al(manager, stock), "cache (fetch OHLCV reddedildi)"
    merged = manager.to_dataframe(stock)
    if merged is None or merged.empty:
        raise ValueError("kabul edilen fetch sonrasi cache bos")
    return merged, "yfinance(taze)"


def main():
    force_cache = "--cache" in sys.argv
    deque_manager = StockDequeManager()
    lifecycle = PatternLifecycleManager()
    pacer = YahooRequestPacer(
        batch_size=SCAN_REQUEST_BATCH_SIZE,
        request_delay_min=SCAN_REQUEST_DELAY_MIN_SEC,
        request_delay_max=SCAN_REQUEST_DELAY_MAX_SEC,
        batch_pause_min=SCAN_BATCH_PAUSE_MIN_SEC,
        batch_pause_max=SCAN_BATCH_PAUSE_MAX_SEC,
    )

    rapor_satirlari = []
    bulgular = []  # (stock, tf, cand, snap, df_tf)
    kaynak_notlari = []
    veri_son_barlari = []  # veri tazeligi icin (hisse basina son bar zamani)

    for i, stock in enumerate(ACTIVE_STOCKS):
        if shutdown_requested():
            break
        kaynak = "-"
        try:
            if not force_cache:
                try:
                    with pacer.request(f"{stock} 1H"):
                        if shutdown_requested():
                            raise RuntimeError("kapanis_istendi")
                        fetched_1h = taze_veri_cek(stock)
                except Exception as e:
                    df_1h = cache_veri_al(deque_manager, stock)
                    kaynak = f"cache (fetch basarisiz: {type(e).__name__})"
                else:
                    df_1h, kaynak = _taze_framei_ekle_ve_cache_sec(
                        deque_manager, stock, fetched_1h
                    )
            else:
                df_1h = cache_veri_al(deque_manager, stock)
                kaynak = "cache"
        except Exception as e:
            kaynak_notlari.append(f"{stock}: VERI YOK ({e})")
            continue

        son_bar = df_1h.index[-1]
        veri_son_barlari.append(son_bar)
        kaynak_notlari.append(f"{stock}: {kaynak}, son bar {son_bar}")

        tfs = resample_all_timeframes(df_1h)
        # 1D için derin veri (FAZ 2): resample sadece ~40 bar verir, ayrı deque ~500.
        if not force_cache and deque_manager.gunluk_veri_eksik_mi(stock):
            with pacer.request(f"{stock} 1D"):
                if shutdown_requested():
                    taze_gunluk = None
                else:
                    taze_gunluk = fetch_yfinance_1d(stock)
            if (taze_gunluk is not None and len(taze_gunluk) >= 30
                    and deque_manager.append_gunluk_dataframe(stock, taze_gunluk)):
                try:
                    cache_kalici = bool(deque_manager.save_gunluk_to_disk(stock))
                except Exception as exc:
                    cache_kalici = False
                    kaynak_notlari.append(
                        f"{stock}: günlük cache yazımı başarısız ({type(exc).__name__})"
                    )
                deque_manager.gunluk_fetch_denemesi_kaydet(stock, persist=cache_kalici)
                if not cache_kalici:
                    kaynak_notlari.append(
                        f"{stock}: günlük fetch cooldown yalnızca bellekte; kalıcı cache doğrulanmadı"
                    )
            else:
                deque_manager.gunluk_fetch_denemesi_kaydet(stock, basarili=False)
        df_gunluk = deque_manager.to_gunluk_dataframe(stock)
        if df_gunluk is not None and len(df_gunluk) >= 30:
            tfs["1d"] = df_gunluk
        for tf in TFLER:
            df_tf = tfs.get(tf)
            if df_tf is None or len(df_tf) < 30:
                continue
            df_tf = tamamlanmis_mumlar(df_tf, tf)  # seans içindeyken yarım mum beslenmez
            if df_tf is None or len(df_tf) < 30:
                continue
            snap = lifecycle.scan(f"{stock}_{tf}", df_tf)
            cand = _usable_active(snap, TUM_AILELER)
            if cand is not None:
                bulgular.append((stock, tf, cand, snap, df_tf))

    # ---- Rapor ----
    baslik = ("=" * 60 + "\nCANLI FORMASYON TARAMASI — "
              + pd.Timestamp.now(tz=ISTANBUL_TZ).strftime("%d.%m.%Y %H:%M")
              + "\n" + "=" * 60)
    print(baslik)
    rapor_satirlari.append(baslik)

    # Veri tazeligi: TradingView karsilastirmasi icin SON BAR zamani kritik
    if veri_son_barlari:
        en_son_veri = max(veri_son_barlari)
        gecikme_saat = (pd.Timestamp.now(tz=ISTANBUL_TZ) - en_son_veri).total_seconds() / 3600.0
        tazelik = (f"Veri son bar: {en_son_veri.strftime('%d.%m.%Y %H:%M')} "
                   f"({gecikme_saat:.1f} saat once) — TradingView'da AYNI ana bakin")
        print(tazelik)
        rapor_satirlari.append(tazelik)

    print("\n--- Veri kaynaklari ---")
    for n in kaynak_notlari:
        print(" ", n)

    if not bulgular:
        mesaj = "\n>>> SU AN CANLI FORMASYON YOK. <<<"
        print(mesaj)
        rapor_satirlari.append(mesaj)
    else:
        n_ozel = len([b for b in bulgular if b[2].family in ("Bayrak", "Flama")])
        print(f"\n>>> {len(set(b[0] for b in bulgular))} hissede "
              f"{len(bulgular)} CANLI formasyon var ({n_ozel} tanesi flama/bayrak) <<<\n")
        rapor_satirlari.append(f"\n>>> {len(bulgular)} canli formasyon <<<\n")

        sira = 0
        for stock, tf, a, snap, df_tf in bulgular:
            sira += 1
            bas_zaman = df_tf.index[max(0, a.start_bar)] if 0 <= a.start_bar < len(df_tf) else "?"
            satir = [
                f"[{sira}] {stock} | {tf} | {a.pattern_type} | q{snap.effective_quality:.0f} | {snap.state}",
                f"    Ust cizgi: {a.upper_now:.2f}   Alt cizgi: {a.lower_now:.2f}",
                f"    Daralma: %{(a.contraction or 0) * 100:.0f}   Formasyon baslangici: {bas_zaman}",
            ]
            # Pine karşılaştırma detayı: özel formasyonlarda (bayrak/flama) direk + varyant
            if a.family in ("Bayrak", "Flama"):
                satir.append(f"    Pine varyanti: {a.specialized_variant or '-'}")
                if a.has_pole:
                    satir.append(
                        f"    Direk: {'yukari' if a.pole_dir == 1 else 'asagi'} yonlu, "
                        f"{a.pole_duration} bar, {(a.pole_magnitude or 0):.2f} TL, "
                        f"direk kalitesi {a.pole_quality:.0f}")
                if a.family == "Flama":
                    egik = a.specialized_variant == "Flama (eğik)"
                    satir.append(
                        f"    Flama olculeri (Pine esikleri parantezde): derinlik "
                        f"{a.correction_depth:.2f} [{('0.08-0.60' if egik else '0.06-0.70')}], "
                        f"yukseklik orani {a.consolidation_height_ratio:.2f} "
                        f"[{'0.40' if egik else '0.46'}], sure orani {a.duration_ratio:.2f} "
                        f"[{'2.40' if egik else '2.80'}]")
                satir.append(
                    f"    TV KONTROL: {stock} grafigini {tf} periyotta ac; Pine overlay'inde "
                    f"'{a.pattern_type}' etiketi + hemen oncesindeki DIREK gorunmeli; cizgiler "
                    f"ust~{a.upper_now:.2f} / alt~{a.lower_now:.2f} seviyesinde olmali.")
            else:
                satir.append(
                    f"    TV KONTROL: {stock} grafigini {tf} periyotta ac; Pine overlay'inde "
                    f"'{a.pattern_type}' ve state '{snap.state}' etiketi gorunmeli; cizgiler "
                    f"ust~{a.upper_now:.2f} / alt~{a.lower_now:.2f} seviyesinde olmali.")
            for s in satir:
                print(s)
                rapor_satirlari.append(s)
            print()

    ozet = (f"\nToplam: {len(bulgular)} canli formasyon / "
            f"{len(ACTIVE_STOCKS)} sembol x {len(TFLER)} TF")
    print(ozet)
    rapor_satirlari.append(ozet)

    # Pine karşılaştırma rehberi — özel formasyon (bayrak/flama) eşikleri
    n_ozel = len([b for b in bulgular if b[2].family in ("Bayrak", "Flama")])
    rehber = [
        "",
        "PINE KARSILASTIRMA REHBERI (bayrak/flama, Dengeli profili):",
        f"  - Bu taramada {n_ozel} bayrak/flama tespit edildi.",
        "  - Pine'da AYNI hisse+periyotta bayrak/flama goruyorsaniz ama burada yoksa",
        "    (veya tersi), tipi ve olculeri docs/tasarim/PINE_FARK_ANALIZI.md'deki dogrulama",
        "    listesine not edin (Pine dosyasi ile karsilastirma bekleniyor).",
        "  - Standart flama (Simetrik Ucgen): derinlik 0.06-0.70, yukseklik orani <=0.46,",
        "    sure orani <=2.80, sure <= 40 bar, eff < direk eff + 0.08, kalite >= 50",
        "  - Egik flama (Yuksen/Alcan Ucgen): direk kalitesi >= 59, derinlik 0.08-0.60,",
        "    yukseklik orani <=0.40, sure orani <=2.40, sure <= 34 bar, eff < direk eff,",
        "    kalite >= 58",
        "  - Bayrak: paralel kanal (daralma yok), direk sart, kalite >= 50",
    ]
    for s in rehber:
        print(s)
        rapor_satirlari.append(s)
    print("\nRapor dosyasi: CANLI_FORMASYONLAR.txt")

    with open("CANLI_FORMASYONLAR.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(rapor_satirlari) + "\n")


if __name__ == "__main__":
    main()
