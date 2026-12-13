"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations


def _grafik_tazelik_esigi_dk(_context, tf: str, seans_acik: bool) -> float:
    """Grafikte TF'ye uygun son kapanış yaşı sınırı.

    1H tarama kapısı mevcut 120 dk davranışını korur. Üst TF ve günlük mumun
    normal kapanış aralığı daha uzun olduğundan, aynı 120 dk eşiğiyle geçerli
    1D (yaklaşık 23 saatlik) veriyi yanlışlıkla bayat saymayız.
    """
    if not seans_acik:
        return float(_context.OFFSESSION_CACHE_MAX_AGE_DAYS * 24 * 60)
    dakika = {"1h": 60, "2h": 120, "4h": 240, "1d": 24 * 60}.get(tf, 60)
    return float(_context.STALE_BAR_UYARI_DK if tf == "1h" else dakika + _context.STALE_BAR_UYARI_DK)


def _grafik_cache_tazelik_durumu(_context, frame, tf: str, now) -> dict:
    """Kapanmış mum yaşı + TF tavanı; fetch öncesi ve sonrası aynı kapı."""
    if now is None:
        now = _context._pkg.datetime.now(_context.ISTANBUL_TZ)
    elif now.tzinfo is None:
        now = _context.ISTANBUL_TZ.localize(now)
    else:
        now = now.astimezone(_context.ISTANBUL_TZ)
    tf = str(tf or "").strip().lower()
    seans_acik = bool(_context._pkg.tarama_penceresi_acik_mi(now))
    esik = _context._grafik_tazelik_esigi_dk(tf, seans_acik)

    if frame is None or len(frame) == 0:
        return {"taze": False, "yas_dk": None, "esik_dk": esik,
                "gecikme_dk": None, "aciklama": "kapanmış mum yok"}
    try:
        kapanan = _context._pkg.tamamlanmis_mumlar(frame, tf, now=now)
        if kapanan is None or len(kapanan) < 2:
            return {"taze": False, "yas_dk": None, "esik_dk": esik,
                    "gecikme_dk": None, "aciklama": "en az iki kapanmış mum yok"}
        kapanis = _context._pkg.mum_kapanis_ani(kapanan.index[-1], tf)
        if kapanis is None:
            return {"taze": False, "yas_dk": None, "esik_dk": esik,
                    "gecikme_dk": None, "aciklama": "son mumun kapanış anı belirlenemedi"}
        yas = (now - kapanis).total_seconds() / 60.0
    except (TypeError, ValueError, OverflowError, KeyError) as exc:
        return {"taze": False, "yas_dk": None, "esik_dk": esik,
                "gecikme_dk": None,
                "aciklama": f"mum tazeliği doğrulanamadı ({type(exc).__name__})"}

    # Tarama tarafından sağlanan ortak cache politikası (özellikle test/uygulama
    # özelleştirmeleri) korunur. Seans açıkken 2H/4H/1D için yalnız TF'ye ait
    # kapanış aralığı kadar ek pay verilir; 14 günlük mutlak tavan aşılmaz.
    ortak_kabul = False
    try:
        ortak_kabul = bool(_context._pkg._cache_verisi_kullanilabilir(yas, False, seans_acik))
    except Exception:  # tazelik kapısı hata verirse fail-closed kal
        ortak_kabul = False

    # SEANS AÇIKKEN ÖLÇÜT "YAŞ" DEĞİL "GECİKME" (2026-11-16): seans açıkken
    # geçen süre takvimin doğal sonucudur. Seansın ilk saatlerinde (ilk saatlik
    # mum kapanmadan) son kapanmış mum DÜNKÜdür; yaş ~16 saat olur ve eski kapı
    # bunu "bayat" sayıp /grafik'i "veri yok" ile kapatıyordu. Aynı şekilde 1G
    # grafik, günün günlük mumu kapanana kadar (18:30) bütün gün bayat
    # görünüyordu. Artık veri, seans takvimine göre KAPANMIŞ OLMASI GEREKEN son
    # mumla karşılaştırılır: gecikme = beklenen kapanış - son kapanış.
    gecikme_dk = None
    try:
        beklenen = _context._pkg.beklenen_son_kapanis_ani(tf, now)
    except Exception:  # takvim hatası tazelik kapısını kilitlemesin
        beklenen = None
    if beklenen is not None:
        gecikme_dk = (beklenen - kapanis).total_seconds() / 60.0
    olculen = gecikme_dk if (seans_acik and gecikme_dk is not None) else yas
    # Mutlak tavan `_cache_verisi_kullanilabilir` içindedir (seans dışı 14 gün);
    # seans içinde gecikme modeli zaten "beklenen son kapanış"a bağlar.
    taze = bool(ortak_kabul or (olculen <= esik))

    if taze:
        aciklama = f"son kapanış yaşı {yas:.0f} dk"
    elif gecikme_dk is not None:
        aciklama = (f"son kapanış yaşı {yas:.0f} dk; seans takvimine göre "
                    f"{gecikme_dk:.0f} dk geride (sınır {esik:.0f} dk)")
    else:
        aciklama = f"son kapanış yaşı {yas:.0f} dk (sınır {esik:.0f} dk)"
    return {"taze": taze, "yas_dk": yas, "esik_dk": esik,
            "gecikme_dk": gecikme_dk, "beklenen_kapanis": beklenen,
            "kapanis": kapanis, "aciklama": aciklama}


