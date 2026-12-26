#!/usr/bin/env python3
"""Kurulum doktoru — Render + Supabase + Telegram zincirini tek komutla doğrular.

Kullanım (yerelde, telefondan Termux'ta veya Render Shell'de):

    python deploy_check.py
    python deploy_check.py --url https://formation-bot-xxxx.onrender.com
    python deploy_check.py --url https://formation-bot-xxxx.onrender.com --test-endpoint
    python deploy_check.py --env-file .env --send-test-message
    python deploy_check.py --skip-network          # sadece dosya/env kontrolü

Ne yapar:
  1. Repo tarafı: .python-version (Render 3.12 sabiti), requirements pinleri,
     .github/workflows/keepalive.yml varlığı, yerel bot_data önbelleği.
  2. Env: TELEGRAM_BOT_TOKEN + (TELEGRAM_CHAT_ID veya public hedef) ve TV/Yahoo
     yedek bayrakları tanımlı mı? Değerleri ASLA yazdırmaz. Public-only kurulumda
     DM chat_id boş olabilir; grup/kanal yayını yine çalışır.
  3. Supabase varsa: tablo okunabiliyor mu? Yalnız GET yapılır; yazma testi ve
     güncellenmeyen uzak heartbeat üzerinden canlılık kontrolü yapılmaz.
  4. Telegram: getMe ile token; istenirse gerçek test mesajı. Ardından
     getWebhookInfo ile KOMUT YOLU: webhook kayıtlı mı, teslim hatası
     (`last_error_message`) var mı, bekleyen güncelleme birikmiş mi? —
     "DM'den komut yazıyorum, cevap gelmiyor" sorusunun ilk bakılacak yeri.
  5. Render: https://<servis>.onrender.com/health ayakta mı? /test yalnız açık
     --test-endpoint (veya eski --test-key) isteğiyle denenir ve mesaj gönderir.
     Test anahtarı --test-endpoint için ortamdan/.env'den okunur.

Çıkış kodu 0 = kritik hata yok, 1 = en az bir HATA var (uyarılar kodu bozmaz).
Canlı modda (--url) token + (DM veya public hedef) eksikse HATA; yalnızca DM
chat_id eksik ama public hedef tanımlıysa public-only mod kabul edilir.
Opsiyonel Supabase env'i eksikliği uyarıdır.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from urllib.parse import urlsplit

from secrets_redaction import redact_sensitive_text
from reporting.grafik_ayar import GRAFIK_ACIK_DEGERLER, GRAFIK_KAPALI_DEGERLER, otomatik_grafik_acik

from operations.doctor import local as _doctor_local, graphics as _doctor_graphics
from operations.doctor.report import DoctorReport, OK, WARN, FAIL

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_API_WRAPPER_BASE_URL = "https://apiwrapper.onrender.com"

_rapor = DoctorReport()
_sayac = _rapor.counts


def _kisa(metin: str, sinir: int = 180, *secrets: str) -> str:
    """Sırları çıkardıktan sonra uzun hata metinlerini tek satıra indir."""
    guvenli = redact_sensitive_text(metin, *secrets)
    tek = " ".join(guvenli.split())
    return tek if len(tek) <= sinir else tek[: sinir - 1] + "…"


def _guvenli_url_kaynagi(url: str) -> str:
    """Log için yalnızca origin'i döndür; userinfo, path, query ve fragment yok."""
    try:
        parsed = urlsplit(str(url))
        host = parsed.hostname
        if not parsed.scheme or not host:
            return "[URL gizlendi]"
        host = f"[{host}]" if ":" in host and not host.startswith("[") else host
        try:
            port = parsed.port
        except ValueError:
            port = None
        if port is not None:
            host = f"{host}:{port}"
        return f"{parsed.scheme}://{host}"
    except (TypeError, ValueError):
        return "[URL gizlendi]"


def satir(seviye: str, baslik: str, detay: str = "") -> None:
    # Eski _sayac yeniden-ataması da aynı rapora bağlanır.
    _rapor.counts = _sayac
    _rapor.satir(seviye, baslik, detay)


def bolum(baslik: str) -> None:
    _rapor.bolum(baslik)


def _anahtari_temizle(deger) -> str:
    """Env değerlerindeki tırnak/boşluk kirliliğini temizle."""
    if deger is None:
        return ""
    s = str(deger).strip()
    while len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1].strip()
    return s.strip()


def _oku_env_dosyasi(yol: Path) -> dict:
    """Minimal .env okuyucu (python-dotenv bağımlılığı olmadan).

    Hiçbir değeri loglamaz; yalnızca sözlük döndürür.
    """
    veri: dict[str, str] = {}
    if not yol.exists():
        return veri
    for ham in yol.read_text(encoding="utf-8", errors="replace").splitlines():
        satir_ = ham.strip()
        if not satir_ or satir_.startswith("#") or "=" not in satir_:
            continue
        anahtar, _, deger = satir_.partition("=")
        veri[anahtar.strip()] = _anahtari_temizle(deger)
    return veri


def _ham_env_degeri(anahtar: str, dosya_env: dict) -> str:
    # python-dotenv override=False: süreçte tanımlı boş değer bile önceliklidir.
    return os.environ[anahtar] if anahtar in os.environ else dosya_env.get(anahtar, "")


def env_degeri(anahtar: str, dosya_env: dict) -> str:
    return _anahtari_temizle(_ham_env_degeri(anahtar, dosya_env))


def _supabase_etkin_anahtar(dosya_env: dict) -> str:
    # SupabaseStore.from_env ham anahtarlar arasında seçim yapıp sonra temizler.
    ham = (_ham_env_degeri("SUPABASE_SERVICE_ROLE_KEY", dosya_env)
           or _ham_env_degeri("SUPABASE_SECRET_KEY", dosya_env))
    return _anahtari_temizle(ham)


def _env_bool(deger, varsayilan: bool = False) -> bool:
    """Normalize environment booleans without treating an empty value as False."""
    ham = "" if deger is None else str(deger).strip().lower()
    if not ham:
        return bool(varsayilan)
    return ham not in {"0", "false", "no", "off", "kapali", "kapalı"}


def _supabase_yazma_alanlari(dosya_env: dict) -> list[tuple[str, str]]:
    """Yapılandırılmış dar yazıcılar; bağlantı/yazma başarısı burada doğrulanmaz."""
    def acik(ad: str, varsayilan: bool) -> bool:
        # config._env_bayrak ile aynı; tanımlı boş değer bayrağı kapatır.
        if ad not in os.environ and ad not in dosya_env:
            return varsayilan
        ham = _ham_env_degeri(ad, dosya_env)
        return str(ham).strip().lower() not in {
            "", "0", "false", "off", "no", "none", "hayir", "hayır", "kapali", "kapalı"}

    alanlar = []
    if acik("SUPABASE_DELIVERY_WRITES", False):
        alanlar.append(("teslim", "state:notification_delivery"))
    if acik("NOT_AKTIF", True) and acik("NOT_UZAK_YAZMA", True):
        alanlar.append(("not aynası", "state:beklenti_notlari"))
    if acik("SUPABASE_MARKET_COMMENTARY_WRITES", False):
        alanlar.append(("piyasa yorumu", "state:market_commentary:*"))
    return alanlar


def _jwt_rolu(anahtar: str) -> str:
    """JWT payload'ındaki 'role' alanını okur (imza doğrulaması yapmaz, sır yazmaz)."""
    k = _anahtari_temizle(anahtar)
    if k.count(".") != 2 or not k.startswith("eyJ"):
        return ""
    try:
        payload = k.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        veri = json.loads(base64.urlsafe_b64decode(payload).decode("utf-8", "replace"))
        return str(veri.get("role", ""))
    except Exception:  # noqa: BLE001 - çözülemeyen token sessizce geçilir
        return ""


def anahtar_turu(anahtar: str) -> str:
    """Supabase anahtar türünü değerini loglamadan döndür."""
    k = _anahtari_temizle(anahtar)
    if not k:
        return "boş"
    if k.startswith("sb_secret_"):
        return "yeni secret key (sb_secret_)"
    if k.startswith("sb_publishable_"):
        return "publishable key (sb_publishable_)"
    if k.startswith("eyJ") and k.count(".") == 2:
        rol = _jwt_rolu(k)
        if rol == "service_role":
            return "legacy JWT (service_role)"
        if rol == "anon":
            return "legacy JWT (anon)"
        if rol:
            return f"legacy JWT ({rol})"
        return "legacy JWT"
    if k.startswith("sb_"):
        return f"yeni anahtar ({k[:20]}...)"
    return "bilinmeyen format"


def supabase_basliklari(service_key: str) -> dict:
    """Supabase REST için doğru başlıkları üret.

    Yeni anahtarlar (sb_secret_, sb_publishable_) JWT değildir;
    Authorization: Bearer gönderilirse 401 Invalid JWT döner.
    Sadece apikey başlığı gönderilmeli. Legacy eyJ... JWT'lerde eski davranış
    (apikey + Bearer) korunmalı.
    """
    k = _anahtari_temizle(service_key)
    basliklar = {
        "apikey": k,
        "Accept": "application/json",
    }
    if k.startswith("sb_"):
        # Yeni anahtarlar apikey-only
        return basliklar
    if k.startswith("eyJ") and k.count(".") == 2:
        basliklar["Authorization"] = f"Bearer {k}"
        return basliklar
    # Bilinmeyen: apikey-only (güvenli)
    return basliklar


def kontrol_repo() -> None:
    """Repo ve çalışan interpreter uyumunu raporla."""
    context = sys.modules[__name__]
    _doctor_local.kontrol_repo(context)
    return _doctor_local.kontrol_python_ortami(context)


def kontrol_bagimlilik_guvenligi() -> None:
    """Uyum girişi; bağımlılıklar çağrı anında bu modülden çözülür."""
    return _doctor_local.kontrol_bagimlilik_guvenligi(sys.modules[__name__])


