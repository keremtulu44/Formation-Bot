"""Offline regression tests for the ApiWrapper web-model integration."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

import config
from bot import commands
from market_commentary import haber, news, runtime, service
from market_commentary.formatting import format_daily_report_message
from market_commentary.news import ApiWrapperWebClient, WebSearchError
from market_commentary.store import MarketCommentaryRepository
from telegram_commands import ArkaPlanYaniti


SECRET = "fixture-wrapper-secret"
CUTOFF = datetime(2026, 12, 1, 17, 20, tzinfo=timezone.utc)


def _completion(content: str, *, model: str = "web", finish: str = "stop") -> dict:
    return {"model": model, "choices": [{"message": {"role": "assistant", "content": content},
                                         "finish_reason": finish}]}


def _candidate(**changes) -> dict:
    return {
        "title": "Piyasa başlığı adayı",
        "url": "https://news.example.test/story",
        "snippet": "Model tarafından yazılmış özet.",
        "published_at": "2026-12-01T16:00:00Z",
        **changes,
    }


def _response(rows: list[dict]) -> httpx.Response:
    content = json.dumps({"results": rows}, ensure_ascii=False)
    return httpx.Response(200, json=_completion(content))


@pytest.mark.parametrize("base", [
    "https://wrapper.example.test",
    "https://wrapper.example.test/v1/",
    "https://wrapper.example.test/v1/models",
    "https://wrapper.example.test/v1/ask",
    "https://wrapper.example.test/v1/chat/completions",
])
def test_web_always_uses_chat_completions_even_if_base_includes_another_endpoint(base):
    requests = []

    def handle(req):
        requests.append(req)
        return _response([_candidate()])

    client = ApiWrapperWebClient(SECRET, base_url=base, transport=httpx.MockTransport(handle))
    try:
        assert len(client.search("Altın haber")) == 1
    finally:
        client.close()
    assert len(requests) == 1
    request = requests[0]
    body = json.loads(request.content)
    assert str(request.url) == "https://wrapper.example.test/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    assert body["model"] == "web" and body["stream"] is False
    assert body["messages"][-1] == {"role": "user", "content": "Altın haber"}
    assert SECRET not in str(request.url) and SECRET not in request.content.decode()
    assert "x-api-key" not in request.headers


@pytest.mark.parametrize("response,code", [
    (httpx.Response(401, text="secret should not be echoed"), "http_401"),
    (httpx.Response(503, text="upstream unavailable"), "http_503"),
    (httpx.Response(200, text="not json"), "invalid_json"),
    (httpx.Response(200, json={"results": []}), "invalid_payload"),
    (httpx.Response(200, json=_completion('{"results":[]}', model="fleet")), "unexpected_model"),
    (httpx.Response(200, json=_completion("I cannot search right now.")), "invalid_content"),
    (httpx.Response(200, json=_completion('{"results":[]}', finish="length")), "incomplete_response"),
    (httpx.Response(200, json=_completion('{"results":[],"echo":"fixture-wrapper-secret"}')),
     "sensitive_response"),
])
def test_http_and_model_failures_do_not_trigger_fleet_or_expose_raw_response(response, code):
    requests = []

    def handle(req):
        requests.append(req)
        return response

    client = ApiWrapperWebClient(SECRET, base_url="https://wrapper.example.test",
                                 transport=httpx.MockTransport(handle))
    try:
        with pytest.raises(WebSearchError) as failure:
            client.search("BIST haber")
    finally:
        client.close()
    assert failure.value.code == code
    assert SECRET not in str(failure.value)
    assert len(requests) == 1  # no normal-model or Gemini fallback
    assert json.loads(requests[0].content)["model"] == "web"


def test_redirect_never_forwards_bearer_and_timeout_is_redacted():
    requests = []

    def redirect(req):
        requests.append(str(req.url))
        return httpx.Response(302, headers={"location": "https://other.example.test/steal"})

    client = ApiWrapperWebClient(SECRET, base_url="https://wrapper.example.test",
                                 transport=httpx.MockTransport(redirect))
    try:
        with pytest.raises(WebSearchError, match="http_302"):
            client.search("haber")
    finally:
        client.close()
    assert requests == ["https://wrapper.example.test/v1/chat/completions"]

    def timeout(req):
        raise httpx.ReadTimeout(f"provider echoed {SECRET}", request=req)

    client = ApiWrapperWebClient(SECRET, base_url="https://wrapper.example.test",
                                 transport=httpx.MockTransport(timeout))
    try:
        with pytest.raises(WebSearchError) as failure:
            client.search("haber")
    finally:
        client.close()
    assert failure.value.code == "timeout" and SECRET not in str(failure.value)


def test_json_fence_and_empty_output_are_not_proof_search_happened():
    def handle(_req):
        return httpx.Response(200, json=_completion('```json\n{"results": []}\n```'))

    client = ApiWrapperWebClient(SECRET, base_url="https://wrapper.example.test",
                                 transport=httpx.MockTransport(handle))
    try:
        result = news.search_market_news(CUTOFF, searcher=client, clock=lambda: CUTOFF)
    finally:
        client.close()
    assert result["status"] == "unverified_empty"
    assert result["search_verified"] is False and result["results"] == []


def test_plausible_200_model_answer_still_has_unverified_provenance():
    requests = []
    # A provider may fail internally and let a normal model fabricate valid JSON.
    # These flags are untrusted model text and must never upgrade the candidate.
    row = _candidate(publication_time_verified=True, content_verified=True, search_verified=True)

    def handle(req):
        requests.append(req)
        return _response([row])

    client = ApiWrapperWebClient(SECRET, base_url="https://wrapper.example.test",
                                 transport=httpx.MockTransport(handle))
    try:
        result = news.search_market_news(CUTOFF, searcher=client, clock=lambda: CUTOFF)
    finally:
        client.close()
    assert len(requests) == len(news._queries()) == 9
    assert all(json.loads(req.content)["model"] == "web" for req in requests)
    assert result["status"] == "unverified" and result["search_verified"] is False
    assert result["results"]
    assert all(item["publication_time_in_range"] is True for item in result["results"])
    assert all(item["publication_time_verified"] is False for item in result["results"])
    assert all(item["content_verified"] is False for item in result["results"])
    assert SECRET not in str(result)

    report = {"date": "2026-12-01", "as_of": CUTOFF.isoformat(), "snapshots": {},
              "news": result, "commentary": "XAUUSD XAGUSD XU100 [N1]"}
    message = format_daily_report_message(report)
    assert "arama, URL, içerik ve tarih bağımsız doğrulanmadı" in message
    assert "kaynak/içerik doğrulanmadı" in message and "yayın zamanı doğrulanamadı" in message
    assert row["url"] in message


@pytest.mark.parametrize("url", [
    "http://kap.org.tr/tr/Bildirim/1",
    "https://kap.org.tr.attacker.example/Bildirim/1",
    "https://user:pass@kap.org.tr/tr/Bildirim/1",
    "https://kap.org.tr:invalid/tr/Bildirim/1",
    "https://kap.org.tr/tr/Bildirim/1\nhttps://evil.example",
])
def test_invalid_or_spoofed_kap_urls_are_rejected(url):
    normalized = news._normalize_result(
        _candidate(url=url), {"asset": "XU100", "kind": "kap"},
        cutoff_utc=CUTOFF, oldest_utc=CUTOFF - timedelta(days=1), retrieved_at=CUTOFF.isoformat(),
    )
    assert normalized is None


def test_no_web_candidate_stops_daily_synthesis_and_does_not_store(tmp_path, monkeypatch):
    class BrokenSearch:
        def search(self, *_args, **_kwargs):
            raise RuntimeError(f"provider error {SECRET}")

    class Router:
        providers = ("fake",)
        calls = 0
        def ask(self, *_args, **_kwargs):
            self.calls += 1
            pytest.fail("normal text model must not be presented as a web search")

    monkeypatch.setattr(service, "build_market_snapshots", lambda *_a, **_k: {"XAUUSD": {"status": "available"}})
    repository = MarketCommentaryRepository(tmp_path)
    router = Router()
    outcome = service.generate_daily_commentary(
        {}, {}, as_of=CUTOFF, repository=repository, router=router,
        searcher=BrokenSearch(), clock=lambda: CUTOFF,
    )
    assert outcome["reason"] == "web_candidates_unavailable"
    assert outcome["news"]["status"] == "error"
    assert outcome["news"]["search_verified"] is False
    assert router.calls == 0 and repository.load_daily(CUTOFF.date()) is None
    assert SECRET not in str(outcome)


def test_default_haber_uses_configured_wrapper_without_exa(tmp_path, monkeypatch):
    import ai_prompt.service as ai_service

    requests = []
    real_client = ApiWrapperWebClient

    def handle(req):
        requests.append(req)
        return _response([_candidate()])

    def make_client(key, *, base_url=None):
        assert key == SECRET
        return real_client(key, base_url=base_url, transport=httpx.MockTransport(handle))

    monkeypatch.setattr(config, "AI_WRAPPER_API_KEY", SECRET)
    monkeypatch.setattr(config, "AI_WRAPPER_BASE_URL", "https://wrapper.example.test")
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", False)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.setattr(haber, "ApiWrapperWebClient", make_client)

    class Router:
        providers = ("fake",)
        def ask(self, prompt, **kwargs):
            assert '"arama_dogrulandi_mi":false' in prompt
            return SimpleNamespace(ok=True, text="Web modelinin doğrulanmamış adayı [N1].",
                                   provider="fake", model="deep")

    outcome = haber.generate_haber_commentary(
        "", as_of=CUTOFF, arsiv_yolu=tmp_path / "no.sqlite", router=Router(), clock=lambda: CUTOFF,
    )
    assert outcome["ok"] and outcome["report"]["web"]["status"] == "unverified"
    assert requests and all(json.loads(req.content)["model"] == "web" for req in requests)
    assert all(str(req.url) == "https://wrapper.example.test/v1/chat/completions" for req in requests)
    text = haber.format_haber_message(outcome["report"])
    assert "arama, URL, içerik ve tarih bağımsız doğrulanmadı" in text
    assert "[N1]" in text and SECRET not in text
    assert "AI_WRAPPER_API_KEY" not in text and "EXA_API_KEY" not in text
    assert callable(ai_service.is_ai_configured)  # no live call was made


def test_piyasa_and_haber_commands_accept_wrapper_without_exa(monkeypatch):
    import ai_prompt.service as ai_service

    monkeypatch.setattr(ai_service, "is_ai_configured", lambda: True)
    monkeypatch.setattr(config, "AI_WRAPPER_API_KEY", SECRET)
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", False)
    monkeypatch.setattr(config, "MARKET_COMMENTARY_ENABLED", True)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.setattr(commands._pkg, "_notifier_ref", SimpleNamespace(enabled=True))
    assert isinstance(commands._komut_piyasa(""), ArkaPlanYaniti)
    assert isinstance(commands._komut_haber(""), ArkaPlanYaniti)

    monkeypatch.setattr(config, "AI_WRAPPER_API_KEY", "")
    missing = commands._komut_piyasa("")
    assert "AI_WRAPPER_API_KEY" in missing and "EXA_API_KEY" not in missing
    missing_haber = commands._komut_haber("")
    assert "AI_WRAPPER_API_KEY" in missing_haber and "EXA_API_KEY" not in missing_haber


def test_scheduled_daily_generation_uses_wrapper_key_and_keeps_archive_path(tmp_path, monkeypatch):
    import state.persistence as persistence

    monkeypatch.setattr(config, "MARKET_COMMENTARY_ENABLED", True)
    monkeypatch.setattr(persistence, "gonderim_durumu_yukle", lambda: {})
    calls, sent = [], []
    cutoff = config.ISTANBUL_TZ.localize(datetime(2026, 12, 1, 20, 30))
    report = {"date": "2026-12-01", "as_of": cutoff.isoformat(), "ai": {"provider": "fake"}}

    def generate(**kwargs):
        calls.append(kwargs)
        return {"ok": True, "report": report}

    monkeypatch.setattr(runtime, "generate_daily_from_runtime", generate)
    monkeypatch.setattr(runtime, "deliver_daily_report", lambda saved, notifier: (sent.append(saved) is None, ""))
    result = runtime.run_scheduled_commentary_cycle(
        as_of=cutoff, repository=MarketCommentaryRepository(tmp_path),
        notifier=SimpleNamespace(enabled=True), wrapper_api_key=SECRET, ai_ready=True,
    )
    assert result["daily_delivered"] is True and sent == [report]
    assert calls[0]["wrapper_api_key"] == SECRET and "exa_api_key" not in calls[0]


def test_weekend_model_candidates_and_old_cutoff_are_not_historical_proof(monkeypatch):
    import weekend_analysis.news as weekend_news

    requests = []
    real_client = ApiWrapperWebClient

    def handle(req):
        requests.append(req)
        return _response([_candidate()])

    monkeypatch.setattr(config, "AI_WRAPPER_API_KEY", SECRET)
    monkeypatch.setattr(config, "AI_WRAPPER_BASE_URL", "https://wrapper.example.test")
    monkeypatch.setattr(weekend_news, "ApiWrapperWebClient", lambda key, base_url=None: real_client(
        key, base_url=base_url, transport=httpx.MockTransport(handle)))
    fresh = weekend_news.search_bist_news(CUTOFF, now=CUTOFF)
    assert fresh["status"] == "unverified" and len(requests) == 1
    assert fresh["search_verified"] is False
    assert fresh["results"][0]["publication_time_verified"] is False
    assert fresh["results"][0]["content_verified"] is False
    old = weekend_news.search_bist_news(CUTOFF - timedelta(days=8), now=CUTOFF)
    assert old["status"] == "historical_search_not_verified" and len(requests) == 1


def test_default_daily_uses_wrapper_and_keeps_model_provenance_in_archive(tmp_path, monkeypatch):
    requests, prompts = [], []
    real_client = ApiWrapperWebClient

    def handle(req):
        requests.append(req)
        return _response([_candidate()])

    def make_client(key, *, base_url=None):
        assert key == SECRET
        return real_client(key, base_url=base_url, transport=httpx.MockTransport(handle))

    monkeypatch.setattr(config, "AI_WRAPPER_API_KEY", SECRET)
    monkeypatch.setattr(config, "AI_WRAPPER_BASE_URL", "https://wrapper.example.test/v1")
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.setattr(news, "ApiWrapperWebClient", make_client)
    monkeypatch.setattr(service, "build_market_snapshots", lambda *_a, **_k: {"XAUUSD": {"status": "available"}})

    class Router:
        providers = ("fake",)
        def ask(self, prompt, **kwargs):
            prompts.append((prompt, kwargs))
            return SimpleNamespace(ok=True, text="XAUUSD XAGUSD XU100: model adayı [N1].",
                                   provider="fake", model="deep", total_elapsed_s=0.01)

    repository = MarketCommentaryRepository(tmp_path)
    outcome = service.generate_daily_commentary(
        {}, {}, as_of=CUTOFF, repository=repository, router=Router(), clock=lambda: CUTOFF,
    )
    assert outcome["ok"] is True and len(requests) == 9 and len(prompts) == 1
    assert all(str(req.url) == "https://wrapper.example.test/v1/chat/completions" for req in requests)
    assert all(json.loads(req.content)["stream"] is False for req in requests)
    assert '"search_verified":false' in prompts[0][0]
    archived = repository.load_daily("2026-12-01")
    assert archived["news"]["status"] == "unverified"
    assert archived["news"]["results"][0]["publication_time_verified"] is False
    assert SECRET not in json.dumps(archived, ensure_ascii=False)
    assert "bağımsız doğrulanmadı" in format_daily_report_message(archived)


def test_piyasa_background_failure_reports_web_problem_without_fallback(monkeypatch):
    messages = []
    notifier = SimpleNamespace(send_text=lambda text: messages.append(text))
    monkeypatch.setattr(config, "MARKET_COMMENTARY_ENABLED", True)
    monkeypatch.setattr(config, "AI_WRAPPER_API_KEY", SECRET)
    monkeypatch.setattr(runtime, "create_repository", lambda **_k: object())
    monkeypatch.setattr(commands._pkg, "create_yahoo_pacer", lambda: object())
    monkeypatch.setattr(runtime, "generate_daily_from_runtime", lambda **_k: {
        "ok": False, "reason": "web_candidates_unavailable", "news": {"status": "error"},
    })
    monkeypatch.setattr(runtime, "deliver_daily_report", lambda *_a: pytest.fail("no report should be sent"))
    commands._piyasa_isi_calistir("daily", notifier, None)
    assert len(messages) == 1 and "ApiWrapper web" in messages[0]
    assert "doğrulanamadı" in messages[0] and SECRET not in messages[0]
    assert "EXA_API_KEY" not in messages[0]


def test_long_queries_keep_domain_hint_inside_wrapper_search_limit():
    received = []

    def handle(req):
        received.append(json.loads(req.content)["messages"][-1]["content"])
        return _response([])

    client = ApiWrapperWebClient(SECRET, base_url="https://wrapper.example.test",
                                 transport=httpx.MockTransport(handle))
    try:
        client.search("a" * 1000, include_domains=("kap.org.tr",))
    finally:
        client.close()
    assert len(received[0]) <= 400 and received[0].endswith("site:kap.org.tr")


@pytest.mark.parametrize("base", ["https://user:secret@example.test", "https://example.test/?key=secret",
                                   "ftp://example.test", "https://example.test:bad"])
def test_bad_wrapper_url_rejected_without_echoing_credentials(base):
    with pytest.raises(ValueError) as failure:
        ApiWrapperWebClient(SECRET, base_url=base)
    assert "secret" not in str(failure.value) and SECRET not in str(failure.value)
