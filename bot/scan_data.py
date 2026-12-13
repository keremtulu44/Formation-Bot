"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations

from scan_pacer import YahooRequestPacer


def create_yahoo_pacer(_context) -> YahooRequestPacer:
    """Süreç-geneli, kapanış sinyaline duyarlı Yahoo pacing yöneticisi.

    Daha önce her tarama kendi pacer'ını kuruyordu; grafik worker'ı güvenli
    biçimde tarama isteğinin arasına giremiyordu. Tek örnek tüm sağlayıcı
    çağrılarını aynı sıra/aralık/grup bütçesine bağlar.
    """
    # Geç import döngüsel modül bağımlılığını önler. Uzun grup beklemeleri
    # SIGTERM sonrası yeniden deploy'da güvenli kapanışı geciktirmesin.
    from bot.app import _shutdown_bekle


    if _context._yahoo_pacer_ref is not None:
        return _context._yahoo_pacer_ref
    with _context._yahoo_pacer_init_lock:
        if _context._yahoo_pacer_ref is None:
            _context._yahoo_pacer_ref = _context.YahooRequestPacer(
                batch_size=_context.SCAN_REQUEST_BATCH_SIZE,
                request_delay_min=_context.SCAN_REQUEST_DELAY_MIN_SEC,
                request_delay_max=_context.SCAN_REQUEST_DELAY_MAX_SEC,
                batch_pause_min=_context.SCAN_BATCH_PAUSE_MIN_SEC,
                batch_pause_max=_context.SCAN_BATCH_PAUSE_MAX_SEC,
                sleep_fn=_shutdown_bekle,
                logger=_context._pkg.logger,
            )
    return _context._yahoo_pacer_ref


def _repair_intraday_1h(_context, stock, frame, manager, pacer, now, period):
    from data.quality import missing_intraday_hourly_labels

    if (period != _context.ROUTINE_1H_FETCH_PERIOD or _context.config.sembol_turu(stock) == "makro"
            or _context._pkg._shutdown_requested):
        return frame
    missing = missing_intraday_hourly_labels(frame, now)
    if missing.empty or not manager.bosluk_tamir_uygun_mu(stock, now):
        return frame
    manager.bosluk_tamir_kaydet(stock, now)
    _context._pkg.logger.info("%s: 1H ara onarım, %d eksik etiket; ilk %s", stock, len(missing), missing[0])
    try:
        with pacer.request(f"{stock} 1H ara onarım"):
            if _context._pkg._shutdown_requested:
                return frame
            repair, _, _ = _context._pkg.fetch_yfinance_1h(stock, period=_context.FULL_1H_FETCH_PERIOD, with_status=True)
        if repair is not None and isinstance(repair.index, _context.pd.DatetimeIndex):
            labels = repair.index
            if labels.tz is None:
                labels = labels.tz_localize(_context.ISTANBUL_TZ)
            rows = repair.loc[labels.isin(missing)]
            if not rows.empty and manager.append_dataframe(stock, rows):
                updated = manager.to_dataframe(stock)
                remaining = missing_intraday_hourly_labels(updated, now)
                updated.attrs.update(frame.attrs)
                _context._pkg.logger.info("%s: 1H ara onarım, kalan eksik etiket: %d", stock, len(remaining))
                return updated
    except Exception as exc:  # Repair must not interrupt the symbol scan.
        _context._pkg.logger.warning("%s: 1H ara onarım hatası (%s)", stock, type(exc).__name__)
    _context._pkg.logger.info("%s: 1H ara onarım eksik etiketleri karşılamadı", stock)
    return frame


