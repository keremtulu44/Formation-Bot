"""MCP işlem katmanı: yetki, asenkron sonuç ve Telegram'dan bağımsızlık."""

from __future__ import annotations

import base64
import json
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import config
from bot import commands, mcp_actions as actions, notes_service
from state.notes import NotDefteri


@pytest.fixture(autouse=True)
def _temiz_islem_ortami(monkeypatch):
    monkeypatch.setattr(config, "MCP_ACTIONS_ENABLED", True)
    monkeypatch.setattr(config, "ACTIVE_STOCKS", ["THYAO", "GARAN"])
    actions.reset_action_manager_for_tests()
    yield
    actions.reset_action_manager_for_tests()


def _wait(job_id: str, timeout: float = 4.0) -> dict:
    bitis = time.monotonic() + timeout
    son = {}
    while time.monotonic() < bitis:
        son = actions.get_action_status(job_id)
        if son.get("islem_durumu") in {"tamamlandi", "hata"}:
            return son
        time.sleep(0.01)
    pytest.fail(f"Job zamanında bitmedi: {son}")


def test_islem_bayragi_yalniz_acik_opt_in_degerlerini_kabul_eder(monkeypatch):
    for deger in ("1", "true", "on", "yes", " TRUE "):
        monkeypatch.setenv("MCP_ACTIONS_ENABLED", deger)
        assert config._env_opt_in("MCP_ACTIONS_ENABLED") is True
    for deger in ("", "0", "false", "off", "no", "garbage", "evet"):
        monkeypatch.setenv("MCP_ACTIONS_ENABLED", deger)
        assert config._env_opt_in("MCP_ACTIONS_ENABLED") is False


def test_islem_kapisi_fail_closed_ve_giris_dogrulama(monkeypatch):
    monkeypatch.setattr(config, "MCP_ACTIONS_ENABLED", False)
    sonuc = actions.request_scan(["THYAO"])
    assert sonuc["durum"] == "hata"
    assert sonuc["hata_tipi"] == "mcp_islemleri_kapali"
    assert actions.list_action_jobs()["adet"] == 0

    monkeypatch.setattr(config, "MCP_ACTIONS_ENABLED", True)
    assert actions.request_scan([])["hata_tipi"] == "gecersiz_symbols"
    assert actions.request_scan(["XU100"])["hata_tipi"] == "evren_disi_sembol"
    assert actions.run_ai_analysis("XU100")["hata_tipi"] == "hisse_disi"
    assert actions.generate_chart("THYAO", "3h")["hata_tipi"] == "gecersiz_tf"
    assert actions.create_note("THYAO", "ab")["hata_tipi"] == "gecersiz_beklenti"
    assert actions.set_note_result(1, "belki")["hata_tipi"] == "gecersiz_sonuc"


def test_ai_islemi_capture_metni_ile_tamamlanir(monkeypatch):
    main = SimpleNamespace(
        _ai_is_kilidi=threading.Lock(), _ai_aktif_is={}, _deque_manager_ref=None)

    def calistir(istek, notifier, _yonetici):
        assert istek == {"hisse": "THYAO", "tf": "4h"}
        notifier.send_text("AI SONUC")

    main._ai_isi_calistir = calistir
    monkeypatch.setattr(actions, "_main", lambda: main)
    monkeypatch.setattr("ai_prompt.service.is_ai_configured", lambda: True)

    accepted = actions.run_ai_analysis("thyao.is", "4s")
    assert accepted["durum"] == "var"
    final = _wait(accepted["job_id"])
    assert final["islem_durumu"] == "tamamlandi"
    assert final["sonuc"]["message"] == "AI SONUC"
    assert final["sonuc"]["telegram_gonderildi"] is False
    assert main._ai_aktif_is == {}


