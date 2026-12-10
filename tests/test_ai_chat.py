"""ApiWrapper ve OpenAI-compatible AI sohbet uçları, model durumu ve fallback regresyonları."""
from __future__ import annotations

import json
import time

import httpx
import pytest

from ai_prompt import (
    AIChatState,
    AIClientRouter,
    API_WRAPPER_MAX_INPUT_CHARS,
    API_WRAPPER_VIRTUAL_MODELS,
    ApiWrapperClient,
    ChatCompletionsClient,
    GeminiFreeClient,
    MAX_CHAT_COMPLETION_TOKENS,
    get_ai_chat_models,
    select_ai_chat_model,
    selected_ai_chat_model,
    MAX_CHAT_PROMPT_CHARS,
    MAX_AI_INPUT_CHARS,
    fit_chat_messages,
)


def _sse(*pieces: str) -> str:
    lines = []
    for piece in pieces:
        lines.append("data: " + json.dumps(
            {"choices": [{"delta": {"content": piece}}]}, ensure_ascii=False
        ))
    lines.append("data: [DONE]")
    return "\n\n".join(lines) + "\n"


def test_api_wrapper_uses_static_public_aliases_caps_input_and_sends_selected_virtual_model():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.method == "POST"
        assert str(request.url) == "https://wrapper.example.test/v1/ask"
        assert request.headers["authorization"] == "Bearer wrapper-secret"
        assert request.headers["content-type"] == "application/json"
        payload = json.loads(request.content)
        assert set(payload) == {"prompt", "system", "model"}
        assert payload["model"] == "web"
        from ai_prompt.budget import utf16_len
        assert utf16_len(payload["system"]) + utf16_len(payload["prompt"]) <= API_WRAPPER_MAX_INPUT_CHARS
        return httpx.Response(
            200,
            text='data: {"status":"wait"}\n\ndata: {"status":"done","text":"Arama tamam."}\n',
            headers={"content-type": "text/event-stream"},
        )

    client = ApiWrapperClient(
        "https://wrapper.example.test",
        "wrapper-secret",
        transport=httpx.MockTransport(handler),
    )
    models = client.fetch_models(force_refresh=True)
    assert tuple(model.id for model in models) == API_WRAPPER_VIRTUAL_MODELS
    assert client.model_state.selected_model() == "fleet"
    assert seen == []  # /v1/ask model seçenekleri için /models çağrısı yapılmaz.
    client.model_state.select_model("web", require_catalog=True)

    deltas = []
    text, record = client.chat(
        [
            {"role": "system", "content": "Türkçe yanıt ver."},
            {"role": "user", "content": "Soru: " + "uzun bağlam " * 1_000},
        ],
        on_delta=deltas.append,
    )
    assert text == "Arama tamam."
    assert deltas == ["Arama tamam."]
    assert record.ok and record.model == "web"
    assert len(seen) == 1


def test_api_wrapper_rejects_non_public_model_names():
    with pytest.raises(ValueError, match="sanal modeller"):
        ApiWrapperClient("https://wrapper.example.test", "key", model="provider/raw-model")


def test_service_exposes_and_selects_virtual_models_without_network_catalog_fetch():
    def must_not_call(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"virtual model catalog unexpectedly used the network: {request.url}")

    router = AIClientRouter.from_env(
        {"AI_WRAPPER_API_KEY": "wrapper-secret"},
        wrapper_transport=httpx.MockTransport(must_not_call),
    )
    models = get_ai_chat_models(router=router, force_refresh=True)
    assert tuple(model.id for model in models) == API_WRAPPER_VIRTUAL_MODELS
    assert selected_ai_chat_model(router=router) == "fleet"
    assert select_ai_chat_model("deep", router=router) == "deep"
    with pytest.raises(ValueError, match="model listesinde bulunmuyor"):
        select_ai_chat_model("provider/raw-model", router=router)


