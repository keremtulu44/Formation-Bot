"""bot/commands.py — main.py'den taşındı (modülerleştirme, davranış aynı).
Yama yüzeyi main.py namespace'inde kalır; okumalar _pkg.X üzerinden."""

import bot.command_handlers.notes as _notes
import bot.command_handlers.ai as _ai
import bot.command_handlers.charts as _charts
import bot.command_handlers.manual_scan as _manual_scan
import os
import re
import sys
import time
import json
import signal
import logging
import math
import random
import socket
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, time as dt_time
from typing import List, Dict

import pandas as pd

try:
    from dotenv import load_dotenv
    load_dotenv()  # .env dosyasindan TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID okur
except ImportError:
    pass

from config import (ISTANBUL_TZ, ACTIVE_STOCKS, PROFILE, PROFILE_PARAMS, LOCAL_LOG_DIR, LOG_DIR,
                    ALERT_MIN_QUALITY, ALERT_MIN_QUALITY_GLOBAL, ALERT_STATES, BIST_OPEN,
                    SCAN_DELAY_AFTER_CLOSE_MIN, STALE_BAR_UYARI_DK, VERI_YOK_MODU_ESIK_DK,
                    OFFSESSION_CACHE_MAX_AGE_DAYS,
                    TARAMA_SURESI_UYARI_DK, SCAN_REQUEST_BATCH_SIZE,
                    SCAN_REQUEST_DELAY_MIN_SEC, SCAN_REQUEST_DELAY_MAX_SEC,
                    FULL_1H_FETCH_PERIOD, ROUTINE_1H_FETCH_PERIOD,
                    SCAN_BATCH_PAUSE_MIN_SEC, SCAN_BATCH_PAUSE_MAX_SEC,
                    SCAN_RETRY_BACKOFF_MIN_SEC, SCAN_RETRY_BACKOFF_MAX_SEC,
                    SUMMARY_HOURS, DEFERRED_ALERT_DIGEST_TIME, DEFERRED_ALERT_DIGEST_LIMIT,
                    POST_CLOSE_ANALYSIS_TIME, ACIL_KUYRUK_BOSALTMA_ARALIK_SN,
                    HEARTBEAT_MIN_ARALIK_SN, HEARTBEAT_UZAK_ARALIK_SN,
                    PUBLIC_MIN_QUALITY,
                    MORNING_PRELOAD_HOUR, MORNING_PRELOAD_MINUTE, EVREN_BUYUME_UYARI_ESIGI,
                    TELEGRAM_WEBHOOK_SECRET, TELEGRAM_WEBHOOK_URL, RENDER_EXTERNAL_URL,
                    TERMINAL_TAZE_BAR,
                    DM_MIN_DEVLAMLILIK)
from data import (StockDequeManager, tarama_penceresi_acik_mi, tarama_animi_mi,
                  islem_gunu_mu,
                  son_kapanan_mum_ani, time_until_next_open, is_bist_open,
                  resample_all_timeframes, resample_ohlcv, fetch_yfinance_1h, fetch_yfinance_1d,
                  fetch_last_bar,
                  select_yfinance_1h_period, tamamlanmis_mumlar,
                  mum_kapanis_ani, bar_kapandi_mi)
from scan_pacer import YahooRequestPacer
from patterns import PatternLifecycleManager
from telegram_alert_flow import DeferredAlertBuffer, WATCH_STATES
from notifier import TelegramNotifier, devamlilik_puani
from reporting.grafik_ayar import otomatik_grafik_acik
import config
import ampirik_referans as ampirik
from notification_context import (
    format_domain_context, domain_bolumleri, karsi_deliller,
)
from karne import (KarneDefteri, atr_hesapla, hafta_damgasi, karne_gunu_mu, karne_uret)
from supabase_store import SupabaseStore
from health_server import start_render_health_server
from live_state import LiveState
from telegram_commands import (
    TelegramCommandListener,
    ArkaPlanYaniti,
    TelegramReply,
    TelegramStreamReply,
)

# Batch 8 / C2: raporlama katmanı `reporting/format.py`'ye ayrıldı. Burada eski
# iç adlar (`_sayi`, `_panel_*`) alias olarak korunuyor: main döngüsü ve testler
# aynı isimlerle çalışmaya devam eder, davranış değişmez.
from reporting.panel import panel_raporu
from reporting.format import (
    STATE_TR, PANEL_TIMEFRAMES, PANEL_MESAJ_SINIRI,
    PANEL_DURUM_PUANI, PANEL_IPUCU, son_bar_yasi_dakika_str,
    sayi as _sayi, gecen_sure as _gecen_sure,
    filtrele_formasyonlar as _filtrele_formasyonlar, break_ok as _break_ok,
    veri_durumu_satiri as _veri_durumu_satiri,
    kisa_durum as _kisa_durum, tf_kisa as _tf_kisa,
    panel_kalite as _panel_kalite, panel_sembol as _panel_sembol,
    panel_hucre as _panel_hucre, panel_aday_puani as _panel_aday_puani,
    panel_kritik_anahtar as _panel_kritik_anahtar,
    panel_filtre_coz as _panel_filtre_coz,
    panel_durum_sayilari as _panel_durum_sayilari,
    panel_kritik_listesi as _panel_kritik_listesi,
    panel_sigdir as _panel_sigdir,
    mum_kapanis_metni as _mum_bilgisi,
    format_deferred_alert_summary as _format_deferred_alert_summary,
    format_urgent_alert_queue_summary as _format_urgent_queue_summary,
)

from state import persistence as _state_persistence
from state import paths as _state_paths
from transport import telegram as _transport_telegram

import main as _pkg  # geç bağlama: yamalı adlar _pkg.X (plan §3)

def _public_hedefler_health(ham):
    """`/health` için public hedef teşhisini kimlik sızdırmadan kopyala.

    `/durum` operatörün bağlı tartışma grubunu bulması için ham `bagli_grup`
    alanını korur. `/health` herkese açık bir uç olduğu için aynı kaydı doğrudan
    döndürmek yerine kimliği maskele; kaynak listeyi de değiştirme.
    """
    if not isinstance(ham, list):
        return ham
    guvenli = []
    for kayit in ham:
        if not isinstance(kayit, dict):
            guvenli.append(kayit)
            continue
        temiz = dict(kayit)
        bagli = temiz.get("bagli_grup")
        if bagli is not None and str(bagli):
            temiz["bagli_grup"] = _pkg.TelegramCommandListener._maskele(str(bagli))
        guvenli.append(temiz)
    return guvenli


def _komut_durumu() -> dict:
    """`/health` için komut katmanı özeti (mod + sayaçlar).

    NEDEN: /health "status: ok" derken DM komutlarının hiç çalışmaması mümkündü;
    bu blok modu (webhook/yoklama/kapali), dinleyicinin canlı olup olmadığını ve
    gelen komut sayaçlarını gösterir. Kişisel sohbet kimliği maskelenir.
    """
    dinleyici = _pkg._telegram_listener_ref or _pkg._telegram_update_processor_ref
    ozet: dict = {
        "mod": _pkg._komut_modu,
        "hedef_tanimli": bool(getattr(_pkg._notifier_ref, "chat_id", "")),
        # Public hedeflerin GERÇEK tipi (getChat). Kanal hedefi komut alamaz;
        # bu alan "neden public'te komut çalışmıyor" sorusunun cevabını taşır.
        "public_hedefler": _public_hedefler_health(
            getattr(_pkg, "_public_hedef_bilgisi", None)),
    }
    try:
        if dinleyici is not None and hasattr(dinleyici, "durum"):
            ozet.update(dinleyici.durum() or {})
    except Exception as exc:  # noqa: BLE001 - /health asla düşmesin
        ozet["hata"] = f"{type(exc).__name__}: {exc}"[:120]

    # Webhook modunda komut processor'ı HTTP isteği başına çağrılır; getUpdates
    # thread'i özellikle BAŞLATILMAZ. Bu nedenle processor.durum()['calisiyor']
    # webhook için doğal olarak False'tur. Sağlık çıktısında gerçek taşıma
    # hazırlığını ayrı ve doğru bir alanla raporla; polling'de thread liveness'ı
    # kullan, kapalı/başlangıç durumunda False dön.
    if _pkg._komut_modu == "webhook":
        ozet["dinleyici_canli"] = bool(
            _pkg._health_server_ref is not None
            and _pkg._telegram_update_processor_ref is not None
            and not _pkg._shutdown_requested
        )
    elif _pkg._komut_modu == "yoklama":
        ozet["dinleyici_canli"] = bool(ozet.get("calisiyor"))
    else:
        ozet["dinleyici_canli"] = False
    return ozet