def _grafik_derin_gunluk_kaynak_mi(_context, kaynak: str) -> bool:
    """1D günlük deque/dosyası mı, yoksa yüzeysel 1H resample mı?"""
    yazi = str(kaynak or "")
    return yazi.startswith("bellek/1d") or "_gunluk.json" in yazi


def _grafik_tazele(_context, hisse: str, tf: str, yonetici, now) -> dict:
    """Bayat/eksik grafik verisini bir kez, ortak Yahoo pacer'ıyla yenile.

    1s/2s/4s aynı 1H cache'ini paylaşır; 1g ayrı derin 1D cache'idir. Provider
    yanıtı önce kapanmış mum/tazelik kapısından geçer, sonra manager'ın normal
    append + yerel JSON save kapılarından yazılır. Uzak/Supabase yazımı kapalıdır.
    """
    tf = str(tf or "").strip().lower()
    baz = "1d" if tf == "1d" else "1h"
    sembol = str(hisse or "").strip().upper().replace(".IS", "")
    anahtar = (sembol, baz)
    simdi_mono = _context.time.monotonic()
    with _context._grafik_yenileme_kilidi:
        onceki = _context._grafik_yenileme_durum.get(anahtar)
        if onceki:
            gecen = max(0.0, simdi_mono - float(onceki.get("at", simdi_mono)))
            if onceki.get("in_progress"):
                return {"ok": False, "detail": "aynı veri kaynağı için yenileme sürüyor"}
            if not onceki.get("result", {}).get("ok") and gecen < _context._GRAFIK_TAZELEME_COOLDOWN_SN:
                onceki_neden = onceki.get("result", {}).get("detail") or "önceki deneme başarısız"
                kalan = int(max(0, _context._GRAFIK_TAZELEME_COOLDOWN_SN - gecen))
                return {"ok": False,
                        "detail": f"son denemeden sonra {kalan} sn bekleme sınırı ({onceki_neden})"}
        _context._grafik_yenileme_durum[anahtar] = {"at": simdi_mono, "in_progress": True}

    def tamamla(sonuc):
        with _context._grafik_yenileme_kilidi:
            if sonuc.get("ok"):
                _context._grafik_yenileme_durum.pop(anahtar, None)
            else:
                _context._grafik_yenileme_durum[anahtar] = {
                    "at": _context.time.monotonic(), "result": dict(sonuc),
                }
        return sonuc

    try:
        if _context._pkg._shutdown_requested:
            return tamamla({"ok": False, "detail": "bot kapanıyor; sağlayıcı isteği başlatılmadı"})
        if now is None:
            now = _context._pkg.datetime.now(_context.ISTANBUL_TZ)
        elif now.tzinfo is None:
            now = _context.ISTANBUL_TZ.localize(now)
        else:
            now = now.astimezone(_context.ISTANBUL_TZ)
        if yonetici is None:
            yonetici = _context._pkg.StockDequeManager(data_dir=_context.config.DATA_DIR)

        if baz == "1d":
            interval = "1d"
            period = _context.config.GUNLUK_FETCH_PERIOD
        else:
            interval = "1h"
            cached = yonetici.to_dataframe(sembol)
            period = _context._pkg.select_yfinance_1h_period(cached, now)

        def adayi_kabul_et(frame):
            if interval == "1d":
                secilen = frame
            elif tf == "1h":
                secilen = frame
            else:
                secilen = _context._pkg.resample_ohlcv(frame, tf)
            durum = _context._grafik_cache_tazelik_durumu(secilen, tf, now)
            return durum["taze"], durum["aciklama"]

        pacer = _context._pkg.create_yahoo_pacer()

        @_context.contextmanager
        def saglayici_istegi(ticker):
            if _context._pkg._shutdown_requested:
                raise RuntimeError("Bot kapanıyor; Yahoo isteği başlatılmadı")
            with pacer.request(f"/grafik {sembol} {interval} ({ticker})"):
                if _context._pkg._shutdown_requested:
                    raise RuntimeError("Bot kapanıyor; Yahoo isteği başlatılmadı")
                yield

        frame, gecici_hata, hata = _context._pkg.fetch_yfinance_chart_data(
            sembol,
            interval,
            period,
            frame_validator=adayi_kabul_et,
            request_context=saglayici_istegi,
        )
        # Geçici sağlayıcı hatası (429/timeout/503…) tek istekte kareyi
        # düşürmesin: sınırlı bir yeniden deneme. Yedeğe geçiş YOK (spot/vadeli
        # ayrımı korunur); aynı sembol, aynı pencere, kısa bekleme.
        deneme = 1
        while (frame is None or len(frame) == 0) and gecici_hata and deneme < _context._GRAFIK_HATA_DENEME:
            if _context._pkg._shutdown_requested:
                break
            bekleme = min(2.0 * deneme, 4.0)
            _context._pkg.logger.info(
                "/grafik %s %s geçici sağlayıcı hatası (%s); %.1f sn sonra yeniden denenecek (%d/%d)",
                sembol, interval, (hata or "")[:120], bekleme, deneme + 1, _context._GRAFIK_HATA_DENEME,
            )
            _context.time.sleep(bekleme)
            deneme += 1
            frame, gecici_hata, hata = _context._pkg.fetch_yfinance_chart_data(
                sembol,
                interval,
                period,
                frame_validator=adayi_kabul_et,
                request_context=saglayici_istegi,
            )
        if frame is None or len(frame) == 0:
            neden = str(hata or ("geçici sağlayıcı hatası" if gecici_hata else "boş veri"))
            return tamamla({"ok": False, "detail": neden, "retryable": bool(gecici_hata)})
        if _context._pkg._shutdown_requested:
            return tamamla({"ok": False, "detail": "bot kapanıyor; gelen veri cache'e yazılmadı"})

        # Test/adapter sağlayıcısının da validator'ı atlaması halinde cache'e
        # yazmadan önce aynı güvenlik kapısı son kez uygulanır.
        kontrol = adayi_kabul_et(frame)
        if not kontrol[0]:
            return tamamla({"ok": False,
                            "detail": f"sağlayıcı yanıtı reddedildi: {kontrol[1]}"})
        ekle = (yonetici.append_gunluk_dataframe(sembol, frame) if baz == "1d"
                else yonetici.append_dataframe(sembol, frame))
        if not ekle:
            return tamamla({"ok": False, "detail": "OHLCV/cache doğrulaması veriyi reddetti"})
        if baz == "1d":
            kaydedildi = yonetici.save_gunluk_to_disk(sembol, persist_remote=False)
        else:
            kaydedildi = yonetici.save_to_disk(sembol, persist_remote=False)

        provider = str((getattr(frame, "attrs", {}) or {}).get("provider_symbol") or "")
        birincil = _context.config.yahoo_ticker_for_symbol(sembol)
        notlar = []
        if provider and provider != birincil:
            notlar.append(f"yedek kaynak {provider}; birincil {birincil} ile aynı seri olmayabilir")
        if not kaydedildi:
            notlar.append("taze veri bellekte; yerel diske kalıcılaştırılamadı")
        _context._pkg.logger.info(
            "/grafik %s %s cache yenilendi: %d bar, kaynak=%s, kalici=%s",
            sembol, baz, len(frame), provider or birincil, bool(kaydedildi),
        )
        return tamamla({"ok": True, "provider": provider, "period": period,
                        "bars": len(frame), "persisted": bool(kaydedildi),
                        "note": "; ".join(notlar)})
    except Exception as exc:  # sağlayıcı/cache sorunu eski cache'i başarıya yükseltmez
        _context._pkg.logger.warning("/grafik %s %s yenilemesi başarısız: %s",
                            sembol, baz, type(exc).__name__)
        return tamamla({"ok": False, "detail": f"{type(exc).__name__}"})


