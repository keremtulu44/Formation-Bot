"""Do not start new external work after SIGTERM arrives during startup."""

from datetime import time

import pytest

import bot.app as app
import main as M


def test_shutdown_during_startup_prevents_new_telegram_and_provider_work(monkeypatch):
    calls = []

    class Manager:
        def __init__(self, **_kwargs):
            pass

        def save_all(self):
            calls.append("save_all")

    class Notifier:
        enabled = public_enabled = True

        def __init__(self, **_kwargs):
            pass

        def check_connection(self):
            calls.append("connection started")
            M._shutdown_requested = True  # signal while getMe was in flight

        def check_public_connection(self):
            pytest.fail("new public API call after shutdown")

    def forbidden(*_args, **_kwargs):
        pytest.fail("new Telegram/provider work after shutdown")

    monkeypatch.setattr(M, "_shutdown_requested", False)
    monkeypatch.setattr(M, "ACTIVE_STOCKS", [])
    monkeypatch.setattr(M, "_telegram_listener_ref", None)
    for name in ("_startup_ready", "_supabase_store_ref", "_deque_manager_ref",
                 "_lifecycle_manager_ref", "_notifier_ref", "_telegram_update_processor_ref"):
        monkeypatch.setattr(M, name, getattr(M, name))
    monkeypatch.setattr(app.SupabaseStore, "from_env", lambda **_: None)
    monkeypatch.setattr(app, "StockDequeManager", Manager)
    monkeypatch.setattr(app, "PatternLifecycleManager", lambda **_: object())
    monkeypatch.setattr(app, "TelegramNotifier", Notifier)
    monkeypatch.setattr(app._state_persistence, "gonderim_durumu_yukle", lambda: {})
    for name in ("setup_logging", "son_tarama_yukle", "_formation_history_baslangic_kontrolu",
                 "digest_tamponu_yukle", "_gunluk_sayac_yukle", "son_tarama_kaydet",
                 "digest_tamponu_kaydet", "write_heartbeat", "_tekil_ornek_kontrolu"):
        monkeypatch.setattr(M, name, lambda *_args, **_kwargs: None)
    for name in ("_kacirilan_digest_ozeti", "_acil_kuyruk_acilista_isle",
                 "_telegram_komut_katmanini_kur", "fetch_1h_stocks_paced"):
        monkeypatch.setattr(M, name, forbidden)
    monkeypatch.setattr(M, "_render_runtime_status_init", lambda: {})
    monkeypatch.setattr(M, "_evren_olcek_uyarisi", lambda: "")
    monkeypatch.setattr(M, "_ozet_isaretlerini_yukle", lambda: ({}, {}))
    monkeypatch.setattr(M, "_parse_deferred_alert_digest_time", lambda: time(18, 45))
    monkeypatch.setattr(M, "_parse_post_close_analysis_time", lambda: time(20, 0))
    monkeypatch.setattr(M, "_effective_summary_hours", lambda: [])
    monkeypatch.setattr(M, "_gece_mum_yenileme_son_gun_oku", lambda: None)
    monkeypatch.setattr(M, "create_yahoo_pacer", lambda: object())
    app.main_loop()
    assert calls == ["connection started", "save_all"]
    assert M._startup_ready is False
    assert M._telegram_update_processor_ref is None