def _bildirim_sagligi() -> dict:
    """/health için sır içermeyen bildirim/kuyruk özeti.

    DM `enabled=False` tek başına hata değildir: public-only kurulumda grup/kanal
    yayını `public_enabled` ile sürer. Bu yüzden mod, public sayaçları, kalıcı
    teslim/özel kuyruklar ve operatör incelemesi gerektiren durumlar ayrı raporlanır.
    `/health` yine 200 kalır; okuma hatası liveness'ı düşürmez.
    """
    ozet = {
        "enabled": None,
        "public_enabled": None,
        "mod": "bilinmiyor",
        "durum": "bilinmiyor",
        "nedenler": ["notifier kurulmadi"],
        "uzak_yedek": "kapali",
        "teslim_kuyrugu": None,
        "acil_kuyruk": None,
        "public_kuyruk": None,
        "public_ozel_kuyruk": None,
        "dm_ozel_kuyruk": None,
        "public_hedef_inceleme": None,
        "grafik_kuyruk": None,
        "son_basarili_gonderim": None,
        "son_public_gonderim": None,
        "son_gonderme_hatasi": None,
        "public_hatasi": None,
    }
    notifier = getattr(_pkg, "_notifier_ref", None)
    if notifier is None:
        return ozet
    try:
        enabled = bool(getattr(notifier, "enabled", False))
        public_enabled = bool(getattr(notifier, "public_enabled", False))
        ozet["enabled"] = enabled
        ozet["public_enabled"] = public_enabled
        store = (getattr(notifier, "remote_delivery_store", None)
                 or getattr(notifier, "persistent_store", None))
        if store is not None and getattr(store, "writable", True) is not False:
            ozet["uzak_yedek"] = "aktif"
        gd = {}
        durum_fn = getattr(notifier, "gonderim_durumu", None)
        if callable(durum_fn):
            ham = durum_fn()
            if isinstance(ham, dict):
                gd = ham
    except Exception as exc:  # noqa: BLE001 - /health asla düşmesin
        ozet["hata"] = type(exc).__name__
        return ozet

    def _tam(value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    ozet.update({
        "teslim_kuyrugu": gd.get("teslim_kuyrugu"),
        "acil_kuyruk": gd.get("acil_kuyruk"),
        "public_kuyruk": gd.get("public_kuyruk"),
        "public_ozel_kuyruk": gd.get("public_ozel_kuyruk"),
        "dm_ozel_kuyruk": gd.get("dm_ozel_kuyruk"),
        "public_hedef_inceleme": gd.get("public_hedef_inceleme"),
        "grafik_kuyruk": gd.get("grafik_kuyruk"),
        "son_basarili_gonderim": gd.get("son_basarili_gonderim"),
        "son_public_gonderim": gd.get("son_public_gonderim"),
        "son_gonderme_hatasi": gd.get("son_gonderme_hatasi"),
        "public_hatasi": gd.get("public_hatasi"),
    })
    nedenler: list = []
    if not enabled and not public_enabled:
        ozet["mod"] = "kapali"
        ozet["durum"] = "kapali"
        nedenler.append("Telegram teslim hedefi yok")
    else:
        ozet["mod"] = ("dm+public" if enabled and public_enabled
                       else "public-only" if public_enabled else "dm-only")
        for ad, etiket in (("public_ozel_kuyruk", "public özel"),
                           ("dm_ozel_kuyruk", "DM özel")):
            durum = ozet.get(ad)
            if isinstance(durum, dict):
                if _tam(durum.get("review")):
                    nedenler.append(f"{etiket} kuyruk inceleme: {_tam(durum['review'])}")
                if durum.get("available") is False:
                    nedenler.append(f"{etiket} kuyruk dosyası okunamadı")
        teslim = ozet.get("teslim_kuyrugu")
        if isinstance(teslim, dict):
            if _tam(teslim.get("pending")) and (teslim.get("last_error")
                                                 or _tam(teslim.get("attempts")) >= 3):
                nedenler.append("DM teslim kuyruğu tekrarlanan hatada")
        hedef = ozet.get("public_hedef_inceleme")
        if isinstance(hedef, dict):
            if hedef.get("available") is False:
                nedenler.append("public hedef inceleme arşivi okunamadı")
            if _tam(hedef.get("archives")):
                nedenler.append(f"public hedef değişimi inceleme: {_tam(hedef['archives'])}")
        if _tam(gd.get("public_kuyruk_tasmasi")):
            nedenler.append("public ana kuyruk taştı")
        if gd.get("public_state_writable") is False:
            nedenler.append("public durum dosyası yazılamıyor")
        ozet["durum"] = "inceleme" if nedenler else "tamam"
    ozet["nedenler"] = nedenler
    return ozet


def _saglik_ozeti() -> dict:
    """GET /health için canlılık alanları (denetim B-4).

    `/health` DAİMA 200 döner; Render'ın health check davranışı değişmez. Bu özet
    "bot ayakta mı, tarama ne kadar süredir sürüyor, seans açık mı" sorusunu
    dışarıdan cevaplanabilir yapar; `?strict=1` ile çağıran monitör heartbeat
    bayatken 503 alır. `scan_stale`, aktif tarama yaşı uyarı eşiğini aşınca true olur.

    Bayatlama eşiği:
      - tarama sürüyorsa  → TARAMA_SURESI_UYARI_DK (uzun tam evren taraması yanlış
        alarm üretmesin),
      - seans açıkken     → 30 dk (tarama aralığı ~5 dk + gecikme payı),
      - seans kapalıyken  → 72 sa (hafta sonu/tatil boşluğunda heartbeat üretilmez).
    """
    simdi = _pkg.datetime.now(ISTANBUL_TZ)
    try:
        seans_acik = bool(_pkg.is_bist_open(simdi))
    except Exception:
        seans_acik = None
    try:
        scan_status = _pkg._live_state.status() or {}
        tarama_suruyor = bool(scan_status.get("tarama_suruyor"))
    except Exception:
        scan_status = {}
        tarama_suruyor = None

    tarama_esigi_sn = int(TARAMA_SURESI_UYARI_DK * 60)
    tarama_yasi_sn = None
    if tarama_suruyor:
        baslangic = scan_status.get("son_is_baslangic")
        try:
            baslangic = _pkg.datetime.fromisoformat(str(baslangic))
            if baslangic.tzinfo is None:
                baslangic = ISTANBUL_TZ.localize(baslangic)
            else:
                baslangic = baslangic.astimezone(ISTANBUL_TZ)
            tarama_yasi_sn = max(0, int((simdi - baslangic).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            tarama_yasi_sn = None

    if tarama_suruyor:
        esik_sn = tarama_esigi_sn
    elif seans_acik:
        esik_sn = 1800
    else:
        esik_sn = 259200
    yas = _pkg._heartbeat_yasi_sn(simdi)
    # --- BİLDİRİM SAĞLIĞI ---
    # "/health 200 ama Telegram'a hiçbir şey gitmiyor" durumu dışarıdan
    # görünsün: DM/public modu, bekleyen teslim/özel/public kuyrukları, kalıcı
    # yedek durumu ve operatör incelemesi gerektiren nedenler. Okuma hatası
    # /health'i düşürmez; Render'ın sorgusuz canlılık çağrısı 200 kalır.
    bildirim = _bildirim_sagligi()
    # --- VERİ SAĞLAYICI SAĞLIĞI (Yahoo birincil / TV reaktif yedek) ---
    # Hangi kaynağın kullanıldığı, TV'nin kurulu olup olmadığı ve son hatalar
    # /health üzerinden görünür olsun. Okuma hatası /health'i düşürmez.
    try:
        from data import saglayici_durumu
        veri_saglayicilari = saglayici_durumu()
    except Exception as exc:  # noqa: BLE001 - /health asla düşmesin
        veri_saglayicilari = {"hata": type(exc).__name__}
    tarama_bayat = (
        None if tarama_suruyor is None or (tarama_suruyor and tarama_yasi_sn is None)
        else bool(tarama_suruyor and tarama_yasi_sn > tarama_esigi_sn)
    )
    kap_runner = getattr(_pkg, "_kap_runner_ref", None)
    try:
        kap_status = dict(kap_runner.status()) if kap_runner is not None else None
    except Exception:  # noqa: BLE001 - /health asla düşmesin
        kap_status = None
    kap_baglam_ozet = {
        "aktif": bool(config.kap_baglam_enabled()),
        "calisiyor": bool(kap_status.get("running")) if isinstance(kap_status, dict) else False,
        "son_hata": kap_status.get("last_error") if isinstance(kap_status, dict) else None,
    }
    try:
        from ai_prompt.service import ai_health_summary

        ai_istemci_ozet = ai_health_summary()
    except Exception:  # noqa: BLE001 - /health asla düşmesin
        ai_istemci_ozet = {
            "aktif": False,
            "hazir": False,
        }
    try:
        from bot.mcp_server import mcp_durumu

        mcp_ozet = mcp_durumu()
    except Exception:  # noqa: BLE001 - /health asla düşmesin
        # Bilinmeyen durum aktif sayılmaz; sağlık ucu yine 200 kalır.
        mcp_ozet = {"aktif": False}
    return {
        "startup_complete": bool(_pkg._startup_ready) and not _pkg._shutdown_requested,
        "heartbeat_age_s": None if yas is None else int(yas),
        "heartbeat_stale": None if yas is None else bool(yas > esik_sn),
        "heartbeat_stale_esik_s": esik_sn,
        "tarama_suruyor": tarama_suruyor,
        "scan_age_s": tarama_yasi_sn,
        "scan_stale": tarama_bayat,
        "scan_stale_after_s": tarama_esigi_sn,
        "seans_acik": seans_acik,
        "bildirim": bildirim,
        "veri_saglayicilari": veri_saglayicilari,
        "kap_baglam": kap_baglam_ozet,
        "ai_istemci": ai_istemci_ozet,
        "mcp": {
            "aktif": bool(mcp_ozet.get("aktif")),
            "yol": "/mcp",
            "mod": mcp_ozet.get("mod") or ("okuma_islem" if getattr(config, "MCP_ACTIONS_ENABLED", False) else "salt_okuma"),
            "islemler_aktif": bool(mcp_ozet.get("islemler_aktif", getattr(config, "MCP_ACTIONS_ENABLED", False))),
            "islem_isleri": mcp_ozet.get("islem_isleri", 0),
            "hedef": mcp_ozet.get("hedef"),
            "son_hata": mcp_ozet.get("son_hata"),
        },
        "evren": len(_pkg.ACTIVE_STOCKS),
        "son_tarama_akisi": (_pkg.last_run_stats or {}).get("flow"),
        "instance_id": _pkg.INSTANCE_ID,
        "komut": _pkg._komut_durumu(),
    }


# === TELEGRAM KOMUTLARI (iki yönlü) ===
# Bot alarm gönderir; bu bölüm Telegram'dan GELEN komutları yanıtlar. Yetki: DM
# sohbeti (TELEGRAM_CHAT_ID, tüm komutlar) + public grup YÖNETİCİLERİ (okuma
# komutları). Kapı telegram_commands.py içinde; yanıtlar geldiği sohbete gider.
KOMUT_YARDIM = """🤖 Formation-Bot komutları
🧭 /menu — ana komutlar butonlu yan menüde (dokun, çalışsın)

📋 SON ANALİZİ GÖRÜNTÜLE
/formasyonlar · /formasyon · /liste — detaylı liste
/canli · /c — kısa liste
/ozet · /o · /gunluk — günlük özet
/sikisanlar · /sikisan · /sıkışanlar · /sıkışan · /s — sıkışanlar
/tamamlanan · /tamam · /t — tamamlananlar
/retest · /r — retest bekleyen veya başarılı
/kirilim · /kırılım · /k — kırılım adayı veya teyitli
/stabil [HISSE] — yapısal destek durumu (güçlü çıkış, sağlam zemin, düşüş)
Örnek filtre: /formasyonlar THYAO 4h

🔎 YENİ ANALİZ VE GRAFİK
/panel · /p · /genel · /tablo — tüm evren, 4 zaman dilimi ve ilk 12 aday. Örnek: /panel THYAO 1h
/tara [HISSE] — hisseyi/tüm evreni yeniden analiz eder; seans dışında da çalışır.
/grafik · /g HISSE [1s|2s|4s|1g] [sade|detay] [odak|baglam] [mobil] — eski/eksik cache için sınırlı Yahoo yenilemesi dener; TF yoksa 4 kare. Örnek: /grafik THYAO 4s sade
/ai · /yorum HISSE [1s|2s|4s|1g] — özel DM: çoklu-TF teknik AI + KAP (AI API → Gemini #1 → #2). Örnek: /ai BIMAS 4s
/piyasa [yenile|son|hafta] — özel DM: XAUUSD, XAGUSD ve XU100 kaynaklı günlük/haftalık AI yorumu. /piyasa yenile hafta sentezi yeniler.
/sohbet [mesaj] — özel DM: /models ile model seç, mesaj yaz; yanıt akar. /sohbet model <id> veya /sohbet kapat.
/test [HISSE] — özel DM: 4 arşiv karesinden TF ve yön tahmini (ör. 1s aşağı); tarih gizli, skor yok. Örnek: /test ASTOR

✍️ BEKLENTİ NOTU VE PİYASA (yalnız özel DM)
/not SEMBOL [süre] beklenti — AI veriyle karşılaştırır, ufuk günü 18:45'te hatırlatır. Örn: /not THYAO 3 gün 312,40 üstü
/notlar · /not_sonuc N oldu|olmadı · /not_sil N — listele, düzelt/kapat, sil
/genislik · /bolgeler — 20/100/200 günlük genişlik ve sektör haritası
/kap [HISSE] — yerel arşivden son 48s KAP özeti veya tek hisse son 7g KAP bildirimi (ağsız, anında)
/haber [HISSE] — tekniksiz KAP + web gündem AI yorumu (tüm BIST hisseleri veya genel gündem; yalnız DM)

📊 BİLGİ VE DİĞER KOMUTLAR
/durum — bot, piyasa, veri sağlığı, AI/KAP durumu ve tarama ilerlemesi
/akis · /akış — mum çekme, kurtarma ve alarm eleme sicili
/render · /uyku — Render süreç süresi, olası kesinti/uyanma aralığı ve mum/görsel durumu
/teshis · /teşhis — grup/kanal komut ve teslim teşhisi
/olcum · /ölçüm · /referans — karttaki arşiv ölçümlerinin kaynağı
/karne · /karnem [gün] — yerel doğruluk ve performans karnesi
/backtest · /bt [gün] [detay] — kayıtlı geçmiş sonuçların analizi
/evet · /onay · /kabul veya /hayir · /hayır · /red — gece önerisini onayla/reddet; ayarlar otomatik değişmez
/yardim · /help · /start — bu liste

🔐 YETKİ VE TESLİM
• TELEGRAM_CHAT_ID özel DM'inde tüm komutlar çalışır. /ai (/yorum), /piyasa, /sohbet, /test, /kap, /haber ve not/genişlik yalnız DM'de; gruba açılamaz. AI piyasa/haber yorumu public özete eklenmez.
• TELEGRAM_GROUP_ID / PUBLIC_COMMAND_CHATS gruplarında yalnız YÖNETİCİ; izinli okuma komutları varsayılan açık. /tara, /grafik, /evet ve /hayir PUBLIC_COMMAND_EXTRA ile açılır. Yanıt gruba gider; grafik sonucu ulaşamazsa DM'e hata notuyla düşebilir.
• Kanal hedefleri komut KABUL ETMEZ; grup kurulumu için /teshis.

ℹ️ /durum ilerlemeyi, listeler son tamamlanan analizi gösterir. /panel ve /tara sırayla çalışır; en fazla 3 istek bekler. 30 dakikayı aşan iş çalışmaz, yeniden başlatmada sıra silinir.
15 dakikadan eski iletiler açılışta atlanabilir. Geciken /yardim ve /durum uyarıyla yanıtlanabilir; diğer eski komutlar çalıştırılmaz. Bu bot yatırım tavsiyesi vermez."""


def _komut_yardim(_arguman: str) -> str:
    if str(_arguman or "").strip().lower() in {"detay", "tum", "tüm"}:
        return _pkg.KOMUT_YARDIM
    return (
        "🧭 Başlamak için /menu yazın.\n"
        "📊 /formasyonlar ve /panel: son analiz ve genel görünüm\n"
        "🔎 /grafik THYAO 4s: grafik · /tara THYAO: yeni tarama\n"
        "🤖 /ai THYAO ve /sohbet: özel DM'de AI araçları\n"
        "📰 /kap [THYAO] · 🗞 /haber [THYAO]: KAP listesi ve tekniksiz KAP+web AI yorumu (özel DM)\n"
        "📈 /karne · /durum: performans ve sistem durumu\n"
        "✖️ /iptal: devam eden hisse seçimini iptal et\n"
        "Ayrıntılı komut listesi: /yardim detay\n"
        "Grupta yalnız yetkili yöneticilerin izin verilen komutları çalışır."
    )


def _komut_menu(_arguman: str) -> str:
    """Yan menü gövdesi; klavye dinleyici tarafından eklenir (telegram_menu.py).

    Public/DM ayrımı dinleyicide bilinir; burada yalnız genel metin döner,
    klavye seçimi `TelegramCommandListener.handle_update` içindedir.
    """
    from telegram_menu import menu_metni

    return menu_metni()


def _komut_stabil(arguman: str) -> str:
    """Önbellekteki günlük/4s mumlardan anlamlı Stabil grupları veya tek sembol özeti."""
    from bot.stabil_service import format_stabil_universe_command

    return format_stabil_universe_command(
        arguman,
        deque_manager=_pkg._deque_manager_ref,
        active_stocks=_pkg.ACTIVE_STOCKS,
        now=_pkg.datetime.now(ISTANBUL_TZ),
        formations=_pkg._live_state.formations(),
    )


def _komut_not(arguman: str) -> str:
    """DM'e özel beklenti notu: `/not SEMBOL [süre] beklenti`."""
    return _notes._komut_not(sys.modules[__name__], arguman)


def _komut_notlar(_arguman: str) -> str:
    """DM'e özel: beklenti notları ve sonuçları."""
    return _notes._komut_notlar(sys.modules[__name__], _arguman)


def _komut_not_sonuc(arguman: str) -> str:
    """DM'e özel: `/not_sonuc N oldu|olmadı`."""
    return _notes._komut_not_sonuc(sys.modules[__name__], arguman)


def _komut_not_sil(arguman: str) -> str:
    """DM'e özel: `/not_sil N`."""
    return _notes._komut_not_sil(sys.modules[__name__], arguman)


def _komut_genislik(_arguman: str) -> str:
    """DM'e özel: 20/100/200 günlük ortalamaların üstündeki hisse oranı."""
    if not getattr(config, "GENISLIK_AKTIF", True):
        return "ℹ️ Piyasa genişliği kapalı (GENISLIK_AKTIF=0)."
    from reporting.genislik import genislik_hesapla, genislik_ozeti, hisse_sembolleri

    dm = _pkg._deque_manager_ref
    cerceveler = []
    for sembol in hisse_sembolleri(_pkg.ACTIVE_STOCKS):
        try:
            cerceveler.append(dm.to_gunluk_dataframe(sembol))
        except Exception:  # noqa: BLE001 - tek sembol hatası komutu bozmaz
            continue
    return genislik_ozeti(genislik_hesapla(cerceveler)) or "ℹ️ Günlük kapanış verisi henüz yok."


def _komut_bolgeler(_arguman: str) -> str:
    """DM'e özel: sektör bazında 20 günlük ortalamanın üstündeki hisse payı."""
    if not getattr(config, "GENISLIK_AKTIF", True):
        return "ℹ️ Piyasa genişliği kapalı (GENISLIK_AKTIF=0)."
    from reporting.bolgeler import bolge_satiri
    from reporting.genislik import hisse_sembolleri

    metin = bolge_satiri(_pkg._deque_manager_ref, hisse_sembolleri(_pkg.ACTIVE_STOCKS))
    return metin or "ℹ️ Günlük kapanış verisi henüz yok."


def _komut_kap(arguman: str) -> str:
    """DM'e özel salt-okunur KAP özeti: `/kap` (son 48s) veya `/kap THYAO` (son 7g)."""
    from kap.runtime import kap_komut_yaniti

    return kap_komut_yaniti(
        arguman,
        evren=_pkg.ACTIVE_STOCKS,
        now=datetime.now(ISTANBUL_TZ),
    )


def _komut_haber(arguman: str):
    """DM'e özel tekniksiz KAP + web gündem AI yorumu (`/haber` veya `/haber SEMBOL`)."""
    if config.shutdown_requested():
        return None
    from ai_prompt.service import is_ai_configured
    from market_commentary.haber import parse_haber_target

    symbol, parse_err = parse_haber_target(arguman)
    if parse_err:
        return parse_err
    if not is_ai_configured():
        return "🤖 Haber yorumu için AI sağlayıcısı yapılandırılmamış; AI_WRAPPER veya Gemini anahtarı gerekli."
    if not config.AI_WRAPPER_API_KEY and not config.kap_baglam_enabled():
        return "📰 KAP arşivi kapalı ve web modeli için AI_WRAPPER_API_KEY tanımlı değil."

    notifier = _pkg._notifier_ref
    if notifier is None or not getattr(notifier, "enabled", False):
        return "Telegram sahibi DM teslimi kapalı; /haber yorumu gönderilemiyor."

    hedef = symbol or "genel BIST"

    def _start():
        if config.shutdown_requested():
            return
        try:
            if config.shutdown_requested():
                return
            threading.Thread(
                target=_haber_isi_calistir,
                args=(arguman, notifier),
                name="haber-ai-yorumu",
                daemon=True,
            ).start()
        except Exception as exc:  # noqa: BLE001 - başlatma hatası kullanıcıya bildirilir
            _pkg.logger.warning("/haber arka plan işi başlatılamadı (%s)", type(exc).__name__)
            try:
                notifier.send_text("❌ Haber yorumu arka plan işi başlatılamadı.")
            except Exception as notify_err:  # noqa: BLE001 - asıl hata loglandı
                _pkg.logger.debug("/haber başlatma hatası iletilemedi (%s)", type(notify_err).__name__)

    return ArkaPlanYaniti(
        f"⏳ {hedef} için tekniksiz KAP + web gündem yorumu hazırlanıyor; tamamlanınca özel DM'ine gönderilecek.",
        _start,
    )


def _haber_isi_calistir(arguman: str, notifier) -> None:
    from market_commentary.haber import format_haber_message, generate_haber_commentary

    try:
        if config.shutdown_requested():
            return
        outcome = generate_haber_commentary(
            arguman,
            as_of=_pkg.datetime.now(ISTANBUL_TZ),
            universe=_pkg.ACTIVE_STOCKS,
        )
        if not outcome.get("ok"):
            reason = str(outcome.get("reason") or "unknown")
            if reason == "busy":
                notifier.send_text("⏳ Şu an başka bir /haber yorumu hazırlanıyor; biraz sonra tekrar dene.")
            elif outcome.get("message"):
                notifier.send_text(str(outcome["message"]))
            else:
                notifier.send_text(f"⚠️ Haber yorumu hazırlanamadı ({reason}).")
            return
        metin = format_haber_message(outcome["report"])
        notifier.send_text(metin)
    except Exception as exc:  # noqa: BLE001 - on-demand iş botu düşürmemeli
        _pkg.logger.warning("/haber arka plan işi hata verdi (%s)", type(exc).__name__)
        try:
            notifier.send_text(f"❌ Haber yorumu tamamlanamadı ({type(exc).__name__}).")
        except Exception as notify_err:  # noqa: BLE001 - asıl hata loglandı
            _pkg.logger.debug("/haber hata bildirimi gönderilemedi (%s)", type(notify_err).__name__)


def _komut_piyasa(arguman: str):
    """DM'e özel günlük/haftalık XAUUSD, XAGUSD ve XU100 piyasa yorumu."""
    if config.shutdown_requested():
        return None
    from market_commentary.formatting import (
        format_daily_report_message,
        format_weekly_report_message,
    )
    from market_commentary.runtime import create_repository

    parcalar = [parca.strip().lower() for parca in str(arguman or "").split() if parca.strip()]
    if len(parcalar) > 2 or any(parca not in {"son", "hafta", "yenile"} for parca in parcalar):
        return "Kullanım: /piyasa [yenile|son|hafta]"
    if parcalar == ["son"]:
        repository = create_repository(remote_reader=getattr(_pkg, "_supabase_store_ref", None))
        report = repository.latest_daily(lookback_days=30)
        if report is None:
            return "Henüz arşivlenmiş günlük piyasa yorumu yok. /piyasa ile yeni rapor isteyebilirsin."
        return format_daily_report_message(report)

    if parcalar == ["hafta"]:
        repository = create_repository(remote_reader=getattr(_pkg, "_supabase_store_ref", None))
        report = repository.latest_weekly(as_of=_pkg.datetime.now(ISTANBUL_TZ).date())
        if report is not None:
            return format_weekly_report_message(report)
        if not config.MARKET_COMMENTARY_ENABLED:
            return "🔒 AI piyasa yorumu yapılandırmada kapalı."
        from ai_prompt.service import is_ai_configured

        if not is_ai_configured():
            return "🤖 Haftalık sentez için AI sağlayıcısı yapılandırılmalı."
        task = "weekly"
    elif parcalar == ["yenile", "hafta"]:
        if not config.MARKET_COMMENTARY_ENABLED:
            return "🔒 AI piyasa yorumu yapılandırmada kapalı."
        from ai_prompt.service import is_ai_configured

        if not is_ai_configured():
            return "🤖 Haftalık sentez için AI sağlayıcısı yapılandırılmalı."
        task = "weekly_force"
    elif parcalar in ([], ["yenile"]):
        if not config.MARKET_COMMENTARY_ENABLED:
            return "🔒 AI piyasa yorumu yapılandırmada kapalı."
        if not config.AI_WRAPPER_API_KEY:
            return "📰 Web modeli için AI_WRAPPER_API_KEY yapılandırılmalı."
        from ai_prompt.service import is_ai_configured

        if not is_ai_configured():
            return "🤖 AI sağlayıcısı yapılandırılmamış; AI_WRAPPER veya Gemini anahtarı gerekli."
        task = "daily"
    else:
        return "Kullanım: /piyasa [yenile|son|hafta]"

    notifier = _pkg._notifier_ref
    if notifier is None or not getattr(notifier, "enabled", False):
        return "Telegram sahibi DM teslimi kapalı; /piyasa raporu gönderilemiyor."

    def _start():
        if config.shutdown_requested():
            return
        try:
            if config.shutdown_requested():
                return
            threading.Thread(
                target=_piyasa_isi_calistir,
                args=(task, notifier, _pkg._deque_manager_ref),
                name="piyasa-ai-raporu",
                daemon=True,
            ).start()
        except Exception as exc:  # noqa: BLE001 - komut yanıtı başarıyla döndüyse başlatma hatasını bildirelim
            _pkg.logger.warning("/piyasa arka plan işi başlatılamadı (%s)", type(exc).__name__)
            try:
                notifier.send_text("❌ Piyasa yorumu arka plan işi başlatılamadı.")
            except Exception as notify_error:  # noqa: BLE001 - başlatma hatası loglandı
                _pkg.logger.debug("/piyasa başlatma hatası DM'e iletilemedi (%s)", type(notify_error).__name__)

    return ArkaPlanYaniti(
        "⏳ Piyasa yorumu hazırlanıyor; tamamlanınca yalnızca özel DM'ine gönderilecek.",
        _start,
    )


def _piyasa_isi_calistir(task: str, notifier, yonetici) -> None:
    from market_commentary.runtime import (
        create_repository,
        deliver_daily_report,
        deliver_weekly_report,
        generate_daily_from_runtime,
        generate_weekly_from_repository,
    )

    try:
        if config.shutdown_requested():
            return
        repository = create_repository(remote_reader=getattr(_pkg, "_supabase_store_ref", None))
        now = _pkg.datetime.now(ISTANBUL_TZ)
        if task in {"weekly", "weekly_force"}:
            outcome = generate_weekly_from_repository(
                as_of=now,
                repository=repository,
                force=(task == "weekly_force"),
            )
            if not outcome.get("ok"):
                notifier.send_text(f"⚠️ Haftalık piyasa sentezi hazırlanamadı ({outcome.get('reason', 'unknown')}).")
                return
            sent, detail = deliver_weekly_report(outcome["report"], notifier)
            if not sent:
                _pkg.logger.warning("/piyasa haftalık DM teslim edilmedi (%s)", detail)
            return

        if not config.MARKET_COMMENTARY_ENABLED:
            notifier.send_text("🔒 AI piyasa yorumu yapılandırmada kapalı.")
            return
        if not config.AI_WRAPPER_API_KEY:
            notifier.send_text("📰 Web modeli için AI_WRAPPER_API_KEY yapılandırılmalı.")
            return
        outcome = generate_daily_from_runtime(
            as_of=now,
            deque_manager=yonetici,
            pacer=_pkg.create_yahoo_pacer(),
            repository=repository,
        )
        if not outcome.get("ok"):
            if outcome.get("reason") == "web_candidates_unavailable":
                status = str((outcome.get("news") or {}).get("status") or "unknown")
                notifier.send_text(
                    f"📰 ApiWrapper web yanıtında kullanılabilir kaynak adayı yok ({status}); "
                    "haber yokluğu veya aramanın gerçekleştiği doğrulanamadı."
                )
                return
            notifier.send_text(f"⚠️ Günlük piyasa yorumu hazırlanamadı ({outcome.get('reason', 'unknown')}).")
            return
        sent, detail = deliver_daily_report(outcome["report"], notifier)
        if not sent:
            _pkg.logger.warning("/piyasa günlük DM teslim edilmedi (%s)", detail)
    except Exception as exc:  # noqa: BLE001 - on-demand iş botu/dinleyiciyi düşürmemeli
        _pkg.logger.warning("/piyasa arka plan işi hata verdi (%s)", type(exc).__name__)
        try:
            notifier.send_text(f"❌ Piyasa yorumu tamamlanamadı ({type(exc).__name__}).")
        except Exception as notify_error:  # noqa: BLE001 - asıl hata yukarıda loglandı
            _pkg.logger.debug("/piyasa hata bildirimi gönderilemedi (%s)", type(notify_error).__name__)


def _komut_ai(arguman: str):
    """Yalnız özel sahip DM'inde çalışan canlı AI teknik yorum komutu (`/ai HISSE [TF]`)."""
    if config.shutdown_requested():
        return None
    return _ai._komut_ai(sys.modules[__name__], arguman)


def _ai_isi_calistir(istek, notifier, yonetici):
    if config.shutdown_requested():
        return
    return _ai._ai_isi_calistir(sys.modules[__name__], istek, notifier, yonetici)


def _ai_sohbet_chat_id() -> str:
    return _ai._ai_sohbet_chat_id(sys.modules[__name__])


_SohbetKomutu = _ai._make__SohbetKomutu(sys.modules[__name__])


_komut_sohbet = _SohbetKomutu()


def _komut_test(arguman: str) -> str:
    """Kişisel DM'de geçmişten tek eğitim sorusu; veri yalnız yerel arşivdir."""
    from research.replay_egitim import session
    notifier = _pkg._notifier_ref
    if notifier is None or not getattr(notifier, "enabled", False) or not getattr(notifier, "chat_id", ""):
        return "Eğitim modu için özel sohbet ve Telegram gönderimi gerekli."
    return session.yeni(arguman, notifier)


def _test_metin(metin: str):
    from research.replay_egitim import session
    notifier = _pkg._notifier_ref
    if notifier is None or not getattr(notifier, "chat_id", ""):
        return None
    return session.cevap(metin, notifier)


_komut_test.text_handler = _test_metin


def _komut_olcum(_arguman: str) -> str:
    """Arşiv ölçümü referansı (karttaki `◇` satırlarının kaynağı).

    Okuma-yalnız ve durum bağımsız: piyasa kapalıyken de aynı metni verir.
    Hatasında komut sessiz kalmaz; kısa bir açıklama döner.
    """
    try:
        return ampirik.komut_metni()
    except Exception as exc:  # noqa: BLE001 - komut yanıtsız kalmasın
        _pkg.logger.warning("Ölçüm referansı üretilemedi: %s", exc)
        return "◇ Arşiv ölçümü şu an üretilemedi; ayrıntı logda."


def _komut_teshis(_arguman: str) -> str:
    """`/teshis` — public komutların neden çalışmadığını Telegram'a sorarak söyler.

    NEDEN: "public'te komutlar çalışmıyor" üç ayrı sebeple olabilir ve üçü de
    dışarıdan aynı görünür: (1) hedef KANAL, (2) bot grupta değil/yönetici değil,
    (3) webhook güncellemeleri teslim etmiyor. Komut listesine bir teşhis komutu
    eklemek, Render loglarına bakmadan kesin cevabı verir.

    Salt-okunur: hiçbir ayar değiştirmez, mesaj göndermez.
    """
    satirlar = ["🩺 Public komut teşhisi"]
    try:
        token = _pkg._telegram_token_al()
        if not token:
            return "❌ TELEGRAM_BOT_TOKEN yok; teşhis yapılamadı."

        # 1) Public hedefler ve GERÇEK tipleri
        sohbetler = _pkg._public_komut_sohbetleri()
        if not sohbetler:
            satirlar += ["", "❌ Public komut hedefi YOK.",
                         "   TELEGRAM_GROUP_ID ya da PUBLIC_COMMAND_CHATS tanımlayın."]
        else:
            bilgiler = _public_hedef_tipi_getir(sohbetler)
            satirlar.append("")
            satirlar.append("Hedefler:")
            for k in bilgiler:
                if not k.get("okundu"):
                    # Ham API açıklaması ŞART: "okunamadı" tek başına sebebi
                    # söylemez ve kullanıcı env'i körlemesine değiştirir.
                    satirlar.append(f"  • {k.get('sohbet')}: okunamadı → "
                                    f"{k.get('hata') or 'sebep bilinmiyor'}")
                    satirlar.append("    (kimlik yanlış, bot sohbette değil ya da "
                                    "hedef bir davet bağlantısı)")
                    continue
                isaret = "✅" if k.get("komut") else "❌"
                satirlar.append(f"  {isaret} {k.get('sohbet')}: {k.get('tur')}"
                                + ("" if k.get("komut")
                                   else " → komut ALAMAZ"))
            if any(k.get("tur") == "channel" for k in bilgiler):
                satirlar += [
                    "",
                    "🔴 SEBEP: hedef bir KANAL.",
                    "   Telegram'da üyeler kanala mesaj yazamaz; admin gönderileri",
                    "   `channel_post` olarak gelir ve gönderen kişi bilgisi (`from`)",
                    "   yoktur → yöneticilik doğrulanamaz, komut çalıştırılamaz.",
                    "",
                ]
                # Kanala bağlı tartışma grubu varsa kimliği HAZIR ver — kullanıcı
                # -100… kimliğini elle aramak zorunda kalmasın.
                bagli = next((k.get("bagli_grup") for k in bilgiler
                              if k.get("tur") == "channel" and k.get("bagli_grup")), None)
                if bagli:
                    satirlar += [
                        "✅ HAZIR: kanala bağlı bir TARTIŞMA GRUBU var.",
                        "   Yapman gereken tek şey şu satırı Render → Environment'a eklemek:",
                        f"     PUBLIC_COMMAND_CHATS={bagli}",
                        "   Botu o gruba ekle ve kendi hesabın grup YÖNETİCİSİ olsun;",
                        "   sonra grupta /durum yaz. Kanal yayını aynen sürer.",
                    ]
                else:
                    satirlar += [
                        "✅ ÇÖZÜM: komutlar için bir GRUP açın (kanala bağlı tartışma",
                        "   grubu olabilir), botu gruba ekleyip YÖNETİCİ yapın ve grubun",
                        "   kimliğini PUBLIC_COMMAND_CHATS'e yazın:",
                        "     PUBLIC_COMMAND_CHATS=-1001234567890",
                        "   Kanal yayını TELEGRAM_GROUP_ID ile aynen sürer.",
                    ]

        # 2) Webhook durumu: güncellemeler gerçekten teslim ediliyor mu?
        satirlar.append("")
        try:
            yanit = _pkg._telegram_api_cagri("getWebhookInfo", token, {})
            ok, aciklama = _pkg._telegram_yanit_oku(yanit)
            if ok:
                bilgi = ((yanit.json() or {}).get("result") or {})
                url = str(bilgi.get("url") or "")
                satirlar.append(f"Webhook: {'kurulu' if url else 'YOK (yoklama modu)'}")
                bekleyen = bilgi.get("pending_update_count")
                if bekleyen is not None:
                    satirlar.append(f"  bekleyen güncelleme: {bekleyen}")
                turler = bilgi.get("allowed_updates") or []
                satirlar.append("  izlenen türler: "
                                + (", ".join(turler) if turler else "hepsi"))
                if "message" not in turler and turler:
                    satirlar.append("  ⚠️ `message` yok: GRUP komutları hiç gelmez!")
                hata = str(bilgi.get("last_error_message") or "").strip()
                if hata:
                    satirlar.append(f"  ⚠️ son hata: {_redakte(hata, token)}")
            else:
                satirlar.append(f"Webhook bilgisi okunamadı: {_redakte(aciklama, token)}")
        except Exception as exc:  # noqa: BLE001 - teşhis yarım kalsa da değerli
            satirlar.append(f"Webhook bilgisi okunamadı: {_redakte(exc, token)}")

        # 3) Botun hedeflerdeki üyelik/yönetici durumu
        satirlar.append("")
        try:
            ben = _pkg._telegram_api_cagri("getMe", token, {})
            bot_id = (((ben.json() or {}).get("result")) or {}).get("id")
        except Exception:  # noqa: BLE001
            bot_id = None
        for hedef in sohbetler:
            if not bot_id:
                break
            try:
                yanit = _pkg._telegram_api_cagri(
                    "getChatMember", token,
                    {"chat_id": _pkg.telegram_sohbet_kimligi(hedef),
                     "user_id": str(bot_id)})
                uye = ((yanit.json() or {}).get("result") or {})
                durum = str(uye.get("status") or "?")
                satirlar.append(f"Bot üyeliği ({_pkg.TelegramCommandListener._maskele(str(hedef))}): "
                                f"{durum}")
                if durum in ("left", "kicked"):
                    satirlar.append("  ❌ Bot bu sohbette DEĞİL → hiçbir mesaj gelmez.")
                elif durum not in ("administrator", "creator"):
                    satirlar.append("  ⚠️ Bot yönetici değil. Grup komutları için botun "
                                    "yönetici olması gerekmez ama ÖNERİLİR; asıl şart "
                                    "komutu YAZAN kişinin yönetici olmasıdır.")
            except Exception as exc:  # noqa: BLE001 - teşhis yarım kalsın
                _pkg.logger.debug("Teşhis: üyelik durumu okunamadı: %s", exc)

        # 4) Özet sayaçlar: güncelleme gelip gelmediği
        try:
            durum = _pkg._komut_durumu()
            satirlar += ["", "Sayaçlar:",
                         f"  mod={durum.get('mod')} · işlenen={durum.get('islenen')} · "
                         f"public={durum.get('public_islenen')} · "
                         f"yetkisiz_kullanıcı={durum.get('yetkisiz_kullanici')} · "
                         f"kanal_gönderisi={durum.get('kanal_gonderisi')}",
                         f"  son komut: {durum.get('son_komut')} "
                         f"({durum.get('son_komut_kaynagi') or '-'})"]
        except Exception as exc:  # noqa: BLE001 - teşhis yarım kalsın
            _pkg.logger.debug("Teşhis: sayaçlar okunamadı: %s", exc)
        # 5) AI ve KAP servis hazırlığı (yalnız yerel durum, ek API çağrısı yapmaz)
        try:
            from ai_prompt.service import ai_health_summary

            ai_oz = ai_health_summary()
            ai_zincir = " → ".join(ai_oz.get("saglayicilar") or []) or "anahtar yok"
            kap_r = getattr(_pkg, "_kap_runner_ref", None)
            kap_st = dict(kap_r.status()) if kap_r is not None else {}
            kap_dur = (
                "çalışıyor" if kap_st.get("running")
                else ("beklemede" if config.kap_baglam_enabled() else "kapalı")
            )
            satirlar += [
                "",
                "AI & KAP:",
                f"  AI komutları: {'açık' if ai_oz.get('aktif') else 'kapalı'} ({ai_zincir})",
                f"  KAP bağlamı: {kap_dur}",
            ]
        except Exception as exc:  # noqa: BLE001
            _pkg.logger.debug("Teşhis: AI/KAP durumu okunamadı: %s", exc)
        return "\n".join(satirlar)
    except Exception as exc:  # noqa: BLE001 - komut yanıtsız kalmasın
        return f"❌ Teşhis çalıştırılamadı: {_redakte(exc, '')[:200]}"


def _ms_hata_kaydet(outputs, stock: str = "") -> None:
    """MS motoru bu turda hata verdiyse hisseyi sayaca yaz (istisna sızdırmaz)."""
    try:
        import notification_context as _nc
        if not _nc.market_yapisi_hatali(outputs):
            return
        _pkg._ms_hata_sayaci.setdefault("hisseler", set()).add(str(stock or "?").upper())
        for tf in ("1h", "2h", "4h", "1d"):
            sonuc = (outputs or {}).get(tf, {}).get("market_structure") if isinstance(outputs, dict) else None
            hata = sonuc.get("error") if isinstance(sonuc, dict) else None
            if hata:
                _pkg._ms_hata_sayaci["son"] = str(hata)[:60]
                break
    except Exception as exc:  # noqa: BLE001 - sayaç alarmı düşürmesin
        _pkg.logger.debug("MS hata sayacı yazılamadı: %s", exc)


def _ms_hata_satiri() -> str:
    """`/durum` için MS arıza satırı; hata yoksa boş (sessizlik)."""
    hisseler = _pkg._ms_hata_sayaci.get("hisseler") or set()
    adet = len(hisseler) if isinstance(hisseler, (set, list, tuple)) else int(hisseler or 0)
    if adet <= 0:
        return ""
    satir = f"⚠️ MS (piyasa yapısı) motoru: {adet} sembolde hata"
    son = str(_pkg._ms_hata_sayaci.get("son") or "").strip()
    if son:
        satir += f" · son: {son}"
    # Kart etkilenmez: kart yalnız kendi alanlarını basar; bu satır teşhis içindir.
    return satir + " · alarm kartı etkilenmez"


def _komut_render(_arguman: str) -> str:
    """Render process uptime, prior heartbeat gap, candle freshness and image mode."""
    now = _pkg.datetime.now(ISTANBUL_TZ)
    runtime = getattr(_pkg, "_render_runtime_status", {}) or {}

    def zaman_metni(value):
        if not value:
            return "bilinmiyor"
        try:
            stamp = _pkg.datetime.fromisoformat(str(value))
            stamp = (
                ISTANBUL_TZ.localize(stamp)
                if stamp.tzinfo is None else stamp.astimezone(ISTANBUL_TZ)
            )
            return stamp.strftime("%d.%m.%Y %H:%M:%S TSİ")
        except (TypeError, ValueError, OverflowError):
            return "bilinmiyor"

    def sure_metni(seconds):
        total = max(0, int(seconds))
        days, total = divmod(total, 86400)
        hours, total = divmod(total, 3600)
        minutes, _seconds = divmod(total, 60)
        parts = []
        if days:
            parts.append(f"{days}g")
        if hours:
            parts.append(f"{hours}sa")
        if minutes or not parts:
            parts.append(f"{minutes}dk")
        return " ".join(parts)

    started_at = runtime.get("started_at")
    started_monotonic = runtime.get("started_monotonic")
    try:
        uptime_seconds = max(0.0, time.monotonic() - float(started_monotonic))
    except (TypeError, ValueError, OverflowError):
        try:
            started = _pkg.datetime.fromisoformat(str(started_at))
            started = (
                ISTANBUL_TZ.localize(started)
                if started.tzinfo is None else started.astimezone(ISTANBUL_TZ)
            )
            uptime_seconds = max(0.0, (now - started).total_seconds())
        except (TypeError, ValueError, OverflowError):
            uptime_seconds = None

    satirlar = ["☁️ Render / uyku durumu"]
    if _pkg._shutdown_requested:
        satirlar.append("Durum: kapanış istenmiş")
    elif _pkg._startup_ready:
        satirlar.append("Durum: uyanık ve hazır")
    else:
        satirlar.append("Durum: süreç ayakta, başlangıç hazırlığı sürüyor")

    if started_at:
        satirlar.append(
            f"Bu süreç uyandı/başladı: {zaman_metni(started_at)} · "
            f"çalışma süresi {sure_metni(uptime_seconds) if uptime_seconds is not None else 'bilinmiyor'}"
        )
    else:
        satirlar.append("Bu sürecin başlangıç zamanı henüz kaydedilmedi")

    # ŞU ANKİ canlılık ayrıca basılır: açılıştaki eski boşluk (uyku/deploy)
    # geçmişte kalmış olabilir; kullanıcı "hâlâ uyuyor mu?" sanmasın.
    try:
        hb_yas = _pkg._heartbeat_yasi_sn(now)
    except Exception:  # noqa: BLE001 - teşhis komutu düşmesin
        hb_yas = None
    if hb_yas is None:
        satirlar.append("Son heartbeat: henüz yazılmadı/bilinmiyor")
    elif hb_yas < 180:
        satirlar.append(f"Şu an canlı: son heartbeat {max(0, int(hb_yas))} sn önce")
    elif hb_yas < 3600:
        satirlar.append(f"Son heartbeat: {int(hb_yas // 60)} dk önce")
    else:
        satirlar.append(
            f"⚠️ Son heartbeat {hb_yas / 3600:.1f} sa önce — ana döngü takılmış olabilir")

    previous_at = runtime.get("previous_heartbeat_at")
    gap_seconds = runtime.get("estimated_gap_seconds")
    if previous_at and gap_seconds is not None:
        gap = sure_metni(gap_seconds)
        if runtime.get("possible_sleep_or_restart"):
            satirlar.append(
                f"⚠️ Olası uyku/kesinti: son heartbeat {zaman_metni(previous_at)} → "
                f"açılış {zaman_metni(started_at)} · yaklaşık {gap}. "
                "Son heartbeat düşüşün kesin saati değildir."
            )
        else:
            satirlar.append(
                f"Önceki heartbeat {zaman_metni(previous_at)} · açılışa kadar {gap}; "
                "uzun kesinti işareti yok."
            )
    else:
        satirlar.append(
            "Önceki heartbeat diskte yok; ilk açılış/ephemeral disk nedeniyle "
            "uyku süresi belirlenemiyor."
        )

    live_status = _pkg._live_state.status() or {}
    last_run = getattr(_pkg, "last_run_stats", {}) or {}
    data_asof = live_status.get("son_tarama_veri_zamani") or last_run.get("data_asof")
    fresh = live_status.get("son_tarama_taze_veri")
    requested = live_status.get("son_tarama_beklenen_hisse")
    fetch_failures = live_status.get("son_tarama_fetch_hatasi")
    oldest_age = live_status.get("son_tarama_en_eski_veri_yasi_dk")
    if data_asof is None:
        data_asof = last_run.get("data_asof")
    if fresh is None:
        fresh = last_run.get("fresh_fetch")
    if requested is None:
        requested = last_run.get("requested")
    if fetch_failures is None:
        fetch_failures = last_run.get("fetch_failures")
    if oldest_age is None:
        oldest_age = last_run.get("oldest_bar_age_minutes")
    satirlar.append(_veri_durumu_satiri(
        data_asof, fresh, requested, fetch_failures, oldest_age
    ))

    grafik_degeri = (os.environ.get("TELEGRAM_GRAFIK") or "").strip().lower()
    grafik_durumu = "açık" if otomatik_grafik_acik(grafik_degeri) else "kapalı"
    satirlar.append(
        f"Alarm görselleri: {grafik_durumu} (TELEGRAM_GRAFIK={grafik_degeri or 'yok'}). "
        "/grafik isteği ayrıca cache tazeliğiyle doğrulanır."
    )
    return "\n".join(satirlar)


def _komut_akis(_arguman: str) -> str:
    """Salt okunur yerel mum/alarm sicili; API veya tarama başlatmaz."""
    from bot.scan_evidence import command_report
    return command_report()


def _komut_durum(_arguman: str) -> str:
    now = _pkg.datetime.now(ISTANBUL_TZ)
    st = _pkg._live_state.status()
    if _pkg.tarama_penceresi_acik_mi(now):
        piyasa = "AÇIK (tarama penceresi içinde)"
    else:
        try:
            kalan = time_until_next_open(now)
            piyasa = f"KAPALI · açılışa {_sayi(kalan / 3600, 1)} saat"
        except Exception:
            piyasa = "KAPALI"
    formations = _pkg._live_state.formations()
    en_iyi = formations[0] if formations else None
    status = st.get("son_tarama_durumu", "yok")
    requested = st.get("son_tarama_beklenen_hisse")
    processed = st.get("son_tarama_hissesi")
    if status == "basarisiz":
        requested = _pkg.last_run_stats.get("requested", st.get("son_is_hisse_istek"))
        processed = _pkg.last_run_stats.get("processed", st.get("son_is_hisse_basarili"))
    else:
        if requested is None:
            requested = _pkg.last_run_stats.get("requested")
        if processed is None:
            processed = _pkg.last_run_stats.get("processed")
    fresh = st.get("son_tarama_taze_veri")
    fetch_failures = st.get("son_tarama_fetch_hatasi")
    if status == "basarisiz":
        # Son başarılı taramanın sayaçlarını başarısız son denemeye mal etme.
        fresh = _pkg.last_run_stats.get("fresh_fetch")
        fetch_failures = _pkg.last_run_stats.get("fetch_failures")
    elif status == "yok":
        fresh = None
        fetch_failures = None
    else:
        if fresh is None:
            fresh = _pkg.last_run_stats.get("fresh_fetch")
        if fetch_failures is None:
            fetch_failures = _pkg.last_run_stats.get("fetch_failures")

    satirlar = [
        "🤖 Formation-Bot durum",
        f"Profil: {PROFILE} · Evren: {config.evren_ozeti(_pkg.ACTIVE_STOCKS)}",
        f"Piyasa: {piyasa}",
    ]
    if st.get("tarama_suruyor"):
        sira = st.get("aktif_tarama_sirasi") or 0
        toplam = st.get("son_is_hisse_istek") or len(_pkg.ACTIVE_STOCKS)
        sembol = st.get("aktif_tarama_sembolu")
        asama = f"{sira}/{toplam} · {sembol}" if sembol else "veriler hazırlanıyor"
        baslangic = _gecen_sure(st.get("son_is_baslangic"))
        satirlar.append(f"⏳ Analiz sürüyor: {asama} · başlangıç {baslangic}.")
    elif _pkg._scan_job_active.is_set():
        satirlar.append("⏳ Analiz bekliyor veya tamamlanan sonuç hazırlanıyor.")
    elif status == "basarisiz":
        satirlar.append("⚠️ Son analiz başarısız; boş sonuç olarak yayımlanmadı.")
    elif status == "yok":
        satirlar.append("ℹ️ Bu oturumda henüz başarılı analiz yok; /panel ile başlat.")
    with _pkg._scan_request_lock:
        aktif_istek = _pkg._scan_job_request
        bekleyen = len(_pkg._scan_job_queue) + int(bool(aktif_istek and not aktif_istek.get("basladi")))
    if bekleyen:
        satirlar.append(f"📥 Analiz sırasında bekleyen istek: {bekleyen}")

    kapsam = (f"{processed if processed is not None else '—'}/"
              f"{requested if requested is not None else len(_pkg.ACTIVE_STOCKS)} sembol")
    sure = (st.get("son_is_suresi_dk") if status == "basarisiz"
            else st.get("son_tarama_suresi_dk"))
    sure_metni = "—" if sure is None else _sayi(sure, 1)
    onceki_bitis = st.get("son_tarama_bitis")
    if onceki_bitis:
        if status == "basarisiz":
            onceki_islenen = st.get("son_tarama_hissesi")
            onceki_istenen = st.get("son_tarama_beklenen_hisse")
            onceki_kapsam = (f"{onceki_islenen if onceki_islenen is not None else '—'}/"
                              f"{onceki_istenen if onceki_istenen is not None else '—'} sembol")
            onceki_sure = st.get("son_tarama_suresi_dk")
            onceki_sure_metni = "—" if onceki_sure is None else _sayi(onceki_sure, 1)
        else:
            onceki_kapsam, onceki_sure_metni = kapsam, sure_metni
        satirlar.append(f"Son başarılı analiz: {_gecen_sure(onceki_bitis)} "
                        f"(kapsam: {onceki_kapsam}, süre: {onceki_sure_metni} dk)")
    else:
        satirlar.append("Son başarılı analiz: henüz yok")
    if status == "basarisiz":
        satirlar.append(f"Son deneme: başarısız (kapsam: {kapsam}, süre: {sure_metni} dk)")
    veri_satiri = _veri_durumu_satiri(
        (_pkg.last_run_stats.get('data_asof') if status == "basarisiz" else
         st.get('son_tarama_veri_zamani') or _pkg.last_run_stats.get('data_asof')),
        fresh, requested, fetch_failures,
        (_pkg.last_run_stats.get("oldest_bar_age_minutes") if status == "basarisiz"
         else st.get("son_tarama_en_eski_veri_yasi_dk")),
    )
    if status == "basarisiz":
        veri_satiri = "Son deneme veri durumu:\n" + veri_satiri
    elif st.get("tarama_suruyor") or _pkg._scan_job_active.is_set():
        veri_satiri = "Son tamamlanan taramanın veri özeti (aktif tarama değil):\n" + veri_satiri
    satirlar += [
        f"Sonuçtaki formasyon: {len(formations)}" + (
            f" · en yüksek: {en_iyi['stock']} {en_iyi['timeframe']} "
            f"{en_iyi['pattern_name']} q{_sayi(en_iyi.get('quality'), 0)}" if en_iyi else ""),
        veri_satiri,
        f"Günlük toplam: {_pkg.daily_stats['patterns_found']} formasyonlu sembol, "
        f"{_pkg.daily_stats['alerts_sent']} alarm, {_pkg.daily_stats['errors']} hata",
    ]
    # --- ADAY HUNİSİ: "kaç aday üretildi, kaçı nereye gitti?" ---
    # Kullanıcı sorusu: "18 çıktı alıyoruz ama 3-5'inden bahsediyoruz". Bu satır
    # her adayın akıbetini tek bakışta gösterir; düşen aday sessiz kalmaz.
    huni = (f"🔎 Aday hunisi: {_pkg.daily_stats['patterns_found']} formasyonlu sembol · "
            f"{_pkg.daily_stats['alerts_sent']} push · {_pkg.daily_stats['alerts_deferred']} digest · "
            f"{_pkg.daily_stats['alerts_state_disabled']} state dışı · "
            f"{_pkg.daily_stats['alerts_below_threshold']} eşik altı gözlem")
    if _pkg.daily_stats.get('alerts_digest_overflow'):
        huni += f" · {_pkg.daily_stats['alerts_digest_overflow']} digest taşması"
    if _pkg.daily_stats.get('alerts_kuyruk'):
        huni += f" · {_pkg.daily_stats['alerts_kuyruk']} kuyruğa alındı"
    if _pkg.daily_stats.get('ai_kuyruk_alinan'):
        huni += f" · {_pkg.daily_stats['ai_kuyruk_alinan']} AI kuyruğunda"
    if _pkg.daily_stats.get('alerts_bar_kapanmadi'):
        # Güvenlik kapısı: kapanmamış bar ile push denenmedi, sonraki tura bırakıldı.
        huni += f" · {_pkg.daily_stats['alerts_bar_kapanmadi']} kapanmamış bar (ertelendi)"
    if _pkg.daily_stats.get('alerts_break_close_invalid'):
        huni += f" · {_pkg.daily_stats['alerts_break_close_invalid']} kapanış teyidi yok"
    satirlar.append(huni)
    satirlar.append("ℹ️ Semboller tekil; diğer sayaçlarda tekrarlı tarama gözlemleri olabilir.")
    # P2 — arşiv sağlığı (gece ölçümünün dayandığı 4 tablo; P0_P1_P2 planı madde 3)
    try:
        arsiv = getattr(_pkg, "_son_arsiv_sagligi", None)
        olcum = getattr(_pkg, "_son_olcum_ozeti", None)
        tut = getattr(_pkg, "_son_tutarlilik_ozeti", None)
        if isinstance(arsiv, dict) and arsiv.get("sayilar"):
            say = arsiv["sayilar"]
            parcalar = []
            for k in ("f2_formations", "f2_events", "f2_outcome_links", "f2_snapshots"):
                v = say.get(k)
                parcalar.append(f"{k} {v if v is not None else '—'}")
            arsiv_satri = "🗄 Arşiv: " + " · ".join(parcalar)
            if arsiv.get("uyarilar"):
                arsiv_satri += " — " + "; ".join(arsiv["uyarilar"])[:120]
            satirlar.append(arsiv_satri)
        if isinstance(olcum, dict) and olcum.get("karar"):
            satirlar.append(f"🌙 Gece ölçümü ({olcum.get('gun','')}): {olcum.get('karar')} — {olcum.get('metin','')[:140]}")
        if isinstance(tut, dict) and tut.get("sapma") is not None:
            satirlar.append(f"🔬 Tutarlılık ({tut.get('gun','')}): {tut.get('sapma')} sapma / {tut.get('kontrol',0)} kontrol")
    except Exception:  # noqa: S110 - opsiyonel gece ölçümü/tutarlılık satırları; hata mesajı düşürmesin
        pass
    gosterim = None
    gosterim_public = None
    gosterim_grafik = None
    gonderim = getattr(_pkg._notifier_ref, "gonderim_durumu", None)
    if callable(gonderim):
        try:
            gd = gonderim()
            engel = gd.get("engeller") or {}
            gosterim = (f"🚧 Gönderim engeli: {engel.get('cooldown', 0)} cooldown · "
                        f"{engel.get('gunluk_kap', 0)} günlük kap · "
                        f"{engel.get('saatlik_kap', 0)} saatlik kap · "
                        f"{engel.get('tekrar', 0)} aynı-olay · "
                        f"{gd.get('hatalar', 0)} hata")
            dm_ozel = gd.get("dm_ozel_kuyruk")
            if isinstance(dm_ozel, dict):
                gosterim += (f"\n   DM özel alarmlar: {dm_ozel.get('pending', 0)} bekliyor · "
                             f"{dm_ozel.get('review', 0)} elle inceleme")
                if dm_ozel.get("paused"):
                    gosterim += f" · {dm_ozel['paused']} duraklatıldı"
                if dm_ozel.get("available") is False:
                    gosterim += " · ⚠️ kuyruk okunamadı"
            if gd.get("public_enabled"):
                gosterim_public = (f"📣 Public: {gd.get('public_gonderilen', 0)} gönderim · "
                                   f"{gd.get('public_hatasi', 0)} hata · "
                                   f"kuyruk {gd.get('public_kuyruk', 0)} · "
                                   f"bütçe engeli {gd.get('public_engel', 0)}")
                hedef = str(gd.get("public_chat_id") or "")
                if hedef:
                    gorunen = hedef if hedef.startswith("@") else "…" + hedef[-4:]
                    gosterim_public += f"\n   Hedef: {gorunen}"
                hedef_bilgi = gd.get("public_hedef_bilgi")
                if isinstance(hedef_bilgi, dict) and hedef_bilgi:
                    def izin(deger):
                        return "evet" if deger is True else "hayır" if deger is False else "bilinmiyor"
                    gosterim_public += (
                        f" · {hedef_bilgi.get('tip') or 'tip bilinmiyor'}"
                        f"\n   Açılış izin kontrolü: metin {izin(hedef_bilgi.get('can_post'))} · "
                        f"fotoğraf {izin(hedef_bilgi.get('can_send_photos'))}"
                    )
                if "public_saatlik_limit" in gd:
                    gosterim_public += (
                        f"\n   Metin bütçesi: saat {gd.get('public_saatlik', 0)}/"
                        f"{gd['public_saatlik_limit']} · gün {gd.get('public_gunluk', 0)}/"
                        f"{gd.get('public_gunluk_limit', 0)}"
                    )
                hedef_inceleme = gd.get("public_hedef_inceleme")
                if isinstance(hedef_inceleme, dict):
                    if hedef_inceleme.get("archives"):
                        gosterim_public += f"\n   Eski hedef state'i: {hedef_inceleme['archives']} arşiv · elle inceleme"
                    if hedef_inceleme.get("available") is False:
                        gosterim_public += "\n   ⚠️ Hedef inceleme arşivi okunamadı"
                ozel = gd.get("public_ozel_kuyruk")
                if isinstance(ozel, dict):
                    gosterim_public += (
                        f"\n   Özel alarmlar: {ozel.get('pending', 0)} bekliyor · "
                        f"{ozel.get('review', 0)} elle inceleme"
                    )
                    if ozel.get("paused"):
                        gosterim_public += f" · {ozel['paused']} duraklatıldı"
                    if ozel.get("available") is False:
                        gosterim_public += " · ⚠️ kuyruk okunamadı"
                filtre = gd.get("public_filtre_sayac")
                if isinstance(filtre, dict):
                    gosterim_public += (
                        f"\n   Filtre (süreçteki denemeler): "
                        f"state {filtre.get('state', 0)} · kalite {filtre.get('kalite', 0)} · "
                        f"puan {filtre.get('devamlilik', 0)} · tekrar {filtre.get('tekrar', 0)} · "
                        f"teyit yok {filtre.get('teyit_yok', 0)}"
                    )
                if "public_states" in gd:
                    kapali = sorted({"KIRILIM_TEYITLI", "RETEST_BASARILI", "KIRILIM_GECERSIZLESTI"}
                                    - set(gd.get("public_states") or []))
                    if kapali:
                        gosterim_public += "\n   ⚠️ Kanalda kapalı state: " + ", ".join(kapali)
                # Görsel ayrı satır: metin satırı zaten 300 px sınırında; kare
                # sayacı 0/0 olsa da yazılır (\"hiç görüntü gelmiyor\" teşhisi).
                if "public_grafik_gonderilen" in gd:
                    gosterim_public += (f"\n   🖼 public kare: "
                                        f"{gd.get('public_grafik_gonderilen', 0)} gönderildi · "
                                        f"{gd.get('public_grafik_hatasi', 0)} hata")
            elif gd.get("public_enabled") is False:
                if gd.get("public_state_writable") is False:
                    gosterim_public = ("⚠️ Public durduruldu: eski hedef state'i güvenle "
                                       "arşivlenemedi/yazılamadı; log ve diski inceleyin.")
                else:
                    gosterim_public = ("⚠️ Public hedef kapalı: kanal/grup kimliği veya "
                                       "bot token'ı tanımlı değil; DM'in çalışması yeterli değil.")
            # Görsel sayaçları (§4): metin kotasından AYRIDIR. Açık şalterde
            # sıfır sonuç da teşhis için görünür; kapalıyken yalnız eski/bugünkü
            # görsel etkinliği varsa satır kalır ve bunu başında belirtir.
            grafik_acik = bool(gd.get("grafik_acik", False))
            grafik_hareketi = any(gd.get(anahtar) for anahtar in (
                "grafik_olay", "grafik_olay_karesiz", "grafik_kopru_hata",
                "grafik_gonderilen", "grafik_kuyruk", "grafik_atlanan_hata",
                "grafik_atlanan_kota", "grafik_atlanan_baglam", "grafik_ort_ms",
            ))
            if grafik_acik or grafik_hareketi:
                grafik_satiri = (
                    ("🖼 Grafik karesi: " if grafik_acik else
                     "🖼 (şalter kapalı) Grafik karesi: ")
                    + f"{gd.get('grafik_olay', 0)} alarm kartı · "
                    + f"{gd.get('grafik_gonderilen', 0)} kare gönderildi · "
                    + f"{gd.get('grafik_atlanan_hata', 0)} hata · "
                    + f"kuyruk {gd.get('grafik_kuyruk', 0)} · "
                    + f"ort {gd.get('grafik_ort_ms', 0)} ms"
                )
                grafik_ekleri = []
                if gd.get("grafik_atlanan_kota"):
                    grafik_ekleri.append(
                        f"{gd['grafik_atlanan_kota']} adet sınırda kesildi")
                if gd.get("grafik_atlanan_baglam"):
                    grafik_ekleri.append(
                        f"{gd['grafik_atlanan_baglam']} bağlam güncellemesi")
                if gd.get("grafik_olay_karesiz"):
                    grafik_ekleri.append(
                        f"{gd['grafik_olay_karesiz']} karesiz "
                        "(tarama anında şalter kapalı ya da köprü atladı)")
                if gd.get("grafik_kopru_hata"):
                    kopru = f"köprü hatası {gd['grafik_kopru_hata']}"
                    son_neden = str(gd.get("grafik_son_neden") or "").strip()
                    if son_neden:
                        kopru += f" · son neden: {son_neden}"
                    grafik_ekleri.append(kopru)
                if grafik_ekleri:
                    grafik_satiri += " · " + " · ".join(grafik_ekleri)
                gosterim_grafik = grafik_satiri
        except Exception as exc:  # noqa: BLE001 - komut asla çökmesin
            _pkg.logger.debug(f"Gönderim durumu okunamadı: {exc}")
    if gosterim:
        satirlar.append(gosterim)
    if gosterim_public:
        satirlar.append(gosterim_public)
    if gosterim_grafik:
        satirlar.append(gosterim_grafik)
    try:
        from ai_prompt.service import ai_health_summary

        ai_oz = ai_health_summary()
        if ai_oz.get("aktif"):
            saglayicilar = " → ".join(ai_oz.get("saglayicilar") or []) or "yapılandırılmamış"
            ai_parcalar = [f"🤖 AI komutları: açık (/ai · /sohbet · /haber · /piyasa · {saglayicilar})"]
            if ai_oz.get("wrapper_sogumada"):
                ai_parcalar.append(f"wrapper soğumada {ai_oz.get('wrapper_kalan_soguma_sn', 0)} sn")
            satirlar.append(" · ".join(ai_parcalar))
        else:
            satirlar.append("🤖 AI komutları: kapalı (sağlayıcı anahtarı yok)")
    except Exception as exc:  # noqa: BLE001 - /durum asla çökmesin
        _pkg.logger.debug("AI durumu okunamadı: %s", exc)
    try:
        if config.kap_baglam_enabled():
            kap_runner = getattr(_pkg, "_kap_runner_ref", None)
            kap_st = dict(kap_runner.status()) if kap_runner is not None else {}
            kap_etiket = "çalışıyor" if kap_st.get("running") else "beklemede"
            if kap_st.get("last_error"):
                kap_etiket += f" · son hata: {str(kap_st['last_error'])[:60]}"
            satirlar.append(f"📰 KAP bağlamı: açık ({kap_etiket})")
    except Exception as exc:  # noqa: BLE001
        _pkg.logger.debug("KAP durumu okunamadı: %s", exc)
    # Notifier pasifse (token/chat_id yok) komut bunu açıkça söyler: aksi halde
    # kullanıcı "hiç mesaj gelmiyor ama bot çalışıyor" durumunu ayırt edemez.
    if _pkg._cift_ornek_durumu.get("uyari"):
        kimlikler = ", ".join(str(d.get("id")) for d in _pkg._cift_ornek_durumu.get("canli_digerleri") or [])
        satirlar.append(f"🚨 Çoklu örnek uyarısı: başka canlı kopya görünüyor ({kimlikler})")
    if getattr(_pkg._notifier_ref, "enabled", None) is False:
        satirlar.append("⚠️ Telegram PASİF: token/chat_id tanımlı değil, hiçbir bildirim gönderilmiyor.")
    if st.get("son_tarama_hatasi"):
        satirlar.append(f"⚠️ Son hata: {st['son_tarama_hatasi']}")
    kapsam_notu = _pkg._kismi_kapsam_notu()
    if kapsam_notu:
        satirlar.append(kapsam_notu)
    ms_hatasi = _pkg._ms_hata_satiri()
    if ms_hatasi:
        satirlar.append(ms_hatasi)
    satirlar += ["", "Komutlar: /panel · /tara [HISSE] · /formasyonlar · /grafik [HISSE] · /ai [HISSE] · /durum · /yardim"]
    return "\n".join(satirlar)


def _sonuc_yok_mesaji(basarili_bos_mesaji: str, tamamlandi: bool = False) -> str:
    """İstenen filtrede sonuç yokken tarama kalitesini de doğru belirt."""
    st = _pkg._live_state.status()
    if not tamamlandi and st.get("tarama_suruyor"):
        if st.get("son_tarama_bitis"):
            sonuc = (f"{basarili_bos_mesaji}\n"
                     "⏳ Yeni analiz sürüyor; bu bilgi son tamamlanan analize ait.")
            kapsam_notu = _pkg._kismi_kapsam_notu()
            if kapsam_notu and "kısmi kapsam" not in basarili_bos_mesaji:
                sonuc += f"\n{kapsam_notu}"
            veri = _liste_veri_satiri()
            return f"{sonuc}\n{veri}" if veri else sonuc
        return "⏳ Analiz sürüyor; henüz tamamlanmış sonuç yok. İlerleme: /durum"
    status = st.get("son_tarama_durumu", "yok")
    if status == "basarisiz":
        return ("⚠️ Son analiz başarısız veya eksik; bunu 'sonuç yok' olarak "
                "yorumlama. /durum ile kapsamı kontrol et.")
    if status == "tamamlandi":
        kapsam_notu = _pkg._kismi_kapsam_notu()
        satirlar = [basarili_bos_mesaji]
        if kapsam_notu and "kısmi kapsam" not in basarili_bos_mesaji:
            satirlar.append(kapsam_notu)
        veri = _liste_veri_satiri()
        if veri:
            satirlar.append(veri)
        return "\n".join(satirlar)
    return "ℹ️ Henüz başarılı analiz yok. Güncel hesaplama için /panel yaz."


def _bos_analiz_mesaji(tamamlandi: bool = False) -> str:
    st = _pkg._live_state.status()
    beklenen = st.get("son_tarama_beklenen_hisse")
    if (st.get("son_tarama_durumu") in ("tamamlandi", "calisiyor") and beklenen is not None
            and 0 < int(beklenen) < len(_pkg.ACTIVE_STOCKS)):
        mesaj = f"ℹ️ Son başarılı analiz {beklenen} sembollük kısmi kapsamdaydı; bu kapsamda canlı formasyon bulunmadı."
    else:
        mesaj = "ℹ️ Son başarılı analiz tamamlandı; canlı formasyon bulunmadı."
    return _pkg._sonuc_yok_mesaji(mesaj, tamamlandi=tamamlandi)


def _liste_veri_satiri() -> str:
    """Listeye son analizin en yeni mumunu ve şu anki yaşını iliştir.

    Tarama yeni bitmiş olsa bile veri eski olabilir; kısmi kapsam notu, önceki
    hisselerin bu en yeni mumdan da eski olabileceğini ayrıca açıklar.
    """
    zaman = _pkg._live_state.status().get("son_tarama_veri_zamani")
    return _veri_durumu_satiri(zaman) if zaman else ""


def _onceki_sonuc_uyarisi() -> str:
    """Yarım çalışma veya hata sırasında eski sonuçları güncelmiş gibi sunma."""
    st = _pkg._live_state.status()
    if st.get("tarama_suruyor"):
        return "⏳ Yeni analiz sürüyor; aşağıdaki kayıtlar son tamamlanan analize ait."
    if st.get("son_tarama_durumu") == "basarisiz":
        return "⚠️ Son analiz başarısız; aşağıdaki kayıtlar önceki başarılı analizdendir."
    return ""


def _kismi_kapsam_notu() -> str:
    """Hisse-özel taramadan sonra korunmuş eski evren kayıtlarını açıkça belirt."""
    st = _pkg._live_state.status()
    istek = st.get("son_tarama_beklenen_hisse")
    if (st.get("son_tarama_durumu") in ("tamamlandi", "calisiyor") and istek is not None
            and 0 < int(istek) < len(_pkg.ACTIVE_STOCKS)):
        islenen = st.get("son_tarama_hissesi") or istek
        return (f"ℹ️ Son başarılı analiz {islenen}/{istek} sembollük kısmi kapsamdı; "
                "diğer sembollerin kayıtları önceki başarılı analizden korunuyor.")
    return ""


def _komut_formasyonlar(arguman: str, tamamlandi: bool = False) -> str:
    st = _pkg._live_state.status()
    formations = _pkg._live_state.formations()
    filtre = (arguman or "").strip().lower()

    if filtre:
        # Yardımdaki `/formasyonlar THYAO 4h` örneği de dahil, diğer liste ve
        # panel komutlarıyla aynı çok sözcüklü filtre sözleşmesini kullan.
        formations = _filtrele_formasyonlar(formations, arguman)
        if not formations:
            durum_mesaji = _pkg._sonuc_yok_mesaji(
                f"🔍 '{arguman.strip()}' filtresine uyan canlı formasyon yok.",
                tamamlandi=tamamlandi,
            )
            return durum_mesaji + "\nFiltresiz liste için: /formasyonlar"

    baslik = [f"📊 CANLI FORMASYONLAR — {_pkg.datetime.now(ISTANBUL_TZ).strftime('%d.%m.%Y %H:%M')}"]
    if st.get("son_tarama_bitis"):
        baslik.append(f"Son başarılı tarama: {_gecen_sure(st['son_tarama_bitis'])}")
    if formations and _liste_veri_satiri():
        baslik.append(_liste_veri_satiri())
    if st.get("tarama_suruyor") and formations:
        baslik.append("⏳ Yeni analiz sürüyor; aşağıdaki kayıtlar son tamamlanan analize ait.")
    elif st.get("son_tarama_durumu") == "basarisiz":
        baslik.append("⚠️ Son deneme başarısız; gösterilen kayıt varsa önceki başarılı taramadandır.")
    if not formations:
        baslik.append("")
        baslik.append(_pkg._bos_analiz_mesaji(tamamlandi=tamamlandi))
        if st.get("son_tarama_durumu") == "tamamlandi":
            beklenen = st.get("son_tarama_beklenen_hisse")
            if beklenen is not None and 0 < int(beklenen) < len(_pkg.ACTIVE_STOCKS):
                baslik.append(
                    f"Yalnızca {beklenen} sembollük kısmi kapsam analiz edildi; "
                    "tam evrende formasyon olmadığı sonucu çıkarılamaz."
                )
            else:
                baslik.append(f"{config.evren_ozeti()} ve 4 zaman diliminde "
                              "uygun canlı formasyon bulunmadı.")
        else:
            baslik.append("Yeni tam tarama için /panel · tek hisse için /tara THYAO")
        return "\n".join(baslik)

    gosterilecek = formations[:15]
    satirlar = list(baslik)
    satirlar.append("")
    for i, f in enumerate(gosterilecek, 1):
        q = float(f.get("quality") or 0.0)
        yon = "⬆️ yukarı" if f.get("break_dir") == 1 else ("⬇️ aşağı" if f.get("break_dir") == -1 else "↔️ belirsiz")
        durum = STATE_TR.get(str(f.get("state")), str(f.get("state") or "—"))
        esik = f.get("min_quality")
        esik_notu = "" if esik is None else ("" if q >= float(esik) else f" (alarm eşiği {_sayi(esik, 0)} altında)")
        satirlar.append(f"{i}) {f.get('stock')} · {f.get('timeframe')} · {f.get('pattern_name')}")
        satirlar.append(f"   kalite {_sayi(q, 0)}{esik_notu} · {durum} · {yon}")
        satirlar.append(f"   üst {_sayi(f.get('upper'))} / alt {_sayi(f.get('lower'))}"
                        f" · kritik {_sayi(f.get('critical_price'))}")
    if len(formations) > len(gosterilecek):
        satirlar.append("")
        satirlar.append(f"… ve {len(formations) - len(gosterilecek)} tane daha "
                        f"(filtre: /formasyonlar 1h veya /formasyonlar THYAO)")
    satirlar.append("")
    taranan = st.get("son_tarama_hissesi")
    beklenen = st.get("son_tarama_beklenen_hisse")
    taranan_metni = "—" if taranan is None else str(taranan)
    if beklenen is not None:
        taranan_metni += f"/{beklenen}"
    satirlar.append(f"Toplam {len(formations)} canlı formasyon · son başarılı tarama {taranan_metni} sembol")
    kapsam_notu = _pkg._kismi_kapsam_notu()
    if kapsam_notu:
        satirlar.append(kapsam_notu)
    ms_hatasi = _pkg._ms_hata_satiri()
    if ms_hatasi:
        satirlar.append(ms_hatasi)
    return "\n".join(satirlar)


def _komut_canli(arguman: str) -> str:
    """Kısayol: canlı hisselerde olan formasyonları tek mesajda kompakt at."""
    formations = _pkg._live_state.formations()
    formations = _filtrele_formasyonlar(formations, arguman)
    if not formations:
        filt = f" ('{arguman}' filtresi)" if arguman else ""
        return (f"🔍 {_pkg._sonuc_yok_mesaji('Son başarılı analizde canlı formasyon yok.')}{filt}\n"
                "/formasyonlar ile detaylı listeye bak.")
    sirali = sorted(formations, key=lambda x: float(x.get("quality") or 0), reverse=True)[:20]
    saat = _pkg.datetime.now(ISTANBUL_TZ).strftime("%H:%M")
    filt_notu = f" [{arguman}]" if arguman else ""
    satirlar = [f"⚡ CANLI ({len(formations)}){filt_notu} - {saat} - tek mesaj"]
    onceki_uyari = _pkg._onceki_sonuc_uyarisi()
    if onceki_uyari:
        satirlar.append(onceki_uyari)
    kapsam_notu = _pkg._kismi_kapsam_notu()
    if kapsam_notu:
        satirlar.append(kapsam_notu)
    veri = _liste_veri_satiri()
    if veri:
        satirlar.append(veri)
    ms_hatasi = _pkg._ms_hata_satiri()
    if ms_hatasi:
        satirlar.append(ms_hatasi)
    for f in sirali:
        q = f.get("quality") or 0
        ok = _break_ok(f.get("break_dir"))
        # Yorum "TR map varsa kısa kullan" diyordu ama ham enum basılıyordu:
        # /canli çıktısında SIKISMA_GUCLENIYOR / KIRILIM_TEYITLI okunamıyordu.
        durum = _kisa_durum(f.get("state"))
        tf = _tf_kisa(f.get("timeframe"))
        satirlar.append(
            f"{f.get('stock')} {tf} {f.get('pattern_name')} q{float(q):.0f} {ok} {durum}"
        )
    if len(formations) > 20:
        satirlar.append(f"... ve {len(formations)-20} daha (/formasyonlar ile hepsi)")
    satirlar.append("")
    satirlar.append("💡 /ozet günlük özet, /s sıkışanlar, /r retest, /k kırılım")
    return "\n".join(satirlar)


def _komut_karne(arguman: str) -> str:
    """Haftalık doğruluk karnesi: /karne · /karne 30 (son 30 gün).

    Kaynak: yerel sinyal defteri (DATA_DIR/karne_defteri.json). Supabase gerekmez.
    Cuma gün sonu mesajının altına otomatik eklenir; bu komut istenildiği an verir.
    """
    arguman = (arguman or "").strip()
    gun_sayisi = None
    if arguman:
        try:
            gun_sayisi = max(1, min(365, int(arguman.split()[0])))
        except (TypeError, ValueError):
            return ("Kullanım: /karne · /karne 30\n"
                    "(sayı = kaç günlük karne; boş bırakılırsa bu hafta)")
    defter = _pkg._karne_al()
    if defter.boyut() == 0:
        return ("📊 Doğruluk karnesi boş: henüz kayıtlı sinyal yok.\n"
                "Defter tarama sırasında kendiliğinden dolar (yerel dosya; "
                "Supabase gerekmez). Cuma günü gün sonu mesajının altında otomatik gelir.")
    try:
        metin = karne_uret(defter, _pkg._karne_seri_saglayici(_pkg._deque_manager_ref),
                           gun_sayisi=gun_sayisi)
    except Exception as exc:  # noqa: BLE001 - komut asla çökmesin
        _pkg.logger.error("Karne üretilemedi: %s", exc, exc_info=True)
        return "⚠️ Karne üretilemedi; ayrıntı için bot loglarına bakın."
    # Kayıtlar/tarih bilgisi: kullanıcı karnenin kaynağını ve yaşını görsün.
    # NOT: "📁 Kayıt: /tmp/..." satırı kaldırıldı; dosya yolu iç işletim bilgisidir
    # ve komut çıktısı kopyalanıp paylaşıldığında dışarı sızıyordu.
    return metin


def _komut_backtest(arguman: str) -> str:
    """FAZ 3 Backtest V1 — salt-okunur tarihsel outcome raporu.

    Kullanım: /backtest · /backtest 30 · /backtest 90 detay.
    Yalnızca KAYITLI veriler okunur (Formation History + outcome link + Karne
    defteri); yeniden hesaplama yoktur, hiçbir yere yazılmaz, eşik/scoring/
    matematik değiştirilmez. Ağırlaştırılmış iş yükü istememek için tarama
    kilidiyle etkileşime girmez (yalnız dosya okur).
    """
    try:
        from analytics.backtest import komut as _bt_komut
        return _bt_komut(arguman or "", simdi=_pkg.datetime.now(ISTANBUL_TZ),
                         store=_pkg._supabase_store_ref)
    except Exception as exc:  # noqa: BLE001 - komut asla çökmesin
        _pkg.logger.error("Backtest üretilemedi: %s", exc, exc_info=True)
        return "⚠️ Backtest üretilemedi; ayrıntı için bot loglarına bakın."


def _komut_ozet(arguman: str) -> str:
    """Kısayol: günlük özet tek mesajda. Filtre destekler."""
    try:
        formations = _pkg._live_state.formations()
        formations = _filtrele_formasyonlar(formations, arguman)
        summary_payload = _pkg._daily_summary_payload()
        if not formations:
            # Restart'tan kalan snapshotı "bugünkü canlı sonuç" gibi sunma.
            # Güncel tam tarama yoksa mevcut summary formatı eski aday listesini
            # gizler ve son başarılı tam tarama zamanını açıkça gösterir.
            if not summary_payload.get("tam_tarama_guncel"):
                notifier = _pkg._notifier_ref
                if notifier and hasattr(notifier, "format_daily_summary"):
                    bos = notifier.format_daily_summary([], summary_payload)
                    if arguman.strip():
                        bos = (f"Filtre '{arguman.strip()}' için güncel tam tarama yok; "
                               "önceki sonuç kullanılmadı.\n" + bos)
                    return bos
            if not arguman.strip():
                bos = _pkg._bos_analiz_mesaji()
            else:
                bos = _pkg._sonuc_yok_mesaji(
                    f"Son başarılı analizde '{arguman.strip()}' filtresine uyan aktif formasyon bulunmadı."
                )
            return f"📊 BIST Formasyon Özeti — {_pkg.datetime.now(ISTANBUL_TZ).strftime('%d.%m %H:%M')}\n{bos}"
        notifier = _pkg._notifier_ref
        if notifier and hasattr(notifier, "format_daily_summary"):
            aktif = []
            for f in formations:
                aktif.append({
                    "stock_name": f.get("stock"),
                    "timeframe": f.get("timeframe"),
                    "pattern_name": f.get("pattern_name"),
                    "state": f.get("state"),
                    "confidence_score": f.get("quality"),
                    "contraction": f.get("contraction"),
                    "break_dir": f.get("break_dir", 0),
                })
            ozet = notifier.format_daily_summary(aktif, summary_payload)
            uyarilar = [x for x in (_pkg._onceki_sonuc_uyarisi(), _pkg._kismi_kapsam_notu(),
                                      _liste_veri_satiri()) if x]
            return "\n".join(uyarilar + [ozet]) if uyarilar else ozet
        if not formations:
            return "📊 Özet: " + _pkg._bos_analiz_mesaji()
        tamam = len([f for f in formations if f.get("state") == "FORMASYON_TAMAMLANDI"])
        retest = len([f for f in formations if str(f.get("state", "")).startswith("RETEST")])
        sikis = len([f for f in formations if f.get("state") == "SIKISMA_GUCLENIYOR"])
        kirilim = len([f for f in formations if str(f.get("state", "")).startswith("KIRILIM")])
        filt = f" [{arguman}]" if arguman else ""
        uyarilar = [x for x in (_pkg._onceki_sonuc_uyarisi(), _pkg._kismi_kapsam_notu(),
                                      _liste_veri_satiri()) if x]
        return (
            ("\n".join(uyarilar) + "\n" if uyarilar else "")
            + f"📊 Özet {_pkg.datetime.now(ISTANBUL_TZ).strftime('%H:%M')}{filt}\n"
            + f"Canlı: {len(formations)} | Tamamlanan: {tamam} | Retest: {retest} | Sıkışan: {sikis} | Kırılım: {kirilim}\n"
            + "/canli ile tek mesajda hepsi"
        )
    except Exception as e:
        return f"Özet alınamadı: {e}"


def _komut_sikisanlar(arguman: str) -> str:
    formations = [f for f in _pkg._live_state.formations() if f.get("state") == "SIKISMA_GUCLENIYOR"]
    formations = _filtrele_formasyonlar(formations, arguman)
    if not formations:
        filt = f" ('{arguman}')" if arguman else ""
        return _pkg._sonuc_yok_mesaji(f"⚡ Son başarılı analizde yüksek sıkışma yok{filt}.")
    sirali = sorted(formations, key=lambda x: float(x.get("quality") or 0), reverse=True)[:15]
    satirlar = [f"⚡ SIKIŞANLAR ({len(formations)})" + (f" [{arguman}]" if arguman else "")]
    onceki_uyari = _pkg._onceki_sonuc_uyarisi()
    if onceki_uyari:
        satirlar.append(onceki_uyari)
    kapsam_notu = _pkg._kismi_kapsam_notu()
    if kapsam_notu:
        satirlar.append(kapsam_notu)
    veri = _liste_veri_satiri()
    if veri:
        satirlar.append(veri)
    ms_hatasi = _pkg._ms_hata_satiri()
    if ms_hatasi:
        satirlar.append(ms_hatasi)
    for f in sirali:
        satirlar.append(
            f"{f.get('stock')} {f.get('timeframe')} {f.get('pattern_name')} q{float(f.get('quality') or 0):.0f} {_break_ok(f.get('break_dir'))}"
        )
    if len(formations) > 15:
        satirlar.append(f"... ve {len(formations)-15} daha")
    return "\n".join(satirlar)


def _komut_tamamlanan(arguman: str) -> str:
    formations = [f for f in _pkg._live_state.formations() if f.get("state") == "FORMASYON_TAMAMLANDI"]
    formations = _filtrele_formasyonlar(formations, arguman)
    if not formations:
        filt = f" ('{arguman}')" if arguman else ""
        return _pkg._sonuc_yok_mesaji(f"🏁 Son başarılı analizde tamamlanan yok{filt}.")
    sirali = sorted(formations, key=lambda x: float(x.get("quality") or 0), reverse=True)[:15]
    satirlar = [f"🏁 TAMAMLANAN ({len(formations)})" + (f" [{arguman}]" if arguman else "")]
    onceki_uyari = _pkg._onceki_sonuc_uyarisi()
    if onceki_uyari:
        satirlar.append(onceki_uyari)
    kapsam_notu = _pkg._kismi_kapsam_notu()
    if kapsam_notu:
        satirlar.append(kapsam_notu)
    veri = _liste_veri_satiri()
    if veri:
        satirlar.append(veri)
    ms_hatasi = _pkg._ms_hata_satiri()
    if ms_hatasi:
        satirlar.append(ms_hatasi)
    for f in sirali:
        satirlar.append(
            f"{f.get('stock')} {f.get('timeframe')} {f.get('pattern_name')} q{float(f.get('quality') or 0):.0f} {_break_ok(f.get('break_dir'))}"
        )
    if len(formations) > 15:
        satirlar.append(f"... ve {len(formations)-15} daha")
    return "\n".join(satirlar)


def _komut_retest(arguman: str) -> str:
    formations = [
        f for f in _pkg._live_state.formations()
        if str(f.get("state", "")).startswith("RETEST")
    ]
    formations = _filtrele_formasyonlar(formations, arguman)
    if not formations:
        filt = f" ('{arguman}')" if arguman else ""
        return _pkg._sonuc_yok_mesaji(f"🎯 Son başarılı analizde retest bekleyen/başarılı yok{filt}.")
    sirali = sorted(formations, key=lambda x: float(x.get("quality") or 0), reverse=True)[:15]
    satirlar = [f"🎯 RETEST ({len(formations)})" + (f" [{arguman}]" if arguman else "")]
    onceki_uyari = _pkg._onceki_sonuc_uyarisi()
    if onceki_uyari:
        satirlar.append(onceki_uyari)
    kapsam_notu = _pkg._kismi_kapsam_notu()
    if kapsam_notu:
        satirlar.append(kapsam_notu)
    veri = _liste_veri_satiri()
    if veri:
        satirlar.append(veri)
    ms_hatasi = _pkg._ms_hata_satiri()
    if ms_hatasi:
        satirlar.append(ms_hatasi)
    for f in sirali:
        satirlar.append(
            f"{f.get('stock')} {_tf_kisa(f.get('timeframe'))} {f.get('pattern_name')} "
            f"{_kisa_durum(f.get('state'))} q{float(f.get('quality') or 0):.0f} {_break_ok(f.get('break_dir'))}"
        )
    if len(formations) > 15:
        satirlar.append(f"... ve {len(formations)-15} daha")
    return "\n".join(satirlar)


def _komut_kirilim(arguman: str) -> str:
    formations = [
        f for f in _pkg._live_state.formations()
        if str(f.get("state", "")).startswith("KIRILIM")
    ]
    formations = _filtrele_formasyonlar(formations, arguman)
    if not formations:
        filt = f" ('{arguman}')" if arguman else ""
        return _pkg._sonuc_yok_mesaji(f"🚀 Son başarılı analizde kırılım adayı/teyitli yok{filt}.")
    sirali = sorted(formations, key=lambda x: float(x.get("quality") or 0), reverse=True)[:15]
    satirlar = [f"🚀 KIRILIM ({len(formations)})" + (f" [{arguman}]" if arguman else "")]
    onceki_uyari = _pkg._onceki_sonuc_uyarisi()
    if onceki_uyari:
        satirlar.append(onceki_uyari)
    kapsam_notu = _pkg._kismi_kapsam_notu()
    if kapsam_notu:
        satirlar.append(kapsam_notu)
    veri = _liste_veri_satiri()
    if veri:
        satirlar.append(veri)
    ms_hatasi = _pkg._ms_hata_satiri()
    if ms_hatasi:
        satirlar.append(ms_hatasi)
    for f in sirali:
        satirlar.append(
            f"{f.get('stock')} {_tf_kisa(f.get('timeframe'))} {f.get('pattern_name')} "
            f"{_kisa_durum(f.get('state'))} q{float(f.get('quality') or 0):.0f} {_break_ok(f.get('break_dir'))}"
        )
    if len(formations) > 15:
        satirlar.append(f"... ve {len(formations)-15} daha")
    return "\n".join(satirlar)


def _panel_raporu(arguman: str = "", tamamlandi: bool = False) -> str:
    """Panel metni (Batch 8 / 8.3): bağlam burada toplanır, üretim reporting'te.

    Global durumu okuyan tek yer burasıdır; metin üretimi saf fonksiyona taşındı.
    """
    return panel_raporu(
        arguman,
        durum=_pkg._live_state.status(),
        formations=_pkg._live_state.formations(),
        aktif_hisseler=list(_pkg.ACTIVE_STOCKS),
        tarama_suruyor=_pkg._scan_job_active.is_set(),
        last_run_stats=_pkg.last_run_stats,
        tamamlandi=tamamlandi,
        kapsam_notu=_pkg._kismi_kapsam_notu(),
        bos_analiz_mesaji=_pkg._bos_analiz_mesaji(tamamlandi=tamamlandi),
        daily_stats=getattr(_pkg, "daily_stats", None),
    )


def _gun_sonu_sakin_mesaji() -> str:
    """20:00 gün sonu mesajının kısa biçimi (OZET_SAKIN=1).

    Aynı kaynaktan beslenir; slot ızgarası ve teşhis satırları yazılmaz.
    """
    from reporting.sakin import gun_sonu_sakin

    return gun_sonu_sakin(
        _pkg._live_state.status(),
        _pkg._live_state.formations(),
        list(_pkg.ACTIVE_STOCKS),
        # `_pkg` (main) yalnız `import config` yapar; ayar doğrudan config'ten okunur.
        adet=int(getattr(config, "OZET_SAKIN_ADAY", 5)),
    )


# Uzun analizler saatlerce birikmesin ve zamanlanmış taramaları aç bırakmasın.
# Sıra yalnız süreç belleğindedir; yeniden başlatılırsa bekleyen istekler silinir.
_MANUEL_TARAMA_KUYRUK_SINIRI = 3
_MANUEL_TARAMA_BEKLEME_SN = 30 * 60


def _manuel_tarama_istegi(tip: str, arguman: str = "") -> str:
    """İsteği sınırlı FIFO'ya al; taramaları yalnız ana döngü çalıştırır."""
    return _manual_scan._manuel_tarama_istegi(sys.modules[__name__], tip, arguman)


def _komut_panel(arguman: str) -> str:
    """Yeni bir tam evren analizi başlatır; filtreler yalnızca sonuç görünümüne uygulanır."""
    return _pkg._manuel_tarama_istegi("panel", arguman)


_GRAFIK_TAZELEME_COOLDOWN_SN = 120.0
#: /grafik sağlayıcı isteği: geçici hata (429/timeout/503) için toplam deneme.
#: 1 = yeniden deneme yok. Kare isteği kullanıcıyı beklettiği için üst sınır küçük.
_GRAFIK_HATA_DENEME = 2
_grafik_yenileme_kilidi = threading.Lock()
_grafik_yenileme_durum = {}


def _grafik_tazelik_esigi_dk(tf: str, seans_acik: bool) -> float:
    """Grafikte TF'ye uygun son kapanış yaşı sınırı.

    1H tarama kapısı mevcut 120 dk davranışını korur. Üst TF ve günlük mumun
    normal kapanış aralığı daha uzun olduğundan, aynı 120 dk eşiğiyle geçerli
    1D (yaklaşık 23 saatlik) veriyi yanlışlıkla bayat saymayız.
    """
    return _charts._grafik_tazelik_esigi_dk(sys.modules[__name__], tf, seans_acik)


def _grafik_cache_tazelik_durumu(frame, tf: str, now=None) -> dict:
    """Kapanmış mum yaşı + TF tavanı; fetch öncesi ve sonrası aynı kapı."""
    return _charts._grafik_cache_tazelik_durumu(sys.modules[__name__], frame, tf, now)


def _grafik_derin_gunluk_kaynak_mi(kaynak: str) -> bool:
    """1D günlük deque/dosyası mı, yoksa yüzeysel 1H resample mı?"""
    return _charts._grafik_derin_gunluk_kaynak_mi(sys.modules[__name__], kaynak)


def _grafik_tazele(hisse: str, tf: str, yonetici, now=None) -> dict:
    """Bayat/eksik grafik verisini bir kez, ortak Yahoo pacer'ıyla yenile.

    1s/2s/4s aynı 1H cache'ini paylaşır; 1g ayrı derin 1D cache'idir. Provider
    yanıtı önce kapanmış mum/tazelik kapısından geçer, sonra manager'ın normal
    append + yerel JSON save kapılarından yazılır. Uzak/Supabase yazımı kapalıdır.
    """
    return _charts._grafik_tazele(sys.modules[__name__], hisse, tf, yonetici, now)


def _komut_grafik(arguman: str) -> str:
    """`/grafik [HISSE] [TF] [sade|detay]` — kare(ler) üretir (G4 / §4).

    Neden ayrı komut: alarm kareleri yalnız `TELEGRAM_GRAFIK=alarm` iken gidiyor;
    kullanıcı istediği zaman bakabilsin diye kapıdan bağımsız bir yüzey lazım.
    `sade`, mum/bant/kritik fiyat hiyerarşisini öne çıkarır; `detay` bütün
    domain işaretlerini gösterir. Kabul cevabından sonra sınırlı arka plan işi
    çalışır. Taze cache okunur; eksik/bayat veri yalnız bu istekte, ortak Yahoo
    pacing kuyruğundan geçerek ve kapanmış mum doğrulamasıyla sınırlı yenilenir.
    """
    return _charts._komut_grafik(sys.modules[__name__], arguman)


def _grafik_isi_calistir(istek, notifier, yonetici):
    # Import/bağımlılık/timer kurulumu bile başarısız olsa rezervasyon bırakılmaz.
    return _charts._grafik_isi_calistir(sys.modules[__name__], istek, notifier, yonetici)


def _grafik_isi_yurut(istek, notifier, yonetici):
    """Yalnız seçilen sembol/TF; sınırlı cache yenileme ve sohbet teslimi.

    Teslim hedefi `istek["hedef_sohbet"]`tir: komut gruptan geldiyse kareler
    (ve sonuç metni) O gruba, DM'den geldiyse eskisi gibi DM'e gider. İlerleme/
    gecikme mesajları her durumda DM'de kalır — grup sohbetine bot gürültüsü
    olmasın; sonuç ve hata görünür kalır.

    Eksik/bayat 1H veya 1D kaynağı en fazla bir kez, taramayla paylaşılan Yahoo
    pacer'ı üzerinden denenir. Yalnız doğrulanmış kapanmış mumlar manager'a
    eklenir; başarısız/boş/bayat yanıt eski cache'i taze gibi göstermemelidir.
    """
    return _charts._grafik_isi_yurut(sys.modules[__name__], istek, notifier, yonetici)


def _grafik_ozet_metni(hisse: str, tfler, adet: int, sure: float,
                       istek: dict) -> str:
    """`/grafik` başarı metni: hisse EN BAŞTA, seçimler arkada (2026-10-23).

    Kullanıcı: "grafik çağırınca hisse metninde gelsin, düzenli şekilde".
    Albüm tek başına yanıttı ve hangi hisseye ait olduğunu söyleyen metin
    yoktu. Metin iki satırdır ve satır başına 283 px bütçesine sığar; sığmayan
    süs (görünüm seçimleri, süre) sırayla düşer — hisse ve TF listesi kalır.
    """
    return _charts._grafik_ozet_metni(sys.modules[__name__], hisse, tfler, adet, sure, istek)


def _kare_altyazisi(hisse: str, tf: str, meta: dict) -> str:
    """Albümde mum ETİKETİ yerine gerçek kapanış anını İstanbul saatiyle yaz."""
    return _charts._kare_altyazisi(sys.modules[__name__], hisse, tf, meta)


def _komut_tara(arguman: str) -> str:
    """İstenen hisseyi (yoksa evreni) seans saatinden bağımsız analiz eder."""
    return _manual_scan._komut_tara(sys.modules[__name__], arguman)


def _manuel_tarama_mesaji_gonder(request: dict, mesaj: str, notifier) -> None:
    """Sonucu komutun geldiği hedefe gönder; public hatasında DM'e düşme."""
    # MCP istekleri job yanıtı kullanır; Telegram notifier'ına teslim edilmez.
    if request.get("mcp_kaynak") == "mcp":
        # MCP isteği ana döngüde de çalışsa Telegram'a gerçek notifier verilmez.
        # Sonuç get_action_status üzerinden döndürülür; grup/DM sızıntısı olmaz.
        return None
    return _manual_scan._manuel_tarama_mesaji_gonder(sys.modules[__name__], request, mesaj, notifier)


def _manuel_istegi_bitir(request: dict) -> None:
    """Yalnız biten işi çıkar; bu sırada gelen sonraki istekleri koru."""
    try:
        return _manual_scan._manuel_istegi_bitir(sys.modules[__name__], request)
    finally:
        # Normal MCP tamamlanmasında extracted gövde önce _manuel_istegi_bitir'i
        # çağırır. Sonuç kancası daha sonra geldiği için burada job'u erkenden
        # hataya çevirme; dış _manuel_tarama_tamamla finally bloğu kesin sonucu yazar.
        # Diğer çıkışlarda (zaman aşımı/beklenmedik çıkış) fail-closed kalır.
        if not (request.get("mcp_kaynak") == "mcp"
                and request.get("_mcp_tamamlama_kancali")):
            try:
                from bot import mcp_actions

                mcp_actions.scan_istegi_bitti(request)
            except Exception as exc:  # noqa: BLE001 - ana döngüyü bozmasın
                _pkg.logger.debug("MCP tarama bitiş kancası: %s", type(exc).__name__)


def _manuel_tarama_tamamla(request: dict, result: dict, notifier) -> None:
    """Manuel iş tamamlanınca başlatan isteğe tek final mesajı gönder."""
    mcp_istek = request.get("mcp_kaynak") == "mcp"
    if mcp_istek:
        # extracted gövdenin iç finally'sindeki kuyruk temizliği bu işaretle
        # MCP hata kancasını tetiklemez; dış finally kesin job sonucunu yazar.
        request["_mcp_tamamlama_kancali"] = True
    sonuc = {"status": "hata", "aciklama": "Tarama tamamlama gövdesi beklenmedik biçimde çıktı."}
    try:
        deger = _manual_scan._manuel_tarama_tamamla(
            sys.modules[__name__], request, result, None if mcp_istek else notifier)
        sonuc = result if result is not None else {"status": "hata"}
        return deger
    finally:
        # MCP job'ları için sonuç kancası; Telegram isteklerinde eşleşen job
        # olmadığından davranış değişmez. Beklenmedik çıkışta sahte başarı yazılmaz.
        try:
            from bot import mcp_actions

            try:
                mcp_actions.scan_tamamlandi(request, sonuc)
            finally:
                if mcp_istek:
                    request.pop("_mcp_tamamlama_kancali", None)
                    # Sonuç eşleşmezse açık job'ı da açıkça başarısız kapat.
                    mcp_actions.scan_istegi_bitti(request)
        except Exception as exc:  # noqa: BLE001 - komut teslimini bozmasın
            _pkg.logger.debug("MCP tarama tamamlama kancası: %s", type(exc).__name__)


def _komut_oneri_cevabi(cevap: str) -> str:
    """`/evet` · `/hayır`: gece önerisinin kararını yazar (eşik DEĞİŞMEZ)."""
    try:
        import oneri
        return oneri.cevapla(cevap, store=_pkg._supabase_store_ref)
    except Exception as exc:  # noqa: BLE001 - komut sessiz kalmamalı
        _pkg.logger.warning("Gece önerisi yanıtlanamadı: %s", exc)
        return "Gece önerisi kaydı okunamadı; karar yazılmadı. Birkaç dakika sonra yeniden deneyin."


def _komut_evet(_arguman: str) -> str:
    """Gece önerisini kabul et — kayda geçer, kod kendiliğinden değişmez."""
    return _pkg._komut_oneri_cevabi("evet")


def _komut_hayir(_arguman: str) -> str:
    """Gece önerisini reddet — ölçüm sürer, aynı öneri bir süre tekrar sorulmaz."""
    return _pkg._komut_oneri_cevabi("hayır")


TELEGRAM_KOMUTLARI = {
    "start": _komut_yardim,
    "yardim": _komut_yardim,
    "help": _komut_yardim,
    "menu": _komut_menu,
    "durum": _komut_durum,
    "akis": _komut_akis,
    "akış": _komut_akis,
    "render": _komut_render,
    "uyku": _komut_render,
    "formasyonlar": _komut_formasyonlar,
    "formasyon": _komut_formasyonlar,
    "liste": _komut_formasyonlar,
    "tara": _komut_tara,
    "canli": _komut_canli,
    "c": _komut_canli,
    "ozet": _komut_ozet,
    "o": _komut_ozet,
    "gunluk": _komut_ozet,
    "sikisanlar": _komut_sikisanlar,
    "sikisan": _komut_sikisanlar,
    "sıkışanlar": _komut_sikisanlar,
    "sıkışan": _komut_sikisanlar,
    "s": _komut_sikisanlar,
    "tamamlanan": _komut_tamamlanan,
    "tamam": _komut_tamamlanan,
    "t": _komut_tamamlanan,
    "retest": _komut_retest,
    "r": _komut_retest,
    "kirilim": _komut_kirilim,
    "kırılım": _komut_kirilim,
    "k": _komut_kirilim,
    "olcum": _komut_olcum,
    "ölçüm": _komut_olcum,
    "referans": _komut_olcum,
    # Teşhis: public komutların neden çalışmadığını Telegram'a sorarak söyler.
    "teshis": _komut_teshis,
    "teşhis": _komut_teshis,
    "karne": _komut_karne,
    "karnem": _komut_karne,
    "backtest": _komut_backtest,
    "bt": _komut_backtest,
    "panel": _komut_panel,
    "p": _komut_panel,
    "grafik": _komut_grafik,
    "g": _komut_grafik,
    "stabil": _komut_stabil,
    # Beklenti notu ve piyasa genişliği: yalnız özel DM.
    "not": _komut_not,
    "notlar": _komut_notlar,
    "not_sonuc": _komut_not_sonuc,
    "not_sil": _komut_not_sil,
    "genislik": _komut_genislik,
    "bolgeler": _komut_bolgeler,
    "kap": _komut_kap,
    "haber": _komut_haber,
    "piyasa": _komut_piyasa,
    "ai": _komut_ai,
    "yorum": _komut_ai,
    "sohbet": _komut_sohbet,
    "test": _komut_test,
    "genel": _komut_panel,
    "tablo": _komut_panel,
    # Gece önerisi kararı (§15): onay/red KAYDA geçer, eşik değişmez.
    "evet": _komut_evet,
    "onay": _komut_evet,
    "kabul": _komut_evet,
    "hayir": _komut_hayir,
    "hayır": _komut_hayir,
    "red": _komut_hayir,
}


# === PUBLIC GRUP KOMUTLARI (2026-10-28) ===
# Public sohbette (grup/supergroup) YALNIZCA bu işleyicilere bağlı komutlar
# çalışır. Liste İŞLEYİCİ bazlıdır, ad bazlı değil: `TELEGRAM_KOMUTLARI`'nda 40+
# alias var (`/p` → panel, `/o` → özet); ad listesi tutulsaydı `/p` açılıp
# `/panel` kapalı kalabilirdi. Ağır ya da durum DEĞİŞTİREN komutlar dışarıda:
#   /tara   → tam evren taraması (dakikalarca sürer, grupta istek yarışı)
#   /grafik → görsel üretimi + dosya gönderimi (DM'e gider, grupta karmaşa)
#   /evet, /hayir → gece önerisi kararı KAYDA geçer (yetki tartışmalı, DM'de kalır)
# `PUBLIC_COMMAND_EXTRA` ile tek tek açılabilir (örn. "tara").
PUBLIC_KOMUT_ISLEYICILERI = (
    _komut_yardim, _komut_menu, _komut_durum, _komut_akis, _komut_render, _komut_formasyonlar, _komut_canli, _komut_ozet,
    _komut_sikisanlar, _komut_tamamlanan, _komut_retest, _komut_kirilim,
    _komut_olcum, _komut_karne, _komut_backtest, _komut_panel, _komut_teshis,
    _komut_stabil,
)


_DM_ONLY_KOMUT_ISLEYICILERI = (
    _komut_ai, _komut_test, _komut_sohbet, _komut_piyasa, _komut_haber, _komut_kap,
    _komut_not, _komut_notlar, _komut_not_sonuc, _komut_not_sil, _komut_genislik,
    _komut_bolgeler,
)


def _public_komut_adlari() -> set:
    """Public'te çalışmasına izin verilen KOMUT ADLARI (alias'lar çözülmüş).

    Varsayılan: okuma komutları. `PUBLIC_COMMAND_EXTRA` virgülle ayrılmış ad
    ekler (örn. `tara,evet`); `/ai` (`/yorum`) ve `/test` kesinlikle DM-özeldir,
    `PUBLIC_COMMAND_EXTRA` ile bile gruba açılamaz.
    """
    adlar = {ad for ad, isleyici in TELEGRAM_KOMUTLARI.items()
             if isleyici in PUBLIC_KOMUT_ISLEYICILERI}
    for ek in getattr(_pkg, "PUBLIC_COMMAND_EXTRA", []) or []:
        ad = str(ek).strip().lower()
        isleyici = TELEGRAM_KOMUTLARI.get(ad)
        if isleyici in _DM_ONLY_KOMUT_ISLEYICILERI:
            _pkg.logger.warning(
                "PUBLIC_COMMAND_EXTRA içinde DM-özel komut reddedildi: %s", ad)
        elif isleyici is not None:
            adlar.add(ad)
        elif ad:
            _pkg.logger.warning(
                "PUBLIC_COMMAND_EXTRA içinde bilinmeyen komut: %s (yok sayıldı)", ad)
    return adlar


def _public_komut_sohbetleri() -> list:
    """Komut kabul eden public sohbetler (grup öncelikli, sonra kanal).

    Açıkça `PUBLIC_COMMAND_CHATS` verilmediyse mevcut `TELEGRAM_GROUP_ID` /
    `TELEGRAM_CHANNEL_ID` kullanılır: ek env gerekmeden çalışır. Kanal hedefi
    listede olsa bile `channel_post` gönderileri yetki doğrulanamadığı için
    komut olarak ÇALIŞMAZ (bkz. telegram_commands.mesaj_sohbeti).
    """
    if not getattr(_pkg, "PUBLIC_COMMANDS_ENABLED", True):
        return []
    acik = list(getattr(_pkg, "PUBLIC_COMMAND_CHATS", []) or [])
    if acik:
        return acik
    sohbetler = []
    grup = str(getattr(config, "TELEGRAM_GROUP_ID", "") or "").strip()
    kanal = str(getattr(config, "TELEGRAM_CHANNEL_ID", "") or "").strip()
    if grup:
        sohbetler.append(grup)
    if kanal and kanal != grup:
        sohbetler.append(kanal)
    return sohbetler


#: Telegram'da KOMUT alabilen sohbet tipleri. Kanal YOKTUR: üyeler kanala mesaj
#: yazamaz ve admin gönderilerinde (`channel_post`) gönderen kullanıcı bilgisi
#: (`from`) bulunmaz — yöneticilik doğrulanamaz, komut imkânsızdır.
KOMUT_ALABILEN_SOHBET_TIPLERI = ("group", "supergroup")


def _public_hedef_tipi_getir(sohbetler=None) -> list:
    """Her public hedef için `getChat` ile GERÇEK sohbet tipini okur.

    Döner: `[{"sohbet": maskeli, "tur": "channel"|"supergroup"|..., "komut": bool}]`

    NEDEN: `TELEGRAM_GROUP_ID` adı "grup" dese de bir KANAL gösterebilir (kanal
    kimliği de `@ad` / `-100…` biçimindedir). Kanalda komut çalışmaz; bunu
    kullanıcıya söylemenin tek güvenilir yolu Telegram'a sormaktır.
    """
    token = _pkg._telegram_token_al()
    hedefler = list(sohbetler if sohbetler is not None else _pkg._public_komut_sohbetleri())
    if not token or not hedefler:
        return []
    bilgiler = []
    for hedef in hedefler:
        tur = None
        basarili = False
        hata = ""
        bagli_grup = None
        try:
            # API'ye `@kullanıcı_adı` biçiminde gitmeli: yapılandırma/eşleştirme
            # biçimi (`@` atılmış) doğrudan gönderilirse "chat not found" döner.
            yanit = _pkg._telegram_api_cagri(
                "getChat", token, {"chat_id": _pkg.telegram_sohbet_kimligi(hedef)})
            ok, aciklama = _pkg._telegram_yanit_oku(yanit)
            if ok:
                sohbet = ((yanit.json() or {}).get("result") or {})
                tur = str(sohbet.get("type") or "").strip().lower() or None
                # Kanala bağlı TARTIŞMA GRUBU varsa komutlar orada çalışabilir.
                # Kullanıcı -100… kimliğini aramak zorunda kalmasın: kimliği biz
                # okuyup tam env satırını yazıyoruz.
                bagli = sohbet.get("linked_chat_id")
                bagli_grup = str(bagli) if bagli is not None else None
                basarili = True
            else:
                # Hatanın KENDİSİNİ sakla: "okunamadı" tek başına sebebi söylemez
                # (kimlik yanlış mı, bot üye değil mi, hız limiti mi?).
                hata = _redakte(aciklama or "bilinmeyen hata", token)
                _pkg.logger.warning("Public hedef okunamadı (%s): %s",
                                    _pkg.TelegramCommandListener._maskele(str(hedef)),
                                    hata)
        except Exception as exc:  # noqa: BLE001 - teşhis botu düşürmesin
            hata = _redakte(exc, token)
            _pkg.logger.warning("Public hedef tipi okunamadı: %s", hata)
        bilgiler.append({
            "sohbet": _pkg.TelegramCommandListener._maskele(str(hedef)),
            "tur": tur,
            "komut": bool(tur in KOMUT_ALABILEN_SOHBET_TIPLERI),
            "okundu": basarili,
            "hata": hata,
            "bagli_grup": bagli_grup,
        })
    return bilgiler


def _public_hedef_bilgisini_yenile(sohbetler=None) -> list:
    """Teşhis bilgisini arka planda tazeleyip `_pkg._public_hedef_bilgisi`'ne yazar.

    Açılışta ÇAĞRILMAZ (ağ gecikmesi botu bekletmesin); komut katmanı kurulduktan
    sonra daemon thread olarak bir kez çalışır, `/health` sonucu okur.
    """
    bilgi = _public_hedef_tipi_getir(sohbetler)
    setattr(_pkg, "_public_hedef_bilgisi", bilgi or None)
    for kayit in bilgi:
        if kayit.get("tur") == "channel":
            _pkg.logger.warning(
                "PUBLIC HEDEF KANAL (%s): kanalda KOMUT ÇALIŞMAZ. Komutlar için bir "
                "GRUP kullanın ve PUBLIC_COMMAND_CHATS'e o grubun kimliğini yazın; "
                "kanal yayın için TELEGRAM_GROUP_ID olarak kalabilir.",
                kayit.get("sohbet") or "?")
        elif kayit.get("tur"):
            _pkg.logger.info(
                "Public komut hedefi: %s (%s) — komut %s",
                kayit.get("sohbet") or "?", kayit.get("tur"),
                "açık" if kayit.get("komut") else "KAPALI")
    return bilgi


def _public_hedef_bilgisi_baslat(sohbetler=None) -> None:
    """Teşhisi daemon thread'de başlat (açılışı bloklamaz, hata yutulur)."""
    if config.shutdown_requested():
        return

    def _calis():
        try:
            if config.shutdown_requested():
                return
            _pkg._public_hedef_bilgisini_yenile(sohbetler)
        except Exception as exc:  # noqa: BLE001 - teşhis asla botu düşürmesin
            _pkg.logger.warning("Public hedef teşhisi çalıştırılamadı: %s", exc)

    if config.shutdown_requested():
        return
    isci = threading.Thread(target=_calis, name="public-hedef-teshis", daemon=True)
    if config.shutdown_requested():
        return
    isci.start()


def _redakte(deger, token: str = "") -> str:
    """Log için sırları maskele (token/anahtar loga düşmesin)."""
    from secrets_redaction import redact_sensitive_text
    return redact_sensitive_text(deger, token)[:200]


def _telegram_yonetici_mi(chat_id, user_id, *, hata_yukselt=False) -> bool:
    """`getChatMember` ile yönetici kontrolü: `creator` ya da `administrator`.

    Fail-closed: çağrı başarısız/yanıt çözülemezse False döner (yetki VERİLMEZ).
    `can_manage_chat` gibi ek izinlere bakılmaz — Telegram'ın `status` alanı
    yöneticiliğin tek doğru kaynağıdır.
    """
    token = _pkg._telegram_token_al()
    if not token or not chat_id or not user_id:
        if hata_yukselt:
            raise RuntimeError("yönetici kontrolü için token/kimlik eksik")
        return False
    try:
        yanit = _pkg._telegram_api_cagri(
            "getChatMember", token, {"chat_id": str(chat_id), "user_id": str(user_id)})
    except Exception as exc:  # noqa: BLE001 - yetki kararı verilemedi
        _pkg.logger.warning(
            "Public komut yönetici kontrolü başarısız: %s",
            _redakte(exc, token))
        if hata_yukselt:
            raise RuntimeError("yönetici kontrolüne ulaşılamadı") from None
        return False
    ok, aciklama = _pkg._telegram_yanit_oku(yanit)
    if not ok:
        _pkg.logger.warning("Public komut yönetici kontrolü başarısız: %s",
                            _redakte(aciklama, token))
        if hata_yukselt:
            raise RuntimeError("yönetici kontrolü başarısız")
        return False
    try:
        uye = ((yanit.json() or {}).get("result") or {})
        if not isinstance(uye, dict) or "status" not in uye:
            raise ValueError("eksik üye durumu")
    except (AttributeError, TypeError, ValueError):
        if hata_yukselt:
            raise RuntimeError("yönetici kontrolü yanıtı geçersiz") from None
        return False
    durum = str(uye.get("status") or "").strip().lower()
    return durum in ("creator", "administrator")


def _telegram_webhook_secret_ayikla(secret=None) -> str:
    # config değeri ÇAĞRI ANINDA okunur: testlerdeki monkeypatch(main, ...) etkili olur.
    return _transport_telegram.webhook_secret_ayikla(secret, varsayilan=_pkg.TELEGRAM_WEBHOOK_SECRET)


def _telegram_token_al(token=None) -> str:
    return _transport_telegram.token_al(token, notifier=_pkg._notifier_ref)


def _telegram_webhook_url_olustur(secret=None, webhook_url=None, render_url=None) -> str:
    return _transport_telegram.webhook_url_olustur(
        secret=secret, webhook_url=webhook_url, render_url=render_url,
        varsayilan_secret=_pkg.TELEGRAM_WEBHOOK_SECRET,
        varsayilan_url=TELEGRAM_WEBHOOK_URL,
        varsayilan_render=_pkg.RENDER_EXTERNAL_URL)


def _telegram_set_webhook(url=None, secret=None, token=None) -> bool:
    return _transport_telegram.set_webhook(
        url=url, secret=secret, token=token,
        api=_pkg._telegram_api_cagri, yanit_oku_fn=_pkg._telegram_yanit_oku,
        secret_ayikla_fn=_pkg._telegram_webhook_secret_ayikla, token_al_fn=_pkg._telegram_token_al,
        adres_olustur_fn=_pkg._telegram_webhook_url_olustur, gizle_fn=_pkg._webhook_adres_gizle,
    )


def _telegram_delete_webhook(token=None) -> bool:
    return _transport_telegram.delete_webhook(
        token=token, api=_pkg._telegram_api_cagri, yanit_oku_fn=_pkg._telegram_yanit_oku,
        token_al_fn=_pkg._telegram_token_al,
    )


def _telegram_komut_katmanini_kur(notifier, isleyici=None) -> str:
    """Komut katmanını AYNI ANDA TEK modda kurar: 'webhook', 'yoklama' veya 'kapali'.

    - **webhook**: secret + taban adres var, HTTP sunucusu ayakta ve setWebhook
      başarılı. Güncellemeler sırsız `/webhook` ucuna Telegram'ın secret header'ı
      ile gelir; yoklama thread'i AÇILMAZ (aynı token'da getUpdates 409 alır).
    - **yoklama**: eski davranış (getUpdates daemon thread). Webhook kapalıyken ya da
      setWebhook başarısız olduğunda komutlar tamamen susmasın diye buraya düşülür;
      önce eski webhook kaydı silinir (yoksa 409).
    - **kapali**: token/chat_id yok - bot yalnızca alarm gönderir.

    `isleyici` yalnızca testler için verilir (ağa çıkmayan sahte dinleyici).
    """
    global _telegram_listener_ref, _telegram_update_processor_ref, _komut_modu
    sonuc = _transport_telegram.komut_katmanini_kur(
        notifier, isleyici,
        komutlar=_pkg.TELEGRAM_KOMUTLARI, yardim_metni=_pkg.KOMUT_YARDIM,
        tarama_suruyor=lambda: _pkg._scan_job_active.is_set(),
        health_server_var=_pkg._health_server_ref is not None,
        # `_pkg.X`: yama yüzeyi kuralı (§3) — testler `main.TelegramCommandListener`
        # yamaladığında çağrı anında buradan okunur. Modül-seviyesi ad kullanılırsa
        # yama sessizce yok sayılırdı.
        listener_factory=_pkg.TelegramCommandListener,
        adres_olustur=_pkg._telegram_webhook_url_olustur,
        gizle=_pkg._webhook_adres_gizle,
        secret_ayikla=_pkg._telegram_webhook_secret_ayikla,
        set_webhook_fn=_pkg._telegram_set_webhook,
        delete_webhook_fn=_pkg._telegram_delete_webhook,
        # PUBLIC yol (2026-10-28): grup yöneticileri okuma komutlarını çalıştırır.
        # Üçü birlikte verilmezse public komut kapalı kalır (fail-closed).
        public_sohbetler=_pkg._public_komut_sohbetleri(),
        public_komutlar=_pkg._public_komut_adlari(),
        # Geçici API hatası normal "üye değil" sonucuna dönüşmemeli; aksi
        # halde başarısızlık yönetici TTL'i boyunca önbellekte kalıyordu.
        admin_kontrol=lambda chat, user: _pkg._telegram_yonetici_mi(chat, user, hata_yukselt=True),
        admin_cache_sn=float(getattr(_pkg, "PUBLIC_COMMAND_ADMIN_CACHE_SN", 300) or 0),
    )
    setattr(_pkg, "_komut_modu", sonuc["mod"])
    # Public hedefin kanal mı grup mu olduğunu ÖĞREN (asenkron, açılışı bloklamaz):
    # kanal hedefinde komut imkânsızdır ve bu ancak Telegram'a sorularak bilinir.
    if sonuc["mod"] != "kapali" and _pkg._public_komut_sohbetleri():
        _public_hedef_bilgisi_baslat()
    if sonuc["mod"] == "webhook":
        setattr(_pkg, "_telegram_update_processor_ref", sonuc["processor"])
    elif sonuc["mod"] == "yoklama":
        setattr(_pkg, "_telegram_listener_ref", sonuc["listener"])
    return sonuc["mod"]


def _telegram_webhook_isle(guncelleme):
    """health_server'ın /webhook ucundan gelen güncellemeyi işler (thread-safe).

    Dönen değer HTTP kodudur:
      200 → işlendi (cevap sendMessage ile gitti),
      503 → bot hazır değil, cevap bekliyor veya geçici doğrulama hatası
            (Telegram tekrar dener; bellek içi koruma restart garantisi değildir),
      500 → işleyici hatası (Telegram tekrar dener, güncelleme kaybolmaz).
    """
    isleyici = _pkg._telegram_update_processor_ref
    if isleyici is None or _pkg._shutdown_requested:
        return 503
    with _pkg._telegram_webhook_kilidi:
        # Sinyal kilit beklenirken gelebilir veya işlemci kapanışta değişebilir.
        # Yeni işi başlatma; 503, Telegram'ın daha sonra yeniden denemesini sağlar.
        if _pkg._shutdown_requested or isleyici is not _pkg._telegram_update_processor_ref:
            return 503
        try:
            isleyici.handle_update(guncelleme)
            bekliyor = getattr(isleyici, "update_waiting_for_delivery", None)
            update_id = guncelleme.get("update_id") if isinstance(guncelleme, dict) else None
            if callable(bekliyor) and bekliyor(update_id):
                # Cevap gönderilmediyse Telegram 2xx ile ACK almamalı: tekrar
                # aynı update gelince yalnız bekleyen cevap denenir.
                return 503
        except Exception as exc:  # noqa: BLE001 - tek güncelleme sunucuyu düşürmesin
            _pkg.logger.error("Webhook guncellemesi islenemedi: %s",
                              _redakte(exc, getattr(isleyici, "token", "")))
            return 500
    return 200


def _istek_tam_evrende_tamamlandi(result: dict, evren_boyutu: int = None) -> bool:
    """Başarılı tam manuel analiz, aynı kapanış için otomatik taramayı karşılar."""
    return _manual_scan._istek_tam_evrende_tamamlandi(sys.modules[__name__], result, evren_boyutu)


def _calistir_istek_taramasi(deque_manager, lifecycle_manager, notifier) -> bool:
    """Sıradaki taze isteği ana döngüde, seans saatinden bağımsız çalıştır."""
    if notifier is not None:
        # Proxy her çağrıda güncel FIFO request'ine bakar; Telegram→MCP ve
        # MCP→Telegram geçişlerinde de gerçek notifier sızıntısı olmaz.
        from bot.mcp_actions import mcp_scan_notifier

        notifier = mcp_scan_notifier(
            notifier, lambda: getattr(_pkg, "_scan_job_request", None))
    return _manual_scan._calistir_istek_taramasi(sys.modules[__name__], deque_manager, lifecycle_manager, notifier)


def _bekle_veya_tarama(seconds: float) -> bool:
    """Belirtilen süre bekler; /tara isteği gelirse erken döner (True).

    Neden: ana döngü 5 dakikaya kadar uyuyor. Elle tarama isteği geldiğinde
    uykuyu beklemek yerine hemen taramaya geçilir (komut 5 dk askıda kalmasın).
    """
    return _manual_scan._bekle_veya_tarama(sys.modules[__name__], seconds)


