"""Exhaustive tests for `ai_prompt.client` (ApiWrapper SSE spec + cooldown protection + 2× Gemini fallback)."""
from __future__ import annotations

import json

import httpx
import pytest

import deploy_check
from ai_prompt import (
    AIClientRouter,
    ApiWrapperClient,
    DEFAULT_API_WRAPPER_BASE_URL,
    DEFAULT_CONNECT_TIMEOUT_S,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_READ_TIMEOUT_S,
    DEFAULT_WRAPPER_COOLDOWN_S,
    GeminiFreeClient,
    build_api_prompt,
    build_from_local_cache,
)
from secrets_redaction import redact_sensitive_text


#: v3 sözleşmesi: 🧭 KARAR / 📊 KANIT [/ ⚖️ İTİRAZ] / 📌 Eşikler, 60–110 kelime.
SAMPLE_COMMENTARY = (
    "🧭 KARAR\n"
    "423,50 direnci kırıldı ↑, kapanış 432,00 ile bandın üstünde; kırılım teyitli. "
    "1g yapı aynı yönü gösteriyor, ancak kısa vadeli yapı henüz dönmedi.\n\n"
    "📊 KANIT\n"
    "• Yapı: 1g yukarı; 1s ve 2s aşağı — kısa vadede çelişki var.\n"
    "• Hacim: 4s RVOL 0,31× — kırılım hacimle gelmedi, teyit zayıf.\n"
    "• Bölge: kapanış +OB 410,75–423,50 üstünde; bölge destek.\n"
    "• KAP: kayıt yok — son 7 günde bildirim yok.\n\n"
    "⚖️ İTİRAZ\n"
    "Kırılım hacimsiz geldi; 4s kapanış 423,50 altına dönerse tez bozulur.\n\n"
    "📌 Eşikler\n"
    "• Bozulma: 4s kapanış 423,50 altı — kırılım geçersiz, banda dönüş.\n"
    "• Devam: 4s kapanış 432,00 üzeri — sonraki direnç bölgesi."
)


class _UnexpectedProvider:
    name = "api_wrapper"
    model = "test-model"
    cooldown_on_failure = True

    def ask(self, *_args, **_kwargs):
        raise RuntimeError("secret response must not be exposed")


def test_router_rejects_oversized_total_input_before_any_fallback_provider():
    calls = []

    class Provider:
        name = "api_wrapper"
        model = "test"

        def ask(self, *_args, **_kwargs):
            calls.append(True)
            return "should not be called", None

    router = AIClientRouter([Provider()])
    with pytest.raises(ValueError, match="AI girdisi sınırı aşıldı"):
        router.ask("S" * 4_500, system="U" * 4_501)
    with pytest.raises(ValueError, match="AI girdisi sınırı aşıldı"):
        router.ask_bundle({"system": "U" * 4_501, "user": "S" * 4_500})
    assert calls == []


def test_router_ask_unexpected_provider_exception_still_uses_gemini_fallback():
    router = AIClientRouter([
        _UnexpectedProvider(),
        GeminiFreeClient(
            "gemini-key",
            transport=httpx.MockTransport(lambda _request: httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "yedek yanıt"}]}}]},
            )),
        ),
    ])

    result = router.ask("Soru")

    assert result.ok and result.provider == "gemini_free_1"
    assert result.text == "yedek yanıt"
    assert [attempt.outcome for attempt in result.attempts] == ["client_error", "done"]
    assert result.attempts[0].detail == "RuntimeError"
    assert "secret response" not in str(result.attempts)
    assert router.cooldown_status() == {"api_wrapper": DEFAULT_WRAPPER_COOLDOWN_S}


