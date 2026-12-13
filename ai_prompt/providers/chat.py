from __future__ import annotations

import json
import math
import threading
import time
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlsplit
import httpx
from secrets_redaction import redact_sensitive_text
from .types import AIAttemptRecord, ModelCatalogError
from .support import (
    _clean_env_value,
    _build_timeout,
    _validated_read_timeout,
    logger,
    DEFAULT_CONNECT_TIMEOUT_S,
    DEFAULT_READ_TIMEOUT_S,
    DEFAULT_WRITE_TIMEOUT_S,
    DEFAULT_POOL_TIMEOUT_S,
    MAX_AI_INPUT_CHARS,
    MAX_CHAT_COMPLETION_TOKENS,
    DEFAULT_CHAT_COMPLETION_TOKENS,
)
from ..messages import _chat_content_text, fit_chat_messages

def _normalize_chat_api_base_url(base_url: str) -> str:
    raw = _clean_env_value(base_url).rstrip("/")
    if not raw:
        raise ValueError("AI API BASE_URL boş olamaz")
    try:
        parts = urlsplit(raw)
        if (parts.scheme.lower() not in {"http", "https"} or not parts.hostname
                or parts.username is not None or parts.password is not None
                or parts.query or parts.fragment
                or (parts.port is not None and not 1 <= parts.port <= 65535)):
            raise ValueError
    except ValueError as exc:
        raise ValueError("AI API BASE_URL geçerli bir http(s) adresi olmalı; URL içine anahtar koymayın") from exc

    path = parts.path.rstrip("/")
    for suffix in ("/v1/chat/completions", "/v1/models", "/v1/ask"):
        if path.endswith(suffix):
            path = path[:-len(suffix)] + "/v1"
            break
    else:
        if not path.endswith("/v1"):
            path = f"{path}/v1" if path else "/v1"
    return parts._replace(path=path, query="", fragment="").geturl().rstrip("/")


def _openai_delta_text(event: Mapping[str, Any]) -> str:
    choices = event.get("choices")
    if not isinstance(choices, list):
        return ""
    pieces: list[str] = []
    for choice in choices:
        if not isinstance(choice, Mapping):
            continue
        delta = choice.get("delta")
        if isinstance(delta, Mapping):
            pieces.append(_chat_content_text(delta.get("content")))
        # Some compatible services return a final non-streaming choice despite
        # stream=true; accept the standard message.content shape as a fallback.
        message = choice.get("message")
        if isinstance(message, Mapping):
            pieces.append(_chat_content_text(message.get("content")))
    return "".join(pieces)


