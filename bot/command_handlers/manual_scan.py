"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations


def _manuel_tarama_istegi(_context, tip: str, arguman: str) -> str:
    """İsteği sınırlı FIFO'ya al; taramaları yalnız ana döngü çalıştırır."""
    arguman = (arguman or "").strip()
    hisseler = list(_context._pkg.ACTIVE_STOCKS)
    if tip == "tara" and arguman:
        tokenlar = [t.strip().upper() for t in arguman.replace(",", " ").split()]
        hisse_tokenlari = [t for t in tokenlar if t.lower() not in _context.PANEL_TIMEFRAMES]
        if hisse_tokenlari:
            secilen = [s for s in _context._pkg.ACTIVE_STOCKS
                       if any(t == s or (len(t) >= 3 and t in s) for t in hisse_tokenlari)]
            if not secilen:
                return f"🔍 '{arguman}' için hisse bulunamadı. Örnek: /tara THYAO"
            hisseler = list(dict.fromkeys(secilen))

    # Public komutun finali de isteğin geldiği GRUBA gider, DM'e kaçmaz.
    hedef = str(_context._pkg.komut_sohbeti() or "").strip()
    anahtar = (tip, " ".join(arguman.casefold().split()), hedef)
    with _context._pkg._scan_request_lock:
        mevcut = _context._pkg._scan_job_request
        istekler = ([mevcut] if mevcut else []) + list(_context._pkg._scan_job_queue)
        for eski in istekler:
            eski_anahtar = (eski.get("tip"), " ".join(str(eski.get("arguman") or "").casefold().split()),
                            str(eski.get("hedef_sohbet") or ""))
            if eski_anahtar == anahtar:
                return ("⏳ Aynı analiz isteği zaten çalışıyor, sırada veya sonucu iletiliyor; "
                        "yeni bir iş eklenmedi.")

        bekleyen = len(_context._pkg._scan_job_queue) + int(bool(mevcut and not mevcut.get("basladi")))
        if bekleyen >= _context._MANUEL_TARAMA_KUYRUK_SINIRI:
            return (f"⏳ Analiz sırası dolu ({_context._MANUEL_TARAMA_KUYRUK_SINIRI} bekleyen); "
                    "bu istek eklenmedi. /durum ile takip edip daha sonra yeniden deneyin.")
        istek = {
            "tip": tip, "arguman": arguman, "hisseler": hisseler,
            "istek_zamani": _context._pkg.datetime.now(_context.ISTANBUL_TZ).isoformat(),
            "istek_monotonic": _context.time.monotonic(), "basladi": False,
            "hedef_sohbet": hedef,
        }
        if mevcut:
            _context._pkg._scan_job_queue.append(istek)
            sirada = True
        else:
            # Otomatik tarama sürse de ilk bekleyen istek bu alanda tutulur.
            sirada = bool(_context._pkg._scan_job_active.is_set() or
                          _context._pkg._live_state.status().get("tarama_suruyor"))
            setattr(_context._pkg, "_scan_job_request", istek)
            if not sirada:
                _context._pkg._scan_job_active.set()
        _context._pkg._scan_istegi.set()
        sira = bekleyen + 1

    _context._pkg.logger.info("Telegram /%s analizi %s (hisse=%s)",
                     tip, "sıraya alındı" if sirada else "başlatılıyor", ",".join(hisseler))
    kapsam = f"{_context.config.evren_ozeti(hisseler)} × 4 zaman dilimi"
    if sirada:
        return (f"⏳ Analiz isteği sıraya alındı (sıra {sira}): {kapsam}. "
                "Sırası geldiğinde çalışır; sonuç bu sohbete gönderilir.\n"
                "Sırası geldiğinde 30 dk'yı geçmişse çalıştırılmaz; "
                "bot yeniden başlarsa sıra silinir.")
    return f"🔍 Analiz başlatılıyor: {kapsam}. Bittiğinde sonucu bu sohbete göndereceğim."