def test_router_ask_bundle_unexpected_provider_exception_still_uses_gemini_fallback():
    packet = build_from_local_cache(
        "BIMAS", as_of="2026-09-25 18:05+03:00", main_tf="4h", render_charts=False
    )
    bundle = build_api_prompt(packet)
    router = AIClientRouter([
        _UnexpectedProvider(),
        GeminiFreeClient(
            "gemini-key",
            transport=httpx.MockTransport(lambda _request: httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": SAMPLE_COMMENTARY}]}}]},
            )),
        ),
    ])

    result = router.ask_bundle(bundle)

    assert result["ok"] is True
    assert result["result"].provider == "gemini_free_1"
    assert [attempt.outcome for attempt in result["result"].attempts] == ["client_error", "done"]
    assert "secret response" not in str(result["result"].attempts)


def test_api_wrapper_request_contract_wait_comments_unknown_fields_and_ascii_turkish():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.method == "POST"
        assert str(request.url) == "https://wrap.example.test/v1/ask"
        assert request.headers["authorization"] == "Bearer super-secret-key"
        assert request.headers["content-type"] == "application/json"
        body = json.loads(request.content.decode("utf-8"))
        assert body == {
            "prompt": "hisse verisi",
            "model": "fleet",
            "system": "sabit talimat",
        }

        done_json = json.dumps(
            {
                "status": "done",
                "text": "Işık çağrısı başarılı: güncel görünüm.",
                "elapsed": 47.1,
                "id": "job-42",
                "model": "auto-v2",
                "future_field": {"nested": True},
            },
            ensure_ascii=True,
        )
        assert "\\u0131" in done_json
        sse = (
            ": ping\n"
            "\n"
            "event: message\n"
            'data: {"status": "wait", "elapsed": 30, "id": "job-42"}\n'
            "\n"
            ": another comment\n"
            'data: {"status": "wait", "elapsed": 45, "future": 123}\n'
            "\n"
            f"data: {done_json}\n"
        )
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    client = ApiWrapperClient(
        "https://wrap.example.test/",
        "super-secret-key",
        transport=httpx.MockTransport(handler),
    )
    assert client.connect_timeout == DEFAULT_CONNECT_TIMEOUT_S == 10.0
    assert client.read_timeout == DEFAULT_READ_TIMEOUT_S == 45.0

    text, rec = client.ask("hisse verisi", system="sabit talimat")
    assert len(seen) == 1
    assert rec.ok is True
    assert rec.outcome == "done"
    assert rec.http_status == 200
    assert rec.wait_events == 2
    assert text == "Işık çağrısı başarılı: güncel görünüm."


def test_api_wrapper_normalizes_url_and_uses_explicit_public_virtual_model():
    captured_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://wrap.example.test/v1/ask"
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, text='data: {"status":"done","text":"tamam"}\n')

    client = ApiWrapperClient(
        "https://wrap.example.test/v1/ask",
        "key-1",
        model="code",
        transport=httpx.MockTransport(handler),
    )
    text, rec = client.ask("soru")
    assert rec.ok is True and text == "tamam"
    assert captured_bodies[0] == {"prompt": "soru", "model": "code"}
    assert "system" not in captured_bodies[0]


def test_router_uses_fixed_apiwrapper_host_when_only_secret_is_configured():
    def must_not_call(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"router construction unexpectedly made a request: {request.url}")

    router = AIClientRouter.from_env(
        {"AI_WRAPPER_API_KEY": "environment-secret"},
        wrapper_transport=httpx.MockTransport(must_not_call),
    )
    assert len(router.providers) == 1
    provider = router.providers[0]
    assert isinstance(provider, ApiWrapperClient)
    assert provider.ask_url == f"{DEFAULT_API_WRAPPER_BASE_URL}/v1/ask"
    assert provider.model == "fleet"