def test_models_are_loaded_dynamically_and_chat_uses_selected_model_streaming():
    state = AIChatState()
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.headers["authorization"] == "Bearer service-secret"
        assert "service-secret" not in str(request.url)
        if request.method == "GET":
            assert str(request.url) == "https://ai.example.test/v1/models"
            return httpx.Response(200, json={"data": [{"id": "fleet", "name": "Fleet"}]})
        assert str(request.url) == "https://ai.example.test/v1/chat/completions"
        payload = json.loads(request.content)
        assert payload["model"] == "fleet"
        assert payload["stream"] is True
        assert payload["max_tokens"] == MAX_CHAT_COMPLETION_TOKENS
        assert "max_completion_tokens" not in payload
        assert payload["messages"] == [
            {"role": "system", "content": "Türkçe cevap ver."},
            {"role": "user", "content": "Merhaba?"},
        ]
        return httpx.Response(200, text=_sse("Merhaba", " dünya."),
                              headers={"content-type": "text/event-stream"})

    client = ChatCompletionsClient(
        "https://ai.example.test", "service-secret",
        transport=httpx.MockTransport(handler), model_state=state,
    )
    models = client.fetch_models(force_refresh=True)
    assert [model.id for model in models] == ["fleet"]
    assert state.selected_model() == "fleet"
    deltas = []
    text, record = client.chat(
        [
            {"role": "system", "content": "Türkçe cevap ver."},
            {"role": "user", "content": "Merhaba?"},
        ],
        model=state.selected_model(),
        max_tokens=99_999,
        on_delta=deltas.append,
    )
    assert text == "Merhaba dünya."
    assert deltas == ["Merhaba", " dünya."]
    assert record.ok and record.outcome == "done"
    assert len(seen) == 2


def test_chat_model_alias_passes_through_without_hardcoded_provider_ids():
    state = AIChatState()
    state.set_models([])
    selected = state.select_model("max-auto")
    seen_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "fleet"}]})
        seen_payloads.append(json.loads(request.content))
        return httpx.Response(200, text=_sse("ok"),
                              headers={"content-type": "text/event-stream"})

    client = ChatCompletionsClient(
        "https://ai.example.test/v1", "key", model_state=state,
        transport=httpx.MockTransport(handler),
    )
    text, record = client.chat([{"role": "user", "content": "test"}], model=selected)
    assert record.ok and text == "ok"
    assert seen_payloads[0]["model"] == "max-auto"


def test_technical_ask_keeps_catalog_default_separate_from_chat_selection():
    state = AIChatState()
    requested_models = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"data": [
                {"id": "analysis-default"},
                {"id": "chat-choice"},
            ]})
        payload = json.loads(request.content)
        requested_models.append(payload["model"])
        return httpx.Response(200, text=_sse("ok"),
                              headers={"content-type": "text/event-stream"})

    client = ChatCompletionsClient(
        "https://ai.example.test", "key", model_state=state,
        transport=httpx.MockTransport(handler),
    )
    client.fetch_models(force_refresh=True)
    state.select_model("chat-choice", require_catalog=True)

    analysis_text, analysis_record = client.ask("alarm analysis")
    chat_text, chat_record = client.chat([{"role": "user", "content": "hello"}])

    assert analysis_record.ok and analysis_text == "ok"
    assert chat_record.ok and chat_text == "ok"
    assert requested_models == ["analysis-default", "chat-choice"]


def test_chat_base_url_normalizes_existing_endpoint_paths():
    for base in (
        "https://ai.example.test",
        "https://ai.example.test/v1",
        "https://ai.example.test/v1/models",
        "https://ai.example.test/v1/chat/completions",
    ):
        client = ChatCompletionsClient(base, "key", transport=httpx.MockTransport(lambda req: httpx.Response(200)))
        assert client.models_url == "https://ai.example.test/v1/models"
        assert client.chat_url == "https://ai.example.test/v1/chat/completions"


@pytest.mark.parametrize("max_tokens", [1, 8192, 8193, 50_000])
def test_chat_output_token_limit_never_exceeds_service_cap(max_tokens):
    body_seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "fleet"}]})
        body_seen.append(json.loads(request.content))
        return httpx.Response(200, text=_sse("x"),
                              headers={"content-type": "text/event-stream"})

    client = ChatCompletionsClient(
        "https://ai.example.test", "key", transport=httpx.MockTransport(handler)
    )
    _, result = client.chat([{"role": "user", "content": "x"}], model="fleet", max_tokens=max_tokens)
    assert result.ok
    assert 1 <= body_seen[0]["max_tokens"] <= MAX_CHAT_COMPLETION_TOKENS
    assert body_seen[0]["max_tokens"] == min(max_tokens, MAX_CHAT_COMPLETION_TOKENS)