def _komut_grafik(_context, arguman: str) -> str:
    """`/grafik [HISSE] [TF] [sade|detay]` — kare(ler) üretir (G4 / §4).

    Neden ayrı komut: alarm kareleri yalnız `TELEGRAM_GRAFIK=alarm` iken gidiyor;
    kullanıcı istediği zaman bakabilsin diye kapıdan bağımsız bir yüzey lazım.
    `sade`, mum/bant/kritik fiyat hiyerarşisini öne çıkarır; `detay` bütün
    domain işaretlerini gösterir. Kabul cevabından sonra sınırlı arka plan işi
    çalışır. Taze cache okunur; eksik/bayat veri yalnız bu istekte, ortak Yahoo
    pacing kuyruğundan geçerek ve kapanmış mum doğrulamasıyla sınırlı yenilenir.
    """
    parcalar = (arguman or "").split()
    if not parcalar:
        return ("Kullanım: /grafik HISSE [1s|2s|4s|1g] [sade|detay] [odak|baglam] [mobil]\n"
                "Örnek: /grafik THYAO 4s sade. TF yazılmazsa 4 TF karesi denenir.")
    if len(parcalar) > 5:
        return "Kullanım: /grafik THYAO [1s|2s|4s|1g] [sade|detay] [odak|baglam] [mobil]"
    hisse = parcalar[0].strip().upper()
    eslesme = _context._pkg._GRAFIK_SEMBOL.match(hisse)
    if not eslesme:
        return "Geçersiz sembol yazımı. Örnek: /grafik THYAO 4s sade"
    hisse = eslesme.group(1)

    tf = None
    sade = None
    bolge_gorunumu = None
    mobil = False
    for secim in parcalar[1:]:
        secim = secim.strip().lower()
        if secim in {"odak", "baglam", "bağlam"}:
            if bolge_gorunumu is not None:
                return "Bölge görünümü yalnız bir kez seçilebilir: odak veya baglam."
            bolge_gorunumu = "odak" if secim == "odak" else "baglam"
            continue
        if secim == "mobil":
            if mobil:
                return "Mobil görünüm yalnız bir kez seçilebilir."
            mobil = True
            continue
        if secim in _context._pkg._GRAFIK_GORUNUM:
            if sade is not None:
                return "Görünüm yalnız bir kez seçilebilir: sade veya detay."
            sade = _context._pkg._GRAFIK_GORUNUM[secim]
            continue
        if secim in _context._pkg._GRAFIK_TF:
            if tf is not None:
                return "Yalnızca bir zaman dilimi seçin: 1s · 2s · 4s · 1g."
            tf = _context._pkg._GRAFIK_TF[secim]
            continue
        return (f"Seçenek tanınmadı: {secim}\n"
                "Zaman: 1s · 2s · 4s · 1g\n"
                "Görünüm: sade|detay · odak|bağlam · mobil\n"
                "Örnek: /grafik THYAO 4s sade")
    tfler = (tf,) if tf else ("1h", "2h", "4h", "1d")

    notifier = _context._pkg._notifier_ref
    if notifier is None:
        return "Telegram gönderimi kapalı: kare üretilemiyor."
    # KOMUTUN GELDİĞİ SOHBET (2026-10-28): `/grafik` gruptan çağrıldığında
    # kareler ve sonuç metni o gruba gider; DM'den çağrıldığında eski davranış
    # (DM) aynen korunur. Yalnız NEGATİF kimlik kabul edilir: grup/supergroup
    # işaretidir, DM'e (pozitif) ve geçersiz değere asla dosya gönderilmez.
    komut_sohbeti_fn = getattr(_context._pkg, "komut_sohbeti", None)
    hedef_sohbet = str(komut_sohbeti_fn() if callable(komut_sohbeti_fn) else "").strip()
    try:
        grup_hedefi = bool(hedef_sohbet) and int(hedef_sohbet) < 0
    except (TypeError, ValueError):
        grup_hedefi = False
    if not grup_hedefi:
        hedef_sohbet = ""
    # `enabled` yalnız DM hedefini gösterir. Public-only kurulumda yetkili
    # grubun /grafik isteği için token yeterlidir; DM hedefi gerekmemeli.
    if (hedef_sohbet and not getattr(notifier, "token", "")) or (
        not hedef_sohbet and not getattr(notifier, "enabled", False)
    ):
        return "Telegram gönderimi kapalı: kare üretilemiyor."
    # Tek aktif manuel grafik işi: çakışan TF'ler ve sınırsız thread/kuyruk yok.
    with _context._pkg._grafik_is_kilidi:
        if _context._pkg._grafik_aktif_is:
            cakisma = _context._pkg._grafik_aktif_is["hisse"] == hisse and bool(
                set(tfler) & set(_context._pkg._grafik_aktif_is["tfler"]))
            return ("⏳ Aynı sembol/TF grafik isteği zaten hazırlanıyor." if cakisma else
                    "⏳ Başka grafik isteği hazırlanıyor; bitince yeniden deneyin.")
        istek = {"hisse": hisse, "tfler": tfler, "sade": sade,
                 "gorunum": bolge_gorunumu, "mobil": mobil,
                 "hedef_sohbet": hedef_sohbet,
                 "asama": "kabul yanıtı bekleniyor"}
        _context._pkg._grafik_aktif_is.update(istek)

    def baslat():
        try:
            _context.threading.Thread(target=_context._pkg._grafik_isi_calistir,
                             args=(istek, notifier, _context._pkg._deque_manager_ref),
                             name="grafik-istegi", daemon=True).start()
        except Exception:
            with _context._pkg._grafik_is_kilidi:
                _context._pkg._grafik_aktif_is.clear()
            raise

    gorunum = (f" · {'sade' if sade else 'detay'} görünüm" if sade is not None else "")
    gorunum += (" · " + bolge_gorunumu if bolge_gorunumu else "") + (" · mobil" if mobil else "")
    yer = "bu gruba" if hedef_sohbet else "DM'e"
    return _context.ArkaPlanYaniti(
        f"⏳ Grafik isteği alındı, hazırlanıyor: {hisse} · "
        + "/".join(_context._tf_kisa(tf) for tf in tfler) + gorunum
        + f". Hedef yaklaşık 1 dakika; sonuç ve görseller {yer} gelecek.", baslat)