def test_shutdown_during_supabase_ping_prevents_following_remote_work(monkeypatch):
    calls = []

    class Store:
        writable = False

        def ping(self):
            calls.append("supabase ping")
            M._shutdown_requested = True  # SIGTERM while the first request is in flight

        def get_many(self, _keys):
            pytest.fail("new remote read after shutdown")

        def ornek_bildir(self, *_args, **_kwargs):
            pytest.fail("new instance write after shutdown")

    class Manager:
        def __init__(self, **_kwargs):
            pass

        def save_all(self):
            calls.append("save_all")

    class Notifier:
        enabled = public_enabled = False

        def __init__(self, **_kwargs):
            pass

    class Karne:
        dosya = "test"

        def boyut(self):
            return 0

        def buda(self):
            pytest.fail("kapanışta yerel karne budaması başlatıldı")

    def forbidden(*_args, **_kwargs):
        pytest.fail("new Telegram/provider work after shutdown")

    from research import replay_egitim
    from state import formation_mirror

    monkeypatch.setattr(replay_egitim, "havuz_baslat", lambda: None)
    monkeypatch.setattr(formation_mirror, "hydrate_all_open", forbidden)
    monkeypatch.setattr(M, "_shutdown_requested", False)
    monkeypatch.setattr(M, "ACTIVE_STOCKS", [])
    monkeypatch.setattr(M, "_telegram_listener_ref", None)
    for name in ("_startup_ready", "_supabase_store_ref", "_deque_manager_ref",
                 "_lifecycle_manager_ref", "_notifier_ref", "_telegram_update_processor_ref"):
        monkeypatch.setattr(M, name, getattr(M, name))
    monkeypatch.setattr(app.SupabaseStore, "from_env", lambda **_: Store())
    monkeypatch.setattr(app.config, "NOT_AKTIF", False)
    monkeypatch.setattr(app.config, "supabase_delivery_writes_enabled", lambda: False)
    monkeypatch.setattr(app, "StockDequeManager", Manager)
    monkeypatch.setattr(app, "PatternLifecycleManager", lambda **_: object())
    monkeypatch.setattr(app, "TelegramNotifier", Notifier)
    monkeypatch.setattr(app._state_persistence, "gonderim_durumu_yukle", lambda: {})
    for name in ("setup_logging", "_formation_history_baslangic_kontrolu",
                 "_gunluk_sayac_yukle", "son_tarama_kaydet", "digest_tamponu_kaydet",
                 "write_heartbeat"):
        monkeypatch.setattr(M, name, lambda *_args, **_kwargs: None)
    for name in ("_tekil_ornek_kontrolu", "_kacirilan_digest_ozeti",
                 "_acil_kuyruk_acilista_isle", "_telegram_komut_katmanini_kur",
                 "fetch_1h_stocks_paced"):
        monkeypatch.setattr(M, name, forbidden)
    monkeypatch.setattr(M, "_karne_al", lambda: Karne())
    # Bunlar yerel yükleyicilerdir; kapanışta çağrılmaları istenir. Adaptörün
    # store=None politikası ayrı testte gerçek dosya/store ile kanıtlanır.
    monkeypatch.setattr(M, "son_tarama_yukle", lambda *_args, **_kwargs: 0)
    monkeypatch.setattr(M, "digest_tamponu_yukle", lambda *_args, **_kwargs: 0)
    monkeypatch.setattr(M, "_ozet_isaretlerini_yukle", lambda: ({}, {}))
    monkeypatch.setattr(M, "_render_runtime_status_init", lambda: {})
    monkeypatch.setattr(M, "_evren_olcek_uyarisi", lambda: "")
    monkeypatch.setattr(M, "_parse_deferred_alert_digest_time", lambda: time(18, 45))
    monkeypatch.setattr(M, "_parse_post_close_analysis_time", lambda: time(20, 0))
    monkeypatch.setattr(M, "_effective_summary_hours", lambda: [])
    monkeypatch.setattr(M, "_gece_mum_yenileme_son_gun_oku", lambda: None)
    monkeypatch.setattr(M, "create_yahoo_pacer", lambda: object())

    app.main_loop()

    assert calls == ["supabase ping", "save_all"]
    assert M._startup_ready is False
    assert M._telegram_update_processor_ref is None


def test_shutdown_saves_remaining_state_when_cache_save_fails(monkeypatch):
    calls = []

    class Manager:
        def __init__(self, **_kwargs):
            pass
        def save_all(self):
            calls.append("cache")
            raise OSError("disk error")

    class Notifier:
        enabled = public_enabled = False
        def __init__(self, **_kwargs):
            pass

    monkeypatch.setattr(M, "_shutdown_requested", True)
    monkeypatch.setattr(M, "ACTIVE_STOCKS", [])
    monkeypatch.setattr(M, "_telegram_listener_ref", None)
    for name in ("_startup_ready", "_supabase_store_ref", "_deque_manager_ref",
                 "_lifecycle_manager_ref", "_notifier_ref", "_telegram_update_processor_ref"):
        monkeypatch.setattr(M, name, getattr(M, name))
    monkeypatch.setattr(app.SupabaseStore, "from_env", lambda **_: None)
    monkeypatch.setattr(app, "StockDequeManager", Manager)
    monkeypatch.setattr(app, "PatternLifecycleManager", lambda **_: object())
    monkeypatch.setattr(app, "TelegramNotifier", Notifier)
    monkeypatch.setattr(app._state_persistence, "gonderim_durumu_yukle", lambda: {})
    for name in ("setup_logging", "son_tarama_yukle", "_formation_history_baslangic_kontrolu",
                 "digest_tamponu_yukle", "_gunluk_sayac_yukle", "_tekil_ornek_kontrolu"):
        monkeypatch.setattr(M, name, lambda *_args, **_kwargs: None)
    monkeypatch.setattr(M, "son_tarama_kaydet", lambda: calls.append("scan"))
    monkeypatch.setattr(M, "digest_tamponu_kaydet", lambda: calls.append("digest"))
    monkeypatch.setattr(M, "write_heartbeat", lambda **_: calls.append("heartbeat"))
    monkeypatch.setattr(M, "_render_runtime_status_init", lambda: {})
    monkeypatch.setattr(M, "_evren_olcek_uyarisi", lambda: "")
    monkeypatch.setattr(M, "_ozet_isaretlerini_yukle", lambda: ({}, {}))
    monkeypatch.setattr(M, "_parse_deferred_alert_digest_time", lambda: time(18, 45))
    monkeypatch.setattr(M, "_parse_post_close_analysis_time", lambda: time(20, 0))
    monkeypatch.setattr(M, "_effective_summary_hours", lambda: [])
    monkeypatch.setattr(M, "_gece_mum_yenileme_son_gun_oku", lambda: None)
    monkeypatch.setattr(M, "create_yahoo_pacer", lambda: object())
    app.main_loop()
    assert calls[-4:] == ["cache", "scan", "digest", "heartbeat"]
