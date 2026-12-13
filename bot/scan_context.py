"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations


def _load_domain_runner(_context):
    """Domain runner'ı yalnızca teyitli bir Telegram olayı gerektiğinde yükle.

    Import hatası cache'lenmez; sonraki tarama/olayda yeniden denenebilir.
    Domain kaynaklarına dokunulmaz ve sonuç cache'lerinden eski çıktı okunmaz.
    """
    global _domain_runner_cache
    if _context._pkg._domain_runner_cache is not None:
        return _context._pkg._domain_runner_cache
    try:
        from domain_engines.runner import run_domain_engines
    except Exception as exc:  # noqa: BLE001 - opsiyonel bağlam taramayı durdurmaz
        _context._pkg.logger.warning("Domain runner yüklenemedi; formation alert domain bağlamı boş kalacak: %s", exc)
        return None
    setattr(_context._pkg, "_domain_runner_cache", run_domain_engines)
    return _context._pkg._domain_runner_cache


def _completed_domain_frames(_context, all_timeframes, now):
    """Runner'a yalnızca timestamp'li, kapanmış ve yeterli uzunluktaki frame'leri ver."""
    prepared = {}
    if not isinstance(all_timeframes, dict):
        return prepared
    for timeframe in _context._pkg._DOMAIN_TIMEFRAMES:
        frame = all_timeframes.get(timeframe)
        if frame is None:
            continue
        if not isinstance(frame, _context.pd.DataFrame):
            _context._pkg.logger.error("Domain frame preparation failed for %s: expected DataFrame", timeframe)
            continue
        if len(frame) == 0:
            continue
        if not isinstance(frame.index, _context.pd.DatetimeIndex):
            _context._pkg.logger.error(
                "Domain frame preparation failed for %s: %s index must be DatetimeIndex",
                timeframe,
                type(frame.index).__name__,
            )
            continue
        required = {"open", "high", "low", "close", "volume"}
        if not required.issubset(set(frame.columns)):
            eksik = sorted(required - set(frame.columns))
            _context._pkg.logger.error("Domain frame preparation failed for %s: missing columns %s", timeframe, eksik)
            continue
        try:
            closed = _context._pkg.tamamlanmis_mumlar(frame, timeframe, now=now)
            if closed is None or len(closed) < 30:
                continue
            if not _context._pkg.bar_kapandi_mi(closed.index[-1], timeframe, now=now):
                continue
            prepared[timeframe] = closed.copy(deep=True)
        except Exception as exc:  # noqa: BLE001 - bozuk domain frame diğer TF'leri engellemesin
            _context._pkg.logger.error("Domain frame preparation failed for %s: %s", timeframe, exc)
    return prepared


def _domain_results_for_notification(_context, stock, all_timeframes, now, cache, frames):
    """Bu scan turunda sembol başına bir kez taze domain sonucu üret.

    `frames` verilirse doğrudan tarama döngüsünün kapanmış DataFrame'leri
    kullanılır; verilmezse eski davranışla `_completed_domain_frames` çağrılır.
    """
    if stock in cache:
        return cache[stock]
    runner = _context._pkg._load_domain_runner()
    if runner is None:
        cache[stock] = {}
        return cache[stock]
    frames = frames if isinstance(frames, dict) else _context._pkg._completed_domain_frames(all_timeframes, now)
    results = {}
    for timeframe, frame in frames.items():
        try:
            output = runner(stock, timeframe, frame, profile=_context.PROFILE)
            if isinstance(output, dict):
                results[timeframe] = output
            else:
                _context._pkg.logger.warning("Domain runner %s/%s beklenmeyen sonuç döndürdü", stock, timeframe)
        except Exception as exc:  # noqa: BLE001 - domain hatası formation uyarısını bastırmasın
            _context._pkg.logger.warning("Domain runner hatası %s/%s: %s", stock, timeframe, exc)
    if results and frames.get("1d") is not None:
        try:
            from domain_engines.runner import run_stabil_symbol_bundle

            stabil_bundle = run_stabil_symbol_bundle(
                stock,
                {tf: frames[tf] for tf in results if tf in frames},
                daily_frame=frames.get("1d"),
                h4_frame=frames.get("4h"),
                as_of_close=now,
            )
            for tf, stabil_res in stabil_bundle.items():
                if tf in results and isinstance(results[tf], dict):
                    results[tf]["stabil"] = stabil_res
        except Exception as exc:  # noqa: BLE001 - Stabil hatası diğer domain'leri ve alarmı engellemez
            _context._pkg.logger.warning("Stabil domain hatası %s: %s", stock, exc)
    cache[stock] = results
    return results


