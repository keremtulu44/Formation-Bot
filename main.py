# --- MAIN LOOP ---
# BIST Bot Ana Döngü - İskelet
# Henüz tam değil, adım adım doldurulacak
# Türkçe yorumlar: Neden uyuyor, neden tarıyor?
#
# 2026-10-26 modülerleştirme: sistem bot/ paketinde; bu dosya İNCE
# başlatıcıdır. `from bot import *` dış API + yama yüzeyini (test_patch_yuzeyi)
# main namespace'ine bağlar — testlerin monkeypatch.setattr(main, X) yamaları
# aynen çalışır (plan §3).

# ruff: noqa: F405  (bilinçli facade: adlar bot.__all__'dan gelir)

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
from datetime import datetime, timedelta, time as dt_time

# ---------------------------------------------------------------------------
# GEÇ BAĞLAMA ALIASI — script modu (`python main.py`) düzeltmesi (2026-10-27)
# ---------------------------------------------------------------------------
# bot/* alt modülleri `import main as _pkg` ile bu dosyanın namespace'ine
# ÇAĞRI ANINDA erişir (bkz. MODULERLESTIRME_PLANI §3). `python main.py` ile
# script olarak çalışınca CPython bu dosyayı `__main__` adıyla sys.modules'e
# koyar; statestore/app/... içindeki `import main` ise AYRI bir modül nesnesi
# oluşturup dosyayı İKİNCİ kez çalıştırırdı. O ikinci çalıştırmada `bot` henüz
# yarım yüklenmiş olduğundan `from bot import *` `signal_handler`'ı getirmez ve
# aşağıdaki sinyal kaydı NameError verirdi — Render logundaki
# "NameError: name 'signal_handler' is not defined" hatasının kök nedeni budur.
# İki ayrı modül nesnesi ayrıca `_pkg.X` ile okunan yamalı adların
# (monkeypatch, _shutdown_requested, _logging_kuruldu) __main__'den sapmasına
# yol açardı. Alias ile script modunda `main` ve `__main__` AYNI nesne olur:
# ne ikinci çalıştırma olur ne de namespace bölünür. `import main` (testler /
# modül modu) yolunda __name__ == "main" olduğu için bu blok çalışmaz.
#
# NOT: `from bot import *` satırının (dolayısıyla bot içindeki `import main`'in)
# ÜSTÜNDE kalmalıdır.
if __name__ == "__main__" and sys.modules.get("main") is not sys.modules.get("__main__"):
    sys.modules["main"] = sys.modules["__main__"]

import pandas as pd  # noqa: E402  (alias bilinçli olarak en üstte)

import config  # noqa: E402
from health_server import start_render_health_server  # noqa: E402

from bot import *  # noqa: F403,F401,E402  (dış API + yama yüzeyi)

logger = logging.getLogger(__name__)


