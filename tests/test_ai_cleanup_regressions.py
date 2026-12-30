"""AI akışı temizliği: veri koruma, paylaşımlı soğuma ve doğrulama kapıları (ağ yok)."""
from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace

import httpx
import pandas as pd
import pytest

import config
from ai_prompt import build_api_prompt, build_from_local_cache, parse_ai_response
from ai_prompt import service
from ai_prompt.budget import utf16_len
from test_ai_live_integration import VALID_AI_REPLY, _mock_router_wrapper_ok
from test_ai_prompt_budget import _worst_kap_payload, _worst_trigger

CUT = config.ISTANBUL_TZ.localize(datetime(2026, 9, 25, 18, 5))


@pytest.fixture(scope="module")
def packet():
    return build_from_local_cache("BIMAS", as_of=CUT, main_tf="4h", render_charts=False)


def _frames_and_packet(monkeypatch, packet, memory):
    monkeypatch.setattr(service, "build_from_local_cache", lambda *a, **k: packet)
    monkeypatch.setattr(service, "build_from_frames", lambda *a, **k: packet)
    frame = pd.DataFrame({"close": [100.0] * 5})
    if not memory:
        return None
    return SimpleNamespace(to_dataframe=lambda _: frame, to_gunluk_dataframe=lambda _: None)


@pytest.mark.parametrize("memory", [False, True])
def test_manual_cache_and_memory_reject_unsafe_output_equally(monkeypatch, packet, memory):
    import test_ai_live_integration as integration

    manager = _frames_and_packet(monkeypatch, packet, memory)
    # v3 metninde geçen bir ifadeyi güvenlik ihlaline çevir.
    bad = VALID_AI_REPLY.replace("kırılım teyitli.", "hemen al fırsatı; kırılım teyitli.")
    monkeypatch.setattr(integration, "VALID_AI_REPLY", bad)
    reply = service.run_manual_ai_analysis(
        "BIMAS",
        deque_manager=manager,
        now=CUT,
        router=_mock_router_wrapper_ok(),
    )
    assert "AI analizi alınamadı (validation_failed)" in reply
    assert "hemen al" not in reply and "🧭 KARAR" not in reply


@pytest.mark.parametrize("memory", [False, True])
@pytest.mark.parametrize("failure", ["prompt_error", "client_error"])
def test_manual_paths_handle_prompt_and_client_exceptions(monkeypatch, packet, memory, failure):
    manager = _frames_and_packet(monkeypatch, packet, memory)
    router = _mock_router_wrapper_ok()

    def fail(*a, **kw):
        raise RuntimeError("synthetic failure")

    if failure == "prompt_error":
        monkeypatch.setattr(service, "build_api_prompt", fail)
    else:
        monkeypatch.setattr(router, "ask_bundle", fail)
    reply = service.run_manual_ai_analysis("BIMAS", deque_manager=manager, now=CUT, router=router)
    assert f"AI analizi alınamadı ({failure})" in reply


def test_shared_live_router_preserves_wrapper_cooldown_across_consecutive_analyses(monkeypatch, packet):
    """ApiWrapper hata verdiğinde paylaşımlı router üzerinde soğuma korunmalı
    ve bir sonraki manuel analizde ApiWrapper sıkıştırılmadan doğrudan Gemini
    yedeğine gidilmelidir.
    """
    _frames_and_packet(monkeypatch, packet, False)
    wrapper_calls = {"n": 0}
    gem_calls = {"n": 0}

    from ai_prompt import AIClientRouter, ApiWrapperClient, GeminiFreeClient

    live_router = AIClientRouter(
        [
            ApiWrapperClient(
                "https://wrap.example.test",
                "w-key",
                transport=httpx.MockTransport(
                    lambda req: (
                        wrapper_calls.__setitem__("n", wrapper_calls["n"] + 1),
                        httpx.Response(200, text='data: {"status":"problem"}\n'),
                    )[1]
                ),
            ),
            GeminiFreeClient(
                "g1-key",
                name="gemini_free_1",
                transport=httpx.MockTransport(
                    lambda req: (
                        gem_calls.__setitem__("n", gem_calls["n"] + 1),
                        httpx.Response(
                            200,
                            json={"candidates": [{"content": {"parts": [{"text": VALID_AI_REPLY}]}}]},
                        ),
                    )[1]
                ),
            ),
        ],
        wrapper_cooldown_seconds=600.0,
    )
    monkeypatch.setattr(service, "get_shared_live_router", lambda: live_router)

    result1 = service.run_manual_ai_analysis("BIMAS", now=CUT)
    result2 = service.run_manual_ai_analysis("BIMAS", now=CUT)
    assert "🧭 KARAR" in result1 and "🧭 KARAR" in result2
    # İlk analizde deep başarısızsa fleet bir kez denenir; ikinci analizde cooldown atlar.
    assert wrapper_calls["n"] == 2
    assert gem_calls["n"] == 2


def test_is_ai_configured_does_not_construct_shared_transport(monkeypatch):
    """`/ai` konfigürasyon kapısı ağ transport yaşam döngüsüne bağlı değildir."""
    monkeypatch.setenv("AI_WRAPPER_API_KEY", "configuration-only-key")
    monkeypatch.setattr(
        service,
        "get_shared_live_router",
        lambda: pytest.fail("konfigürasyon kontrolü shared router kurmamalı"),
    )

    assert service.is_ai_configured() is True


def test_compact_context_compacts_labels_without_dropping_evidence(packet):
    before = deepcopy(packet)
    kwargs = dict(trigger=_worst_trigger(), kap_context=_worst_kap_payload())
    std_bundle = build_api_prompt(packet, **kwargs)
    assert utf16_len(std_bundle["user"]) <= 4000

    # Keep the compaction comparison within the new 9k combined ceiling; with
    # the intentionally worst-case KAP payload, both versions must already
    # compact to the same stage and the label-specific optimization is moot.
    compact_kwargs = {"trigger": kwargs["trigger"]}
    normal = build_api_prompt(packet, budget="extended", **compact_kwargs)
    compact = build_api_prompt(packet, budget="extended", compact_context=True, **compact_kwargs)
    stable = lambda text: [
        line
        for line in text.splitlines()
        if not line.startswith(("Durum: dış yapı=", "Durum: hacim=", "Dış yapı durumu:", "Hacim motoru:"))
    ]
    assert stable(normal["user"]) == stable(compact["user"])
    assert utf16_len(compact["user"]) < utf16_len(normal["user"])
    assert packet == before
    assert "hazır değil" in compact["user"]
    kap_bundle = build_api_prompt(packet, budget="extended", **kwargs)
    assert kap_bundle["metadata"]["kap_rules_included"]


def test_telegram_utf16_limit_rejects_without_cutting(monkeypatch, packet):
    _frames_and_packet(monkeypatch, packet, False)
    monkeypatch.setattr(service, "_format_ai_body", lambda _text: "x" * 5000)
    reply = service.run_manual_ai_analysis(
        "BIMAS", now=CUT, router=_mock_router_wrapper_ok(),
    )
    assert "güvenli mesaj sınırını aştı" in reply
    assert "x" * 100 not in reply


@pytest.mark.parametrize("value", [float("inf"), -float("inf"), float("nan"), True, -1, 0])
def test_invalid_close_prices_are_not_rendered_as_financial_levels(value):
    assert service._tr_price(value) == ""