@pytest.mark.parametrize(
    ("label", "handler", "expected_outcome"),
    [
        (
            "rule1_status_problem",
            lambda req: httpx.Response(200, text='data: {"status": "wait"}\ndata: {"status": "problem"}\n'),
            "problem",
        ),
        (
            "rule2_http_401",
            lambda req: httpx.Response(401, text="unauthorized"),
            "http_error",
        ),
        (
            "rule2_http_429",
            lambda req: httpx.Response(429, text="rate limit"),
            "http_error",
        ),
        (
            "rule2_http_502",
            lambda req: httpx.Response(502, text="bad gateway"),
            "http_error",
        ),
        (
            "rule3_read_timeout_45s",
            lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("45s silence")),
            "read_timeout",
        ),
        (
            "rule4_connect_error",
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused")),
            "connection_error",
        ),
        (
            "rule4_eof_before_done",
            lambda req: httpx.Response(200, text='data: {"status": "wait"}\n\n'),
            "stream_closed",
        ),
        (
            "rule5_invalid_json",
            lambda req: httpx.Response(200, text="data: {not-valid-json\n"),
            "invalid_payload",
        ),
        (
            "rule5_unknown_status",
            lambda req: httpx.Response(200, text='data: {"status": "weird"}\n'),
            "invalid_payload",
        ),
        (
            "rule5_done_with_empty_text",
            lambda req: httpx.Response(200, text='data: {"status": "done", "text": "   "}\n'),
            "invalid_payload",
        ),
        (
            "rule5_done_missing_text",
            lambda req: httpx.Response(200, text='data: {"status": "done"}\n'),
            "invalid_payload",
        ),
    ],
)
def test_api_wrapper_all_five_problem_rules_trigger_immediate_failure_without_retry(
    label, handler, expected_outcome
):
    del label
    calls = {"n": 0}

    def counting_handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return handler(request)

    client = ApiWrapperClient(
        "https://wrap.example.test",
        "secret-wrapper-token",
        transport=httpx.MockTransport(counting_handler),
    )
    text, rec = client.ask("soru", system="talimat")
    assert calls["n"] == 1
    assert text is None
    assert rec.ok is False
    assert rec.outcome == expected_outcome
    assert "secret-wrapper-token" not in str(rec.detail or "")


def test_api_wrapper_optional_wall_clock_cap_closes_and_fails_cleanly():
    ticks = iter([0.0, 0.0, 30.0, 65.0, 65.0])

    def fake_clock() -> float:
        return next(ticks, 65.0)

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        sse = (
            'data: {"status": "wait"}\n'
            'data: {"status": "wait"}\n'
            'data: {"status": "done", "text": "gec kalan"}\n'
        )
        return httpx.Response(200, text=sse)

    client = ApiWrapperClient(
        "https://wrap.example.test",
        "key-1",
        transport=httpx.MockTransport(handler),
        clock=fake_clock,
    )
    text, rec = client.ask("soru", max_wall_seconds=60.0)
    assert text is None
    assert rec.ok is False
    assert rec.outcome == "wall_timeout"


def test_gemini_free_client_uses_header_key_and_filters_thought_parts():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "gem-secret-123"
        assert "gem-secret-123" not in str(request.url)
        assert request.url.path == f"/v1beta/models/{DEFAULT_GEMINI_MODEL}:generateContent"
        body = json.loads(request.content.decode("utf-8"))
        assert body["system_instruction"] == {"parts": [{"text": "sabit kural"}]}
        assert body["contents"] == [{"role": "user", "parts": [{"text": "veri"}]}]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"thought": True, "text": "gizli ic dusunce"},
                                {"text": "Temiz görünür yanıt."},
                            ]
                        }
                    }
                ]
            },
        )

    gem = GeminiFreeClient(
        "gem-secret-123",
        name="gemini_free_1",
        transport=httpx.MockTransport(handler),
    )
    text, rec = gem.ask("veri", system="sabit kural")
    assert rec.ok is True
    assert rec.outcome == "done"
    assert text == "Temiz görünür yanıt."
    assert "gizli ic dusunce" not in text