def kontrol_env(dosya_env: dict, canli_mod: bool = False) -> dict:
    bolum("2) ORTAM DEĞİŞKENLERİ (Render → Environment)")

    beklenti = [
        ("SUPABASE_URL", False, "İsteğe bağlı: Supabase → Settings → API → Project URL (sonda /rest/v1 OLMADAN)"),
        ("SUPABASE_SERVICE_ROLE_KEY", False, "İsteğe bağlı eski uzak cache/state okuması için service_role JWT veya sb_secret_... anahtarı"),
        ("SUPABASE_SECRET_KEY", False, "SERVICE_ROLE_KEY boşsa kullanılabilen alternatif Supabase secret anahtarı"),
        ("TELEGRAM_BOT_TOKEN", True, "@BotFather → /newbot → 'Use this token'"),
        # DM hedefi artık koşullu zorunlu: public hedef varsa public-only kurulum
        # geçerlidir. Aşağıda token + hedef birlikte doğrulanır; burada opsiyonel
        # raporlanır ki public-only deploy yanlışlıkla FAIL almasın.
        ("TELEGRAM_CHAT_ID", False, "@userinfobot'un verdiği Id (DM + komutlar; public-only kurulumda boş olabilir)"),
        ("TELEGRAM_GROUP_ID", False, "PUBLIC GRUP/kanal hedefi (@FormationBot1 veya -100…): yayın burada açılır"),
        ("TELEGRAM_CHANNEL_ID", False, "Eski public kanal değişkeni; TELEGRAM_GROUP_ID boşsa yedek olarak okunur"),
        ("TELEGRAM_WEBHOOK_SECRET", False, "İsteğe bağlı sabit webhook secret'ı; boşsa Render Web Service otomatik üretir"),
        ("TELEGRAM_WEBHOOK_AUTO", False, "Render Web Service'te varsayılan 1: secret otomatik üretilir; 0 = polling'e dön"),
        ("RENDER_EXTERNAL_URL", False, "Render otomatik verir (webhook adresi buradan üretilir); render.yaml'de tanımlıdır"),
        ("PORT", False, "Render Web Service otomatik verir; /health ve /webhook bu portu dinler"),
        ("TZ", False, "Render'da Europe/Istanbul; log damgaları ve günlük kota sıfırlaması"),
        ("DATA_DIR", False, "Canlı veri/kuyruk dizini; Render'da varsayılan /tmp/formation-bot-data geçicidir"),
        ("LOG_DIR", False, "Sunucu log dizini; yazılamazsa LOCAL_LOG_DIR'e düşer"),
        ("LOCAL_LOG_DIR", False, "LOG_DIR yazılamazsa kullanılan yerel log yedeği"),
        ("BOT_PROFILE", False, "Dengeli / Hassas / Seçici"),
        ("TELEGRAM_TEST_KEY", False, "İsteğe bağlı: /test ucunu açar (telefondan Telegram testi)"),
        ("SUPABASE_STORE_PREFIX", False, "Varsayılan formation-bot: ; aynı tabloyu paylaşan 2. kopya için değiştirin"),
        ("SUPABASE_DELIVERY_WRITES", False, "Varsayılan 0: teslim yedeği kapalı; 1 = yalnız state:notification_delivery yedeğine izin"),
        ("BOT_INSTANCE_ID", False, "Varsayılan hostname:pid; salt okunur modda uzak çoklu örnek tespiti kapalıdır"),
        ("PUBLIC_COMMANDS_ENABLED", False, "Public GRUP komutları (varsayılan 1 = açık): yalnız grup YÖNETİCİLERİ okuma komutlarını çalıştırır"),
        ("PUBLIC_COMMAND_CHATS", False, "Boş = TELEGRAM_GROUP_ID; virgülle çok sohbet (-100…,@grup_adi)"),
        ("PUBLIC_COMMAND_EXTRA", False, "Public'te kapalı komutları aç (örn. tara). Boş = yalnız okuma listesi"),
        ("PUBLIC_COMMAND_ADMIN_CACHE_SN", False, "getChatMember sonucu önbelleği (varsayılan 300 sn; 0 = kapalı)"),
        ("TELEGRAM_GRAFIK", False, ("İsteğe bağlı: 'alarm' uygun DM/public alarmlarına kare ekler; "
                                     "'yok' otomatik kareleri kapatır, /grafik bağımsızdır")),
        ("TELEGRAM_GRAFIK_ADET", False, "DM için üst sınır 1-4 (varsayılan 4); public normal olayda en fazla 2, geçersizleşmede 1"),
        ("GRAFIK_MUM_MAKS", False, "İsteğe bağlı: kadraj tavanı — kaç mum çizilsin "
                                   "(varsayılan TF matrisi: 1s 80 · 2s 74 · 4s 68 · 1g 62)"),
        ("GRAFIK_OLAY_MAKS", False, "İsteğe bağlı: kareye çizilen onaylı BOS/CHoCH sayısı (varsayılan 6)"),
        ("NIGHTLY_CANDLE_REFRESH_HOUR", False, "Gece Supabase-kayıtsız mum temizliği saati (varsayılan 2 -> 02:00 TSİ)"),
        ("STABIL_GERI_ALIM_ALARM", False, "Ayrı 4S Stabil güçlü geri alım alarmları (varsayılan 1 = açık)"),
        ("YENI_DOMAIN_ALARM", False, "Ayrı yeni domain alarm kanalı (varsayılan 0 = kapalı; klasik düzen)"),
        ("YENI_DOMAIN_ALARM_POLITIKA", False, "Yeni domain alarm politikası (P0/P4/P6; varsayılan P6)"),
        ("AI_YORUM_MAX_BEKLEME_SN", False, "Manuel /ai analizinde sağlayıcı başına üst bekleme sn (0 = 420 sn)"),
        ("AI_ITIRAZ", False, "Manuel /ai v3 analizinde '⚖️ En güçlü itiraz' bölümü (varsayılan 1; en fazla 2 cümle)"),
        ("AI_WRAPPER_BASE_URL", False, "Varsayılan fixed ApiWrapper URL'si kod/Render'da; yalnız local/staging override"),
        ("AI_WRAPPER_API_KEY", False, "ApiWrapper Bearer anahtarı (yalnız sunucu ortamında)"),
        ("AI_WRAPPER_PROTOCOL", False, "ask varsayılanı (/v1/ask SSE); chat yalnız eski uyumluluk için"),
        ("AI_WRAPPER_MODEL", False, "Varsayılan fleet; yalnız public sanal model alias'ları"),
        ("AI_TECHNICAL_TASK_MODEL", False, "Teknik analiz model profili (varsayılan deep; sohbetten bağımsız)"),
        ("AI_MARKET_TASK_MODEL", False, "Piyasa sentezi model profili (varsayılan deep)"),
        ("AI_WRAPPER_COOLDOWN_SN", False, "ApiWrapper hata sonrası soğuma süresi, saniye (varsayılan 600)"),
        ("MARKET_COMMENTARY_ENABLED", False, "Günlük/haftalık DM piyasa yorumu (varsayılan 1)"),
        ("MARKET_COMMENTARY_TIME", False, "Piyasa yorumu saati (varsayılan 20:20 TSİ)"),
        ("SUPABASE_MARKET_COMMENTARY_WRITES", False, "Varsayılan 0; 1 yalnız state:market_commentary:* rapor yedeği"),
        ("GEMINI_API_KEY_1", False, "1. ücretsiz Gemini yedek anahtarı (varsayılan model: gemini-2.5-flash)"),
        ("GEMINI_API_KEY_2", False, "2. ücretsiz Gemini yedek anahtarı (varsayılan model: gemini-2.5-flash)"),
        ("GEMINI_MODEL", False, "İsteğe bağlı Gemini model adı (varsayılan: gemini-2.5-flash)"),
        ("KAP_BAGLAM_AKTIF", False, "KAP arka plan SQLite WAL toplayıcısı (varsayılan 1 = açık)"),
        ("KAP_ARSIV_YOLU", False, "İsteğe bağlı KAP SQLite arşiv yolu (boş = DATA_DIR/kap_arsiv.sqlite)"),
        ("KAP_TARAMA_ARALIK_SN", False, "KAP tarama aralığı, saniye (varsayılan 180)"),
        ("KAP_MAX_YAS_GUN", False, "Alarm anında kabul edilecek azami KAP bildirim yaşı, gün (varsayılan 7)"),
        ("KAP_WARMUP_ACILISTA", False, "Açılışta boş KAP arşivini son 7 günle doldur (varsayılan 1 = açık)"),
        ("MCP_TOKEN", False, "Dış MCP kapısı (/mcp); tanımsızsa kapı kapalı"),
        ("MCP_ACTIONS_ENABLED", False, "MCP işlemlerini ayrı opt-in ile açar (varsayılan 0; 1 = okuma+işlem)"),
        ("MCP_IC_PORT", False, "MCP iç sunucu localhost portu (varsayılan 18765)"),
        # --- Yahoo birincil / TV reaktif yedek (üretim zinciri) ---------------
        ("TV_YEDEK_AKTIF", False, "Yahoo boş/geçersiz dönerse tvDatafeed yedeği (varsayılan 1; 0 = Yahoo-only)"),
        ("TV_GERCEK_4S_AKTIF", False, "TV yedeği devredeyken gerçek 4s barları kullan (varsayılan 1)"),
        ("TV_EXCHANGE", False, "TradingView borsa kodu (varsayılan BIST)"),
        ("TV_BAR_SAYISI", False, "TV geçmiş bar sayısı (varsayılan 500; kısa 5d/1d çekimde küçülür)"),
        ("TV_ZAMAN_ASIMI_SN", False, "Tek TV/WS çağrısı üst sınırı, saniye (varsayılan 25)"),
        # --- Beklenti notu + haftalık karne ekleri (2026-12-03) ---------------
        ("NOT_AKTIF", False, "Beklenti notu /not komutları (varsayılan 1 = açık)"),
        ("NOT_AI", False, "Not giriş özeti ve sonuç kararı için AI (varsayılan 1)"),
        ("NOT_AI_TOPLAM_SN", False, "Not AI çağrısı toplam bekleme, saniye (varsayılan 45)"),
        ("NOT_AI_SAGLAYICI_SN", False, "Not AI çağrısı sağlayıcı başına bekleme, saniye (varsayılan 30)"),
        ("NOT_MAKS_ACIK", False, "Aynı anda açık not üst sınırı (varsayılan 10)"),
        ("NOT_VARSAYILAN_UFUK_GUN", False, "Süre verilmezse varsayılan ufuk, işlem günü (varsayılan 3)"),
        ("NOT_UZAK_YAZMA", False, "Varsayılan 1: YALNIZ state:beklenti_notlari anahtarını yazan dar ayna"),
        ("SICIL_AKTIF", False, "Haftalık karne 'sonra ne oldu' kırılım sicili (varsayılan 1)"),
        ("HAFTALIK_DERS_AI", False, "Haftalık karne AI ders cümlesi (varsayılan 1)"),
        ("GENISLIK_AKTIF", False, "Piyasa genişliği satırı, /genislik ve /bolgeler komutları (varsayılan 1)"),
        # --- Kısa (sakin) özet mesajları + komut menüsü eşitlemesi -----------
        ("OZET_SAKIN", False, "18:45 ve 20:00 DM mesajları kısa biçimde (varsayılan 1; 0 = eski uzun biçim)"),
        ("OZET_SAKIN_MADDE", False, "Sakin özette bölüm başına madde sınırı (varsayılan 3)"),
        ("OZET_SAKIN_ADAY", False, "Gün sonu kısa mesajında listelenen aday sayısı (varsayılan 5)"),
        ("TELEGRAM_KOMUT_MENUSU_OTO", False, "Açılışta komut menülerini ve menü düğmesini eşitler (varsayılan 1)"),
    ]

    degerler = {}
    for anahtar, zorunlu, aciklama in beklenti:
        deger = env_degeri(anahtar, dosya_env)
        degerler[anahtar] = deger
        if deger:
            satir(OK, f"{anahtar} tanımlı ({len(deger)} karakter)")
        elif zorunlu:
            seviye = FAIL if canli_mod else WARN
            satir(seviye, f"{anahtar} tanımlı değil", aciklama)
        else:
            satir(OK, f"{anahtar} tanımlı değil (opsiyonel)", aciklama)

    # Şalter yorumu çalışan kodla ortaktır; kapalıyken grafik katmanı yüklenmez.
    grafik_anahtari = (degerler.get("TELEGRAM_GRAFIK") or "").strip().lower()
    if grafik_anahtari not in GRAFIK_ACIK_DEGERLER | GRAFIK_KAPALI_DEGERLER:
        satir(WARN, "TELEGRAM_GRAFIK değeri tanınmıyor",
              "Geriye uyumluluk için açık sayılır; belirsizliği önlemek üzere alarm veya yok kullanın.")
    if otomatik_grafik_acik(grafik_anahtari):
        try:
            import matplotlib  # noqa: F401
            import grafik  # noqa: F401
            satir(OK, "Otomatik alarm grafikleri açık",
                  "Uygun DM/public olaylarında kare üretilebilir; /grafik ayrıca çalışır.")
        except Exception as hata:  # noqa: BLE001
            satir(FAIL, "TELEGRAM_GRAFIK tanımlı ama grafik katmanı çalışmıyor",
                  f"{type(hata).__name__}: "
                  f"{_kisa(hata, 120, degerler.get('TELEGRAM_BOT_TOKEN', ''), degerler.get('TELEGRAM_CHAT_ID', ''))} — "
                  "`bash scripts/install_deploy_dependencies.sh` sonra botu yeniden başlatın.")
    else:
        satir(OK, "Otomatik alarm grafikleri kapalı", "/grafik komutu bu şalterden bağımsızdır.")
    yeni_domain_ham = (degerler.get("YENI_DOMAIN_ALARM") or "").strip().lower()
    if yeni_domain_ham in {"1", "true", "yes", "on", "acik", "açık", "evet"}:
        satir(WARN, "YENI_DOMAIN_ALARM ortamda AÇIK",
              "Klasik formasyon + Stabil düzeni için ortam değişkenini 0 yapın veya kaldırın.")
    elif yeni_domain_ham and yeni_domain_ham not in {"0", "false", "no", "off", "kapali", "kapalı", "hayir", "hayır"}:
        satir(WARN, f"YENI_DOMAIN_ALARM değeri tanınmıyor ({yeni_domain_ham})",
              "Belirsizliği önlemek için 0 veya 1 kullanın.")
    politika_ham = (degerler.get("YENI_DOMAIN_ALARM_POLITIKA") or "").strip().upper()
    if politika_ham and politika_ham not in {"P0", "P4", "P6"}:
        satir(WARN, f"YENI_DOMAIN_ALARM_POLITIKA tanınmıyor ({politika_ham})",
              "Desteklenen canlı politikalar: P0, P4, P6 (varsayılan P6).")
    def _temiz(v: str) -> str:
        s = (v or "").strip()
        while len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
            s = s[1:-1].strip()
        return s.strip()

    wrapper_url_override = _temiz(degerler.get("AI_WRAPPER_BASE_URL") or "")
    wrapper_url = wrapper_url_override or DEFAULT_API_WRAPPER_BASE_URL
    wrapper_key = _temiz(degerler.get("AI_WRAPPER_API_KEY") or "")
    gem1 = _temiz(degerler.get("GEMINI_API_KEY_1") or degerler.get("GEMINI_API_KEY") or "")
    gem2 = _temiz(degerler.get("GEMINI_API_KEY_2") or "")
    if wrapper_url_override and wrapper_url_override != DEFAULT_API_WRAPPER_BASE_URL and not wrapper_key:
        satir(WARN, "AI_WRAPPER_BASE_URL override tanımlı ama AI_WRAPPER_API_KEY eksik",
              "URL public fixed default'tan farklı; ApiWrapper kullanımı için anahtar gerekir.")
    if wrapper_url and not wrapper_url.startswith(("http://", "https://")):
        satir(WARN, "AI_WRAPPER_BASE_URL geçerli bir http(s) adresi değil",
              f"Production varsayılanı: {DEFAULT_API_WRAPPER_BASE_URL}.")
    wrapper_protocol = _temiz(degerler.get("AI_WRAPPER_PROTOCOL") or "ask").lower() or "ask"
    if wrapper_protocol not in {"ask", "chat"}:
        satir(WARN, "AI_WRAPPER_PROTOCOL tanınmıyor",
              "Varsayılan/değer olarak ask veya geçiş modu chat kullanın.")
    try:
        from ai_prompt.client import _validate_api_wrapper_model
    except ImportError:
        _validate_api_wrapper_model = None
        satir(WARN, "AI model doğrulaması yapılamadı", "Önce canlı bağımlılıkları kurun.")
    if _validate_api_wrapper_model is not None:
        for model_key, default in (("AI_WRAPPER_MODEL", "fleet"),
                                   ("AI_TECHNICAL_TASK_MODEL", "deep"),
                                   ("AI_MARKET_TASK_MODEL", "deep")):
            try:
                _validate_api_wrapper_model(_temiz(degerler.get(model_key) or default))
            except ValueError:
                satir(WARN, f"{model_key} desteklenen sanal model değil",
                      "Desteklenenler: fleet, web, fast, deep, code, vision ve belgelenmiş takma adları.")
    if wrapper_protocol == "ask":
        satir(OK, "AI görev modelleri: teknik ve piyasa sentezi",
              "Varsayılan deep; AI_WRAPPER_MODEL ayrı olarak genel sohbet varsayılanıdır.")
    tanimli_saglayicilar = []
    if wrapper_url and wrapper_key and wrapper_url.startswith(("http://", "https://")):
        tanimli_saglayicilar.append("ApiWrapper")
    if gem1:
        tanimli_saglayicilar.append("Gemini#1")
    if gem2:
        tanimli_saglayicilar.append("Gemini#2")
    if tanimli_saglayicilar:
        satir(OK, f"AI zinciri hazır (/ai, /sohbet, /haber, /piyasa komutları): {' -> '.join(tanimli_saglayicilar)}",
              "Alarm kartları AI ile üretilmez; alarmlar her durumda düz teknik kart olarak gider.")
    else:
        satir(WARN, "Hiçbir AI sağlayıcı anahtarı tanımlı değil",
              "AI_WRAPPER_API_KEY veya GEMINI_API_KEY_1/2 eklenene kadar /ai, /sohbet, /haber ve /piyasa çalışmaz; alarmlar etkilenmez.")
    commentary_enabled = (degerler.get("MARKET_COMMENTARY_ENABLED") or "1").strip().lower()
    commentary_active = commentary_enabled not in {"0", "false", "no", "off", "kapali", "kapalı", "hayir", "hayır"}
    if commentary_active and not wrapper_key:
        satir(WARN, "Günlük web modeli için AI_WRAPPER_API_KEY eksik",
              "Yeni günlük rapor atlanır; haftalık sentez yalnız arşivden üretilebilir. "
              "Anahtarın ApiWrapper chat/completions yetkisi olmalıdır.")
    elif commentary_active:
        satir(OK, "Web isteği için ApiWrapper anahtarı tanımlı",
              "Chat yetkisi, web sağlayıcısı, aramanın gerçekleşmesi ve kaynaklar burada doğrulanmadı.")
    kap_ham = (degerler.get("KAP_BAGLAM_AKTIF") or "1").strip().lower()
    if kap_ham in {"1", "true", "yes", "on", "acik", "açık", "evet"}:
        try:
            import httpx  # noqa: F401
            import kap  # noqa: F401
            satir(OK, "KAP_BAGLAM_AKTIF açık ve kap/httpx modülleri hazır")
        except Exception as kap_hata:  # noqa: BLE001
            satir(FAIL, "KAP_BAGLAM_AKTIF açık ama kap/httpx yüklenemedi",
                  f"{type(kap_hata).__name__}: {kap_hata} — `bash scripts/install_deploy_dependencies.sh` çalıştırın.")
    elif kap_ham and kap_ham not in {"0", "false", "no", "off", "kapali", "kapalı", "hayir", "hayır"}:
        satir(WARN, f"KAP_BAGLAM_AKTIF değeri tanınmıyor ({kap_ham})",
              "Belirsizliği önlemek için 0 veya 1 kullanın.")
    # --- Dış MCP (okuma + ayrı opt-in işlemler; token yoksa kapı kapalı) -----
    mcp_islem = str(degerler.get("MCP_ACTIONS_ENABLED") or "0").strip().lower()
    if mcp_islem not in {"", "0", "1", "true", "false", "on", "off", "yes", "no"}:
        satir(WARN, f"MCP_ACTIONS_ENABLED değeri tanınmıyor ({mcp_islem})",
              "0/1 kullanın; tanınmayan değer fail-closed sayılır.")
    if (degerler.get("MCP_TOKEN") or "").strip():
        mod = "okuma+işlem" if mcp_islem in {"1", "true", "on", "yes"} else "salt-okuma"
        satir(OK, f"MCP {mod} kapısı tanımlı (/mcp, Bearer token gerekli)",
              "Token uzunluğu/güvenliği ve ajan erişimi burada doğrulanmaz; "
              "işlemler ayrıca MCP_ACTIONS_ENABLED=1 ister; kılavuz: "
              "docs/mimari/MCP_KULLANIMI.md.")
    else:
        satir(OK, "MCP_TOKEN tanımlı değil (opsiyonel)",
              "/mcp yolu kapalı kalır; alarmlar ve komutlar etkilenmez.")
    # --- DM kimliği görsel kapısı (2026-10-22) -----------------------------
    # DM grafik yolu pozitif tamsayı sohbet ister; public grafik ve grup /grafik
    # ayrı hedef/yetki kapıları kullanır. Bu kontrol public teslimini kanıtlamaz.
    dm_hedef = (degerler.get("TELEGRAM_CHAT_ID") or "").strip()
    public_hedef = ((degerler.get("TELEGRAM_GROUP_ID") or "").strip()
                    or (env_degeri("TELEGRAM_CHANNEL_ID", dosya_env) or "").strip())
    if dm_hedef:
        try:
            dm_pozitif = int(dm_hedef) > 0
        except (TypeError, ValueError):
            dm_pozitif = False
        if dm_pozitif:
            satir(OK, "TELEGRAM_CHAT_ID pozitif tamsayı (DM görsel kimliği uygun)",
                  "Bu yalnız biçim kontrolüdür; Telegram izinlerini ve teslimi ayrıca doğrulayın.")
        else:
            satir(WARN, "TELEGRAM_CHAT_ID pozitif tamsayı değil",
                  "Metin gidebilir ama DM GÖRSELLER gönderilmez (DM kapısı pozitif "
                  "tamsayı ister); public yol ayrıdır. @userinfobot'un verdiği sayıyı kullanın.")
        if public_hedef and dm_hedef == public_hedef:
            satir(FAIL, "TELEGRAM_CHAT_ID ile public hedef AYNI",
                  "Aynı sohbet hem DM hem grup olamaz; görseller DM kapısından "
                  "reddedilir ve alarm iki kez düşer. Grup için TELEGRAM_GROUP_ID'yi "
                  "-100… kimliğiyle ayrı tanımlayın.")
    # Token + en az BİR teslim hedefi gerekir. Public-only modda yalnızca
    # TELEGRAM_GROUP_ID/CHANNEL_ID geçerlidir; DM chat_id boşken doktor FAIL
    # basmamalı. `notifier.enabled` yalnızca DM kapısını açar, public yayın
    # `public_enabled` ile ayrıdır.
    if not degerler.get("TELEGRAM_BOT_TOKEN"):
        satir(FAIL if canli_mod else WARN, "Telegram token eksik",
              "TELEGRAM_BOT_TOKEN olmadan ne DM ne public mesaj gönderilir.")
    if not dm_hedef and not public_hedef:
        satir(FAIL if canli_mod else WARN, "Telegram teslim hedefi yok",
              "TELEGRAM_CHAT_ID (DM) veya TELEGRAM_GROUP_ID/TELEGRAM_CHANNEL_ID "
              "(public) tanımlayın; hedefsiz bot hiç mesaj göndermez.")
    elif not dm_hedef:
        satir(OK, "Public-only Telegram kurulumu",
              "DM/comut hedefi yok; grup/kanal yayını ve public komutları "
              "TELEGRAM_GROUP_ID/TELEGRAM_CHANNEL_ID ile çalışır.")
    supabase_anahtar = _supabase_etkin_anahtar(dosya_env)
    supabase_var = bool(degerler.get("SUPABASE_URL") and supabase_anahtar)
    if not supabase_var:
        satir(WARN, "Supabase kapalı olacak",
              "Analiz yine çalışır; eski uzak kayıtlar okunamaz.")
    # Salt okunur uyarı yalnızca uzak store tanımlıysa anlamlıdır. Supabase
    # hiç yoksa aynı risk zaten yukarıdaki uyarıda bildirildi; iki kez basılmaz.
    if supabase_var:
        alanlar = _supabase_yazma_alanlari(dosya_env)
        if alanlar:
            satir(WARN, "Supabase dar yazma ayarları açık",
                  "Etkin yazma alanları: " + ", ".join(alan for _, alan in alanlar) + ". "
                  "Bu yalnız ayardır; bağlantı ve yazma başarısı doğrulanmadı. Genel durum, "
                  "önbellek ve karne yerel kalır; uzak çoklu örnek tespiti kapalıdır.")
        else:
            satir(WARN, "Yeni durum Supabase'e yedeklenmez",
                  "Bot salt okunur çalışır; geçici DATA_DIR silinirse yeni önbellek, karne, "
                  "beklenti notları ve bildirim durumu kaybolabilir. "
                  "Teslim, not ve piyasa yorumları için ayrı dar yazma ayarları vardır; "
                  "uzak çoklu örnek tespiti yine kapalıdır.")
    anahtar = supabase_anahtar
    anahtar_adi = ("SUPABASE_SERVICE_ROLE_KEY" if _ham_env_degeri("SUPABASE_SERVICE_ROLE_KEY", dosya_env)
                   else "SUPABASE_SECRET_KEY")
    rol = _jwt_rolu(anahtar)
    tur = anahtar_turu(anahtar) if anahtar else ""
    if anahtar.startswith("sb_publishable_"):
        satir(WARN, f"{anahtar_adi} 'publishable' anahtar ({tur})",
              "RLS açıkken bu anahtar 401/403 alır; service_role JWT veya 'sb_secret_...' kullanın.")
    elif rol == "anon":
        satir(WARN, f"{anahtar_adi} 'anon' rolünde ({tur})",
              "service_role JWT veya 'sb_secret_...' kullanın; anon anahtar tabloya yazamaz.")
    elif rol == "service_role":
        satir(OK, f"Supabase anahtarı service_role rolünde ({tur})")
    elif anahtar.startswith("sb_secret_"):
        satir(OK, f"Supabase anahtarı yeni secret key ({tur})")
    elif anahtar:
        satir(OK, f"Supabase anahtar türü: {tur}")
    return degerler