def test_ai_hata_metni_sir_sizdirmaz(monkeypatch):
    main = SimpleNamespace(
        _ai_is_kilidi=threading.Lock(), _ai_aktif_is={}, _deque_manager_ref=None)

    def calistir(_istek, notifier, _yonetici):
        notifier.send_text("❌ AI_WRAPPER_API_KEY=SUPERSECRET başarısız")

    main._ai_isi_calistir = calistir
    monkeypatch.setattr(actions, "_main", lambda: main)
    monkeypatch.setattr("ai_prompt.service.is_ai_configured", lambda: True)
    monkeypatch.setenv("AI_WRAPPER_API_KEY", "SUPERSECRET")

    accepted = actions.run_ai_analysis("THYAO")
    final = _wait(accepted["job_id"])
    assert final["durum"] == "hata"
    assert "SUPERSECRET" not in json.dumps(final, ensure_ascii=False)


def test_grafik_base64_doner_ve_gecici_dosyayi_siler(monkeypatch, tmp_path):
    png = tmp_path / "mcp-chart.png"
    main = SimpleNamespace(
        _grafik_is_kilidi=threading.Lock(), _grafik_aktif_is={},
        _deque_manager_ref=None)

    def calistir(istek, notifier, _yonetici):
        assert istek["tfler"] == ("4h",)
        png.write_bytes(b"PNG-TEST")
        assert notifier.grafik_toplu_gonder([(str(png), "caption")]) == [True]
        notifier.send_text("grafik hazır")

    main._grafik_isi_calistir = calistir
    monkeypatch.setattr(actions, "_main", lambda: main)

    accepted = actions.generate_chart("THYAO", "4h", detail=False)
    final = _wait(accepted["job_id"])
    assert final["islem_durumu"] == "tamamlandi"
    image = final["sonuc"]["images"][0]
    assert base64.b64decode(image["base64"]) == b"PNG-TEST"
    assert image["timeframe"] == "4h"
    assert final["sonuc"]["telegram_gonderildi"] is False
    assert not png.exists()
    assert main._grafik_aktif_is == {}


def test_not_olustur_guncelle_sil_ve_structured_okuma(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "NOT_AKTIF", True)
    monkeypatch.setattr(config, "NOT_AI", False)
    ledger = NotDefteri(data_dir=str(tmp_path))
    monkeypatch.setattr(notes_service, "_DEFTER", ledger)
    monkeypatch.setattr(notes_service, "_uzak_kaydet", lambda: None)
    monkeypatch.setattr(commands, "_pkg", SimpleNamespace(_deque_manager_ref=None))

    accepted = actions.create_note("THYAO", "312,40 üstü kapanış", "3 gün")
    created = _wait(accepted["job_id"])
    assert created["islem_durumu"] == "tamamlandi"
    note_id = created["sonuc"]["note_id"]
    assert note_id == 1
    assert created["sonuc"]["record_verified"] is True
    assert actions.get_note(note_id)["note"]["sembol"] == "THYAO"

    updated = _wait(actions.set_note_result(note_id, "oldu")["job_id"])
    assert updated["sonuc"]["note"]["durum"] == "oldu"
    deleted = _wait(actions.delete_note(note_id)["job_id"])
    assert deleted["sonuc"]["deleted_note_id"] == note_id
    assert actions.get_note(note_id)["durum"] == "yok"
    assert ledger.kayitlar() == []


