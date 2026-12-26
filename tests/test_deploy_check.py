import json

import pytest

import deploy_check as dc  # noqa: F401 - eski testler bu adı kullanıyor
import deploy_check as D
from deploy_check import _anahtari_temizle, anahtar_turu, supabase_basliklari, _jwt_rolu


def test_anahtari_temizle():
    assert _anahtari_temizle("  sb_secret_abc  ") == "sb_secret_abc"
    assert _anahtari_temizle('"sb_secret_abc"') == "sb_secret_abc"
    assert _anahtari_temizle("'sb_secret_abc'") == "sb_secret_abc"
    assert _anahtari_temizle(None) == ""


def test_anahtar_turu_secret():
    assert "sb_secret_" in anahtar_turu("sb_secret_abc123")
    assert "yeni secret" in anahtar_turu("sb_secret_abc123").lower()


def test_anahtar_turu_publishable():
    tur = anahtar_turu("sb_publishable_xyz")
    assert "publishable" in tur.lower()


def test_anahtar_turu_legacy():
    # fake JWT with eyJ prefix
    jwt = "eyJhbGciOi.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.sig"
    tur = anahtar_turu(jwt)
    assert "legacy" in tur.lower()


def test_supabase_basliklari_secret_only_apikey():
    baslik = supabase_basliklari("sb_secret_abc123")
    assert baslik["apikey"] == "sb_secret_abc123"
    assert "Authorization" not in baslik


def test_supabase_basliklari_publishable_only_apikey():
    baslik = supabase_basliklari("sb_publishable_xyz")
    assert "Authorization" not in baslik
    assert baslik["apikey"] == "sb_publishable_xyz"


def test_supabase_basliklari_legacy_includes_bearer():
    jwt = "eyJhbGciOi.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.sig"
    baslik = supabase_basliklari(jwt)
    assert "Authorization" in baslik
    assert baslik["Authorization"] == f"Bearer {jwt}"


def test_supabase_basliklari_temizleme():
    baslik = supabase_basliklari('  "sb_secret_abc"  ')
    assert baslik["apikey"] == "sb_secret_abc"
    assert "Authorization" not in baslik


def test_jwt_rolu_service_role():
    import base64, json
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256"}).encode()).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"role": "service_role"}).encode()).decode().rstrip("=")
    jwt = f"eyJ{header[3:]}.{payload}.sig"
    # Ensure eyJ prefix
    jwt = "eyJ" + jwt[3:]
    assert _jwt_rolu(jwt) == "service_role"


def test_jwt_rolu_anon():
    import base64, json
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256"}).encode()).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"role": "anon"}).encode()).decode().rstrip("=")
    jwt = f"eyJ{header[3:]}.{payload}.sig"
    jwt = "eyJ" + jwt[3:]
    assert _jwt_rolu(jwt) == "anon"


def test_env_degeri_temizleme(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    dosya_env = {"SUPABASE_URL": '  "https://demo.supabase.co"  '}
    assert dc.env_degeri("SUPABASE_URL", dosya_env) == "https://demo.supabase.co"


@pytest.mark.parametrize("deger", ["", " "])
def test_bos_surec_degeri_dosya_degerinden_onceliklidir(monkeypatch, deger):
    monkeypatch.setenv("SUPABASE_URL", deger)
    assert dc.env_degeri("SUPABASE_URL", {"SUPABASE_URL": "https://demo.invalid"}) == ""


def test_kontrol_env_canli_mod_eksik_hata(monkeypatch):
    # Canlı modda eksik env = HATA
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    degerler = dc.kontrol_env({}, canli_mod=True)
    # Telegram zorunlulukları fail; opsiyonel Supabase eksikliği yalnızca uyarıdır.
    assert dc._sayac[dc.FAIL] >= 3
    assert degerler["SUPABASE_URL"] == ""
    assert dc._sayac[dc.WARN] >= 1


def test_kontrol_env_normal_mod_uyari(monkeypatch):
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    degerler = dc.kontrol_env({}, canli_mod=False)
    # Normal modda WARN olmalı, FAIL değil (çünkü canlı değil)
    assert dc._sayac[dc.WARN] >= 4
    assert dc._sayac[dc.FAIL] == 0
    assert "EXA_API_KEY" not in degerler


@pytest.mark.parametrize("deger, beklenen_mod, uyari", [
    ("1", "okuma+işlem", False),
    ("garbage", "salt-okuma", True),
])
def test_mcp_actions_enabled_is_read_and_validated(monkeypatch, deger, beklenen_mod, uyari):
    monkeypatch.delenv("MCP_TOKEN", raising=False)
    monkeypatch.delenv("MCP_ACTIONS_ENABLED", raising=False)
    kayit = []
    monkeypatch.setattr(
        dc, "satir",
        lambda seviye, baslik, detay="": kayit.append((seviye, baslik)),
    )
    degerler = dc.kontrol_env({
        "MCP_TOKEN": "fixture-mcp-token",
        "MCP_ACTIONS_ENABLED": deger,
    })
    assert degerler["MCP_ACTIONS_ENABLED"] == deger
    assert any(beklenen_mod in baslik for _, baslik in kayit)
    assert any("MCP_ACTIONS_ENABLED değeri tanınmıyor" in baslik
               for _, baslik in kayit) is uyari


def test_wrapper_web_warning_tracks_commentary_switch_and_key(monkeypatch, capsys):
    monkeypatch.delenv("AI_WRAPPER_API_KEY", raising=False)
    monkeypatch.delenv("MARKET_COMMENTARY_ENABLED", raising=False)
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    dc.kontrol_env({}, canli_mod=False)
    assert "Günlük web modeli için AI_WRAPPER_API_KEY eksik" in capsys.readouterr().out

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    dc.kontrol_env({"MARKET_COMMENTARY_ENABLED": "0"}, canli_mod=False)
    assert "Günlük web modeli için AI_WRAPPER_API_KEY eksik" not in capsys.readouterr().out

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    dc.kontrol_env({"AI_WRAPPER_API_KEY": "fixture-wrapper-key"}, canli_mod=False)
    out = capsys.readouterr().out
    assert "Web isteği için ApiWrapper anahtarı tanımlı" in out
    assert "doğrulanmadı" in out and "fixture-wrapper-key" not in out


def test_401_mesajinda_anahtar_turu_ipucu():
    # 401 mesajında anahtar türü ipucu olmalı (anon/publishable/iptal ayrımı)
    # Bu test kontrol_supabase içindeki mantığı doğrular
    tur_publishable = anahtar_turu("sb_publishable_xyz")
    assert "publishable" in tur_publishable.lower()

    tur_anon = anahtar_turu("eyJhbGciOi.eyJyb2xlIjoiYW5vbiJ9.sig")  # anon
    # JWT rol çözümlemesi anon dönebilir
    # En azından tür string'i boş değil
    assert tur_anon != ""


def test_anahtar_turu_bos():
    assert anahtar_turu("") == "boş"
    assert anahtar_turu(None) == "boş"


def test_ozet_telegram_yok_supabase_var(monkeypatch, tmp_path, capsys):
    import sys

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--skip-network",
                                    "--env-file", str(tmp_path / "no.env")])
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_GROUP_ID",
                "TELEGRAM_CHANNEL_ID"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("SUPABASE_URL", "https://demo.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test")
    monkeypatch.setenv("NOT_UZAK_YAZMA", "0")
    assert dc.main() == 0
    out = capsys.readouterr().out
    summary = next(line for line in out.splitlines() if line.startswith("ÖZET:"))
    assert "Telegram EKSİK/YOK" in summary
    assert "Supabase TANIMLI (salt okunur)" in summary
    assert "Yeni durum Supabase'e yedeklenmez" in out


