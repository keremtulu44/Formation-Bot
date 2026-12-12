from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlsplit
import httpx
from secrets_redaction import redact_sensitive_text
from .types import AIAttemptRecord
from .support import (
    _clean_env_value,
    _build_timeout,
    _validated_read_timeout,
    logger,
    DEFAULT_CONNECT_TIMEOUT_S,
    DEFAULT_READ_TIMEOUT_S,
    DEFAULT_WRITE_TIMEOUT_S,
    DEFAULT_POOL_TIMEOUT_S,
    DEFAULT_API_WRAPPER_MODEL,
    API_WRAPPER_VIRTUAL_MODELS,
    API_WRAPPER_MAX_INPUT_CHARS,
    API_WRAPPER_MAX_OUTPUT_TOKENS,
    MAX_CHAT_PROMPT_TOKENS,
)
from ..messages import _fit_api_wrapper_input, fit_chat_messages, _chat_messages_as_prompt

def _normalize_wrapper_ask_url(base_url: str) -> str:
    raw = _clean_env_value(base_url).rstrip("/")
    try:
        parts = urlsplit(raw)
        if (
            parts.scheme.lower() not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or (parts.port is not None and not 1 <= parts.port <= 65_535)
        ):
            raise ValueError
    except ValueError as exc:
        raise ValueError("ApiWrapper BASE_URL geçerli http(s) adresi olmalı; sır URL'ye koymayın") from exc

    path = parts.path.rstrip("/")
    for suffix in ("/v1/ask", "/v1/chat/completions", "/v1/models", "/v1"):
        if path.endswith(suffix):
            path = path[:-len(suffix)] + "/v1/ask"
            break
    else:
        path = f"{path}/v1/ask" if path else "/v1/ask"
    return parts._replace(path=path, query="", fragment="").geturl()


def _validate_api_wrapper_model(model: Any) -> str:
    candidate = _clean_env_value(model).lower() or DEFAULT_API_WRAPPER_MODEL
    candidate = {
        "web-search": "web", "research": "web", "hizli": "fast",
        "derin": "deep", "kod": "code", "gorsel": "vision",
        "auto": "fleet", "default": "fleet", "free": "fleet",
    }.get(candidate, candidate)
    if candidate not in API_WRAPPER_VIRTUAL_MODELS:
        allowed = ", ".join(API_WRAPPER_VIRTUAL_MODELS)
        raise ValueError(f"ApiWrapper model geçersiz; desteklenen sanal modeller: {allowed}")
    return candidate