def _grafik_isi_calistir(_context, istek, notifier, yonetici):
    try:
        _context._pkg._grafik_isi_yurut(istek, notifier, yonetici)
    except (Exception, SystemExit) as hata:
        _context._pkg.logger.warning("/grafik iş kurulumu başarısız: %s", type(hata).__name__)
        metin = (f"❌ Grafik isteği tamamlanamadı: {istek['hisse']} · "
                 f"iş kurulumu/bağımlılık: {type(hata).__name__}")
        hedef = str(istek.get("hedef_sohbet") or "").strip()
        gonderdi = False
        if hedef and hasattr(notifier, "send_to_chat"):
            try:
                gonderdi = bool(notifier.send_to_chat(metin, hedef))
            except Exception as bildirim_hatasi:  # noqa: BLE001 - DM'de de bildirmeyi dene
                _context._pkg.logger.warning("/grafik grup hata bildirimi gönderilemedi: %s",
                                    type(bildirim_hatasi).__name__)
        if not gonderdi:
            if hedef:
                metin = "⚠️ Hata gruba gönderilemedi; bilgi DM'e aktarıldı.\n" + metin
            try:
                notifier.send_text(metin)
            except Exception:  # noqa: BLE001, S110 - en iyi çaba; asıl hata yukarıda loglandı
                pass
    finally:
        with _context._pkg._grafik_is_kilidi:
            _context._pkg._grafik_aktif_is.clear()