def store_onek(deger: str = "") -> str:
    """SUPABASE_STORE_PREFIX'i normalize eder (uygulamayla aynı kural).

    Boş -> "formation-bot:" (uygulama varsayılanı); off/none/yok/0 -> öneksiz.
    """
    ham = (deger or "").strip()
    if not ham:
        return "formation-bot:"
    if ham.lower() in ("off", "none", "yok", "0"):
        return ""
    return ham


def heartbeat_seviyesi(yas_sn):
    """Heartbeat yaşına göre (seviye, başlık, detay) döner; None = bilinmiyor.

    Eşikler: <3 sa taze · <72 sa uyarı (seans dışı/tatil normal) · >=72 sa bayat.
    """
    if yas_sn is None:
        return (WARN, "Heartbeat okunamadı",
                "state:heartbeat kaydı yok ya da bozuk: bot henüz hiç tarama yapmamış olabilir.")
    if yas_sn < 3 * 3600:
        return (OK, f"Heartbeat taze ({yas_sn / 60:.0f} dk)",
                "Bot canlı yazıyor; /health?strict=1 ile bu kontrol monitöre devredilebilir.")
    if yas_sn < 72 * 3600:
        return (WARN, f"Heartbeat {yas_sn / 3600:.1f} saat",
                "Seans dışı/tatil için normaldir; seans içinde 30 dk'yı geçerse bot tıkanmış olabilir.")
    return (FAIL, f"Heartbeat {yas_sn / 3600:.1f} saat (bayat)",
            "Bot 3 gündür heartbeat yazmıyor: Render loglarını ve son deploy olayını kontrol edin.")