class ApiWrapperClient:
    """ApiWrapper `/v1/ask` SSE istemcisi (kurallara birebir uyumlu)."""

    cooldown_on_failure: bool = True

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        model: str | None = DEFAULT_API_WRAPPER_MODEL,
        name: str = "api_wrapper",
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT_S,
        read_timeout: float = DEFAULT_READ_TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        model_state: Any = None,
    ) -> None:
        from ..chat_state import AIChatState, AIModelOption

        self.ask_url = _normalize_wrapper_ask_url(base_url)
        key = _clean_env_value(api_key)
        if not key:
            raise ValueError("ApiWrapper API_KEY boş olamaz")
        self._api_key = key
        self.model = _validate_api_wrapper_model(model)
        self.name = str(name or "api_wrapper")
        self.model_state = model_state or AIChatState()
        self._model_options = tuple(
            AIModelOption(id=model_id, label=model_id.title())
            for model_id in API_WRAPPER_VIRTUAL_MODELS
        )
        self.model_state.set_models(self._model_options)
        if self.model_state.selected_model() not in API_WRAPPER_VIRTUAL_MODELS:
            self.model_state.select_model(self.model, require_catalog=True)
        self.connect_timeout = float(connect_timeout)
        self.read_timeout = float(read_timeout)
        self._transport = transport
        self._clock = clock
        self._client_lock = threading.Lock()
        self._shared_client: httpx.Client | None = None

    def fetch_models(
        self,
        *,
        force_refresh: bool = False,
        max_wall_seconds: float | None = None,
    ) -> tuple[Any, ...]:
        """Döndürülen model kataloğu ağsızdır; yalnız public sanal alias'ları sunar."""
        del force_refresh, max_wall_seconds
        return self.model_state.set_models(self._model_options)

    def reset_model_state(self) -> None:
        self.model_state.reset()
        self.model_state.set_models(self._model_options)
        self.model_state.select_model(self.model, require_catalog=True)

    def _acquire_client(self, req_timeout: httpx.Timeout) -> tuple[httpx.Client, bool]:
        if self._transport is not None:
            return httpx.Client(timeout=req_timeout, follow_redirects=False, transport=self._transport), True
        with self._client_lock:
            if self._shared_client is None or self._shared_client.is_closed:
                base_timeout = _build_timeout(
                    connect_timeout=self.connect_timeout,
                    read_timeout=self.read_timeout,
                )
                self._shared_client = httpx.Client(timeout=base_timeout, follow_redirects=False)
            return self._shared_client, False

    def close(self) -> None:
        with self._client_lock:
            if self._shared_client is not None and not self._shared_client.is_closed:
                self._shared_client.close()
            self._shared_client = None

    def ask(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        max_wall_seconds: float | None = None,
        read_timeout: float | None = None,
    ) -> tuple[str | None, AIAttemptRecord]:
        """Uygun özel model hatasında, kalan süre içinde fleet'i bir kez dene."""
        from dataclasses import replace

        chosen = _validate_api_wrapper_model(model or self.model)
        started = self._clock()
        text, first = self._ask_once(prompt, system=system, model=chosen,
                                     max_wall_seconds=max_wall_seconds,
                                     read_timeout=read_timeout)
        retryable = first.http_status in (400, 404) or (
            chosen in {"web", "deep", "code", "vision"} and (
                first.outcome == "problem" or
                (first.http_status is not None and 500 <= first.http_status <= 599)
            )
        )
        if first.ok or chosen == "fleet" or not retryable:
            return text, first
        remaining = None if max_wall_seconds is None else max_wall_seconds - (self._clock() - started)
        if remaining is not None and remaining <= 0:
            return text, first
        text, second = self._ask_once(prompt, system=system, model="fleet",
                                      max_wall_seconds=remaining, read_timeout=read_timeout)
        detail = f"{chosen}={first.outcome}"
        if first.http_status is not None:
            detail += f" (HTTP {first.http_status})"
        if second.detail:
            detail += f"; fleet={second.detail}"
        return text, replace(second, elapsed_s=round(max(0.0, self._clock() - started), 3),
                             wait_events=first.wait_events + second.wait_events,
                             detail=detail)

    def _ask_once(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        max_wall_seconds: float | None = None,
        read_timeout: float | None = None,
    ) -> tuple[str | None, AIAttemptRecord]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt boş olamaz")
        if max_wall_seconds is not None and float(max_wall_seconds) <= 0:
            raise ValueError("max_wall_seconds pozitif olmalı")
        # /v1/ask: 45 saniye veri gelmezse bağlantı kopmuş sayılır.
        # Bu, wait olayları geldikçe yenilenen sessizlik sınırıdır; toplam
        # 7 dakikalık iş bütçesini kısaltmaz.
        base_read = min(_validated_read_timeout(read_timeout, self.read_timeout), DEFAULT_READ_TIMEOUT_S)

        chosen_model = _validate_api_wrapper_model(model or self.model)
        prompt_text, system_text = _fit_api_wrapper_input(prompt, system)
        payload: dict[str, str] = {"prompt": prompt_text}
        if system_text:
            payload["system"] = system_text
        payload["model"] = chosen_model

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream, application/json",
        }

        started = self._clock()
        wait_events = 0
        http_status: int | None = None

        def _fail(outcome: str, detail: str | None = None) -> tuple[None, AIAttemptRecord]:
            safe_detail = (
                redact_sensitive_text(detail, self._api_key)
                if detail is not None
                else None
            )
            return None, AIAttemptRecord(
                provider=self.name,
                model=chosen_model,
                ok=False,
                outcome=outcome,
                http_status=http_status,
                wait_events=wait_events,
                elapsed_s=round(max(0.0, self._clock() - started), 3),
                detail=safe_detail,
            )

        effective_read = (
            min(base_read, float(max_wall_seconds))
            if max_wall_seconds is not None
            else base_read
        )
        req_timeout = _build_timeout(
            connect_timeout=min(self.connect_timeout, max_wall_seconds) if max_wall_seconds else self.connect_timeout,
            read_timeout=effective_read,
            write_timeout=min(DEFAULT_WRITE_TIMEOUT_S, max_wall_seconds) if max_wall_seconds else DEFAULT_WRITE_TIMEOUT_S,
            pool_timeout=min(DEFAULT_POOL_TIMEOUT_S, max_wall_seconds) if max_wall_seconds else DEFAULT_POOL_TIMEOUT_S,
        )

        client, should_close = self._acquire_client(req_timeout)
        try:
            with client.stream("POST", self.ask_url, headers=headers, json=payload, timeout=req_timeout) as resp:
                http_status = int(resp.status_code)
                if http_status != 200:
                    return _fail("http_error", f"HTTP {http_status}")

                for raw_line in resp.iter_lines():
                    if (
                        max_wall_seconds is not None
                        and (self._clock() - started) >= float(max_wall_seconds)
                    ):
                        return _fail("wall_timeout", f"üst süre doldu ({max_wall_seconds}s)")

                    if not raw_line or not raw_line.strip():
                        continue
                    if raw_line.startswith(":"):
                        continue
                    if not raw_line.startswith("data:"):
                        continue

                    json_part = raw_line[5:].strip()
                    if not json_part:
                        return _fail("invalid_payload", "boş data satırı")
                    try:
                        event = json.loads(json_part)
                    except json.JSONDecodeError:
                        return _fail("invalid_payload", "JSON çözülemedi")
                    if not isinstance(event, dict):
                        return _fail("invalid_payload", "JSON nesne değil")

                    status = event.get("status")
                    if status == "wait":
                        wait_events += 1
                        continue
                    if status == "done":
                        text = event.get("text")
                        if not isinstance(text, str) or not text.strip():
                            return _fail("invalid_payload", "done satırında text boş")
                        rec = AIAttemptRecord(
                            provider=self.name,
                            model=chosen_model,
                            ok=True,
                            outcome="done",
                            http_status=http_status,
                            wait_events=wait_events,
                            elapsed_s=round(max(0.0, self._clock() - started), 3),
                            detail=None,
                        )
                        return text, rec
                    if status == "problem":
                        return _fail("problem", "sunucu problem bildirdi")
                    return _fail("invalid_payload", "tanınmayan status değeri")

                return _fail("stream_closed", "akış done/problem olmadan kapandı")

        except httpx.ReadTimeout:
            return _fail("read_timeout", f"{int(base_read)}s okuma sessizliği")
        except httpx.ConnectTimeout:
            return _fail("connect_timeout", f"{int(self.connect_timeout)}s bağlanma zaman aşımı")
        except httpx.HTTPError as exc:
            return _fail("connection_error", type(exc).__name__)
        finally:
            if should_close:
                client.close()

    def chat(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        max_tokens: int = API_WRAPPER_MAX_OUTPUT_TOKENS,
        max_wall_seconds: float | None = None,
    ) -> tuple[str | None, AIAttemptRecord]:
        # /v1/ask kendi 2.048 output-token varsayılanını uygular; burada max_tokens
        # parametresi yalnız ortak router arayüzüyle uyum için tutulur.
        del max_tokens
        bounded_messages = fit_chat_messages(
            messages,
            max_chars=API_WRAPPER_MAX_INPUT_CHARS - 256,
            max_tokens=MAX_CHAT_PROMPT_TOKENS,
        )
        system, prompt = _chat_messages_as_prompt(bounded_messages)
        text, record = self.ask(
            prompt,
            system=system,
            model=model or self.model_state.selected_model() or self.model,
            max_wall_seconds=max_wall_seconds,
        )
        if record.ok and text and on_delta is not None:
            try:
                on_delta(text)
            except Exception as exc:  # noqa: BLE001 - görüntüleme hatası sağlayıcı yanıtını düşürmez
                logger.warning("AI akış görüntüleme callback'i başarısız (%s)", type(exc).__name__)
        return text, record