def test_router_wrapper_cooldown_prevents_hammering_and_recovers_after_expiry():
    """ApiWrapper problem dediğinde soğumaya alınmalı (wrapper sıkıştırılmamalı),
    soğuma dolduğunda tekrar denenmeli ve düzeldiyse soğuma kalkmalıdır.
    """
    now = [100.0]
    wrapper_state = {"broken": True, "calls": 0}
    gem1_calls = {"n": 0}
    gem2_calls = {"n": 0}

    def wrapper_handler(request: httpx.Request) -> httpx.Response:
        del request
        wrapper_state["calls"] += 1
        if wrapper_state["broken"]:
            return httpx.Response(200, text='data: {"status": "problem"}\n')
        return httpx.Response(200, text=f'data: {json.dumps({"status": "done", "text": SAMPLE_COMMENTARY})}\n')

    def gem1_handler(request: httpx.Request) -> httpx.Response:
        del request
        gem1_calls["n"] += 1
        return httpx.Response(429, json={"error": {"message": "free quota exceeded"}})

    def gem2_handler(request: httpx.Request) -> httpx.Response:
        del request
        gem2_calls["n"] += 1
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": SAMPLE_COMMENTARY}]}}]},
        )

    assert DEFAULT_WRAPPER_COOLDOWN_S == 600.0
    router = AIClientRouter(
        [
            ApiWrapperClient("https://wrap.example.test", "w-key", transport=httpx.MockTransport(wrapper_handler), clock=lambda: now[0]),
            GeminiFreeClient("g1-key", name="gemini_free_1", transport=httpx.MockTransport(gem1_handler), clock=lambda: now[0]),
            GeminiFreeClient("g2-key", name="gemini_free_2", transport=httpx.MockTransport(gem2_handler), clock=lambda: now[0]),
        ],
        wrapper_cooldown_seconds=600.0,
        clock=lambda: now[0],
    )

    # 1) t=100s: ApiWrapper problem -> 600s soğumaya girer, Gemini #1 (429) -> Gemini #2 başarılı!
    res1 = router.ask("soru 1", system="talimat")
    assert res1.ok is True and res1.provider == "gemini_free_2"
    assert wrapper_state["calls"] == 1
    assert router.cooldown_status() == {"api_wrapper": 600.0}

    # 2) t=250s (soğuma bitmedi): ApiWrapper HİÇ çağrılmaz (cooldown_skip), doğrudan yedeklere geçer!
    now[0] = 250.0
    res2 = router.ask("soru 2", system="talimat")
    assert res2.ok is True and res2.provider == "gemini_free_2"
    assert wrapper_state["calls"] == 1  # ApiWrapper sıkıştırılmadı!
    assert res2.attempts[0].provider == "api_wrapper"
    assert res2.attempts[0].outcome == "cooldown_skip"
    assert router.cooldown_status() == {"api_wrapper": 450.0}

    # 3) t=701s (600s soğuma doldu): ApiWrapper iyileşti -> tekrar ilk sırada denenir ve soğuma kalkar!
    now[0] = 701.0
    wrapper_state["broken"] = False
    res3 = router.ask("soru 3", system="talimat")
    assert res3.ok is True and res3.provider == "api_wrapper"
    assert wrapper_state["calls"] == 2
    assert router.cooldown_status() == {}


def test_router_ask_bundle_falls_back_when_first_provider_fails_validation():
    """Birincil sağlayıcı yapı/uzunluk doğrulamasından geçemeyen yanıt dönerse yedek sağlayıcı denenir."""
    pkt = build_from_local_cache("BIMAS", as_of="2026-09-25 18:05+03:00", main_tf="4h", render_charts=False)
    bundle = build_api_prompt(pkt)

    router = AIClientRouter([
        ApiWrapperClient(
            "https://wrap.example.test",
            "w-key",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, text='data: {"status":"done","text":"basliksiz bozuk metin"}\n')
            ),
        ),
        GeminiFreeClient(
            "g1-key",
            name="gemini_free_1",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={"candidates": [{"content": {"parts": [{"text": SAMPLE_COMMENTARY}]}}]},
                )
            ),
        ),
    ])

    out = router.ask_bundle(bundle)
    assert out["ok"] is True
    assert out["fallback_to_normal_alarm"] is False
    assert out["result"].provider == "gemini_free_1"
    assert [a.outcome for a in out["result"].attempts] == ["validation_failed", "done"]
    # Biçim hatası sunucu çökmesi olmadığı için ApiWrapper'ı 10 dk soğumaya sokmaz.
    assert router.cooldown_status() == {}