def _heartbeat_kontrol(kok: str, basliklar: dict, onek: str) -> None:
    """Supabase'deki state:heartbeat kaydından botun canlı olup olmadığını raporlar."""
    try:
        import requests
    except ImportError:
        return
    anahtar = f"{onek}state:heartbeat"
    gizli = basliklar.get("apikey", "")
    try:
        r = requests.get(
            f"{kok}/rest/v1/bot_store",
            headers=basliklar,
            params={"select": "payload", "store_key": f"eq.{anahtar}", "limit": 1},
            timeout=12,
        )
    except Exception as exc:  # noqa: BLE001
        satir(WARN, "Heartbeat okunamadı", f"{type(exc).__name__}: {_kisa(exc, 180, gizli, kok)}")
        return
    if r.status_code != 200:
        satir(WARN, "Heartbeat okunamadı", f"HTTP {r.status_code}: {_kisa(r.text, 180, gizli, kok)}")
        return
    yas_sn = None
    try:
        satirlar = r.json()
        payload = (satirlar[0] or {}).get("payload") if satirlar else None
        ham = (payload or {}).get("last_scan") if isinstance(payload, dict) else None
        if ham:
            damga = datetime.fromisoformat(str(ham))
            if damga.tzinfo is None:
                damga = damga.replace(tzinfo=timezone.utc)
            yas_sn = max(0.0, (datetime.now(timezone.utc) - damga).total_seconds())
    except Exception:  # noqa: BLE001 - bozuk kayıt "bilinmiyor" sayılır
        yas_sn = None
    satir(*heartbeat_seviyesi(yas_sn))


def kontrol_supabase(url: str, anahtar: str, onek: str = None) -> None:
    bolum("3) SUPABASE")
    if not url or not anahtar:
        satir(WARN, "Atlandı", "SUPABASE_URL ve SUPABASE_SERVICE_ROLE_KEY veya SUPABASE_SECRET_KEY gerekli.")
        return

    try:
        import requests
    except ImportError:
        satir(WARN, "Atlandı", "requests kurulu değil (bash scripts/install_deploy_dependencies.sh).")
        return

    temiz = _anahtari_temizle(url).rstrip("/")
    if temiz.endswith("/rest/v1"):
        temiz = temiz[: -len("/rest/v1")]
        satir(WARN, "SUPABASE_URL sonunda /rest/v1 var",
              "Kod bunu temizliyor, ama doğrusu: https://<ref>.supabase.co")
    if not temiz.startswith("https://"):
        satir(WARN, "SUPABASE_URL https:// ile başlamıyor",
              f"Girilen kaynak: {_guvenli_url_kaynagi(temiz)}")

    basliklar = supabase_basliklari(anahtar)
    # Content-Type ve Prefer sadece yazma için, okuma için de ekleyelim zararsız
    basliklar_okuma = {**basliklar, "Accept": "application/json"}
    tur = anahtar_turu(anahtar)

    try:
        r = requests.get(
            f"{temiz}/rest/v1/bot_store",
            headers=basliklar_okuma,
            params={"select": "store_key", "limit": 1},
            timeout=12,
        )
    except Exception as exc:  # noqa: BLE001 - kullanıcıya tek satır özet yeter
        satir(FAIL, "Supabase'e ulaşılamadı",
              f"{type(exc).__name__}: {_kisa(exc, 180, anahtar, temiz)}")
        return

    if r.status_code == 200:
        satir(OK, f"Supabase bağlantısı OK ({tur})",
              f"{_guvenli_url_kaynagi(temiz)} · tablo: bot_store")
    elif r.status_code == 404:
        satir(FAIL, "Tablo yok (HTTP 404)",
              "Supabase → SQL Editor → New query → supabase_schema.sql içeriğini yapıştır → Run.")
    elif r.status_code in (401, 403):
        # Anahtar türü ipucu
        ipucu = ""
        if "sb_publishable_" in anahtar or tur.startswith("publishable"):
            ipucu = "Publishable anahtar (sb_publishable_) RLS açıkken yazamaz ve 401/403 döner. Doğrusu: sb_secret_... veya service_role JWT."
        elif tur.startswith("legacy JWT (anon)") or _jwt_rolu(anahtar) == "anon":
            ipucu = "Anon anahtar (anon rolü) tabloya yazamaz, 401/403 alır. Doğrusu: service_role JWT (eyJ... service_role) veya sb_secret_..."
        elif "Invalid JWT" in r.text or "invalid" in r.text.lower():
            ipucu = f"Anahtar türü {tur} için Bearer başlığı hatalı olabilir. sb_secret_/sb_publishable_ anahtarlarında sadece apikey gönderilmeli (kod bunu yapıyor). Anahtar iptal edilmiş veya yanlış kopyalanmış olabilir."
        else:
            ipucu = f"Anahtar türü: {tur}. service_role yerine anon/publishable girilmiş ya da anahtar iptal edilmiş. Doğrusu: Settings → API → service_role (veya Secret key sb_secret_...)."
        satir(FAIL, f"Anahtar reddedildi (HTTP {r.status_code}) [{tur}]",
              ipucu)
    elif r.status_code == 400:
        satir(FAIL, "İstek reddedildi (HTTP 400)",
              "URL biçimini kontrol edin: https://<ref>.supabase.co (sonda /rest/v1 olmadan).")
    else:
        satir(FAIL, f"Beklenmeyen yanıt (HTTP {r.status_code})",
              _kisa(r.text, 180, anahtar, temiz))
        return

    # Bot salt okunur modda; tanılama da Supabase'e test satırı yazmamalı.
    # Uzak heartbeat artık güncellenmez, dolayısıyla canlılık için /health kullanılır.
    if r.status_code == 200:
        satir(OK, "Supabase okuma kontrolü tamamlandı",
              "Ana store salt okunur. Yazma testi atlandı; canlılık için Render /health kullanın.")