def test_all_chat_messages_are_shortened_under_global_9000_character_budget():
    messages = [
        {"role": "system", "content": "S" * 20_000},
        {"role": "user", "content": "old" * 100_000},
        {"role": "assistant", "content": "previous" * 50_000},
        {"role": "user", "content": "latest question" * 20_000},
    ]
    fitted = fit_chat_messages(messages)
    from ai_prompt.budget import utf16_len
    chars = sum(utf16_len(message["role"]) + utf16_len(message["content"]) + 4 for message in fitted)
    assert chars <= MAX_CHAT_PROMPT_CHARS
    assert "latest question" in fitted[-1]["content"]
    assert any("kısaltıldı" in message["content"] for message in fitted)


def test_chat_budget_counts_utf16_and_preserves_current_turn():
    from ai_prompt.budget import utf16_len

    fitted = fit_chat_messages([
        {"role": "system", "content": "Talimat 🧭" * 2_000},
        {"role": "user", "content": "Güncel soru 🧭 " * 2_000},
    ])
    total = sum(utf16_len(m["role"]) + utf16_len(m["content"]) + 4 for m in fitted)
    assert total <= MAX_AI_INPUT_CHARS
    assert fitted[-1]["role"] == "user"
    assert "Güncel soru" in fitted[-1]["content"]


def test_gemini_one_failure_falls_through_to_gemini_two_and_reads_later_candidate():
    calls = []

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.headers["x-goog-api-key"])
        if request.headers["x-goog-api-key"] == "gemini-one":
            return httpx.Response(429, json={"error": {"message": "quota"}})
        return httpx.Response(200, json={
            "candidates": [
                {"content": {"parts": []}},
                {"content": {"parts": [{"thought": True, "text": "hidden"},
                                         {"text": "Gemini #2 başarıyla yanıtladı."}]}}
            ]
        })

    router = AIClientRouter.from_env(
        {
            "AI_WRAPPER_BASE_URL": "https://ai.example.test",
            "AI_WRAPPER_API_KEY": "api-key",
            "AI_WRAPPER_PROTOCOL": "chat",
            "GEMINI_API_KEY_1": "gemini-one",
            "GEMINI_API_KEY_2": "gemini-two",
        },
        wrapper_transport=httpx.MockTransport(lambda req: httpx.Response(503)),
        gemini_transport=httpx.MockTransport(gemini_handler),
    )
    result = router.chat(
        [{"role": "system", "content": "Türkçe cevap ver."},
         {"role": "user", "content": "yardım"}],
        model="fleet",
    )
    assert result.ok
    assert result.provider == "gemini_free_2"
    assert result.text == "Gemini #2 başarıyla yanıtladı."
    assert calls == ["gemini-one", "gemini-two"]
    assert [attempt.outcome for attempt in result.attempts] == ["http_error", "http_error", "done"]


def test_router_ask_bundle_uses_chat_api_then_gemini_fallback_on_models_failure():
    gemini_calls = []

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        gemini_calls.append(request.headers["x-goog-api-key"])
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{
            "text": "fallback commentary"
        }]}}]})

    router = AIClientRouter.from_env(
        {
            "AI_WRAPPER_BASE_URL": "https://ai.example.test",
            "AI_WRAPPER_API_KEY": "api-key",
            "AI_WRAPPER_PROTOCOL": "chat",
            "GEMINI_API_KEY_1": "gemini-one",
        },
        wrapper_transport=httpx.MockTransport(lambda req: httpx.Response(503)),
        gemini_transport=httpx.MockTransport(gemini_handler),
    )
    result = router.ask("Kısa analiz", system="Talimat")
    assert result.ok and result.provider == "gemini_free_1"
    assert gemini_calls == ["gemini-one"]
    assert [attempt.outcome for attempt in result.attempts] == ["models_http_error", "done"]