def _komut_tara(_context, arguman: str) -> str:
    """İstenen hisseyi (yoksa evreni) seans saatinden bağımsız analiz eder."""
    return _context._pkg._manuel_tarama_istegi("tara", arguman)


def _manuel_tarama_mesaji_gonder(_context, request: dict, mesaj: str, notifier) -> None:
    """Sonucu komutun geldiği hedefe gönder; public hatasında DM'e düşme."""
    if notifier is None:
        _context._pkg.logger.warning("Manuel analiz sonucu gönderilemedi: Telegram yok")
        return
    hedef = str(request.get("hedef_sohbet") or "").strip()
    if hedef:
        gonder = getattr(notifier, "send_to_chat", None)
        ok = bool(gonder and gonder(mesaj, hedef))
    else:
        yanit = notifier.send_text(mesaj)
        ok = bool(yanit[0] if isinstance(yanit, tuple) else yanit)
    if not ok:
        _context._pkg.logger.warning("Manuel analiz sonucu istenen sohbete gönderilemedi")


def _manuel_istegi_bitir(_context, request: dict) -> None:
    """Yalnız biten işi çıkar; bu sırada gelen sonraki istekleri koru."""
    with _context._pkg._scan_request_lock:
        if _context._pkg._scan_job_request is not request:
            return  # başka bir iş devraldıysa onu temizleme (idempotent)
        if _context._pkg._scan_job_queue:
            setattr(_context._pkg, "_scan_job_request", _context._pkg._scan_job_queue.pop(0))
            _context._pkg._scan_job_active.set()
            _context._pkg._scan_istegi.set()
        else:
            setattr(_context._pkg, "_scan_job_request", None)
            _context._pkg._scan_job_active.clear()
            _context._pkg._scan_istegi.clear()


def _manuel_tarama_tamamla(_context, request: dict, result: dict, notifier) -> None:
    """Manuel iş tamamlanınca başlatan isteğe tek final mesajı gönder."""
    try:
        if result.get("status") != "tamamlandi":
            mesaj = (
                "⚠️ Analiz tamamlanamadı; boş sonuç olarak kaydetmedim.\n"
                f"Başarıyla hesaplanan: {result.get('processed', 0)}/"
                f"{result.get('requested', 0)} sembol · hata/atlanan: "
                f"{result.get('failed', 0)}.\n"
                f"{_context._veri_durumu_satiri(result.get('data_asof'), result.get('fresh_fetch'), result.get('requested'), result.get('fetch_failures'), result.get('oldest_bar_age_minutes'))}\n"
                "Ayrıntı için bot logundaki ilk 'tarama hatası' kaydına bakın."
            )
        elif request.get("tip") == "panel":
            mesaj = _context._pkg._panel_raporu(request.get("arguman", ""), tamamlandi=True)
        else:
            filt = request.get("arguman", "")
            mesaj = _context._pkg._komut_formasyonlar(filt, tamamlandi=True)
            mesaj = (f"✅ Tarama tamamlandı: {result.get('processed', 0)}/"
                     f"{result.get('requested', 0)} sembol.\n"
                     f"{_context._veri_durumu_satiri(result.get('data_asof'), result.get('fresh_fetch'), result.get('requested'), result.get('fetch_failures'), result.get('oldest_bar_age_minutes'))}\n"
                     + mesaj)
        _context._manuel_tarama_mesaji_gonder(request, mesaj, notifier)
    except Exception as exc:
        _context._pkg.logger.error("Manuel analiz sonucu Telegram'a gönderilemedi: %s", exc, exc_info=True)
    finally:
        _context._manuel_istegi_bitir(request)


def _istek_tam_evrende_tamamlandi(_context, result: dict, evren_boyutu: int) -> bool:
    """Başarılı tam manuel analiz, aynı kapanış için otomatik taramayı karşılar."""
    toplam = len(_context._pkg.ACTIVE_STOCKS) if evren_boyutu is None else int(evren_boyutu)
    return bool(
        (result or {}).get("status") == "tamamlandi"
        and (result or {}).get("requested") == toplam
    )