def kontrol_telegram(token: str, chat_id: str, mesaj_gonder: bool,
                     public_hedef: str = "") -> None:
    bolum("4) TELEGRAM")
    if not token:
        satir(WARN, "Atlandı", "TELEGRAM_BOT_TOKEN yok (bot çalışır ama mesaj göndermez).")
        return

    try:
        import requests
    except ImportError:
        satir(WARN, "Atlandı", "requests kurulu değil.")
        return

    if ":" not in token:
        satir(FAIL, "Token biçimi hatalı", "'123456789:AA...' gibi iki nokta içermeli.")
        return

    try:
        r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=12)
    except Exception as exc:  # noqa: BLE001
        satir(FAIL, "Telegram'a ulaşılamadı",
              f"{type(exc).__name__}: {_kisa(exc, 180, token, chat_id)}")
        return

    if r.status_code == 200:
        try:
            govde = r.json()
        except ValueError:
            govde = None
        sonuc = govde.get("result") if isinstance(govde, dict) else None
        if not (isinstance(govde, dict) and govde.get("ok") is True
                and isinstance(sonuc, dict) and sonuc.get("id")):
            satir(FAIL, "getMe yanıtı geçersiz", _kisa(r.text, 160, token, chat_id))
            return
        kullanici = _kisa(sonuc.get("username", "?"), 100, token)
        satir(OK, f"Token geçerli (bot: @{kullanici})")
    elif r.status_code == 401:
        satir(FAIL, "Token reddedildi (HTTP 401)",
              "BotFather token'ının tamamını kopyalayın; sızdıysa /revoke ile yenileyin.")
        return
    else:
        satir(FAIL, f"getMe beklenmeyen yanıt (HTTP {r.status_code})",
              _kisa(r.text, 160, token, chat_id))
        return

    if not chat_id:
        if not public_hedef:
            satir(WARN, "chat_id ve public hedef yok",
                  "Telegram'a gönderim için TELEGRAM_CHAT_ID veya TELEGRAM_GROUP_ID şart.")
            return
        # Public-only kurulum: getMe doğrulandı, DM komut hedefi bilerek yok.
        satir(OK, "Public-only hedef: DM chat_id yok",
              "Grup/kanal yayını ayrı doğrulanır; public komutları PUBLIC_COMMANDS_ENABLED "
              "ve grup hedefiyle çalışır. Kişisel DM komutları isteniyorsa TELEGRAM_CHAT_ID ekleyin.")
    else:
        satir(OK, "DM hedefi tanımlı: /formasyonlar · /durum · /tara · /grafik · /ai · /yardim",
              "getMe ve hedefin varlığı komut yolunun veya mesaj tesliminin çalıştığını kanıtlamaz; "
              "yetkili sohbetten komut deneyin. Aynı token'ı ikinci bir kopya da dinlerse "
              "Telegram 409 Conflict verebilir.")
        if not chat_id.lstrip("-").isdigit():
            satir(WARN, "chat_id sayı değil", "Kendine mesaj için pozitif Id, grup için -100... ile başlar.")
        else:
            satir(OK, f"chat_id sayı biçiminde (uzunluk {len(chat_id)})")

    if not mesaj_gonder:
        satir(OK, "Gerçek mesaj gönderilmedi", "Denemek için: --send-test-message")
        return

    # DM hedefi yoksa test mesajını public hedefe gönder; aksi halde public-only
    # kurulumda --send-test-message sessizce hiçbir teslim sınamazdı.
    teslim_hedefi = chat_id or public_hedef
    metin = "✅ Formation-Bot kurulum kontrolü: bu mesajı görüyorsan Telegram tarafı tamam."
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": teslim_hedefi, "text": metin},
            timeout=15,
        )
    except Exception as exc:  # noqa: BLE001
        satir(FAIL, "Test mesajı gönderilemedi",
              f"{type(exc).__name__}: {_kisa(exc, 180, token, chat_id, public_hedef)}")
        return

    if r.status_code == 200:
        satir(OK, "Test mesajı gönderildi", "Telegram'ı açıp kontrol edin.")
    else:
        aciklama = _kisa(r.text, 200, token, chat_id, public_hedef)
        ipucu = ""
        if "chat not found" in aciklama:
            ipucu = " Kendi botunuza Telegram'da bir kez 'Start' yazın."
        elif "bot was blocked" in aciklama:
            ipucu = " Bot engellenmiş: sohbette Unblock yapın."
        satir(FAIL, f"sendMessage başarısız (HTTP {r.status_code})", aciklama + ipucu)


def _webhook_sir_gizle(metin: str) -> str:
    """`…/webhook/<sır>` geçen metinlerde sırrı maskeler.

    Telegram'ın `last_error_message` alanı kayıtlı adresi içerebilir; eski
    biçimde adresin son parçası sırdır ve ekrana/loglara düşmemelidir.
    """
    metin = str(metin or "")
    if "/webhook/" not in metin:
        return metin
    cikti: list = []
    kalan = metin
    while "/webhook/" in kalan:
        bas, _, kalan = kalan.partition("/webhook/")
        cikti.append(bas + "/webhook/")
        i = 0
        while i < len(kalan) and kalan[i] not in " \t\r\n\"'),;":
            i += 1
        if i > 0:
            cikti.append("***")
            kalan = kalan[i:]
    cikti.append(kalan)
    return "".join(cikti)


def _webhook_adres_gizle(url: str, token: str = "") -> str:
    """Kayıtlı adresin yalnız origin ve standart /webhook yolunu göster.

    Eski ya da başka bir uygulamanın kullandığı yolda/query'de bilinmeyen bir
    sır olabilir; yalnızca belirli anahtar adlarını maskelemek yeterli değildir.
    """
    adres = str(url or "").strip()
    kaynak = _guvenli_url_kaynagi(adres)
    if kaynak == "[URL gizlendi]":
        return kaynak
    try:
        parsed = urlsplit(adres)
        yol = parsed.path
        if yol and yol not in ("/", "/webhook", "/webhook/"):
            yol = "/[REDACTED]"
        sorgu = "?[REDACTED]" if parsed.query else ""
        parca = "#[REDACTED]" if parsed.fragment else ""
        return _kisa(kaynak + yol + sorgu + parca, 120, token)
    except (TypeError, ValueError):
        return "[URL gizlendi]"


def _direnc_dumanini_raporla(meta: dict, token: str = "", chat_id: str = "") -> None:
    """Uyum girişi; bağımlılıklar çağrı anında bu modülden çözülür."""
    return _doctor_graphics._direnc_dumanini_raporla(sys.modules[__name__], meta, token, chat_id)


def kontrol_grafik(token: str, chat_id: str, mesaj_gonder: bool, *,
                   hisse: str = "AKBNK", tf: str = "4h",
                   public_hedef: str = "") -> None:
    """Uyum girişi; bağımlılıklar çağrı anında bu modülden çözülür."""
    return _doctor_graphics.kontrol_grafik(sys.modules[__name__], token, chat_id, mesaj_gonder, hisse=hisse, tf=tf, public_hedef=public_hedef)


def _kontrol_grafik_uretim(token: str, chat_id: str, mesaj_gonder: bool,
                           hisse: str, tf: str, public_hedef: str, dizin: str) -> None:
    """Uyum girişi; bağımlılıklar çağrı anında bu modülden çözülür."""
    return _doctor_graphics._kontrol_grafik_uretim(sys.modules[__name__], token, chat_id, mesaj_gonder, hisse, tf, public_hedef, dizin)


def kontrol_telegram_yol(token: str, webhook_secret_tanimli: bool, *,
                         render_service: bool = False, webhook_auto: bool = False) -> None:
    """Komutların gerçekten hangi yoldan geldiğini Telegram tarafından doğrular.

    Telegram `getWebhookInfo` webhook kaydını ve teslim hatalarını gösterir.
    Render auto-webhook modunda secret her açılışta bellekte üretildiğinden bu
    makinedeki `.env` dosyasında bulunmayabilir; kesin çalışma modu `/health`
    içinden ayrıca okunur. Polling yerelde uygundur ama uyuyan Render Free
    Web Service Telegram'ın getUpdates bağlantısıyla uyandırılamaz.
    """
    if not token:
        return
    try:
        import requests
    except ImportError:
        return

    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/getWebhookInfo", timeout=12)
    except Exception as exc:  # noqa: BLE001
        satir(WARN, "Webhook durumu okunamadı", f"{type(exc).__name__}: {_kisa(exc, 180, token)}")
        return
    if getattr(r, "status_code", 0) != 200:
        satir(WARN, f"getWebhookInfo beklenmeyen yanıt (HTTP {getattr(r, 'status_code', '?')})",
              _kisa(getattr(r, "text", ""), 160, token))
        return
    try:
        bilgi = ((r.json() or {}).get("result") or {})
    except Exception:  # noqa: BLE001
        satir(WARN, "getWebhookInfo gövdesi çözümlenemedi", "")
        return

    url = (bilgi.get("url") or "").strip()
    bekleyen = bilgi.get("pending_update_count")
    son_hata = (bilgi.get("last_error_message") or "").strip()
    hata_zamani = bilgi.get("last_error_date")

    if url and not webhook_secret_tanimli and not (render_service and webhook_auto):
        satir(FAIL, "Webhook kayıtlı ama yapılandırılmış secret yok",
              "Bu dağıtım webhook modunda değilse getUpdates 409 Conflict alır ve komutlar "
              "çalışmaz. Secret'ı ekleyin veya mevcut kaydı temizleyin; canlı mod için `/health` → komut.mod'u doğrulayın. "
              f"Kayıtlı adres: {_webhook_adres_gizle(url, token)}")
    elif url and not webhook_secret_tanimli:
        satir(WARN, f"Webhook kayıtlı: {_webhook_adres_gizle(url, token)}",
              "Secret bu makinede görünmüyor; Render otomatik üretmiş olabilir. Gerçek işlem modunu "
              "/health → komut.mod ve komut.dinleyici_canli alanlarından doğrulayın.")
    elif url:
        satir(OK, f"Webhook kayıtlı: {_webhook_adres_gizle(url, token)}",
              "Yalnız Telegram kaydı doğrulandı; /health ve yetkili sohbetten komut yolunu da deneyin.")
    elif webhook_secret_tanimli:
        satir(WARN, "Webhook bekleniyor ama Telegram'da kayıtlı değil",
              "Bot açılışta setWebhook yapamamış (RENDER_EXTERNAL_URL/HTTPS?). Komutlar "
              "getUpdates yoklamasına düşebilir; canlı `/health` → komut.mod ve logları kontrol edin.")
    elif render_service and webhook_auto:
        satir(WARN, "Render otomatik webhook bekleniyor ama kayıtlı değil",
              "TELEGRAM_BOT_TOKEN, PORT ve RENDER_EXTERNAL_URL ile yeni sürümde webhook otomatik açılır. "
              "Eski commit çalışıyor olabilir veya setWebhook başarısızdır; Render logları ve `/health` → komut.mod'u kontrol edin.")
    elif render_service:
        satir(WARN, "Render'da komutlar polling (getUpdates) modunda",
              "TELEGRAM_WEBHOOK_AUTO=0 ve secret yok. Render Free uyursa polling servisi uyandıramaz; "
              "auto-webhook'u açın veya sürekli çalışan bir worker kullanın.")
    else:
        satir(OK, "Webhook yok; komutlar getUpdates yoklamasıyla gelir",
              "Yerel/systemd kullanımında beklenen mod. 15 dakikadan eski komutlar açılışta çalıştırılmaz.")

    if bekleyen:
        satir(WARN, f"Telegram'da bekleyen güncelleme: {_kisa(bekleyen, 40, token)}",
              "Bot bunları işlemiyor: servis uykuda/çökmüş ya da webhook adresi hatalı "
              "olabilir. /health → komut alanına ve Render loglarına bakın.")

    if son_hata:
        yas = None
        if hata_zamani:
            try:
                yas = max(0, int(time.time() - float(hata_zamani)))
            except (TypeError, ValueError):
                yas = None
        yas_metni = "" if yas is None else f" ({yas // 60} dk önce)"
        gizli_hata = _kisa(_webhook_sir_gizle(son_hata), 160, token, url)
        if yas is not None and yas > 3600:
            satir(WARN, f"Telegram webhook teslim hatası (eski){yas_metni}", gizli_hata)
        else:
            satir(FAIL, f"Telegram webhook teslim hatası{yas_metni}", gizli_hata)