def test_tarama_ana_dongu_kancasiyla_tamamlanir(monkeypatch):
    lock = threading.Lock()
    main = SimpleNamespace(
        _scan_request_lock=lock, _scan_job_request=None, _scan_job_queue=[],
        last_run_stats={})
    monkeypatch.setattr(actions, "_main", lambda: main)

    def istek_oluştur(_tip, _arguman):
        request = {
            "tip": "tara", "arguman": "THYAO", "hisseler": ["THYAO"],
            "istek_zamani": "2026-12-25T00:00:00+00:00", "hedef_sohbet": "",
        }
        main._scan_job_request = request
        return "🔍 Analiz başlatılıyor"

    monkeypatch.setattr(commands, "_manuel_tarama_istegi", istek_oluştur)
    accepted = actions.request_scan(["THYAO"])
    bitis = time.monotonic() + 4
    while time.monotonic() < bitis:
        pending = actions.get_action_status(accepted["job_id"])
        if pending.get("islem_durumu") == "ana_dongude_bekliyor":
            break
        time.sleep(0.01)
    else:
        pytest.fail(f"Tarama job'ı ana döngüye alınmadı: {pending}")
    request = main._scan_job_request
    assert request["mcp_job_id"] == accepted["job_id"]

    # Aynı parametreli fakat MCP'ye ait olmayan istek job'u tamamlayamaz.
    telegram_request = dict(request)
    telegram_request.pop("mcp_job_id", None)
    telegram_request.pop("mcp_kaynak", None)
    assert actions.scan_tamamlandi(
        telegram_request, {"status": "tamamlandi"}) is False
    assert actions.get_action_status(accepted["job_id"])["islem_durumu"] == "ana_dongude_bekliyor"

    class Notifier:
        def __init__(self):
            self.calls = []

        def send_text(self, text):
            self.calls.append(("dm", text))
            return True, "ok"

        def send_to_chat(self, text, chat_id):
            self.calls.append((chat_id, text))
            return True

    notifier = Notifier()

    def fake_tamamlama(_context, req, _result, notifier_arg):
        # Gerçek extracted gövdenin sırası: önce bildirim, sonra iç kuyruk temizliği.
        assert notifier_arg is None
        commands._manuel_tarama_mesaji_gonder(req, "MCP sonucu", notifier)
        commands._manuel_istegi_bitir(req)

    def fake_bitir(_context, req):
        assert main._scan_job_request is req
        main._scan_job_request = None

    monkeypatch.setattr(commands._manual_scan, "_manuel_tarama_tamamla", fake_tamamlama)
    monkeypatch.setattr(commands._manual_scan, "_manuel_istegi_bitir", fake_bitir)
    commands._manuel_tarama_tamamla(
        request, {"status": "tamamlandi", "requested": 1, "processed": 1}, notifier)
    assert notifier.calls == []  # MCP sonucu Telegram'a sızmaz
    assert main._scan_job_request is None
    final = actions.get_action_status(accepted["job_id"])
    assert final["islem_durumu"] == "tamamlandi"
    assert final["sonuc"]["scan"]["processed"] == 1


def test_job_hatasi_ham_exception_icermiyor(monkeypatch):
    def bozuk(_job_id, _params):
        raise RuntimeError("MCP_TOKEN=GIZLI_DEĞER")

    monkeypatch.setattr(actions, "_ai_islemi", bozuk)
    accepted = actions.run_ai_analysis("THYAO")
    final = _wait(accepted["job_id"])
    assert final["islem_durumu"] == "hata"
    assert "GIZLI_DEĞER" not in json.dumps(final, ensure_ascii=False)
    assert final["hata_tipi"] == "RuntimeError"


def test_tarama_son_statistik_kendi_istegini_kanitlamaz(monkeypatch):
    main = SimpleNamespace(
        _scan_request_lock=threading.Lock(), _scan_job_request=None, _scan_job_queue=[],
        last_run_stats={
            "status": "tamamlandi", "requested": 1, "processed": 1,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        })
    monkeypatch.setattr(actions, "_main", lambda: main)
    monkeypatch.setattr(
        commands, "_manuel_tarama_istegi",
        lambda _tip, _arguman: "🔍 Analiz başlatılıyor")

    accepted = actions.request_scan(["THYAO"])
    final = _wait(accepted["job_id"])
    assert final["islem_durumu"] == "hata"
    assert final["hata_tipi"] == "tarama_istegi_yakalanamadi"


def test_tarama_zaman_asimi_acik_hata_yapar(monkeypatch):
    monkeypatch.setattr(actions, "_SCAN_JOB_TIMEOUT_SN", 0.05)
    main = SimpleNamespace(
        _scan_request_lock=threading.Lock(), _scan_job_request=None, _scan_job_queue=[],
        last_run_stats={})
    monkeypatch.setattr(actions, "_main", lambda: main)

    def istek_oluştur(_tip, _arguman):
        main._scan_job_request = {
            "tip": "tara", "arguman": "THYAO", "hisseler": ["THYAO"],
            "istek_zamani": datetime.now(timezone.utc).isoformat(),
            "hedef_sohbet": "-100", "basladi": False,
        }
        return "🔍 Analiz başlatılıyor"

    monkeypatch.setattr(commands, "_manuel_tarama_istegi", istek_oluştur)
    accepted = actions.request_scan(["THYAO"])
    final = _wait(accepted["job_id"], timeout=2)
    assert final["islem_durumu"] == "hata"
    assert final["hata_tipi"] == "tarama_zaman_asimi"
    assert main._scan_job_request["hedef_sohbet"] == ""