def test_router_all_three_fail_falls_back_cleanly_to_normal_alarm():
    router = AIClientRouter([
        ApiWrapperClient(
            "https://wrap.example.test",
            "w-key",
            transport=httpx.MockTransport(lambda req: httpx.Response(200, text='data: {"status":"problem"}\n')),
        ),
        GeminiFreeClient(
            "g1-key",
            name="gemini_free_1",
            transport=httpx.MockTransport(lambda req: httpx.Response(429, text="quota")),
        ),
        GeminiFreeClient(
            "g2-key",
            name="gemini_free_2",
            transport=httpx.MockTransport(lambda req: httpx.Response(503, text="down")),
        ),
    ])
    res = router.ask("soru", system="talimat")
    assert res.ok is False
    assert res.text is None
    assert res.provider is None
    assert res.fallback_to_normal_alarm is True
    assert len(res.attempts) == 3
    assert [a.outcome for a in res.attempts] == ["problem", "http_error", "http_error"]


def test_router_from_env_and_ask_bundle_end_to_end():
    env = {
        "AI_WRAPPER_BASE_URL": "https://wrap.example.test",
        "AI_WRAPPER_API_KEY": "w-secret",
        "AI_WRAPPER_COOLDOWN_SN": "900",
        "GEMINI_API_KEY_1": "g1-secret",
        "GEMINI_API_KEY_2": "g2-secret",
    }

    def wrapper_ok(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://wrap.example.test/v1/ask"
        assert request.headers["authorization"] == "Bearer w-secret"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "fleet"
        assert "<veri_paketi" in body["prompt"]
        assert "<mtf_ozet>" in body["prompt"]
        assert body["system"]
        assert "🧭 KARAR" in body["system"]
        sse = (
            'data: {"status":"wait"}\n\n'
            f'data: {json.dumps({"status": "done", "text": SAMPLE_COMMENTARY}, ensure_ascii=False)}\n'
        )
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    router = AIClientRouter.from_env(
        env,
        wrapper_transport=httpx.MockTransport(wrapper_ok),
        gemini_transport=httpx.MockTransport(lambda req: httpx.Response(500)),
    )
    assert router.provider_names() == ("api_wrapper", "gemini_free_1", "gemini_free_2")
    assert router.wrapper_cooldown_seconds == 900.0
    assert router.providers[0].model == "fleet"
    assert router.providers[1].model == DEFAULT_GEMINI_MODEL == "gemini-2.5-flash"
    assert router.providers[2].model == DEFAULT_GEMINI_MODEL == "gemini-2.5-flash"

    # GEMINI_MODEL env override desteği
    custom_router = AIClientRouter.from_env({**env, "GEMINI_MODEL": "gemini-2.5-pro"})
    assert custom_router.providers[1].model == "gemini-2.5-pro"

    pkt = build_from_local_cache("BIMAS", as_of="2026-09-25 18:05+03:00", main_tf="4h", render_charts=False)
    bundle = build_api_prompt(pkt)
    out = router.ask_bundle(bundle)
    assert out["result"].ok is True
    assert out["fallback_to_normal_alarm"] is False
    assert out["parsed"]["ok_for_telegram"] is True
    assert "🧭 KARAR" in out["parsed"]["visible_text"]
    assert "📌 Eşikler" in out["parsed"]["visible_text"]


def test_secret_redaction_and_deploy_check_partial_wrapper_warning(monkeypatch, capsys):
    masked = redact_sensitive_text(
        "Authorization: Bearer abc12345 x-goog-api-key: gem999 ?key=xyz",
    )
    assert "abc12345" not in masked
    assert "gem999" not in masked
    assert "xyz" not in masked

    env = {
        "TELEGRAM_BOT_TOKEN": "123:abc",
        "TELEGRAM_CHAT_ID": "12345",
        "TELEGRAM_GRAFIK": "yok",
        "AI_WRAPPER_BASE_URL": "https://wrap.example.test",
    }
    monkeypatch.setattr(deploy_check, "env_degeri", lambda name, _dosya: env.get(name, ""))
    deploy_check.kontrol_env({}, canli_mod=False)
    out = capsys.readouterr().out
    assert "AI_WRAPPER_BASE_URL override tanımlı ama AI_WRAPPER_API_KEY eksik" in out


@pytest.mark.parametrize("model,status", [("deep", 500), ("code", 400), ("fast", 404), ("web", 503), ("vision", 502)])
def test_special_model_failure_retries_fleet_once(model, status):
    calls = []
    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload["model"])
        if len(calls) == 1:
            return httpx.Response(status)
        return httpx.Response(200, text='data: {"status":"done","text":"ok"}\n')
    client = ApiWrapperClient("https://wrap.example.test", "key", model=model,
                              transport=httpx.MockTransport(handler))
    text, rec = client.ask("question")
    assert calls == [model, "fleet"]
    assert text == "ok" and rec.model == "fleet" and rec.ok
    assert model in rec.detail