def kontrol_komut_menusu(token: str, dm_chat_id: str = "") -> None:
    """Komut menülerini ve mesaj kutusu yanındaki menü düğmesini Telegram'dan okur.

    YAZMA YOK. "Menü düğmesi görünmüyor / komutlar listede yok" sorusunu tek
    komutla yanıtlar: tanım `acilis_metinleri.py`, yazan yol
    `telegram_komut_menusu.py` (açılışta otomatik ya da
    `python kanal_acilis.py --komutlar-uygula`).
    """
    if not token or ":" not in token:
        return
    try:
        import requests
    except ImportError:
        return
    try:
        import acilis_metinleri as metinler
        import telegram_komut_menusu as menuler
    except Exception as exc:  # noqa: BLE001
        satir(WARN, "Komut menüsü kontrolü atlandı", f"{type(exc).__name__}: {_kisa(exc, 180, token)}")
        return

    def _oku(method: str, **govde):
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/{method}",
                              json=govde or None, timeout=12)
        except Exception as exc:  # noqa: BLE001
            return None, f"{type(exc).__name__}: {_kisa(exc, 160, token)}"
        if getattr(r, "status_code", 0) != 200:
            return None, f"HTTP {getattr(r, 'status_code', '?')}: {_kisa(getattr(r, 'text', ''), 160, token)}"
        try:
            sonuc = (r.json() or {}).get("result")
        except Exception:  # noqa: BLE001
            return None, "gövde çözümlenemedi"
        return sonuc, ""

    adlar = {"varsayilan": "varsayılan", "grup_yoneticileri": "grup yöneticileri",
             "sahip_dm": "sahip DM"}
    varsayilan_liste = None
    for etiket, scope, ciftler in menuler.kapsam_listesi(dm_chat_id):
        istenen = menuler.komut_yukle(ciftler)
        sonuc, hata = _oku("getMyCommands", scope=scope)
        if hata:
            satir(WARN, f"Komut menüsü okunamadı ({adlar[etiket]})", hata)
            continue
        mevcut = menuler._normalize(sonuc)
        if etiket == "varsayilan":
            varsayilan_liste = mevcut
        if mevcut == istenen:
            satir(OK, f"Komut menüsü güncel ({adlar[etiket]}: {len(istenen)} komut)")
        elif not mevcut:
            satir(WARN, f"Komut menüsü boş ({adlar[etiket]})",
                  "Bot açılışta yazar (TELEGRAM_KOMUT_MENUSU_OTO=1); çalışan sürüm eskiyse "
                  "`python kanal_acilis.py --komutlar-uygula` ile yazın.")
        else:
            eksik = [k["command"] for k in istenen
                     if k["command"] not in {m.get("command") for m in mevcut}]
            satir(WARN, f"Komut menüsü tanımdan farklı ({adlar[etiket]}: {len(mevcut)}/{len(istenen)})",
                  f"Eksik: {', '.join(eksik[:8]) or '—'}. Açılış eşitlemesi ya da "
                  "`python kanal_acilis.py --komutlar-uygula` düzeltir.")

    sonuc, hata = _oku("getChatMenuButton")
    if hata:
        satir(WARN, "Menü düğmesi okunamadı", hata)
        return
    tur = (sonuc or {}).get("type") if isinstance(sonuc, dict) else None
    if tur == "commands":
        satir(OK, "Menü düğmesi: komut listesi (commands)")
    elif tur == "default" and varsayilan_liste:
        satir(OK, "Menü düğmesi: varsayılan (komut listesi yine açılır)",
              "Kararlı davranış için açık `commands` önerilir; açılış eşitlemesi yazar.")
    elif tur == "default":
        satir(WARN, "Menü düğmesi: varsayılan ama komut listesi boş",
              "Düğme boş açılır; `python kanal_acilis.py --komutlar-uygula` ile listeyi ve düğmeyi yazın.")
    elif tur == "web_app":
        satir(WARN, "Menü düğmesi: Mini App (web_app)",
              "Bu düğme komut listesini gizler. `commands` tipine çevirmek için açılış eşitlemesini "
              "bekleyin ya da `python kanal_acilis.py --komutlar-uygula` çalıştırın.")
    else:
        satir(WARN, "Menü düğmesi tipi beklenmedik", _kisa(str(sonuc), 120, token))


def kontrol_public_hedef(token: str, grup_id: str, chat_id: str = "",
                        public_komut_acik: bool = False) -> bool:
    """Kanal/grup hedefini doğrular: bot orada mı, yönetici mi, mesaj yazabilir mi?

    NEDEN: Public yayın DM'den bağımsız çalışır; hedef yanlışsa bot çalışır ama
    kanala hiçbir şey düşmez ve bunu ancak loglardan anlarsınız. Bu kontrol
    kurulumun en kritik adımını (yönetici + mesaj izni) tek komutla doğrular.
    Döner: hedef hazır mı (özet satırı için).
    """
    if not token:
        # Token yoksa Telegram bölümü zaten uyarı verdi.
        return False
    ready = False
    try:
        import requests
    except ImportError:
        return False
    if not grup_id:
        satir(WARN, "Public kanal hedefi yok (TELEGRAM_GROUP_ID)",
              "Grup/kanal yayını kapalı: yalnız DM çalışır. Hedefi tanımlayın ve botun üyeliğini kontrol edin.")
        return False
    from telegram_commands import telegram_sohbet_kimligi
    grup_id = telegram_sohbet_kimligi(grup_id)
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/getChat",
                          json={"chat_id": grup_id}, timeout=12)
    except Exception as exc:  # noqa: BLE001
        satir(FAIL, "Public hedefe ulaşılamadı", f"{type(exc).__name__}: {_kisa(exc, 180, token)}")
        return False
    veri = (r.json() or {}) if r.status_code == 200 else {}
    sohbet = veri.get("result") or {}
    if not sohbet:
        ipucu = "Bot hedefe ekli değil ya da adres yanlış (@... / -100...)."
        if "channel" in (r.text or "") or "chat not found" in (r.text or "").lower():
            ipucu = "Bot kanala eklenmeli ve YÖNETİCİ yapılmalı (kanal → Yöneticiler → Bot Ekle)."
        satir(FAIL, f"Public hedef bulunamadı ({_kisa(grup_id, 100, token)})", ipucu)
        return False
    baslik = sohbet.get("title") or sohbet.get("username") or grup_id
    tip = sohbet.get("type", "?")
    satir(OK, f"Public hedef bulundu: {_kisa(baslik, 100, token)} ({_kisa(tip, 50, token)})")

    # Bot kimliği + üyelik durumu
    uye = {}
    try:
        ben = requests.post(f"https://api.telegram.org/bot{token}/getMe", timeout=12)
        bot_id = ((ben.json() or {}).get("result") or {}).get("id")
        if bot_id:
            ru = requests.post(f"https://api.telegram.org/bot{token}/getChatMember",
                               json={"chat_id": grup_id, "user_id": bot_id}, timeout=12)
            if ru.status_code == 200:
                uye = (ru.json() or {}).get("result") or {}
    except Exception as exc:  # noqa: BLE001
        satir(WARN, "Üyelik durumu okunamadı", f"{type(exc).__name__}: {_kisa(exc, 180, token)}")

    durum = str(uye.get("status") or "?")
    if durum in ("administrator", "creator"):
        satir(OK, "Bot hedefte YÖNETİCİ", "Üyelik okundu; yayın izinleri ayrıca kontrol edilir.")
        if tip == "channel":
            if durum == "creator" or uye.get("can_post_messages"):
                satir(OK, "Kanal izni var: Mesaj gönderme", "Yayın açık.")
                ready = True
            else:
                satir(FAIL, "Kanal izni KAPALI: Mesaj gönderme",
                      "Kanal → Yöneticiler → bot → 'Mesaj gönderme' açık olmalı; yoksa gönderim 403 döner.")
        elif tip in ("group", "supergroup"):
            satir(OK, "Grup: mesaj gönderme serbest", "Yönetici bot grup ayarlarından etkilenmez.")
            ready = True
        else:
            satir(WARN, "Sohbet tipi bilinmiyor", "Yayın izni doğrulanamadı.")
    elif tip in ("group", "supergroup") and durum in ("member", "restricted"):
        if durum == "restricted" and not uye.get("is_member", True):
            satir(FAIL, "Bot hedefte YOK (restricted)", "Botu gruba ekleyin.")
        else:
            izin = uye if durum == "restricted" else sohbet.get("permissions") or {}
            metin = izin.get("can_send_messages")
            fotograf = izin.get("can_send_photos")
            if metin is True and fotograf is True:
                satir(OK, "Grup metin ve fotoğraf izni var", "Komut yönetici doğrulaması için bot yöneticiliği önerilir.")
                ready = True
            elif metin is False or fotograf is False:
                satir(FAIL, "Grup metin/fotoğraf izni kısıtlı",
                      _kisa(f"metin={metin}, fotoğraf={fotograf}", 120, token))
            else:
                satir(WARN, "Grup metin/fotoğraf izni doğrulanamadı",
                      _kisa(f"metin={metin}, fotoğraf={fotograf}", 120, token))
    elif durum == "left":
        satir(FAIL, "Bot hedefte YOK (left)",
              "Botu kanala/grupa ekleyin; kanalda ayrıca YÖNETİCİ yapın (Mesaj gönderme izni).")
    else:
        satir(FAIL, f"Bot yönetici değil (status={_kisa(durum, 60, token)})",
              "Kanal → Yöneticiler → Bot Ekle → 'Mesaj gönderme' (+ sabit mesaj için 'Mesajları sabitle').")

    if tip == "channel" and uye and not uye.get("can_post_messages"):
        satir(WARN, "Sabit karşılama için 'Mesajları sabitle' izni",
              "İzin yoksa kanal_acilis.py --uygula yalnız açıklama yazar.")
    if not chat_id:
        # 2026-10-28: public komut yolu açıksa komutlar artık çalışır.
        if public_komut_acik:
            satir(OK, "DM chat_id yok; public komut yolu açık",
                  "Grup YÖNETİCİLERİ okuma komutlarını çalıştırabilir. Kendi DM'inizden "
                  "komut istiyorsanız TELEGRAM_CHAT_ID ekleyin.")
        else:
            satir(WARN, "DM chat_id yok: komutlar kapalı",
                  "Public yayın sürer ama /panel,/durum çalışmaz. Komutlar için "
                  "TELEGRAM_CHAT_ID ekleyin ya da PUBLIC_COMMANDS_ENABLED=1 bırakın.")
    return ready


def _public_komut_acik(degerler: dict) -> bool:
    """Public grup komut yolu açık mı? (env + grup hedefi birlikte gerekli).

    Kural `config.py` ile AYNI: PUBLIC_COMMANDS_ENABLED kapalı değilse ve bir grup
    hedefi (PUBLIC_COMMAND_CHATS ya da TELEGRAM_GROUP_ID) varsa açıktır. Kanal
    hedefi tek başına yetmez: `channel_post` gönderilerinde yöneticilik
    doğrulanamaz, kanal komut kabul etmez.
    """
    ham = str(degerler.get("PUBLIC_COMMANDS_ENABLED", "1") or "1").strip().lower()
    if ham in ("0", "false", "no", "off", "hayir"):
        return False
    acik = (degerler.get("PUBLIC_COMMAND_CHATS") or "").strip()
    if acik:
        return True
    return bool((degerler.get("TELEGRAM_GROUP_ID") or "").strip())


def _health_hedefi(url: str) -> str:
    temiz = _anahtari_temizle(url).rstrip("/")
    if temiz.endswith("/health") or temiz.endswith("/"):
        return temiz if temiz.endswith("/health") else temiz + "health"
    # Servis kökü verildiyse /health'e tamamla; başka bir yol verildiyse dokunma.
    if temiz.count("/") == 2:
        return temiz + "/health"
    return temiz