def _grafik_isi_yurut(_context, istek, notifier, yonetici):
    """Yalnız seçilen sembol/TF; sınırlı cache yenileme ve sohbet teslimi.

    Teslim hedefi `istek["hedef_sohbet"]`tir: komut gruptan geldiyse kareler
    (ve sonuç metni) O gruba, DM'den geldiyse eskisi gibi DM'e gider. İlerleme/
    gecikme mesajları her durumda DM'de kalır — grup sohbetine bot gürültüsü
    olmasın; sonuç ve hata görünür kalır.

    Eksik/bayat 1H veya 1D kaynağı en fazla bir kez, taramayla paylaşılan Yahoo
    pacer'ı üzerinden denenir. Yalnız doğrulanmış kapanmış mumlar manager'a
    eklenir; başarısız/boş/bayat yanıt eski cache'i taze gibi göstermemelidir.
    """
    import grafik
    import grafik_uret
    from secrets_redaction import redact_sensitive_text

    veri_dizini = (yonetici.data_dir if yonetici is not None
                   else grafik_uret._veri_dizini(None))
    if yonetici is None:
        yonetici = _context._pkg.StockDequeManager(data_dir=veri_dizini)
    yenileme_durumlari = {}  # istek içinde 1H (1s/2s/4s) ve 1D ayrı ayrı en çok bir kez

    baslangic = _context.time.monotonic()
    tamam = _context.threading.Event()
    bildirim_kilidi = _context.threading.Lock()
    asama = {"ad": "cache yükleme"}
    ozetler = []
    basarili = 0
    # Grup isteği: kareler/sonuç o sohbete. Negatif kimlik şartı `_komut_grafik`te
    # bir kez uygulanır; burada yalnız taşınır.
    hedef_sohbet = str(istek.get("hedef_sohbet") or "").strip()

    def durum(ad):
        asama["ad"] = ad
        _context._pkg.logger.info("/grafik %s aşama: %s", istek["hisse"], ad)

    def bildir(metin):
        try:
            ok, neden = notifier.send_text(metin)
            if not ok:
                _context._pkg.logger.warning("/grafik durum teslimi başarısız: %s",
                               redact_sensitive_text(str(neden), getattr(notifier, "token", ""))[:160])
        except Exception as hata:
            _context._pkg.logger.warning("/grafik durum teslimi başarısız: %s", type(hata).__name__)

    def sonuc_bildir(metin):
        """SONUÇ metni: grup isteğinde gruba, aksi hâlde DM'e (grup hatasında DM'e düşer)."""
        if hedef_sohbet:
            try:
                if bool(notifier.send_to_chat(metin, hedef_sohbet)):
                    return
                _context._pkg.logger.warning("/grafik grup sonuç metni gönderilemedi; DM'e düşülüyor")
            except Exception as hata:  # noqa: BLE001 - sonuç kaybı olmasın
                _context._pkg.logger.warning("/grafik grup sonuç metni hatası: %s", type(hata).__name__)
            metin = "⚠️ Sonuç gruba gönderilemedi; aşağıdaki bilgi DM'e aktarıldı.\n" + metin
        bildir(metin)

    def gecikme():
        with bildirim_kilidi:
            if not tamam.is_set():
                metin = (f"⏳ {istek['hisse']}: 1 dakika hedefi aşıldı; "
                         f"henüz bitmedi. Aşama: {asama['ad']}. Sonuç ayrıca bildirilecek.")
                if hedef_sohbet and not getattr(notifier, "enabled", False):
                    sonuc_bildir(metin)  # public-only: DM bulunmadığından gruba bildir
                else:
                    bildir(metin)

    zamanlayici = _context.threading.Timer(_context._pkg._GRAFIK_HEDEF_SN, gecikme)
    zamanlayici.daemon = True
    zamanlayici.start()
    paketler = []        # (tf, yol, caption): kareler TEK albümde gider (metin araya girmez)
    ozetler = []         # üretilemeyen kareler: albüm başlığına eklenir / yalnız hiç kare yoksa metin
    try:
        for tf in istek["tfler"]:
            durum(f"{_context._tf_kisa(tf)}: cache tazeliği")
            hedef = grafik.kare_yolu(istek["hisse"], tf)
            yol = None
            baz = "1d" if tf == "1d" else "1h"
            kaynak = ""
            try:
                simdi = _context._pkg.datetime.now(_context.ISTANBUL_TZ)
                try:
                    cache_frame, kaynak = grafik_uret.cerceve_getir(
                        istek["hisse"], tf, veri_dizini, yonetici=yonetici)
                except grafik_uret.VeriYok:
                    cache_frame, kaynak = None, ""
                cache_tazelik = _context._grafik_cache_tazelik_durumu(cache_frame, tf, simdi)
                derin_gunluk_eksik = (
                    tf == "1d" and not _context._grafik_derin_gunluk_kaynak_mi(kaynak))
                if not cache_tazelik["taze"] or derin_gunluk_eksik:
                    durum(f"{_context._tf_kisa(tf)}: sınırlı {baz} yenilemesi")
                    if baz not in yenileme_durumlari:
                        yenileme_durumlari[baz] = _context._grafik_tazele(
                            istek["hisse"], tf, yonetici, now=simdi)

                # Fetch/pacing sürerken kapanış sınırı değişmiş olabilir; son çizim
                # kapısı her zaman yeniden alınan İstanbul saatini kullanır.
                simdi = _context._pkg.datetime.now(_context.ISTANBUL_TZ)

                def tazelik(frame, kaynak):
                    kontrol = _context._grafik_cache_tazelik_durumu(frame, tf, simdi)
                    if not kontrol["taze"]:
                        yenileme = yenileme_durumlari.get(baz) or {}
                        ek = ""
                        if yenileme and not yenileme.get("ok"):
                            detay = yenileme.get("detail") or "sağlayıcı güncel veri vermedi"
                            ek = f" Yenileme denemesi: {detay}."
                        raise grafik_uret.VeriYok(
                            f"cache eski: son kapanmış mum {frame.index[-1].isoformat()} "
                            f"({kontrol['aciklama']}). Kaynak: {kaynak}.{ek}")

                sonuc = grafik_uret.kare_uret(
                    istek["hisse"], tf, zone=True, formasyon_tara=True, yonetici=yonetici,
                    veri_dizin=veri_dizini,
                    sade=istek.get("sade"), gorunum=istek.get("gorunum"),
                    mobil=istek.get("mobil", False),
                    cikti=hedef, asama=lambda ad: durum(f"{_context._tf_kisa(tf)}: {ad}"),
                    tazelik_kontrol=tazelik, simdi=simdi)
                yol, meta = sonuc.get("yol"), sonuc.get("meta") or {}
                kaynak = str(sonuc.get("kaynak") or kaynak or "")
                yenileme = yenileme_durumlari.get(baz) or {}
                if not yol:
                    neden = sonuc.get("hata") or " · ".join(meta.get("uyarilar") or []) or "çizim reddi"
                    if yenileme and not yenileme.get("ok"):
                        detay = yenileme.get("detail") or "güncel sağlayıcı verisi alınamadı"
                        if "Yenileme denemesi" not in str(neden):
                            neden = f"{neden} Yenileme denemesi: {detay}."
                    neden = redact_sensitive_text(neden, getattr(notifier, "token", ""))
                    ozetler.append(f"{_context._tf_kisa(tf)} ✗ {neden}")
                    continue

                caption = _context._pkg._kare_altyazisi(istek["hisse"], tf, meta)
                notlar = str(yenileme.get("note") or "").strip()
                if yenileme.get("ok") and notlar:
                    caption += "\n⚠ " + notlar
                elif (tf == "1d" and yenileme and not yenileme.get("ok")
                      and kaynak.startswith("resample(1d)")):
                    caption += "\n⚠ Derin 1g kaynak yenilenemedi; kare mevcut 1s cache'inden türetildi"
                paketler.append((tf, yol, caption))
            except grafik_uret.VeriYok as hata:
                neden = str(hata)
                yenileme = yenileme_durumlari.get(baz) or {}
                if yenileme and not yenileme.get("ok"):
                    detay = yenileme.get("detail") or "güncel sağlayıcı verisi alınamadı"
                    if "Yenileme denemesi" not in neden:
                        neden += f" Yenileme denemesi: {detay}."
                neden = redact_sensitive_text(neden, getattr(notifier, "token", ""))
                ozetler.append(f"{_context._tf_kisa(tf)} ✗ {neden or 'veri yok'}")
                _context._pkg.logger.warning("/grafik veri yok (%s %s)", istek["hisse"], tf)
            except (Exception, SystemExit) as hata:
                ozetler.append(f"{_context._tf_kisa(tf)} ✗ aşama {asama['ad']}: {type(hata).__name__}")
                _context._pkg.logger.warning("/grafik iş hatası (%s %s): %s", istek["hisse"], tf,
                               type(hata).__name__)
            finally:
                if yol is None:
                    # Yalnız üretilemeyen kare: yazılmış kısmi PNG varsa temizlenir.
                    try:
                        _context.os.remove(hedef)
                    except OSError:
                        pass
        basarili = 0
        if paketler:
            if ozetler:
                # Üretilemeyen TF'ler albümün ilk karesinin altına tek satır olarak yazılır.
                paketler[0] = (paketler[0][0], paketler[0][1],
                               paketler[0][2] + "\n⚠ " + " · ".join(ozetler))
            durum(f"albüm: {len(paketler)} kare")
            # Teslim yolu: grup isteği → `grafik_sohbete_gonder(chat_id=…)`,
            # DM isteği → eski `grafik_toplu_gonder`. İkisi de dosyaları siler.
            try:
                paket_ciftleri = [(y, c) for _t, y, c in paketler]
                if hedef_sohbet:
                    sonuc_ok = notifier.grafik_sohbete_gonder(paket_ciftleri,
                                                              chat_id=hedef_sohbet)
                else:
                    sonuc_ok = notifier.grafik_toplu_gonder(paket_ciftleri)
            except Exception as hata:  # noqa: BLE001 - görsel süreci düşürmesin
                _context._pkg.logger.warning("/grafik albüm gönderimi istisna: %s", type(hata).__name__)
                sonuc_ok = [False] * len(paketler)
                for _t, y, _c in paketler:
                    try:
                        _context.os.remove(y)
                    except OSError:
                        pass
            sonuc_ok = list(sonuc_ok or [])[:len(paketler)]
            sonuc_ok.extend([False] * (len(paketler) - len(sonuc_ok)))
            basarili = sum(1 for ok in sonuc_ok if ok)
            if basarili < len(paketler):
                ozetler.extend(f"{_context._tf_kisa(t)} ✗ görsel gönderilemedi" for (t, _y, _c), ok
                               in zip(paketler, sonuc_ok) if not ok)
        with bildirim_kilidi:
            tamam.set()
            if not paketler or basarili == 0:
                sonuc_bildir(redact_sensitive_text(
                    f"❌ Grafik isteği tamamlanamadı: {istek['hisse']} · "
                    f"{_context.time.monotonic() - baslangic:.1f} sn\n" + "\n".join(ozetler),
                    getattr(notifier, "token", "")))
            elif basarili < len(istek["tfler"]):
                sonuc_bildir(redact_sensitive_text(
                    f"⚠️ Grafik isteği kısmen tamamlandı: {istek['hisse']} · "
                    f"{basarili}/{len(istek['tfler'])} kare · "
                    f"{_context.time.monotonic() - baslangic:.1f} sn\n" + "\n".join(ozetler),
                    getattr(notifier, "token", "")))
            else:
                # Albümün kendisi görsel; hangi hisse/TF olduğunu söyleyen tek
                # metin mesajı ayrıca gider (2026-10-23 kullanıcı isteği).
                sonuc_bildir(redact_sensitive_text(
                    _context._pkg._grafik_ozet_metni(istek["hisse"], istek["tfler"], basarili,
                                       _context.time.monotonic() - baslangic, istek),
                    getattr(notifier, "token", "")))
            _context._pkg.logger.info("/grafik %s bitti: %d/%d kare, %.1f sn", istek["hisse"], basarili,
                        len(istek["tfler"]), _context.time.monotonic() - baslangic)
    finally:
        zamanlayici.cancel()
        with bildirim_kilidi:
            tamam.set()


