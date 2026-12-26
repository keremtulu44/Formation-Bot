"""SIGTERM sonrasında yerel kalıcılığın uzak store olmadan çalıştığı sözleşmesi."""

import json
from datetime import datetime, timezone

import pytest
import requests

import main as M
import notifier as notifier_module
from live_state import LiveState
from state.paths import digest_pending_yolu
from supabase_store import SupabaseStore
from telegram_alert_flow import DeferredAlertBuffer


class _YasakStore:
    writable = True

    def get_many(self, _keys):
        raise AssertionError("kapanışta uzak okuma başlatıldı")

    def upsert(self, *_args):
        raise AssertionError("kapanışta uzak yazma başlatıldı")


def test_shutdown_son_tarama_yerel_dosyayi_oku_yaz(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_shutdown_requested", True)
    monkeypatch.setattr(M, "_supabase_store_ref", _YasakStore())
    state = LiveState()
    monkeypatch.setattr(M, "_live_state", state)
    payload = {
        "surum": 1,
        "kayit_zamani": datetime.now(timezone.utc).isoformat(),
        "status": {},
        "formations": [{"stock": "THYAO", "timeframe": "1h", "quality": 80}],
    }
    (tmp_path / M.SON_TARAMA_DOSYA).write_text(json.dumps(payload), encoding="utf-8")

    assert M.son_tarama_yukle(_YasakStore(), tmp_path) == 1
    assert state.formations()[0]["stock"] == "THYAO"
    assert M.son_tarama_kaydet(_YasakStore(), tmp_path) is True
    assert json.loads((tmp_path / M.SON_TARAMA_DOSYA).read_text(encoding="utf-8"))["formations"]


def test_shutdown_digest_yerel_dosyayi_oku_yaz(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_shutdown_requested", True)
    monkeypatch.setattr(M, "_supabase_store_ref", _YasakStore())
    monkeypatch.setattr(M, "_digest_son_gonderim_gun", None)
    now = datetime.now(timezone.utc).astimezone()
    source = DeferredAlertBuffer()
    source.observe("AKBNK", "1h", {
        "stock": "AKBNK", "timeframe": "1h", "pattern_name": "Üçgen",
        "state": "SIKISMA_GUCLENIYOR", "quality": 80,
    }, now)
    payload = source.snapshot()
    payload["kayit_zamani"] = now.isoformat()
    with open(digest_pending_yolu(str(tmp_path)), "w", encoding="utf-8") as stream:
        json.dump(payload, stream)

    restored = DeferredAlertBuffer()
    monkeypatch.setattr(M, "_deferred_alert_buffer", restored)
    assert M.digest_tamponu_yukle(_YasakStore(), tmp_path) == 1
    assert len(restored.items(now)) == 1
    assert M.digest_tamponu_kaydet(_YasakStore(), tmp_path) is True
    assert json.loads(open(digest_pending_yolu(str(tmp_path)), encoding="utf-8").read())["bekleyen"]


def test_supabase_retry_stops_when_shutdown_arrives(monkeypatch):
    class Session:
        def __init__(self):
            self.calls = 0

        def request(self, *_args, **_kwargs):
            self.calls += 1
            M._shutdown_requested = True
            raise requests.RequestException("in-flight failure")

    monkeypatch.setattr(M, "_shutdown_requested", False)
    session = Session()
    store = SupabaseStore("https://demo.supabase.co", "test-secret", session=session)

    assert store.request_table("bot_store", "GET") is None
    assert session.calls == 1


def test_notifier_does_not_start_telegram_after_shutdown(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_shutdown_requested", True)
    monkeypatch.setattr(notifier_module, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    monkeypatch.setattr("requests.get", lambda *_args, **_kwargs: pytest.fail("Telegram getMe başlatıldı"))
    from notifier import TelegramNotifier

    notifier = TelegramNotifier()

    assert notifier.check_connection() is False