def _yerel_commit() -> str:
    """Yerel main/HEAD kısa commit'i (git yoksa boş)."""
    import subprocess

    try:
        cikti = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=10,
        )
        return cikti.stdout.strip() if cikti.returncode == 0 else ""
    except Exception:  # noqa: BLE001 - git yoksa karşılaştırma yapılmaz
        return ""


def _commit_karsilastir(canli_commit: str) -> None:
    """Canlı sürümü yerel HEAD ile karşılaştır; bilinmeyen de görünür olsun."""
    yerel = _yerel_commit()
    if not canli_commit or not yerel:
        satir(WARN, "Canlı sürüm doğrulanamadı",
              "/health commit alanı veya yerel Git HEAD yok; Render Deploys üzerinden kontrol edin.")
        return
    if canli_commit == yerel[:7] or yerel.startswith(canli_commit) or canli_commit.startswith(yerel):
        satir(OK, f"Canlı sürüm yerelle aynı ({canli_commit})")
        return
    satir(WARN, f"Canlı sürüm yerelden FARKLI (canlı {canli_commit} ≠ yerel {yerel})",
          "Render yeni commit'i henüz deploy etmemiş olabilir: Dashboard → servis → "
          "Events'te 'Deploy succeeded' var mı? Yoksa Manual Deploy → Deploy latest commit. "
          "Auto-Deploy kapalıysa her merge'de elle deploy gerekir.")


def _health_komut_sayisi(komut: dict, anahtar: str) -> int:
    try:
        return max(0, int(komut.get(anahtar) or 0))
    except (TypeError, ValueError, OverflowError):
        return 0


def kontrol_render_komut_durumu(health: dict) -> None:
    """Live `/health` komut alanını değerlendir; env varlığını çalışma kanıtı sayma."""
    komut = health.get("komut") if isinstance(health, dict) else None
    if not isinstance(komut, dict):
        satir(WARN, "Canlı komut durumu raporlanmıyor",
              "Deploy eski olabilir. Güncel sürümde /health → komut.mod ve komut.dinleyici_canli alanlarını gösterir.")
        return

    mod = str(komut.get("mod") or "").strip().lower()
    canli = komut.get("dinleyici_canli")
    if mod == "webhook":
        if canli is True:
            satir(OK, "Telegram komut yolu aktif (webhook)",
                  "Webhook processor ve HTTP sunucusu hazır; teslim hatası/pending sayısını da kontrol edin.")
        elif canli is False:
            satir(FAIL, "Webhook komut yolu hazır değil",
                  "/health → komut.dinleyici_canli=false. Render loglarında setWebhook ve başlangıç hatalarını kontrol edin.")
        else:
            satir(WARN, "Webhook modu bildiriliyor ama liveness bilinmiyor",
                  "Deploy eski olabilir; güncel sürümde komut.dinleyici_canli alanı beklenir.")
    elif mod in {"yoklama", "polling"}:
        if canli is False or (canli is None and komut.get("calisiyor") is False):
            satir(FAIL, "Telegram polling dinleyicisi durmuş",
                  "HTTP 401 token hatasını veya HTTP 409 için ikinci süreç/kayıtlı webhook'u kontrol edin.")
        elif canli is True or komut.get("calisiyor") is True:
            satir(WARN, "Telegram komut yolu polling modunda",
                  "Dinleyici çalışıyor; Render Free servisi uyursa getUpdates servisi uyandıramaz. Webhook modunu kullanın.")
        else:
            satir(WARN, "Polling modu var ama dinleyici durumu bilinmiyor",
                  "Render Logs'ta Telegram komut dinleyicisinin başlangıç/409 kayıtlarını kontrol edin.")
    elif mod == "kapali":
        satir(FAIL, "Telegram komut katmanı kapalı",
              "TELEGRAM_BOT_TOKEN ile TELEGRAM_CHAT_ID'yi kontrol edin; public-only kullanımda grup komut ayarları da gerekir.")
    else:
        satir(WARN, "Komut modu bilinmiyor",
              "Bot henüz komutları kurmamış olabilir veya çalışan deploy eski olabilir.")

    yetkisiz = _health_komut_sayisi(komut, "yetkisiz_sohbet")
    if yetkisiz:
        son = str(komut.get("son_yetkisiz_sohbet") or "")
        satir(WARN, f"Yetkisiz sohbetten {yetkisiz} komut geldi",
              f"TELEGRAM_CHAT_ID gelen DM ile eşleşmiyor olabilir; görülen kimlik maskeli: {son or 'yok'}. @userinfobot'taki sayıyı kontrol edin.")
    bayat = _health_komut_sayisi(komut, "bayat_atlanan")
    if bayat:
        satir(WARN, f"{bayat} eski komut güvenlik nedeniyle çalıştırılmadı",
              "Komutu yeniden gönderin; /health → heartbeat ve Render uyku/uyanma süresini kontrol edin.")
    hatali = _health_komut_sayisi(komut, "isleyici_hatasi")
    if hatali:
        satir(WARN, f"Komut işleyicisinde {hatali} hata kaydı var",
              "Render Logs'ta ilgili /komut işleyicisi traceback'ini inceleyin.")
    # T1: yeniden deneme sınırı. Sıfırdan farklı olması "komut geldi ama cevabı
    # gidemedi / yetki doğrulanamadı ve update atlandı" demektir; eski sürümde
    # bu durumda dinleyici kilitlenirdi.
    teslim_edilemedi = _health_komut_sayisi(komut, "teslim_edilemedi")
    if teslim_edilemedi:
        satir(WARN, f"{teslim_edilemedi} komut cevabı teslim edilemedi",
              "Kalıcı Telegram hatası (4xx) ya da deneme sınırı: cevap bırakıldı, sıradaki "
              "güncelleme işlendi. Render Logs'ta 'Telegram cevabı bırakıldı' satırına bakın.")
    yetki_bitti = _health_komut_sayisi(komut, "yetki_hatasi_bitti")
    if yetki_bitti:
        satir(WARN, f"{yetki_bitti} güncelleme yetki doğrulaması başarısız olduğu için atlandı",
              "getChatMember art arda hata verdi; grup yöneticisi doğrulanamadan komut çalışmaz.")
    bekleyen_cevap = _health_komut_sayisi(komut, "bekleyen_cevap")
    if bekleyen_cevap:
        satir(WARN, f"{bekleyen_cevap} komut cevabı yeniden denemeyi bekliyor",
              "Geçici hata (429/5xx/ağ): üstel geri çekilmeyle yeniden denenir.")