def _grafik_ozet_metni(_context, hisse: str, tfler, adet: int, sure: float, istek: dict) -> str:
    """`/grafik` başarı metni: hisse EN BAŞTA, seçimler arkada (2026-10-23).

    Kullanıcı: "grafik çağırınca hisse metninde gelsin, düzenli şekilde".
    Albüm tek başına yanıttı ve hangi hisseye ait olduğunu söyleyen metin
    yoktu. Metin iki satırdır ve satır başına 283 px bütçesine sığar; sığmayan
    süs (görünüm seçimleri, süre) sırayla düşer — hisse ve TF listesi kalır.
    """
    import telegram_measure as _tm
    modlar = []
    if istek.get("sade") is True:
        modlar.append("sade")
    elif istek.get("sade") is False:
        modlar.append("detay")
    if istek.get("gorunum"):
        modlar.append(str(istek["gorunum"]))
    if istek.get("mobil"):
        modlar.append("mobil")
    tf_listesi = [_context._tf_kisa(t) for t in tfler]
    sure_metni = f"{sure:.1f} sn".replace(".", ",")
    adaylar = [
        " · ".join(tf_listesi + [f"{adet} kare", sure_metni] + modlar),
        " · ".join(tf_listesi + [f"{adet} kare"] + modlar),
        " · ".join(tf_listesi + modlar),
        " · ".join(tf_listesi),
    ]
    ikinci = adaylar[-1]
    for aday in adaylar:
        if _tm.genislik(aday) <= _tm.SATIR_BUTCE:
            ikinci = aday
            break
    return f"📈 {hisse} · grafik hazır\n{ikinci}"