def test_canli_ana_dongu_joblari_kuyruk_sinirini_asmaz(monkeypatch):
    monkeypatch.setattr(config, "MCP_ACTION_QUEUE_LIMIT", 1)
    accepted = actions._MANAGER.submit(
        "request_scan", lambda _job_id, _params: actions._PENDING, {})
    assert accepted["job_id"]
    with pytest.raises(RuntimeError):
        actions._MANAGER.submit(
            "request_scan", lambda _job_id, _params: actions._PENDING, {})
    assert len(actions.list_action_jobs()["kayitlar"]) == 1


def test_nested_sonuc_sir_maskeleme_ve_metin_siniri(monkeypatch):
    monkeypatch.setenv("AI_WRAPPER_API_KEY", "SUPERSECRET")

    def sonuclu(_job_id, _params):
        return {
            "durum": "var",
            "nested": {
                "SUPERSECRET": "değer",
                "authorization": "Bearer SUPERSECRET",
                "items": ["x" * 20_000, {"token": "SUPERSECRET"}],
            },
        }

    accepted = actions._submit("run_ai_analysis", sonuclu, {})
    final = _wait(accepted["job_id"])
    payload = json.dumps(final, ensure_ascii=False)
    assert "SUPERSECRET" not in payload
    assert len(final["sonuc"]["nested"]["items"][0]) <= actions._MAX_RESULT_STRING_CHARS


def test_grafik_sinir_asilan_dosya_temizlenir(monkeypatch, tmp_path):
    monkeypatch.setattr(actions, "_MAX_IMAGE_BYTES", 8)
    png = tmp_path / "too-large.png"
    png.write_bytes(b"123456789")
    main = SimpleNamespace(
        _grafik_is_kilidi=threading.Lock(), _grafik_aktif_is={},
        _deque_manager_ref=None)

    def calistir(_istek, notifier, _yonetici):
        assert notifier.grafik_toplu_gonder([(str(png), "caption")]) == [False]

    main._grafik_isi_calistir = calistir
    monkeypatch.setattr(actions, "_main", lambda: main)
    accepted = actions.generate_chart("THYAO")
    final = _wait(accepted["job_id"])
    assert final["islem_durumu"] == "hata"
    assert not png.exists()


def test_tamamlama_sonrasi_pending_durumu_geriye_sarmaz():
    def handler(job_id, _params):
        request = {"mcp_job_id": job_id, "mcp_kaynak": "mcp", "hisseler": ["THYAO"]}
        assert actions.scan_tamamlandi(
            request, {"status": "tamamlandi", "requested": 1, "processed": 1})
        return actions._PENDING

    accepted = actions._MANAGER.submit("request_scan", handler, {})
    final = _wait(accepted["job_id"])
    assert final["islem_durumu"] == "tamamlandi"
    assert final["sonuc"]["scan"]["processed"] == 1


def test_not_basari_metni_structured_kayit_dogrulamasi(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "NOT_AKTIF", True)
    ledger = NotDefteri(data_dir=str(tmp_path))
    monkeypatch.setattr(notes_service, "_DEFTER", ledger)
    monkeypatch.setattr(
        commands, "_komut_not", lambda _arguman: "✍️ Kaydedildi · THYAO")

    accepted = actions.create_note("THYAO", "312,40 üstü kapanış")
    final = _wait(accepted["job_id"])
    assert final["islem_durumu"] == "hata"
    assert final["hata_tipi"] == "not_dogrulanamadi"
    assert ledger.kayitlar() == []