@pytest.mark.parametrize("status", [401, 403, 429])
def test_special_model_auth_and_rate_errors_are_not_retried(status):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(status)
    client = ApiWrapperClient("https://wrap.example.test", "key", model="deep",
                              transport=httpx.MockTransport(handler))
    _, rec = client.ask("question")
    assert len(calls) == 1 and rec.http_status == status


def test_special_model_problem_retries_fleet_but_default_does_not():
    calls = []
    def handler(request):
        calls.append(json.loads(request.content)["model"])
        return httpx.Response(200, text='data: {"status":"problem"}\n')
    client = ApiWrapperClient("https://wrap.example.test", "key", model="deep",
                              transport=httpx.MockTransport(handler))
    _, rec = client.ask("question")
    assert calls == ["deep", "fleet"] and rec.outcome == "problem"


def test_task_model_is_independent_of_default_and_falls_back_to_fleet():
    calls = []
    def handler(request):
        model = json.loads(request.content)["model"]
        calls.append(model)
        if model == "deep":
            return httpx.Response(200, text='data: {"status":"problem"}\n')
        return httpx.Response(200, text='data: {"status":"done","text":"ok"}\n')
    provider = ApiWrapperClient("https://wrap.example.test", "key", model="fleet",
                                transport=httpx.MockTransport(handler))
    router = AIClientRouter([provider])
    result = router.ask("prompt", task_model="deep")
    assert result.ok and result.model == "fleet" and calls == ["deep", "fleet"]
    assert provider.model == "fleet"


def test_api_wrapper_aliases_normalize_to_public_models():
    from ai_prompt.client import _validate_api_wrapper_model
    assert _validate_api_wrapper_model("web-search") == "web"
    assert _validate_api_wrapper_model("derin") == "deep"
    assert _validate_api_wrapper_model("auto") == "fleet"


def test_wrapper_sse_wait_events_allow_long_total_but_cap_silence():
    now = [0.0]
    seen = []

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(6):
                now[0] += 30
                yield b'data: {"status":"wait"}\n\n'
            yield b'data: {"status":"done","text":"Hazir"}\n\n'

    def handler(req):
        seen.append(req.extensions["timeout"]["read"])
        return httpx.Response(200, stream=Stream())

    client = ApiWrapperClient("https://wrap.example.test", "key",
                              transport=httpx.MockTransport(handler), clock=lambda: now[0])
    text, result = client.ask("test", max_wall_seconds=420, read_timeout=420)
    assert text == "Hazir" and result.ok and result.wait_events == 6
    assert result.elapsed_s == 180
    assert seen == [45.0]