def _kare_altyazisi(_context, hisse: str, tf: str, meta: dict) -> str:
    """Albümde mum ETİKETİ yerine gerçek kapanış anını İstanbul saatiyle yaz."""
    ham_ts = meta.get("son_bar_ts")
    ts = ""
    if ham_ts:
        try:
            from data import mum_kapanis_ani
            kapanis = mum_kapanis_ani(ham_ts, tf)
            ts = kapanis.strftime("%d.%m.%Y %H:%M") + " TSİ" if kapanis is not None else ""
        except (TypeError, ValueError, OverflowError):
            ts = ""
    mum = meta.get("mum_sayisi")
    parcalar = [hisse, _context._tf_kisa(tf)]
    mod = meta.get("mod")
    if isinstance(mod, dict) and mod.get("sade"):
        parcalar.append("sade")
    try:
        lejant_gizli = max(0, int(meta.get("lejant_atlanan") or 0))
    except (TypeError, ValueError, OverflowError):
        lejant_gizli = 0
    if lejant_gizli:
        parcalar.append(f"lejant kısaltıldı (+{lejant_gizli})")
    if mum:
        parcalar.append(f"{mum} mum")
    if meta.get("formasyon_ad"):
        import grafik as _grafik_etiket
        durum = _grafik_etiket.formasyon_durum_etiketi(meta.get("formasyon_durum"))
        parcalar.append(f"{meta['formasyon_ad']} ({durum})" if durum
                        else str(meta["formasyon_ad"]))
    else:
        parcalar.append("formasyon yok")
    if ts:
        parcalar.append(f"son mum kapanışı {ts}")
    elif ham_ts:
        parcalar.append("son mum zamanı bilinmiyor")
    caption = " · ".join(parcalar)
    # Manuel grafikte dipnotlar varsayılan olarak PNG'ye basılmaz. Yalnız bu
    # yeni katmanın kaynak/hizalama uyarısını altyazıda görünür kıl; destek
    # mesajlarını ve diğer alarm metinlerini değiştirme. Sade modda katman zaten
    # istenmediğinden uyarı da gösterilmez.
    if not (isinstance(mod, dict) and mod.get("sade")):
        for uyari in meta.get("uyarilar") or []:
            if str(uyari).startswith("Stabil direnç gösterilemedi:"):
                caption += "\n⚠ " + str(uyari)
                break
    return caption