def kontrol_render(url: str, test_key: str) -> None:
    bolum("5) RENDER SERVİSİ")
    if not url:
        satir(WARN, "Atlandı", "Adresi verin: --url https://<servis-adin>.onrender.com")
        return

    try:
        import requests
    except ImportError:
        satir(WARN, "Atlandı", "requests kurulu değil.")
        return

    hedef = _health_hedefi(url)
    kaynak = _guvenli_url_kaynagi(hedef)
    try:
        r = requests.get(hedef, timeout=120)  # uyuyan Free servis ~1 dk'da uyanır
    except Exception as exc:  # noqa: BLE001
        satir(FAIL, f"{kaynak} yanıt vermedi",
              f"{type(exc).__name__}: {_kisa(exc, 180, test_key, url, hedef)}")
        return

    if r.status_code == 200:
        try:
            govde = r.json()
        except ValueError:
            govde = {}
        if isinstance(govde, dict) and govde.get("status") == "ok":
            canli_commit = str(govde.get("commit") or "")
            detay = kaynak + (f" · canlı sürüm: {canli_commit}" if canli_commit else "")
            satir(OK, f"/health ayakta ({govde.get('service', '?')})", detay)
            _commit_karsilastir(canli_commit)
            if govde.get("startup_complete") is True:
                satir(OK, "Başlangıç tamamlandı", "Bu, Telegram veya veri/Supabase sağlığının garantisi değildir.")
            elif govde.get("startup_complete") is False:
                satir(WARN, "Bot henüz hazır değil veya kapanıyor", "/ready 503 döner; Render loglarını izleyin.")
            else:
                satir(WARN, "Başlangıç durumu bilinmiyor", "Eski sürüm veya sağlık sağlayıcısı yok/hatalı olabilir.")
            if govde.get("heartbeat_stale") is True:
                satir(WARN, "Heartbeat bayat", "Tarama ve veri durumunu inceleyin.")
            elif govde.get("heartbeat_stale") is None:
                satir(WARN, "Heartbeat durumu bilinmiyor", "Henüz ilk tarama yapılmamış olabilir; /health 200 çalışırlık kanıtı değildir.")
            if govde.get("scan_stale") is True:
                yas = _health_komut_sayisi(govde, "scan_age_s")
                esik = _health_komut_sayisi(govde, "scan_stale_after_s")
                satir(WARN, f"Aktif analiz uzadı ({yas // 60} dk)",
                      f"/health scan_age_s={yas}, eşik={esik}s. Render Logs'ta ilerleyen sembolü, fetch timeout/retry ve provider gecikmesini inceleyin.")
            elif govde.get("tarama_suruyor") is True and govde.get("scan_stale") is None:
                satir(WARN, "Aktif analiz süresi ölçülmüyor",
                      "Deploy eski olabilir; güncel /health scan_age_s ve scan_stale alanlarını döndürür.")
            bildirim = govde.get("bildirim") if isinstance(govde.get("bildirim"), dict) else {}
            kuyruk = bildirim.get("teslim_kuyrugu") if isinstance(bildirim.get("teslim_kuyrugu"), dict) else {}
            if bildirim.get("enabled") is False:
                satir(WARN, "Telegram bildirimi kapalı", "Token/chat_id tanımlı değil; /health 200 olsa da bildirim gitmez.")
            elif isinstance(kuyruk.get("pending"), int) and kuyruk["pending"]:
                satir(WARN, f"Bildirim kuyruğunda {kuyruk['pending']} bekleyen var",
                      f"En eski: {kuyruk.get('oldest_created') or '?'} · son hata: {_kisa(kuyruk.get('last_error') or 'yok', 120, test_key, url, hedef)} · deneme: {kuyruk.get('attempts')}")
            if isinstance(kuyruk.get("zehirli"), int) and kuyruk["zehirli"]:
                satir(WARN, f"Bildirim kuyruğunda {kuyruk['zehirli']} zehirli satır var",
                      "Art arda başarısız satırlar: diğer hisseleri kilitlemez, 5 dk'da bir yeniden "
                      "denenir ve SİLİNMEZ. Render Logs'ta 'zehirli' ve teslim hatası satırlarını inceleyin.")
            ai_ist = govde.get("ai_istemci") if isinstance(govde.get("ai_istemci"), dict) else None
            if isinstance(ai_ist, dict):
                if ai_ist.get("aktif") and ai_ist.get("hazir"):
                    zincir = " -> ".join(str(x) for x in (ai_ist.get("saglayicilar") or [])) or "?"
                    ek_ai = f"model: {ai_ist.get('gemini_model') or 'gemini-2.5-flash'}"
                    if ai_ist.get("wrapper_sogumada"):
                        ek_ai += f" · ApiWrapper soğumada ({ai_ist.get('wrapper_kalan_soguma_sn', 0)}s)"
                    satir(OK, f"Canlı AI zinciri hazır (/ai, /sohbet) ({zincir})", ek_ai)
                elif ai_ist.get("aktif"):
                    satir(WARN, "Canlıda AI durumu tutarsız görünüyor (aktif ama hazır değil)",
                          "Render → Environment içine AI_WRAPPER_API_KEY veya GEMINI_API_KEY_1/2 ekleyin; ApiWrapper URL'si sabittir.")
                else:
                    satir(WARN, "Canlıda AI sağlayıcı anahtarı yok",
                          "Render → Environment içine AI_WRAPPER_API_KEY veya GEMINI_API_KEY_1/2 ekleyin; /ai ve /sohbet çalışmaz, alarmlar etkilenmez.")
            kap_ist = govde.get("kap_baglam") if isinstance(govde.get("kap_baglam"), dict) else None
            if isinstance(kap_ist, dict) and kap_ist.get("aktif"):
                if kap_ist.get("son_hata"):
                    satir(WARN, "Canlı KAP toplayıcısında son hata kaydı var",
                          _kisa(kap_ist.get("son_hata"), 160, test_key, url, hedef))
                elif kap_ist.get("calisiyor"):
                    satir(OK, "Canlı KAP arka plan toplayıcısı çalışıyor")
            kontrol_render_komut_durumu(govde)
        else:
            satir(FAIL, "200 döndü ama gövde beklenen JSON değil",
                  _kisa(govde, 160, test_key, url, hedef))
    elif r.status_code in (502, 503, 504):
        satir(WARN, f"Servis şu an uyanıyor/başlamadı (HTTP {r.status_code})",
              "30-60 sn sonra tekrar deneyin. Render → Logs'ta 'Render health endpoint ... başladı' satırını arayın.")
    elif r.status_code == 404:
        satir(FAIL, "HTTP 404 — yol yanlış ya da servis deploy edilmemiş",
              "Health Check Path '/health' olmalı; adres https://<servis>.onrender.com biçiminde olmalı.")
    else:
        satir(FAIL, f"Beklenmeyen yanıt (HTTP {r.status_code})",
              _kisa(r.text, 180, test_key, url, hedef))

    if not test_key:
        satir(OK, "/test ucu denenmedi", "Gerçek mesaj göndermek için anahtarı ortamda tutup --test-endpoint kullanın.")
        return

    try:
        # A7 sonrası /test anahtarı varsayılan BAŞLIKTAN okunur (X-Test-Key).
        r = requests.get(
            hedef.rsplit("/health", 1)[0] + "/test",
            headers={"X-Test-Key": test_key},
            # Requests özel başlıkları origin değişiminde kendiliğinden
            # silmez; yönlendirmeyi izlemek test anahtarını sızdırabilir.
            allow_redirects=False,
            timeout=60,
        )
    except Exception as exc:  # noqa: BLE001
        satir(FAIL, "/test çağrısı başarısız",
              f"{type(exc).__name__}: {_kisa(exc, 180, test_key, url, hedef)}")
        return

    test_govde = None
    if r.status_code == 200:
        try:
            test_govde = r.json()
        except ValueError:
            pass
    if isinstance(test_govde, dict) and test_govde.get("ok") is True:
        satir(OK, "/test Telegram mesajı gönderdi", "Telegram'da 'test mesaji' görünmeli.")
    elif r.status_code == 404:
        satir(FAIL, "/test kapalı (HTTP 404)",
              "Render → Environment → TELEGRAM_TEST_KEY ekleyin (secret), servis yeniden deploy edilsin.")
    elif r.status_code == 403:
        satir(FAIL, "Anahtar yanlış (HTTP 403)", "Yerel TELEGRAM_TEST_KEY Render'daki değerle aynı olmalı.")
    elif r.status_code == 503:
        satir(WARN, "Bot henüz başlamadı (HTTP 503)", "Servis uyanıyor; 30 sn sonra tekrar deneyin.")
    else:
        satir(FAIL, f"/test beklenmeyen yanıt (HTTP {r.status_code})",
              _kisa(r.text, 200, test_key, url, hedef))


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Formation-Bot Render/Supabase/Telegram kurulum doktoru",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--url", help="Render servis adresi (https://<servis>.onrender.com)")
    ap.add_argument("--test-key", default="", help="Eski seçenek: /test'e gerçek mesaj isteği yapar; "
                    "sır komut satırında görünür, bunun yerine --test-endpoint kullanın")
    ap.add_argument("--test-endpoint", action="store_true",
                    help="/test ile gerçek Telegram mesajı gönder; TELEGRAM_TEST_KEY ortamdan/.env'den okunur")
    ap.add_argument("--env-file", default=".env", help="Okunacak .env dosyası (varsayılan: .env)")
    ap.add_argument("--send-test-message", action="store_true",
                    help="Telegram'a gerçek bir test mesajı gönder")
    ap.add_argument("--grafik-test", action="store_true",
                    help="Kare üretimini dene (önbellekten çiz; --send-test-message ile "
                         "fotoğrafı gerçekten gönder)")
    ap.add_argument("--skip-network", action="store_true",
                    help="Supabase/Telegram/Render çağrılarını atla (sadece dosya + env)")
    args = ap.parse_args()
    if args.test_endpoint and not args.url:
        ap.error("--test-endpoint için --url gerekli")
    if args.test_endpoint and args.skip_network:
        ap.error("--test-endpoint --skip-network ile birlikte kullanılamaz")

    print("Formation-Bot kurulum doktoru")
    print("Kritik sırlar (token/anahtar) hiçbir zaman yazdırılmaz; yalnızca varlık ve uzunluk bilgisi.")

    dosya_env = {}
    env_yolu = (REPO_ROOT / args.env_file) if not Path(args.env_file).is_absolute() else Path(args.env_file)
    if env_yolu.exists():
        dosya_env = _oku_env_dosyasi(env_yolu)
        print(f".env okundu: {env_yolu.name} ({len(dosya_env)} değişken)")
    else:
        print("Not: .env bulunamadı; yalnızca süreç ortam değişkenleri kullanılacak (Render'da normaldir).")

    canli_mod = bool(args.url)
    kontrol_repo()
    kontrol_bagimlilik_guvenligi()
    degerler = kontrol_env(dosya_env, canli_mod=canli_mod)
    supabase_anahtar = _supabase_etkin_anahtar(dosya_env)

    public_hedef = (degerler.get("TELEGRAM_GROUP_ID", "")
                    or degerler.get("TELEGRAM_CHANNEL_ID", "")).strip()
    dm_hedef = degerler.get("TELEGRAM_CHAT_ID", "").strip()
    public_hazir = False
    if args.skip_network:
        bolum("AĞ KONTROLLERİ")
        satir(WARN, "--skip-network verildi", "Supabase/Telegram/Render kontrolleri atlandı.")
    else:
        kontrol_supabase(degerler.get("SUPABASE_URL", ""), supabase_anahtar,
                         degerler.get("SUPABASE_STORE_PREFIX", ""))
        kontrol_telegram(
            degerler.get("TELEGRAM_BOT_TOKEN", ""),
            dm_hedef,
            args.send_test_message,
            public_hedef=public_hedef,
        )
        # Komut menüsü + mesaj kutusu yanındaki menü düğmesi (yalnız okuma).
        kontrol_komut_menusu(degerler.get("TELEGRAM_BOT_TOKEN", ""), dm_hedef)
        # Komut yolu: webhook mı yoklama mı, Telegram tarafında ne kayıtlı?
        # (DM komutlarının çalışmaması en çok buradan anlaşılır.)
        render_service = bool(args.url or degerler.get("RENDER_EXTERNAL_URL"))
        kontrol_telegram_yol(
            degerler.get("TELEGRAM_BOT_TOKEN", ""),
            bool(degerler.get("TELEGRAM_WEBHOOK_SECRET", "")),
            render_service=render_service,
            webhook_auto=_env_bool(degerler.get("TELEGRAM_WEBHOOK_AUTO"), varsayilan=True),
        )
        public_hazir = kontrol_public_hedef(
            degerler.get("TELEGRAM_BOT_TOKEN", ""),
            public_hedef,
            dm_hedef,
            public_komut_acik=_public_komut_acik(degerler),
        )
        # /test GET olsa da gerçek Telegram mesajı gönderir. Ortamdaki anahtarın
        # bulunması tek başına gönderim izni değildir; açık operatör isteği gerekir.
        test_anahtari = args.test_key or (degerler.get("TELEGRAM_TEST_KEY", "") if args.test_endpoint else "")
        if args.test_endpoint and not test_anahtari:
            satir(FAIL, "/test anahtarı yok", "TELEGRAM_TEST_KEY ortamda veya .env dosyasında tanımlı olmalı.")
        kontrol_render(args.url or "", test_anahtari)

    if args.grafik_test:
        # Çizim çevrimdışı çalışır (yalnız önbellek okunur); fotoğraf gönderimi
        # `--send-test-message` ile ağa çıkar — o yüzden ağ dalının dışında.
        kontrol_grafik(degerler.get("TELEGRAM_BOT_TOKEN", ""),
                       dm_hedef,
                       args.send_test_message and not args.skip_network,
                       public_hedef=public_hedef)

    bolum("ÖZET")
    # Değişkenlerin varlığı, kimlik/erişim veya teslimin başarıyla sınandığını
    # göstermez. Ağ kontrollerinin ayrıntısı yukarıdaki satırlarda kalır.
    token_var = bool(degerler.get("TELEGRAM_BOT_TOKEN"))
    telegram_tanimli = bool(token_var and (dm_hedef or public_hedef))
    supabase_tanimli = bool(degerler.get("SUPABASE_URL") and supabase_anahtar)
    kanal_hedefi = public_hedef
    if telegram_tanimli and not dm_hedef:
        ozet_telegram = "TANIMLI (PUBLIC-ONLY)"
    else:
        ozet_telegram = "TANIMLI" if telegram_tanimli else "EKSİK/YOK"
    alanlar = _supabase_yazma_alanlari(dosya_env)
    if not supabase_tanimli:
        ozet_supabase = "EKSİK/YOK"
    elif alanlar:
        adlar = " + ".join(ad for ad, _ in alanlar)
        ozet_supabase = f"TANIMLI (ana store salt okunur; {adlar} yazma ayarı açık)"
    else:
        ozet_supabase = "TANIMLI (salt okunur)"
    ozet_kanal = "YOK"
    if kanal_hedefi:
        if args.skip_network:
            ozet_kanal = "TANIMLI (DOĞRULANMADI)"
        else:
            ozet_kanal = "İZİN DOĞRULANDI" if public_hazir else "HEDEF VAR, İZİN DOĞRULANAMADI"
    print(f"ÖZET: Telegram {ozet_telegram} · Kanal {ozet_kanal} · Supabase {ozet_supabase}")
    print("TANIMLI yalnızca ayarın varlığıdır; erişim ve teslim için yukarıdaki kontrolleri okuyun.")
    print(f"✅ {_sayac[OK]} tamam   ⚠️  {_sayac[WARN]} uyarı   ❌ {_sayac[FAIL]} hata")
    if _sayac[FAIL] == 0 and _sayac[WARN] == 0:
        print("Her şey yerinde: Render tarafı hazır.")
    elif _sayac[FAIL] == 0:
        print("Kritik hata kaydedilmedi; uyarı ve atlanan kontroller servislerin hazır olduğunu kanıtlamaz.")
        print("UYARI satırlarını yukarıdan aşağı okuyun, docs/kurulum/RENDER_DEPLOY.md §1-5 karşılığını anlatır.")
    else:
        print("HATA satırlarını sırayla düzeltin; her biri için öneri satır altında yazıyor.")
    print("Ayrıntılı rehber: docs/kurulum/RENDER_DEPLOY.md")
    return 1 if _sayac[FAIL] else 0


if __name__ == "__main__":
    sys.exit(main())