def _calistir_istek_taramasi(_context, deque_manager, lifecycle_manager, notifier) -> bool:
    """Sıradaki taze isteği ana döngüde, seans saatinden bağımsız çalıştır."""
    while True:
        with _context._pkg._scan_request_lock:
            request = _context._pkg._scan_job_request
            if not request:
                _context._pkg._scan_istegi.clear()
                _context._pkg._scan_job_active.clear()
                return False
            bekleme = _context.time.monotonic() - request.get("istek_monotonic", _context.time.monotonic())
            if bekleme <= _context._MANUEL_TARAMA_BEKLEME_SN:
                request["basladi"] = True
                _context._pkg._scan_job_active.set()
                _context._pkg._scan_istegi.clear()
                break
        # Çok geç kalan işi yeni ve güncel bir istekmiş gibi çalıştırma. Sıradaki
        # işlere geçmeden önce sahibine açıkça haber ver; ağ I/O kilit dışında.
        try:
            _context._manuel_tarama_mesaji_gonder(
                request,
                f"⌛ /{request.get('tip', 'tara')} isteği sırada 30 dakikayı aştı; "
                "çalıştırılmadı. Güncel analiz için komutu yeniden gönderin.",
                notifier,
            )
        except Exception as exc:
            _context._pkg.logger.warning("Süresi dolan analiz isteği bildirilemedi: %s", exc)
        finally:
            _context._manuel_istegi_bitir(request)
    try:
        try:
            result = _context._pkg.scan_all_stocks(
                deque_manager,
                lifecycle_manager,
                notifier,
                manuel=True,
                stocks=request.get("hisseler"),
                send_alerts=False,
            )
        except Exception as exc:
            _context._pkg.logger.error("İstenen analiz çalışırken hata verdi: %s", exc, exc_info=True)
            adet = len(request.get("hisseler") or [])
            try:
                result = _context._pkg._analiz_hatasi_kaydi(exc, adet, "istenen analiz")
            except Exception as kayit_hatasi:
                # Hata kaydı da bozulsa iş ve takip eden sıra kilitli kalmamalı.
                _context._pkg.logger.error("Analiz hata kaydı oluşturulamadı: %s", kayit_hatasi, exc_info=True)
                result = {"status": "basarisiz", "requested": adet, "processed": 0, "failed": adet}
                setattr(_context._pkg, "last_run_stats", dict(result))
                try:
                    _context._pkg._live_state.fail_scan("İstenen analiz tamamlanamadı", istek_hisse=adet)
                except Exception as durum_hatasi:
                    _context._pkg.logger.error("Analiz hata durumu işaretlenemedi: %s", durum_hatasi)
        _context._pkg._manuel_tarama_tamamla(request, result or {}, notifier)
        return True
    finally:
        # Tamamlama metni/hata kaydı beklenmedik biçimde çökerse de kuyruk ilerler.
        # Normal yolda _manuel_tarama_tamamla bunu zaten yapmıştır (idempotent).
        _context._manuel_istegi_bitir(request)


def _bekle_veya_tarama(_context, seconds: float) -> bool:
    """Belirtilen süre bekler; /tara isteği gelirse erken döner (True).

    Neden: ana döngü 5 dakikaya kadar uyuyor. Elle tarama isteği geldiğinde
    uykuyu beklemek yerine hemen taramaya geçilir (komut 5 dk askıda kalmasın).
    """
    bitis = _context.time.monotonic() + seconds
    while not _context._pkg._shutdown_requested:
        kalan = bitis - _context.time.monotonic()
        if kalan <= 0:
            return False
        if _context._pkg._scan_istegi.wait(min(kalan, 1.0)):
            return True
    return False
