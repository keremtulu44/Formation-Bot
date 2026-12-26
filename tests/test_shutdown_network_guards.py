"""SIGTERM sırasında yeni uzak iş başlatılmadığını gösteren ağsız sentinel testler."""
from __future__ import annotations

import asyncio
from datetime import datetime

import httpx
import pytest

import config
from ai_prompt import service
from ai_prompt.client import AIClientRouter, ApiWrapperClient, GeminiFreeClient
from kap.client import KapError
from kap.runtime import _ShutdownKapClient
from market_commentary import runtime as commentary_runtime
from market_commentary.service import generate_daily_commentary, generate_weekly_commentary


@pytest.fixture(autouse=True)
def _reset_shutdown_gate():
    config.reset_shutdown()
    yield
    config.reset_shutdown()


def test_shutdown_during_first_provider_failure_blocks_every_fallback_request():
    calls: list[str] = []

    def fail_and_signal_shutdown(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        config.request_shutdown()
        return httpx.Response(503, request=request)

    transport = service._ShutdownTransport(httpx.MockTransport(fail_and_signal_shutdown))
    router = AIClientRouter(
        [
            ApiWrapperClient("https://wrapper.example.test", "wrapper-key", transport=transport),
            GeminiFreeClient("gemini-key-1", name="gemini_free_1", transport=transport),
            GeminiFreeClient("gemini-key-2", name="gemini_free_2", transport=transport),
        ],
        wrapper_cooldown_seconds=0,
    )
    try:
        result = router.ask("kısa bir piyasa sorusu")
        assert not result.ok
        assert len(calls) == 1, "SIGTERM sonrası yedek sağlayıcıya ağ isteği gitti"
        assert [attempt.provider for attempt in result.attempts] == [
            "api_wrapper", "gemini_free_1", "gemini_free_2",
        ]
    finally:
        transport.shutdown()


def test_shared_live_router_owns_and_closes_shutdown_transport(monkeypatch):
    monkeypatch.setenv("AI_WRAPPER_BASE_URL", "https://wrapper.example.test")
    monkeypatch.setenv("AI_WRAPPER_API_KEY", "wrapper-key")
    monkeypatch.setenv("AI_WRAPPER_PROTOCOL", "ask")
    monkeypatch.setenv("GEMINI_API_KEY_1", "gemini-key")
    service.reset_shared_live_router()
    router = service.get_shared_live_router()
    transport = router._shutdown_transport
    assert all(provider._transport is transport for provider in router.providers)
    service.reset_shared_live_router()
    assert transport._closed


def test_kap_network_method_is_blocked_after_shutdown():
    class FakeKap:
        def __init__(self):
            self.calls = 0

        async def light(self):
            self.calls += 1
            return "sentinel"

    fake = FakeKap()
    stopped: list[bool] = []
    client = _ShutdownKapClient(fake, lambda: stopped.append(True))
    config.request_shutdown()

    with pytest.raises(KapError, match="shutdown_requested"):
        asyncio.run(client.light())
    assert fake.calls == 0
    assert stopped == [True]


def test_market_commentary_and_delivery_fail_closed_without_remote_work():
    config.request_shutdown()
    as_of = datetime.now(config.ISTANBUL_TZ)
    assert generate_daily_commentary({}, {}, as_of=as_of, repository=None) == {
        "ok": False, "reason": "shutdown_requested",
    }
    assert generate_weekly_commentary([], repository=None) == {
        "ok": False, "reason": "shutdown_requested",
    }

    class Notifier:
        enabled = True

        def send_text(self, _text):
            pytest.fail("kapanışta Telegram gönderimi başlatıldı")

    assert commentary_runtime._send_report(Notifier(), "rapor") == (
        False, "shutdown_requested",
    )