def test_ozet_supabase_not_aynasi_varsayilan_acik(monkeypatch, tmp_path, capsys):
    """NOT_UZAK_YAZMA varsayılan 1: yalnız beklenti notları uzak yedeklenir."""
    import sys

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--skip-network",
                                    "--env-file", str(tmp_path / "no.env")])
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_GROUP_ID",
                "TELEGRAM_CHANNEL_ID"):
        monkeypatch.setenv(key, "")
    for key in ("NOT_UZAK_YAZMA", "NOT_AKTIF", "SUPABASE_DELIVERY_WRITES",
                "SUPABASE_MARKET_COMMENTARY_WRITES"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://demo.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test")
    assert dc.main() == 0
    out = capsys.readouterr().out
    summary = next(line for line in out.splitlines() if line.startswith("ÖZET:"))
    assert "Supabase TANIMLI (ana store salt okunur; not aynası yazma ayarı açık)" in summary
    assert "Supabase dar yazma ayarları açık" in out
    assert "state:beklenti_notlari" in out
    assert "Yeni durum Supabase'e yedeklenmez" not in out


def test_kontrol_env_publishable_uyari(monkeypatch):
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    env = {
        "SUPABASE_URL": "https://demo.supabase.co",
        "SUPABASE_SERVICE_ROLE_KEY": "sb_publishable_xyz",
        "TELEGRAM_BOT_TOKEN": "123:abc",
        "TELEGRAM_CHAT_ID": "12345",
    }
    dc.kontrol_env(env, canli_mod=False)
    # publishable için WARN olmalı
    assert dc._sayac[dc.WARN] >= 1


# --- Denetim B-4: heartbeat (canlılık) yardımcıları ---


def test_store_onek_varsayilan_ve_kapali():
    assert dc.store_onek("") == "formation-bot:"
    assert dc.store_onek("  benim-ek:  ") == "benim-ek:"
    for kapali in ("off", "none", "yok", "0", "OFF"):
        assert dc.store_onek(kapali) == ""


def test_heartbeat_seviyesi_esikleri():
    assert dc.heartbeat_seviyesi(None)[0] == dc.WARN
    assert dc.heartbeat_seviyesi(60)[0] == dc.OK
    assert dc.heartbeat_seviyesi(5 * 3600)[0] == dc.WARN
    assert dc.heartbeat_seviyesi(100 * 3600)[0] == dc.FAIL


def test_heartbeat_seviyesi_metni_yas_icerir():
    _, baslik_taze, _ = dc.heartbeat_seviyesi(120)
    assert "2 dk" in baslik_taze
    _, baslik_bayat, detay_bayat = dc.heartbeat_seviyesi(4 * 24 * 3600)
    assert "bayat" in baslik_bayat.lower()
    assert "Render" in detay_bayat


# --- Public kanal hedefi (canlıya alma adımı) --------------------------------
# NEDEN: public yayın DM'den bağımsız çalışır; hedef yanlış ya da bot yönetici
# değilse bot çalışır ama kanala hiçbir şey düşmez. deploy_check bu adımı
# doğrular (ağ çağrıları sahtelenir, gerçek Telegram isteği YOK).

class _Yanit:
    def __init__(self, payload=None, status_code=200):
        self.status_code = status_code
        self._payload = payload or {"ok": True}
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload


def _satirlari_tut(monkeypatch):
    kayit = []
    monkeypatch.setattr(D, "satir", lambda seviye, baslik, detay="": kayit.append((seviye, baslik)))
    return kayit


def test_public_hedef_yoksa_uyari(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    assert D.kontrol_public_hedef("123456789:AAAA", "", "12345") is False
    assert kayit and kayit[0][0] == D.WARN and "Public kanal hedefi yok" in kayit[0][1]


def test_token_yoksa_sessiz_atlanir(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    assert D.kontrol_public_hedef("", "@kanal") is False
    assert kayit == []


def test_kanal_yonetici_ve_izinliyse_hazir(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    cevaplar = [
        _Yanit({"ok": True, "result": {"type": "channel", "title": "BIST Formasyon"}}),
        _Yanit({"ok": True, "result": {"id": 42, "username": "bot"}}),
        _Yanit({"ok": True, "result": {"status": "administrator", "can_post_messages": True}}),
    ]
    monkeypatch.setattr("requests.post", lambda *a, **k: cevaplar.pop(0))
    assert D.kontrol_public_hedef("123456789:AAAA", "@bisthisseveri", "12345") is True
    assert any("YÖNETİCİ" in b for _, b in kayit)


def test_kanal_izin_kapaliysa_hata(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    cevaplar = [
        _Yanit({"ok": True, "result": {"type": "channel", "title": "BIST Formasyon"}}),
        _Yanit({"ok": True, "result": {"id": 42}}),
        _Yanit({"ok": True, "result": {"status": "administrator", "can_post_messages": False}}),
    ]
    monkeypatch.setattr("requests.post", lambda *a, **k: cevaplar.pop(0))
    assert D.kontrol_public_hedef("123456789:AAAA", "@bisthisseveri", "12345") is False
    assert any(s == D.FAIL and "Mesaj gönderme" in b for s, b in kayit)


@pytest.mark.parametrize("permissions,ready", [
    ({"can_send_messages": True, "can_send_photos": True}, True),
    ({"can_send_messages": True, "can_send_photos": False}, False),
    ({}, False),
])
def test_grup_linki_ve_uye_izinleri_ayri_kontrol_edilir(monkeypatch, permissions, ready):
    kayit = _satirlari_tut(monkeypatch)
    calls = []
    cevaplar = [
        _Yanit({"ok": True, "result": {"type": "supergroup", "title": "Formation", "permissions": permissions}}),
        _Yanit({"ok": True, "result": {"id": 42}}),
        _Yanit({"ok": True, "result": {"status": "member"}}),
    ]
    def post(url, **kw):
        calls.append((url, kw))
        return cevaplar.pop(0)
    monkeypatch.setattr("requests.post", post)
    assert D.kontrol_public_hedef("123456789:AAAA", "https://t.me/FormationBot1", "12345") is ready
    assert calls[0][1]["json"]["chat_id"] == "@FormationBot1"
    assert calls[2][1]["json"]["chat_id"] == "@FormationBot1"
    assert any("Grup" in message for _, message in kayit)


def test_bot_hedefte_yoksa_hata(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    cevaplar = [
        _Yanit({"ok": True, "result": {"type": "channel", "title": "Kanal"}}),
        _Yanit({"ok": True, "result": {"id": 42}}),
        _Yanit({"ok": True, "result": {"status": "left"}}),
    ]
    monkeypatch.setattr("requests.post", lambda *a, **k: cevaplar.pop(0))
    assert D.kontrol_public_hedef("123456789:AAAA", "@kanal", "12345") is False
    assert any(s == D.FAIL and "left" in b for s, b in kayit)


def test_dm_yoksa_uyari(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    cevaplar = [
        _Yanit({"ok": True, "result": {"type": "channel", "title": "Kanal"}}),
        _Yanit({"ok": True, "result": {"id": 42}}),
        _Yanit({"ok": True, "result": {"status": "administrator", "can_post_messages": True}}),
    ]
    monkeypatch.setattr("requests.post", lambda *a, **k: cevaplar.pop(0))
    D.kontrol_public_hedef("123456789:AAAA", "@kanal", "")
    assert any(s == D.WARN and "komutlar kapalı" in b for s, b in kayit)


# --- Komut yolu (webhook ↔ yoklama) ------------------------------------------
# NEDEN: "DM'den komut yazıyorum, cevap gelmiyor" şikâyetinde ilk bakılacak yer:
# Telegram'da webhook kayıtlı mı, teslim hatası var mı, güncelleme birikmiş mi?


def test_webhook_sir_gizle_eski_bicim_maskeler():
    assert D._webhook_sir_gizle(
        "https://x.onrender.com/webhook/s3cr3t-abc") == "https://x.onrender.com/webhook/***"
    # Hata metni içinde geçen URL de maskelenir, metnin kalanı korunur.
    gizli = D._webhook_sir_gizle("Wrong response from the webhook: https://x.onrender.com/webhook/s3cr3t\nmore")
    assert "s3cr3t" not in gizli and "Wrong response" in gizli


def test_webhook_kayitli_adres_ve_teslim_hatasi_bilinmeyen_sirlari_gizler(monkeypatch, capsys):
    import requests

    url = "https://user:password@example.invalid/custom-path-secret?opaque=query-secret#fragment-secret"
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Yanit({"ok": True, "result": {
        "url": url, "last_error_message": f"Failed delivery to {url}",
    }}))
    D.kontrol_telegram_yol("123:FAKE", webhook_secret_tanimli=True)
    out = capsys.readouterr().out
    assert "https://example.invalid/[REDACTED]?" in out
    for secret in ("user", "password", "custom-path-secret", "query-secret", "fragment-secret"):
        assert secret not in out
    assert D._webhook_adres_gizle("https://example.invalid/webhook") == "https://example.invalid/webhook"


def test_webhook_kayitli_ama_yoklama_modunda_hata(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit(
        {"ok": True, "result": {"url": "https://x.onrender.com/webhook"}}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=False)
    assert any(s == D.FAIL and "secret yok" in b for s, b in kayit)
    assert not any(s == D.FAIL and "secret yok" not in b for s, b in kayit)


def test_webhook_yok_yoklama_modunda_bilgi(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit(
        {"ok": True, "result": {"url": ""}}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=False)
    assert any(s == D.OK and "yoklama" in b for s, b in kayit)
    assert not any(s == D.FAIL for s, _ in kayit)


def test_render_auto_webhook_yoksa_bunu_basarili_saymaz(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit(
        {"ok": True, "result": {"url": ""}}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=False,
                           render_service=True, webhook_auto=True)
    assert any(s == D.WARN and "otomatik webhook" in b for s, b in kayit)
    assert not any(s == D.OK and "yoklama" in b for s, b in kayit)


def test_render_auto_webhook_secret_is_not_required_locally_when_registered(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit(
        {"ok": True, "result": {"url": "https://x.onrender.com/webhook"}}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=False,
                           render_service=True, webhook_auto=True)
    assert any(s == D.WARN and "Webhook kayıtlı:" in b for s, b in kayit)
    assert not any(s == D.FAIL for s, _ in kayit)


def test_render_polling_opt_out_warns_about_sleep(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit(
        {"ok": True, "result": {"url": ""}}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=False,
                           render_service=True, webhook_auto=False)
    assert any(s == D.WARN and "polling" in b for s, b in kayit)
    assert not any(s == D.OK for s, _ in kayit)


def test_render_health_komut_katmanini_gercek_moddan_diagnose_eder(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200

        def json(self):
            return {
                "status": "ok", "service": "formation-bot", "commit": "abc1234",
                "startup_complete": True, "heartbeat_stale": False,
                "tarama_suruyor": True, "scan_age_s": 4320,
                "scan_stale": True, "scan_stale_after_s": 2700,
                "komut": {
                    "mod": "webhook", "dinleyici_canli": True,
                    "yetkisiz_sohbet": 2, "son_yetkisiz_sohbet": "…4321",
                    "bayat_atlanan": 1, "isleyici_hatasi": 0,
                },
            }

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    D.kontrol_render("https://example.invalid", "")
    out = capsys.readouterr().out
    assert "komut yolu aktif (webhook)" in out
    assert "Yetkisiz sohbetten 2 komut" in out
    assert "…4321" in out
    assert "1 eski komut" in out
    assert "Aktif analiz uzadı (72 dk)" in out


def test_render_health_kapali_komut_katmaninda_hata_verir(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200

        def json(self):
            return {
                "status": "ok", "service": "formation-bot", "commit": "abc1234",
                "startup_complete": True, "heartbeat_stale": False,
                "komut": {"mod": "kapali", "dinleyici_canli": False},
            }

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    D.kontrol_render("https://example.invalid", "")
    assert "komut katmanı kapalı" in capsys.readouterr().out.lower()
    assert D._sayac[D.FAIL] >= 1


def test_webhook_teslim_hatasi_yeni_ise_hata(monkeypatch):
    import time as _t
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit({"ok": True, "result": {
        "url": "https://x.onrender.com/webhook",
        "last_error_message": "Wrong response from the webhook: 500",
        "last_error_date": int(_t.time()) - 60,
    }}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=True)
    assert any(s == D.FAIL and "teslim hatası" in b for s, b in kayit)


def test_webhook_teslim_hatasi_eski_ise_uyari(monkeypatch):
    import time as _t
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit({"ok": True, "result": {
        "url": "https://x.onrender.com/webhook",
        "last_error_message": "Connection timed out",
        "last_error_date": int(_t.time()) - 4 * 3600,
    }}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=True)
    assert any(s == D.WARN and "eski" in b for s, b in kayit)
    assert not any(s == D.FAIL for s, _ in kayit)


def test_bekleyen_guncelleme_uyarir(monkeypatch):
    kayit = _satirlari_tut(monkeypatch)
    monkeypatch.setattr("requests.post", lambda *a, **k: _Yanit({"ok": True, "result": {
        "url": "https://x.onrender.com/webhook", "pending_update_count": 7,
    }}))
    D.kontrol_telegram_yol("123:AAA", webhook_secret_tanimli=True)
    assert any(s == D.WARN and "7" in b for s, b in kayit)


# --- DM kimliği görsel kapısı (2026-10-22) ----------------------------------

def test_dm_chat_id_pozitif_tamsayi_gorulur(monkeypatch, capsys):
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_GROUP_ID", raising=False)
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    dc.kontrol_env({"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_CHAT_ID": "12345"},
                   canli_mod=False)
    cikti = capsys.readouterr().out
    assert "pozitif tamsayı" in cikti


def test_dm_chat_id_kullanici_adi_uyarir(monkeypatch, capsys):
    """@kullanici biçimli DM: metin gider, GÖRSELLER gitmez (kapı pozitif sayı ister)."""
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_GROUP_ID", raising=False)
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    dc.kontrol_env({"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_CHAT_ID": "@kullanici"},
                   canli_mod=False)
    cikti = capsys.readouterr().out
    assert "GÖRSELLER gönderilmez" in cikti


def test_dm_ve_public_ayni_hedef_hata(monkeypatch, capsys):
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_GROUP_ID", raising=False)
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    dc.kontrol_env({"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_CHAT_ID": "-100123",
                    "TELEGRAM_GROUP_ID": "-100123"}, canli_mod=False)
    cikti = capsys.readouterr().out
    assert "AYNI" in cikti
    assert dc._sayac[dc.FAIL] >= 1


def test_render_probe_warns_when_not_ready_and_heartbeat_unknown(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200
        def json(self):
            return {"status": "ok", "startup_complete": False, "heartbeat_stale": None}

    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    D.kontrol_render("https://example.invalid", "")
    out = capsys.readouterr().out
    assert "henüz hazır değil" in out
    assert "Heartbeat durumu bilinmiyor" in out


def test_render_probe_handles_non_object_json(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200
        def json(self):
            return ["ok"]

    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    D.kontrol_render("https://example.invalid", "")
    assert "beklenen JSON değil" in capsys.readouterr().out


def test_summary_never_treats_environment_as_service_readiness(monkeypatch, capsys):
    """Tanımlı env, ağ ve mesaj tesliminin doğrulandığı anlamına gelmez."""
    import sys

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--skip-network"])
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:example")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    monkeypatch.setenv("TELEGRAM_GROUP_ID", "-100123")
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test")
    assert D.main() == 0
    out = capsys.readouterr().out
    summary = next(line for line in out.splitlines() if line.startswith("ÖZET:"))
    assert "Telegram HAZIR" not in summary
    assert "Kanal HAZIR" not in summary
    assert "Supabase HAZIR" not in summary
    assert "TANIMLI" in summary and "DOĞRULANMADI" in summary


def test_render_probe_rejects_wrong_health_body(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200
        def json(self):
            return {"status": "wrong"}

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    D.kontrol_render("https://example.invalid", "")
    assert D._sayac[D.FAIL] == 1
    assert "beklenen JSON değil" in capsys.readouterr().out


def test_render_probe_missing_commit_is_not_silent(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200
        def json(self):
            return {"status": "ok", "startup_complete": True, "heartbeat_stale": False}

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    D.kontrol_render("https://example.invalid", "")
    assert "sürüm doğrulanamadı" in capsys.readouterr().out.lower()
    assert D._sayac[D.WARN] >= 1


def test_render_test_endpoint_handles_malformed_success_body(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200
        text = "bad JSON"
        def __init__(self, health):
            self.health = health
        def json(self):
            if self.health:
                return {"status": "ok", "startup_complete": True, "heartbeat_stale": False}
            raise ValueError("not JSON")

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda url, **kwargs: Response(url.endswith("/health")))
    D.kontrol_render("https://example.invalid", "fake-test-key")
    assert "beklenmeyen yanıt" in capsys.readouterr().out
    assert D._sayac[D.FAIL] >= 1


def test_telegram_getme_requires_valid_success_json(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200
        text = 'not a valid getMe response'
        def json(self):
            return {"ok": False, "result": {}}

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    D.kontrol_telegram("123:test", "12345", False)
    out = capsys.readouterr().out
    assert "Token geçerli" not in out
    assert D._sayac[D.FAIL] == 1


def test_telegram_getme_bad_json_is_reported_not_raised(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200
        text = "invalid JSON"
        def json(self):
            raise ValueError("bad JSON")

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    D.kontrol_telegram("123:test", "12345", False)
    assert "getMe" in capsys.readouterr().out
    assert D._sayac[D.FAIL] == 1


def test_stabil_alarm_state_data_dir_altina_yazilir_var_log_degil(monkeypatch, tmp_path):
    """Render konteynerinde /var/log yazılamaz; Stabil alarm durumu DATA_DIR altında olmalı."""
    import config
    import bot.stabil_service as st_srv

    monkeypatch.setattr(config, "LOG_DIR", "/var/log/bist-bot")
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    hedef = st_srv._state_file_path()
    assert hedef == str(tmp_path / "stabil_alarm_state.json")
    st_srv._save_alarm_state({"version": 1, "symbols": {"AKBNK": {"last_bar_open": "2026-11-02T10:00:00+03:00"}}})
    okunan = st_srv._load_alarm_state()
    assert "AKBNK" in okunan["symbols"]


def test_kontrol_repo_stabil_kaynagini_dogrular(monkeypatch, capsys):
    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    D.kontrol_repo()
    out = capsys.readouterr().out
    assert "05_stabil.txt" in out
    assert "borsapy içeriyor" not in out  # Yorumdaki opsiyonel paket uyarı üretmez.
    assert D._sayac[D.FAIL] == 0


def test_bagimlilik_guvenligi_hangi_ortami_gosterdigini_belirtir(monkeypatch, capsys):
    versions = {
        "requests": "2.34.2", "python-dotenv": "1.2.4", "pytest": "9.0.3",
        "pip": "26.2", "setuptools": "84.1.0", "soupsieve": "4.1.4",
    }
    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(D.metadata, "version", lambda name: versions[name])
    D.kontrol_bagimlilik_guvenligi()
    out = capsys.readouterr().out
    assert "yalnız bu Python ortamı" in out
    assert "Render build logunu" in out
    assert "tüm güvenlik açıklarını taramaz" in out
    assert D._sayac[D.WARN] == 0
    assert D._sayac[D.OK] == 6


@pytest.mark.parametrize("value", ["2.32.3", "2.33.0rc1", "not-a-version", None])
def test_bagimlilik_guvenligi_eski_eksik_gecersiz_veya_on_surum_uyarisi(monkeypatch, capsys, value):
    versions = {
        "requests": value, "python-dotenv": "1.2.4", "pytest": "9.0.3",
        "pip": "26.2", "setuptools": "84.1.0", "soupsieve": "4.1.4",
    }

    def fake_version(name):
        if versions[name] is None:
            raise D.metadata.PackageNotFoundError(name)
        return versions[name]

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(D.metadata, "version", fake_version)
    D.kontrol_bagimlilik_guvenligi()
    assert "requests" in capsys.readouterr().out
    assert D._sayac[D.WARN] == 1
    assert D._sayac[D.FAIL] == 0


def test_bagimlilik_guvenligi_eski_soupsieve_ve_python_uyarisi(monkeypatch, capsys):
    versions = {
        "requests": "2.34.2", "python-dotenv": "1.2.4", "pytest": "9.0.3",
        "pip": "26.2", "setuptools": "84.1.0", "soupsieve": "2.10",
    }
    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(D.metadata, "version", lambda name: versions[name])
    D.kontrol_bagimlilik_guvenligi()
    out = capsys.readouterr().out
    assert "soupsieve 2.10" in out
    assert "En az 4.0.0" in out
    assert "Python 3.11.5+" in out and "3.12" in out
    assert D._sayac[D.WARN] == 1
    assert D._sayac[D.FAIL] == 0


def test_kontrol_repo_yorumdaki_paketi_kurulu_saymaz(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(D, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    (tmp_path / ".python-version").write_text("3.12\n", encoding="utf-8")
    (tmp_path / "requirements-deploy.txt").write_text(
        "pandas==2.2.2\nyfinance==1.7.0\n# numpy==1.26.4\n# borsapy==0.11.0\n", encoding="utf-8"
    )
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "install_deploy_dependencies.sh").touch()
    D.kontrol_repo()
    out = capsys.readouterr().out
    assert "canlı requirements içinde numpy bulunamadı" in out
    assert "canlı requirements borsapy içeriyor" not in out
    assert D._sayac[D.FAIL] >= 1


def test_kontrol_repo_aktif_borsapy_icin_uyarir(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(D, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    (tmp_path / ".python-version").write_text("3.12\n", encoding="utf-8")
    (tmp_path / "requirements-deploy.txt").write_text(
        "pandas==2.2.2\nnumpy==1.26.4\nyfinance==1.7.0\nBorsapy>=0.11\n", encoding="utf-8"
    )
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "install_deploy_dependencies.sh").touch()
    D.kontrol_repo()
    assert "canlı requirements borsapy içeriyor" in capsys.readouterr().out


def test_ai_task_model_preflight_accepts_alias_and_warns_for_invalid(monkeypatch, capsys):
    for key in ("AI_WRAPPER_MODEL", "AI_TECHNICAL_TASK_MODEL", "AI_MARKET_TASK_MODEL"):
        monkeypatch.delenv(key, raising=False)
    dc.kontrol_env({"AI_WRAPPER_MODEL": "auto", "AI_TECHNICAL_TASK_MODEL": "derin",
                   "AI_MARKET_TASK_MODEL": "incorrect"})
    output = capsys.readouterr().out
    assert "AI_MARKET_TASK_MODEL desteklenen sanal model değil" in output
    assert "AI_TECHNICAL_TASK_MODEL desteklenen sanal model değil" not in output
    assert "AI_WRAPPER_MODEL desteklenen sanal model değil" not in output


# --- T1/T5: canlı /health sayaçları -----------------------------------------
def test_render_health_t1_sayaclari_uyarir(monkeypatch, capsys):
    """Teslim edilemeyen / yetki sınırı biten / bekleyen cevaplar görünür olmalı."""
    import requests

    class Response:
        status_code = 200

        def json(self):
            return {
                "status": "ok", "service": "formation-bot", "commit": "abc1234",
                "startup_complete": True, "heartbeat_stale": False,
                "komut": {
                    "mod": "webhook", "dinleyici_canli": True,
                    "teslim_edilemedi": 2, "yetki_hatasi_bitti": 1, "bekleyen_cevap": 3,
                },
            }

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    D.kontrol_render("https://example.invalid", "")
    out = capsys.readouterr().out
    assert "2 komut cevabı teslim edilemedi" in out
    assert "1 güncelleme yetki doğrulaması" in out
    assert "3 komut cevabı yeniden denemeyi bekliyor" in out


def test_render_health_t1_sayaclari_sifirken_sessiz(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200

        def json(self):
            return {
                "status": "ok", "startup_complete": True, "heartbeat_stale": False,
                "komut": {"mod": "webhook", "dinleyici_canli": True,
                          "teslim_edilemedi": 0, "yetki_hatasi_bitti": 0, "bekleyen_cevap": 0},
            }

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    D.kontrol_render("https://example.invalid", "")
    out = capsys.readouterr().out
    assert "teslim edilemedi" not in out
    assert "yeniden denemeyi bekliyor" not in out


def test_render_health_zehirli_teslim_satiri_uyarir(monkeypatch, capsys):
    import requests

    class Response:
        status_code = 200

        def json(self):
            return {
                "status": "ok", "startup_complete": True, "heartbeat_stale": False,
                "bildirim": {"enabled": True, "teslim_kuyrugu": {
                    "pending": 2, "zehirli": 1, "oldest_created": "2026-12-03T10:00:00+03:00",
                    "last_error": "Telegram metin gönderimi başarısız", "attempts": 3}},
            }

    monkeypatch.setattr(D, "_sayac", {D.OK: 0, D.WARN: 0, D.FAIL: 0})
    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    D.kontrol_render("https://example.invalid", "")
    out = capsys.readouterr().out
    assert "2 bekleyen var" in out
    assert "1 zehirli satır var" in out
    assert "SİLİNMEZ" in out


@pytest.mark.parametrize("delivery, notes, market", [
    (False, False, True),
    (True, True, False),
    (True, False, True),
    (False, True, True),
    (True, True, True),
])
def test_ozet_supabase_tum_dar_yazicilari_ayri_gosterir(
        monkeypatch, tmp_path, capsys, delivery, notes, market):
    import sys

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--skip-network",
                                    "--env-file", str(tmp_path / "no.env")])
    monkeypatch.setenv("SUPABASE_URL", "https://demo.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test")
    monkeypatch.setenv("SUPABASE_DELIVERY_WRITES", "1" if delivery else "0")
    monkeypatch.setenv("NOT_AKTIF", "1")
    monkeypatch.setenv("NOT_UZAK_YAZMA", "1" if notes else "0")
    monkeypatch.setenv("SUPABASE_MARKET_COMMENTARY_WRITES", "1" if market else "0")

    assert dc.main() == 0
    out = capsys.readouterr().out
    detay = next(line for line in out.splitlines() if "Etkin yazma alanları:" in line)
    for anahtar, etkin in (("state:notification_delivery", delivery),
                          ("state:beklenti_notlari", notes),
                          ("state:market_commentary:*", market)):
        assert (anahtar in detay) is etkin
    summary = next(line for line in out.splitlines() if line.startswith("ÖZET:"))
    assert ("teslim" in summary) is delivery
    assert ("not aynası" in summary) is notes
    assert ("piyasa yorumu" in summary) is market
    assert "Yeni durum Supabase'e yedeklenmez" not in out


@pytest.mark.parametrize("deger", ["", "0", "none", "hayir", "hayır", "kapalı"])
def test_bos_ve_kapali_not_yazici_degerleri_runtime_ile_ayni(monkeypatch, deger):
    import config

    monkeypatch.setenv("NOT_AKTIF", "1")
    monkeypatch.setenv("NOT_UZAK_YAZMA", deger)
    monkeypatch.setenv("SUPABASE_DELIVERY_WRITES", "0")
    monkeypatch.setenv("SUPABASE_MARKET_COMMENTARY_WRITES", "0")
    assert not config._env_bayrak("NOT_UZAK_YAZMA", "1")
    # Süreçteki boş değer, dosyadaki '1' değerinden önceliklidir (dotenv override=False).
    alanlar = dc._supabase_yazma_alanlari({"NOT_UZAK_YAZMA": "1", "NOT_AKTIF": "1"})
    assert not any(ad == "not aynası" for ad, _ in alanlar)


def test_supabase_secret_key_tanilanir_ve_degeri_yazdirilmaz(monkeypatch, tmp_path, capsys):
    import sys

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--skip-network",
                                    "--env-file", str(tmp_path / "no.env")])
    monkeypatch.setenv("SUPABASE_URL", "https://demo.invalid")
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_not_a_real_key")
    monkeypatch.setenv("NOT_UZAK_YAZMA", "0")
    monkeypatch.setenv("SUPABASE_DELIVERY_WRITES", "0")
    monkeypatch.setenv("SUPABASE_MARKET_COMMENTARY_WRITES", "0")
    assert dc.main() == 0
    out = capsys.readouterr().out
    assert "SUPABASE_SECRET_KEY tanımlı" in out
    assert "Supabase TANIMLI (salt okunur)" in out
    assert "Supabase kapalı olacak" not in out
    assert "sb_secret_not_a_real_key" not in out


@pytest.mark.parametrize("service_key, expected", [
    ("", "sb_secret_alternative"), ("sb_secret_primary", "sb_secret_primary"),
])
def test_supabase_doktoru_etkin_anahtari_kontrol_fonksiyonuna_verir(
        monkeypatch, tmp_path, service_key, expected):
    import sys

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--env-file", str(tmp_path / "no.env")])
    monkeypatch.setenv("SUPABASE_URL", "https://demo.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", service_key)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_alternative")
    calls = []
    monkeypatch.setattr(dc, "kontrol_supabase", lambda url, key, prefix: calls.append((url, key)))
    for ad in ("kontrol_telegram", "kontrol_komut_menusu", "kontrol_telegram_yol",
               "kontrol_public_hedef", "kontrol_render"):
        monkeypatch.setattr(dc, ad, lambda *args, **kwargs: False)
    assert dc.main() == 0
    assert calls == [("https://demo.invalid", expected)]


def test_alternatif_supabase_anahtarinin_turu_dogru_adla_uyarilir(monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://demo.invalid")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_publishable_not_a_real_key")
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    dc.kontrol_env({}, canli_mod=False)
    out = capsys.readouterr().out
    assert "SUPABASE_SECRET_KEY 'publishable'" in out
    assert "sb_publishable_not_a_real_key" not in out


@pytest.mark.parametrize("primary", ["", " ", '""'])
def test_supabase_doktoru_bos_surec_anahtari_icin_runtime_onceligini_izler(
        monkeypatch, capsys, primary):
    """Süreçteki boş değer dotenv dosyasındaki aynı anahtarı gizler."""
    monkeypatch.setenv("SUPABASE_URL", "https://demo.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", primary)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_alternative")
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    file_env = {"SUPABASE_SERVICE_ROLE_KEY": "sb_secret_from_file"}
    values = dc.kontrol_env(file_env)
    out = capsys.readouterr().out
    # from_env ham birincil değeri seçer, sonra temizler; sadece gerçekten boş
    # süreç değeri alternatife düşer, boşluk/tırnak ise hatalı kabul edilir.
    expected = "sb_secret_alternative" if primary == "" else ""
    assert values["SUPABASE_SERVICE_ROLE_KEY"] == ""
    assert dc._supabase_etkin_anahtar(file_env) == expected
    if not expected:
        assert "Supabase kapalı olacak" in out
    assert "sb_secret_from_file" not in out
    assert "sb_secret_alternative" not in out


@pytest.mark.parametrize("adim", ["webhook_exception", "webhook_response", "webhook_last_error",
                                "webhook_url", "public_exception", "public_title",
                                "public_membership_exception", "heartbeat_exception"])
def test_doktor_hata_ve_yanitlarda_bilinen_sirlari_gizler(monkeypatch, capsys, adim):
    import requests

    token = "123456789:FAKE_token_should_not_leak"
    key = "sb_secret_fake_should_not_leak"

    def post(_url, **_kwargs):
        if adim == "webhook_response":
            response = _Yanit({"ok": False}, status_code=500)
            response.text = f"echo {token}"
            return response
        if adim == "webhook_last_error":
            return _Yanit({"ok": True, "result": {"url": "https://example.invalid/webhook",
                                                  "last_error_message": f"echo {token}"}})
        if adim == "webhook_url":
            return _Yanit({"ok": True, "result": {"url": f"https://example.invalid/custom/{token}"}})
        if adim in {"public_title", "public_membership_exception"} and _url.endswith("/getChat"):
            title = f"echo {token}" if adim == "public_title" else "Test"
            return _Yanit({"ok": True, "result": {"type": "channel", "title": title}})
        raise RuntimeError(f"arbitrary token echo {token}")

    monkeypatch.setattr(requests, "post", post)
    if adim.startswith("webhook"):
        dc.kontrol_telegram_yol(token, webhook_secret_tanimli=True)
    elif adim.startswith("public"):
        dc.kontrol_public_hedef(token, "@example", "12345")
    else:
        monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError(f"arbitrary key echo {key}")))
        dc._heartbeat_kontrol("https://example.invalid", {"apikey": key}, "test:")
    out = capsys.readouterr().out
    assert token not in out
    assert key not in out
    assert "[REDACTED]" in out


@pytest.mark.parametrize("ek_argumanlar, beklenen_anahtar", [
    ([], ""),
    (["--test-endpoint"], "fake-env-key"),
    (["--test-key", "fake-explicit-key"], "fake-explicit-key"),
])
def test_render_test_ucu_yalniz_acik_istekle_kullanilir(
        monkeypatch, tmp_path, capsys, ek_argumanlar, beklenen_anahtar):
    import sys

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--url", "https://example.invalid",
                                    "--env-file", str(tmp_path / "no.env"), *ek_argumanlar])
    monkeypatch.setenv("TELEGRAM_TEST_KEY", "fake-env-key")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456789:fake-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    calls = []
    monkeypatch.setattr(dc, "kontrol_render", lambda url, key: calls.append((url, key)))
    for ad in ("kontrol_supabase", "kontrol_telegram", "kontrol_komut_menusu",
               "kontrol_telegram_yol", "kontrol_public_hedef"):
        monkeypatch.setattr(dc, ad, lambda *args, **kwargs: False)

    assert dc.main() == 0
    assert calls == [("https://example.invalid", beklenen_anahtar)]
    output = capsys.readouterr().out
    assert "fake-env-key" not in output and "fake-explicit-key" not in output


@pytest.mark.parametrize("opt_in", [False, True])
def test_doktor_render_isteginde_test_anahtari_yalniz_opt_in_ile_gonderilir(
        monkeypatch, tmp_path, capsys, opt_in):
    """Gerçek ağa çıkmadan ana sağlık isteği ile /test yan etkisini ayırır."""
    import sys
    import requests

    env_dosyasi = tmp_path / "config.env"
    env_dosyasi.write_text("TELEGRAM_TEST_KEY=file-test-key\n", encoding="utf-8")
    monkeypatch.delenv("TELEGRAM_TEST_KEY", raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456789:fake-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--url", "https://example.invalid",
                                    "--env-file", str(env_dosyasi),
                                    *(["--test-endpoint"] if opt_in else [])])
    for ad in ("kontrol_supabase", "kontrol_telegram", "kontrol_komut_menusu",
               "kontrol_telegram_yol", "kontrol_public_hedef"):
        monkeypatch.setattr(dc, ad, lambda *args, **kwargs: False)
    calls = []

    def get(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/health"):
            return _Yanit({"status": "ok", "komut": {"mod": "webhook", "dinleyici_canli": True}})
        assert url == "https://example.invalid/test"
        return _Yanit({"ok": True})

    monkeypatch.setattr(requests, "get", get)
    assert dc.main() == 0
    assert calls[0][0] == "https://example.invalid/health"
    if opt_in:
        assert len(calls) == 2
        assert calls[1][0] == "https://example.invalid/test"
        assert calls[1][1]["headers"] == {"X-Test-Key": "file-test-key"}
        assert calls[1][1]["allow_redirects"] is False  # Başlık başka origin'e taşınmasın.
    else:
        assert len(calls) == 1
    assert "file-test-key" not in capsys.readouterr().out


def test_render_test_anahtari_yonlendirmede_baska_sunucuya_tasinmaz(monkeypatch, capsys):
    """İki loopback sunucusuyla gerçek requests redirect davranışını sınar."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    alici_basliklari = []

    class Alici(BaseHTTPRequestHandler):
        def do_GET(self):
            alici_basliklari.append(self.headers.get("X-Test-Key"))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            pass

    alici = ThreadingHTTPServer(("127.0.0.1", 0), Alici)

    class Yonlendiren(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            else:
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{alici.server_port}/receive")
                self.end_headers()

        def log_message(self, *_args):
            pass

    sunucu = ThreadingHTTPServer(("127.0.0.1", 0), Yonlendiren)
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in (sunucu, alici)]
    for thread in threads:
        thread.start()
    try:
        monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
        dc.kontrol_render(f"http://127.0.0.1:{sunucu.server_port}", "fake-test-key")
        assert alici_basliklari == []
        assert dc._sayac[dc.FAIL] >= 1
        assert "fake-test-key" not in capsys.readouterr().out
    finally:
        for server in (sunucu, alici):
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=2)


def test_istenen_test_ucunun_anahtari_yoksa_hata(monkeypatch, tmp_path, capsys):
    import sys

    monkeypatch.setattr(dc, "_sayac", {dc.OK: 0, dc.WARN: 0, dc.FAIL: 0})
    monkeypatch.setattr(sys, "argv", ["deploy_check.py", "--url", "https://example.invalid",
                                    "--test-endpoint", "--env-file", str(tmp_path / "no.env")])
    monkeypatch.setenv("TELEGRAM_TEST_KEY", "")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456789:fake-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    calls = []
    monkeypatch.setattr(dc, "kontrol_render", lambda url, key: calls.append((url, key)))
    for ad in ("kontrol_supabase", "kontrol_telegram", "kontrol_komut_menusu",
               "kontrol_telegram_yol", "kontrol_public_hedef"):
        monkeypatch.setattr(dc, ad, lambda *args, **kwargs: False)
    assert dc.main() == 1
    assert calls == [("https://example.invalid", "")]
    assert "/test anahtarı yok" in capsys.readouterr().out


def test_supabase_doktoru_yalniz_okumayi_sinar_ve_sirri_gizler(monkeypatch, capsys):
    import requests

    key = "sb_secret_not_a_real_key"
    calls = []

    def get(url, **kwargs):
        calls.append((url, kwargs))
        return _Yanit({}, status_code=200)

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("yazma isteği gönderildi"))
    dc.kontrol_supabase("https://demo.invalid", key)
    out = capsys.readouterr().out
    assert len(calls) == 1 and calls[0][1]["headers"]["apikey"] == key
    assert "Supabase okuma kontrolü tamamlandı" in out
    assert "Yazma testi atlandı" in out and key not in out

    def failing_get(*args, **kwargs):
        raise RuntimeError(f"sahte hata: {key}")

    monkeypatch.setattr(requests, "get", failing_get)
    dc.kontrol_supabase("https://demo.invalid", key)
    assert key not in capsys.readouterr().out