def fetch_1h_stocks_paced(_context, stocks, pacer: YahooRequestPacer, phase: str, periods, *, validate_freshness: bool):
    """1H verilerini seri çeker; geçici hatalı sembolleri bir kez tekrar dener.

    Dönenler: başarılı DataFrame'ler, kalıcı/son hatalar, retry sayısı,
    retry ile kurtarılan sembol sayısı. Her sağlayıcı yanıtının tamamlanma zamanı
    ve çağrı süresi yalnızca bu tarama içinde profiling/tazelik denetimi için tutulur.
    """
    fetched = {}
    failures = {}
    retryable = {}
    observations = {}
    provider_call_seconds = 0.0
    periods = periods or {}

    for index, stock in enumerate(stocks, start=1):
        if _context._pkg._shutdown_requested:
            _context._pkg.logger.info(f"{phase}: kapanış istendi; veri çekimi durduruluyor")
            break
        period = periods.get(stock, _context.FULL_1H_FETCH_PERIOD)
        request_seconds = 0.0
        try:
            with pacer.request(f"{stock} 1H"):
                # Sinyal pacing beklemesindeyken gelmiş olabilir.
                if _context._pkg._shutdown_requested:
                    break
                request_started = _context.time.monotonic()
                try:
                    frame, can_retry, reason = _context._pkg.fetch_yfinance_1h(
                        stock, period=period, with_status=True,
                        **({"as_of": _context._pkg.datetime.now(_context.ISTANBUL_TZ)} if validate_freshness else {}),
                    )
                finally:
                    request_seconds = max(0.0, _context.time.monotonic() - request_started)
        except Exception as exc:
            frame, can_retry, reason = None, False, f"{type(exc).__name__}: {exc}"
        provider_call_seconds += request_seconds
        observations[stock] = {
            "completed_at": _context._pkg.datetime.now(_context.ISTANBUL_TZ).isoformat(),
            "provider_seconds": request_seconds,
            "attempts": 1,
            "status": "ok" if frame is not None else "failed",
            "source": getattr(frame, "attrs", {}).get("veri_kaynagi"),
            "reason": str(reason or "")[:240],
        }

        if frame is not None:
            fetched[stock] = frame
            _context._pkg.logger.info(
                f"{phase} [{index}/{len(stocks)}] {stock}: {period} 1H yanıtı alındı "
                f"({len(frame)} bar, sağlayıcı çağrısı {request_seconds:.2f} sn)"
            )
        else:
            failures[stock] = reason or "veri alınamadı"
            if can_retry:
                retryable[stock] = failures.pop(stock)
                _context._pkg.logger.warning(
                    f"{phase} {stock}: geçici fetch hatası (sağlayıcı {request_seconds:.2f} sn); "
                    f"son turda bir kez denenecek ({retryable[stock]})"
                )
            else:
                _context._pkg.logger.warning(
                    f"{phase} {stock}: yeniden denenmeyecek fetch hatası "
                    f"(sağlayıcı {request_seconds:.2f} sn; {failures[stock]})"
                )

    retry_count = 0
    recovered_count = 0
    if retryable and _context._pkg._shutdown_requested:
        failures.update(retryable)
    if retryable and not _context._pkg._shutdown_requested:
        backoff = _context.random.uniform(_context.SCAN_RETRY_BACKOFF_MIN_SEC, _context.SCAN_RETRY_BACKOFF_MAX_SEC)
        _context._pkg.logger.warning(
            f"{phase}: {len(retryable)} geçici veri hatası için tek tekrar denemesi; "
            f"{backoff:.1f} sn bekleniyor"
        )
        # Normal retry beklemesi korunur; SIGTERM gelirse en geç bir saniyede
        # bırakılır ve ilk denemede başarısız olan semboller kaybolmaz.
        from bot.app import _shutdown_bekle
        _shutdown_bekle(backoff)
        if not _context._pkg._shutdown_requested:
            pacer.reset_batch()

        for stock, first_reason in retryable.items():
            if _context._pkg._shutdown_requested:
                failures[stock] = first_reason
                continue
            request_seconds = 0.0
            try:
                with pacer.request(f"{stock} 1H retry"):
                    if _context._pkg._shutdown_requested:
                        failures[stock] = first_reason
                        continue
                    retry_count += 1
                    request_started = _context.time.monotonic()
                    try:
                        frame, _can_retry_again, reason = _context._pkg.fetch_yfinance_1h(
                            stock,
                            period=periods.get(stock, _context.FULL_1H_FETCH_PERIOD),
                            with_status=True,
                            **({"as_of": _context._pkg.datetime.now(_context.ISTANBUL_TZ)} if validate_freshness else {}),
                        )
                    finally:
                        request_seconds = max(0.0, _context.time.monotonic() - request_started)
            except Exception as exc:
                frame, reason = None, f"{type(exc).__name__}: {exc}"

            provider_call_seconds += request_seconds
            prior = observations.get(stock, {})
            observations[stock] = {
                "completed_at": _context._pkg.datetime.now(_context.ISTANBUL_TZ).isoformat(),
                "provider_seconds": float(prior.get("provider_seconds") or 0.0) + request_seconds,
                "attempts": int(prior.get("attempts") or 1) + 1,
                "status": "ok" if frame is not None else "failed",
                "source": getattr(frame, "attrs", {}).get("veri_kaynagi"),
                "reason": str(reason or "")[:240],
                "recovered": frame is not None,
            }
            if frame is not None:
                fetched[stock] = frame
                recovered_count += 1
                _context._pkg.logger.info(
                    f"{phase} {stock}: tekrar denemesi başarılı ({len(frame)} bar, "
                    f"sağlayıcı çağrısı {request_seconds:.2f} sn)"
                )
            else:
                failures[stock] = reason or first_reason or "tekrar denemesi başarısız"
                _context._pkg.logger.warning(
                    f"{phase} {stock}: tekrar denemesi de başarısız "
                    f"(sağlayıcı {request_seconds:.2f} sn; {failures[stock]})"
                )

    observation_payload = {
        "by_symbol": observations,
        "provider_call_seconds": provider_call_seconds,
    }
    _context._fetch_observations_local.value = observation_payload
    setattr(_context._pkg, "_last_scan_fetch_observations", observation_payload)
    return fetched, failures, retry_count, recovered_count
