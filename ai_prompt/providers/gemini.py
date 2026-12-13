from __future__ import annotations

import threading
import time
from typing import Any, Callable, Mapping, Sequence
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
    MAX_AI_INPUT_CHARS,
    DEFAULT_GEMINI_BASE_URL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_CHAT_COMPLETION_TOKENS,
)
from ..messages import _fit_api_wrapper_input, fit_chat_messages, _chat_messages_as_prompt

def _extract_gemini_text(body: Mapping[str, Any]) -> str | None:
    """İlk aday boş/filtreliyse sonraki Gemini adaylarından da görünür metni ara."""
    candidates = body.get("candidates")
    if not isinstance(candidates, list):
        return None
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        content = candidate.get("content")
        if not isinstance(content, Mapping):
            continue
        parts = content.get("parts")
        if not isinstance(parts, list):
            continue
        chunks: list[str] = []
        for part in parts:
            if not isinstance(part, Mapping) or part.get("thought") is True:
                continue
            piece = part.get("text")
            if isinstance(piece, str) and piece:
                chunks.append(piece)
        combined = "".join(chunks).strip()
        if combined:
            return combined
    return None


class GeminiFreeClient:
    """Ücretsiz Gemini REST (`generateContent`) yedek istemcisi (SDK'sız, hafif `httpx`)."""

    cooldown_on_failure: bool = False

    def __init__(
        self,
        api_key: str,
        *,
        model: str = DEFAULT_GEMINI_MODEL,
        name: str = "gemini_free_1",
        base_url: str = DEFAULT_GEMINI_BASE_URL,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT_S,
        read_timeout: float = DEFAULT_READ_TIMEOUT_S,
        temperature: float | None = 0.2,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        key = _clean_env_value(api_key)
        if not key:
            raise ValueError("Gemini API anahtarı boş olamaz")
        mdl = _clean_env_value(model) or DEFAULT_GEMINI_MODEL
        while mdl.startswith("models/"):
            mdl = mdl[len("models/"):].strip()
        if not mdl:
            raise ValueError("Gemini model adı boş olamaz")
        root = (_clean_env_value(base_url) or DEFAULT_GEMINI_BASE_URL).rstrip("/")
        if not root.startswith(("http://", "https://")):
            raise ValueError("Gemini base_url geçerli bir http(s) adresi olmalı")

        self._api_key = key
        self.model = mdl
        self.name = str(name or "gemini_free")
        self.endpoint_url = f"{root}/models/{mdl}:generateContent"
        self.connect_timeout = float(connect_timeout)
        self.read_timeout = float(read_timeout)
        self.temperature = temperature
        self._transport = transport
        self._clock = clock
        self._client_lock = threading.Lock()
        self._shared_client: httpx.Client | None = None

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
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt boş olamaz")
        _fit_api_wrapper_input(prompt, system)
        if max_wall_seconds is not None and float(max_wall_seconds) <= 0:
            raise ValueError("max_wall_seconds pozitif olmalı")
        base_read = _validated_read_timeout(read_timeout, self.read_timeout)

        chosen_model = str(model).strip() if model and str(model).strip() else self.model
        while chosen_model.startswith("models/"):
            chosen_model = chosen_model[len("models/"):].strip()
        if not chosen_model:
            chosen_model = self.model
        url = (
            self.endpoint_url
            if chosen_model == self.model
            else self.endpoint_url.replace(f"/models/{self.model}:", f"/models/{chosen_model}:")
        )
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        }
        if system and str(system).strip():
            body["system_instruction"] = {"parts": [{"text": str(system)}]}
        if self.temperature is not None:
            body["generationConfig"] = {"temperature": float(self.temperature)}

        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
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

        started = self._clock()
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
                wait_events=0,
                elapsed_s=round(max(0.0, self._clock() - started), 3),
                detail=safe_detail,
            )

        client, should_close = self._acquire_client(req_timeout)
        try:
            resp = client.post(url, headers=headers, json=body, timeout=req_timeout)
            http_status = int(resp.status_code)
            if max_wall_seconds is not None and self._clock() - started >= max_wall_seconds:
                return _fail("wall_timeout", "sağlayıcı süre bütçesi doldu")
            if http_status != 200:
                return _fail("http_error", f"HTTP {http_status}")
            try:
                data = resp.json()
            except ValueError:
                return _fail("invalid_payload", "JSON çözülemedi")
            if not isinstance(data, dict):
                return _fail("invalid_payload", "JSON nesne değil")
            text = _extract_gemini_text(data)
            if not text:
                return _fail("empty_or_blocked", "boş veya filtrelenmiş yanıt")
            return text, AIAttemptRecord(
                provider=self.name,
                model=chosen_model,
                ok=True,
                outcome="done",
                http_status=http_status,
                wait_events=0,
                elapsed_s=round(max(0.0, self._clock() - started), 3),
                detail=None,
            )
        except httpx.ReadTimeout:
            return _fail("read_timeout", f"{int(effective_read)}s okuma zaman aşımı")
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
        max_tokens: int = DEFAULT_CHAT_COMPLETION_TOKENS,
        max_wall_seconds: float | None = None,
    ) -> tuple[str | None, AIAttemptRecord]:
        # `/models` kimliği yalnız API ana modeline aittir. Gemini yedeği kendi
        # yapılandırılmış Gemini modelini kullanır; fleet/alias Gemini URL'sine
        # taşınmaz.
        del model, max_tokens
        system, prompt = _chat_messages_as_prompt(
            fit_chat_messages(messages, max_chars=MAX_AI_INPUT_CHARS - 256)
        )
        text, record = self.ask(prompt, system=system, max_wall_seconds=max_wall_seconds)
        if record.ok and text and on_delta is not None:
            try:
                on_delta(text)
            except Exception as exc:  # noqa: BLE001 - görüntüleme hatası sağlayıcı yanıtını düşürmez
                logger.warning("AI akış görüntüleme callback'i başarısız (%s)", type(exc).__name__)
        return text, record