if __name__ == "__main__":
    # Render Web Service'te uyuyan servisin Telegram komutuyla uyanabilmesi için
    # varsayılan webhook secret'ını yalnız GERÇEK giriş noktasında türet. Secret
    # process belleğinde kalır; Telegram setWebhook çağrısında güncel değerle
    # eşzamanlanır. Açıkça TELEGRAM_WEBHOOK_SECRET verilmişse olduğu gibi korunur.
    _runtime_webhook_secret, _webhook_secret_auto = config.telegram_webhook_runtime_secret()
    if _runtime_webhook_secret:
        TELEGRAM_WEBHOOK_SECRET = _runtime_webhook_secret

    # Sinyal kaydı yalnızca GERÇEK giriş noktasında (ana thread) yapılır. Modül
    # seviyesinde tutmak iki sorundu: (1) `import bot`/`import main` sırasındaki
    # yarım yüklenmiş döngüsel importta `signal_handler` henüz bağlı değildi;
    # (2) `signal.signal` yalnızca ana thread'de geçerlidir. Import zamanı
    # kayıt zaten bot/__init__.py içinde yapılıyor; burada giriş noktası için
    # açıkça (yeniden) bağlıyoruz. Aynı fonksiyon iki kez kaydedilmesi zararsız.
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    setup_logging()
    if _webhook_secret_auto:
        logger.info(
            "Render Web Service algılandı; Telegram komutları için webhook otomatik açılacak "
            "(TELEGRAM_WEBHOOK_AUTO=0 ile kapatılabilir)"
        )
    # HTTP sunucusu main_loop'tan ÖNCE başlar: Render'ın health check'i ilk veri
    # yüklemesi sürerken de yanıt verir. Webhook modunda güncellemeler bu sunucudan
    # gelir; bot komutları kurana kadar /webhook 503 döner (Telegram tekrar dener).
    _health_server_ref = start_render_health_server(
        test_sender=_render_test_sender,
        webhook_handler=_telegram_webhook_isle,
        webhook_secret=TELEGRAM_WEBHOOK_SECRET,
        # Denetim B-4: /health botun canlılığını da raporlasın (heartbeat yaşı).
        health_provider=_saglik_ozeti,
    )
    # MCP, ana tarama preload'undan ÖNCE başlar. Public health önce portu rezerve
    # eder; MCP_IC_PORT == PORT yanlışlığında bile bot/health kapanmaz.
    # Smoke modunda ise MCP dahil hiçbir arka plan servisi açılmaz.
    mcp_yonetimi_baslatildi = False
    if (os.getenv("BOT_HEALTH_SMOKE_ONLY") != "1" and config.mcp_enabled()
            and not _shutdown_requested):
        try:
            from bot.mcp_server import start_mcp_server

            mcp_yonetimi_baslatildi = True
            if not start_mcp_server():
                logger.warning(
                    "MCP iç sunucusu henüz hazır değil; denetçi retry edecek")
        except Exception as exc:  # noqa: BLE001 - MCP bot açılışını durdurmaz
            logger.warning("MCP başlatma denemesi hatası: %s", type(exc).__name__)
    if os.getenv("BOT_HEALTH_SMOKE_ONLY") == "1":
        # CI liveness dumanı (Render parity): yalnız HTTP sunucusu ayakta kalsın.
        # Notifier kurulmaz, Telegram/Supabase'e istek gitmez, Yahoo fetch ve ana
        # tarama döngüsü BAŞLAMAZ — CI'nın dışa bağımlı olmadan gerçek entrypoint'ı
        # denemesi için tek güvenlik kapısı budur.
        logger.info("Health smoke mode: provider and command loops disabled")
        try:
            while not _shutdown_requested:
                time.sleep(0.25)
        finally:
            try:
                from research.replay_egitim import havuz_kapat

                havuz_kapat()
            except Exception as _replay_stop_err:  # noqa: BLE001
                logger.debug("Replay havuzu kapanış hatası: %s", type(_replay_stop_err).__name__)
            if _health_server_ref is not None:
                _health_server_ref.shutdown()
                _health_server_ref.server_close()
    else:
        try:
            main_loop()
        finally:
            # Açılış ortasında beklenmeyen bir istisna olursa yarım kalmış
            # arka plan iş parçacıkları ve webhook işlemcisi sessizce kapatılır.
            _startup_ready = False
            _telegram_update_processor_ref = None
            for _ref_ad in ("_telegram_listener_ref", "_kap_runner_ref"):
                _ref = globals().get(_ref_ad)
                if _ref is not None:
                    try:
                        _ref.stop()
                    except Exception as _stop_err:  # noqa: BLE001
                        logger.debug("%s kapanış hatası: %s", _ref_ad, type(_stop_err).__name__)
                    globals()[_ref_ad] = None
            if mcp_yonetimi_baslatildi:
                try:
                    from bot.mcp_server import stop_mcp_server

                    stop_mcp_server()
                except Exception as _mcp_stop_err:  # noqa: BLE001
                    logger.debug("MCP kapanış hatası: %s", type(_mcp_stop_err).__name__)
            try:
                from research.replay_egitim import havuz_kapat

                havuz_kapat()
            except Exception as _replay_stop_err:  # noqa: BLE001
                logger.debug("Replay havuzu kapanış hatası: %s", type(_replay_stop_err).__name__)
            if _health_server_ref is not None:
                _health_server_ref.shutdown()
                _health_server_ref.server_close()