class ChatCompletionsClient:
    """OpenAI-uyumlu `/models` + `/chat/completions` istemcisi.

    Kimlik bilgisi yalnız Bearer başlığında taşınır. Model kataloğu API'den
    dinamik alınır; istemci model/provider listesi içermez.
    """

    name = "api_wrapper"
    cooldown_on_failure = True

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        name: str = "api_wrapper",
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT_S,
        read_timeout: float = DEFAULT_READ_TIMEOUT_S,
        models_cache_seconds: float = 300.0,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        model_state: Any = None,
    ) -> None:
        from ..chat_state import AIChatState

        key = _clean_env_value(api_key)
        if not key:
            raise ValueError("AI API anahtarı boş olamaz")
        self.base_url = _normalize_chat_api_base_url(base_url)
        self.models_url = f"{self.base_url}/models"
        self.chat_url = f"{self.base_url}/chat/completions"
        self._api_key = key
        self.name = str(name or "api_wrapper")
        self.connect_timeout = float(connect_timeout)
        self.read_timeout = float(read_timeout)
        self.models_cache_seconds = max(0.0, float(models_cache_seconds))
        self._transport = transport
        self._clock = clock
        self.model_state = model_state or AIChatState()
        # Alarm/technical-analysis calls keep an API default independent from
        # the Telegram conversation's user-selected chat model.
        self._default_model: str | None = None
        self._models_lock = threading.RLock()
        self._models_cache: tuple[Any, ...] = ()
        self._models_cached_at = 0.0
        self._client_lock = threading.Lock()
        self._shared_client: httpx.Client | None = None

    @property
    def model(self) -> str | None:
        """The primary analysis default (not the `/sohbet` conversation selection)."""
        return self._default_model

    def _acquire_client(self, timeout: httpx.Timeout) -> tuple[httpx.Client, bool]:
        if self._transport is not None:
            return httpx.Client(timeout=timeout, follow_redirects=False, transport=self._transport), True
        with self._client_lock:
            if self._shared_client is None or self._shared_client.is_closed:
                self._shared_client = httpx.Client(
                    timeout=_build_timeout(
                        connect_timeout=self.connect_timeout,
                        read_timeout=self.read_timeout,
                    ),
                    follow_redirects=False,
                )
            return self._shared_client, False

    def close(self) -> None:
        with self._client_lock:
            if self._shared_client is not None and not self._shared_client.is_closed:
                self._shared_client.close()
            self._shared_client = None

    def _timeout_for(self, max_wall_seconds: float | None, elapsed: float = 0.0,
                     read_timeout: float | None = None) -> httpx.Timeout:
        remaining = None if max_wall_seconds is None else max(0.001, float(max_wall_seconds) - elapsed)
        base_read = _validated_read_timeout(read_timeout, self.read_timeout)
        return _build_timeout(
            connect_timeout=min(self.connect_timeout, remaining) if remaining is not None else self.connect_timeout,
            read_timeout=min(base_read, remaining) if remaining is not None else base_read,
            write_timeout=min(DEFAULT_WRITE_TIMEOUT_S, remaining) if remaining is not None else DEFAULT_WRITE_TIMEOUT_S,
            pool_timeout=min(DEFAULT_POOL_TIMEOUT_S, remaining) if remaining is not None else DEFAULT_POOL_TIMEOUT_S,
        )

    def fetch_models(
        self,
        *,
        force_refresh: bool = False,
        max_wall_seconds: float | None = None,
    ) -> tuple[Any, ...]:
        """`GET /models`; kısa süre önbellekler, hata halinde varsa son kataloğu korur."""
        from ..chat_state import AIModelOption

        with self._models_lock:
            now = self._clock()
            if (not force_refresh and self._models_cache
                    and now - self._models_cached_at < self.models_cache_seconds):
                return self._models_cache

            timeout = self._timeout_for(max_wall_seconds)
            headers = {
                "Authorization": f"Bearer {self._api_key}",
                "Accept": "application/json",
            }
            client, should_close = self._acquire_client(timeout)
            failure: ModelCatalogError | None = None
            try:
                response = client.get(self.models_url, headers=headers, timeout=timeout)
                status = int(response.status_code)
                if status != 200:
                    failure = ModelCatalogError("models_http_error", status)
                else:
                    try:
                        body = response.json()
                    except ValueError:
                        failure = ModelCatalogError("models_invalid_json", status)
                    else:
                        rows = body.get("data") if isinstance(body, Mapping) else None
                        if not isinstance(rows, list):
                            failure = ModelCatalogError("models_invalid_payload", status)
                        else:
                            options = tuple(
                                option for row in rows
                                if isinstance(row, Mapping)
                                if (option := AIModelOption.from_api(row)) is not None
                            )
                            if not options:
                                failure = ModelCatalogError("models_empty", status)
                            else:
                                self._models_cache = options
                                self._models_cached_at = self._clock()
                                available_ids = {option.id for option in options}
                                if self._default_model not in available_ids:
                                    self._default_model = options[0].id
                                self.model_state.set_models(options)
                                return options
            except httpx.ReadTimeout:
                failure = ModelCatalogError("models_read_timeout")
            except httpx.ConnectTimeout:
                failure = ModelCatalogError("models_connect_timeout")
            except httpx.HTTPError:
                failure = ModelCatalogError("models_connection_error")
            finally:
                if should_close:
                    client.close()

            if self._models_cache:
                logger.warning(
                    "AI /models yenilenemedi (%s); son geçerli katalog kullanılacak",
                    failure.outcome if failure else "models_error",
                )
                return self._models_cache
            raise failure or ModelCatalogError("models_error")

    def chat(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        max_tokens: int = DEFAULT_CHAT_COMPLETION_TOKENS,
        max_wall_seconds: float | None = None,
        read_timeout: float | None = None,
        _use_default_model: bool = False,
    ) -> tuple[str | None, AIAttemptRecord]:
        messages = fit_chat_messages(messages, max_chars=MAX_AI_INPUT_CHARS - 256)
        if max_wall_seconds is not None and (not math.isfinite(max_wall_seconds) or max_wall_seconds <= 0):
            raise ValueError("max_wall_seconds pozitif sonlu olmalı")
        base_read = _validated_read_timeout(read_timeout, self.read_timeout)
        started = self._clock()
        http_status: int | None = None
        wait_events = 0
        partial: list[str] = []

        def _record(outcome: str, detail: str | None = None, *, ok: bool = False):
            safe_detail = redact_sensitive_text(detail, self._api_key) if detail else None
            rec = AIAttemptRecord(
                provider=self.name,
                model=chosen_model,
                ok=ok,
                outcome=outcome,
                http_status=http_status,
                wait_events=wait_events,
                elapsed_s=round(max(0.0, self._clock() - started), 3),
                detail=safe_detail,
            )
            return ("".join(partial) or None), rec

        try:
            preferred_model = (
                self._default_model
                if _use_default_model
                else (self.model_state.selected_model() or self._default_model)
            )
            chosen_model = str(model or preferred_model or "").strip()
            if not chosen_model:
                try:
                    models = self.fetch_models(max_wall_seconds=max_wall_seconds)
                except ModelCatalogError as exc:
                    chosen_model = None
                    return _record(exc.outcome, f"HTTP {exc.http_status}" if exc.http_status else exc.outcome)
                preferred_model = (
                    self._default_model
                    if _use_default_model
                    else (self.model_state.selected_model() or self._default_model
                          or (models[0].id if models else ""))
                )
                chosen_model = str(preferred_model or "").strip()
            if not chosen_model:
                return _record("models_empty", "/models kataloğunda kullanılabilir model yok")
            from ..chat_state import AIChatState
            try:
                chosen_model = AIChatState.validate_model_id(chosen_model)
            except ValueError:
                return _record("invalid_model", "model kimliği geçersiz")

            # Mesajlar girişte zaten UTF-16 bütçesine göre normalize edildi.
            normalized = messages
            requested_tokens = (
                DEFAULT_CHAT_COMPLETION_TOKENS
                if isinstance(max_tokens, bool)
                else int(max_tokens)
            )
            token_limit = max(1, min(MAX_CHAT_COMPLETION_TOKENS, requested_tokens))
            payload = {
                "model": chosen_model,
                "messages": normalized,
                "stream": True,
                # Yalnız standart max_tokens alanı gönderilir; uyumsuz API'lere
                # max_completion_tokens gibi ek alanlar gönderilmez.
                "max_tokens": token_limit,
            }
            headers = {
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream, application/json",
            }
            elapsed = self._clock() - started
            if max_wall_seconds is not None and elapsed >= max_wall_seconds:
                return _record("wall_timeout", "AI istek bütçesi doldu")
            req_timeout = self._timeout_for(max_wall_seconds, elapsed, read_timeout=base_read)
            client, should_close = self._acquire_client(req_timeout)
            try:
                with client.stream(
                    "POST", self.chat_url, headers=headers, json=payload, timeout=req_timeout,
                ) as response:
                    http_status = int(response.status_code)
                    if http_status != 200:
                        return _record("http_error", f"HTTP {http_status}")

                    content_type = str(response.headers.get("content-type") or "").lower()
                    if "application/json" in content_type and "text/event-stream" not in content_type:
                        try:
                            body = response.json()
                        except ValueError:
                            return _record("invalid_payload", "JSON çözülemedi")
                        if isinstance(body, Mapping):
                            text = _openai_delta_text(body)
                            if text:
                                partial.append(text)
                                if on_delta is not None:
                                    try:
                                        on_delta(text)
                                    except Exception as exc:  # noqa: BLE001 - Telegram edit hatası AI yanıtını kesmez
                                        logger.warning("AI akış görüntüleme callback'i başarısız (%s)", type(exc).__name__)
                                return _record("done", ok=True)
                        return _record("empty_or_invalid", "yanıtta choices.content yok")

                    for raw_line in response.iter_lines():
                        if max_wall_seconds is not None and self._clock() - started >= max_wall_seconds:
                            return _record("wall_timeout", "AI akış süresi doldu")
                        if not raw_line or not raw_line.strip() or raw_line.startswith(":"):
                            continue
                        if not raw_line.startswith("data:"):
                            continue
                        data = raw_line[5:].strip()
                        if data == "[DONE]":
                            break
                        if not data:
                            continue
                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            return _record("invalid_payload", "SSE JSON çözülemedi")
                        if not isinstance(event, Mapping):
                            return _record("invalid_payload", "SSE verisi nesne değil")
                        delta = _openai_delta_text(event)
                        if not delta:
                            continue
                        partial.append(delta)
                        if on_delta is not None:
                            try:
                                on_delta(delta)
                            except Exception as exc:  # noqa: BLE001 - Telegram edit hatası AI yanıtını kesmez
                                logger.warning("AI akış görüntüleme callback'i başarısız (%s)", type(exc).__name__)
                        wait_events += 1

                    if not partial:
                        return _record("stream_closed", "akış içerik üretmeden kapandı")
                    return _record("done", ok=True)
            finally:
                if should_close:
                    client.close()
        except httpx.ReadTimeout:
            return _record("read_timeout", f"{int(base_read)}s okuma zaman aşımı")
        except httpx.ConnectTimeout:
            return _record("connect_timeout", f"{int(self.connect_timeout)}s bağlanma zaman aşımı")
        except httpx.HTTPError as exc:
            return _record("connection_error", type(exc).__name__)

    def ask(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        max_wall_seconds: float | None = None,
        read_timeout: float | None = None,
    ) -> tuple[str | None, AIAttemptRecord]:
        messages: list[dict[str, str]] = []
        if system and str(system).strip():
            messages.append({"role": "system", "content": str(system)})
        messages.append({"role": "user", "content": str(prompt)})
        return self.chat(
            messages,
            model=model,
            max_tokens=1_024,
            max_wall_seconds=max_wall_seconds,
            read_timeout=read_timeout,
            _use_default_model=model is None,
        )