def _endekse_gore_guc(_context, df_hisse, df_endeks, adet: int):
    """(fark_puan, adet) — hisse getirisi eksi endeks getirisi; yoksa None."""
    try:
        if df_hisse is None or df_endeks is None:
            return None
        if len(df_hisse) < adet + 1 or len(df_endeks) < adet + 1:
            return None
        hisse = _context.pd.to_numeric(df_hisse["close"], errors="coerce").dropna()
        endeks = _context.pd.to_numeric(df_endeks["close"], errors="coerce").dropna()
        if len(hisse) < adet + 1 or len(endeks) < adet + 1:
            return None
        # Endeks serisi hissenin SON mumuna kadar hizalanır: "aynı pencere"
        # iddiası ancak böyle doğru olur (farklı bitiş tarihleri kıyaslanmaz).
        bitis = hisse.index[-1]
        endeks = endeks[endeks.index <= bitis]
        if len(endeks) < adet + 1:
            return None
        h0, h1 = float(hisse.iloc[-adet - 1]), float(hisse.iloc[-1])
        e0, e1 = float(endeks.iloc[-adet - 1]), float(endeks.iloc[-1])
        if not all(_context.math.isfinite(x) and x > 0 for x in (h0, h1, e0, e1)):
            return None
        return ((h1 / h0 - 1.0) - (e1 / e0 - 1.0)) * 100.0, adet
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


def _goreli_guc_satiri(_context, stock: str, tf_name: str, df_tf, deque_manager, endeks: str) -> str:
    """Kartın YAPI bloğuna giren tek satır; veri yoksa boş metin."""
    if str(stock or "").upper() == endeks:
        return ""
    try:
        df_endeks_1h = deque_manager.to_dataframe(endeks)
        if df_endeks_1h is None or len(df_endeks_1h) == 0:
            return ""
        if str(tf_name).lower() != "1h":
            df_endeks_1h = _context.resample_ohlcv(df_endeks_1h, str(tf_name))
    except Exception as exc:  # noqa: BLE001 - bağlam satırı alarmı düşürmesin
        _context._pkg.logger.debug("Endeks serisi okunamadı (%s): %s", endeks, exc)
        return ""
    sonuc = _context._pkg._endekse_gore_guc(df_tf, df_endeks_1h)
    if sonuc is None:
        return ""
    fark, adet = sonuc
    if abs(fark) < 0.05:
        return f"· {adet} mumda endeksle başabaş"
    # İŞARETLİ değer: "önde/geride" kelimesi satırı 283 px'in üstüne çıkarıyordu
    # (ölçüm: 304,5 px → sarma). "+2,1 puan" aynı bilgiyi 270,5 px'te taşır;
    # birim "puan" kalır çünkü iki yüzdenin farkı yüzde değildir.
    isaret = "+" if fark > 0 else "-"
    # Ölçüm (widen: en kötü hâl iki haneli fark):
    #   `· 20 mumda endeksten +2,1 puan` 270,5 px  → _satir bölüyordu
    #   `· 20 mumda endekse +17,9 puan`  263,5 px  → eşiğin (262,85) üstünde
    #   `· 20 mum endekse +17,9 puan`    243,5 px  → sığar
    # Pencere ("20 mum"), işaret ve birim ("puan") korunur; girintili devam
    # satırı yasak olduğu için kısaltma zorunlu.
    return f"· {adet} mum endekse {isaret}{_context._sayi(abs(fark), 1)} puan"
