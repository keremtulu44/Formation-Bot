"""AI istemci katmanı: ApiWrapper `/v1/ask` -> Gemini #1 -> Gemini #2.

Varsayılan canlı istemci `POST /v1/ask` JSON/SSE sözleşmesini kullanır; `fleet`
varsayılan sanal modeldir ve yalnız kamuya açık sanal alias'lar seçilebilir. Sistem
+ kullanıcı girdisi en fazla 9.000 UTF-16 birimdir; sınırı aşan istek kırpılmadan
reddedilir. ApiWrapper kendi varsayılan 2.048 output token kotasını uygular. API anahtarı yalnız Bearer başlığında kalır. İsteğe bağlı
`AI_WRAPPER_PROTOCOL=chat` geriye dönük OpenAI-compatible `/models` ve
`/chat/completions` yolunu seçer. Ana API hatalarında paylaşılan cooldown uygulanır
ve istek Gemini yedeklerine geçer.
"""
from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.parse import urlsplit

import httpx

from secrets_redaction import redact_sensitive_text

logger = logging.getLogger(__name__)

from .commentary import (
    API_MAX_WORDS,
    API_MIN_WORDS,
    is_explicit_refusal,
    parse_ai_response,
    parse_alarm_ai_response,
)

DEFAULT_CONNECT_TIMEOUT_S = 10.0
DEFAULT_READ_TIMEOUT_S = 45.0
DEFAULT_WRITE_TIMEOUT_S = 15.0
DEFAULT_POOL_TIMEOUT_S = 10.0
DEFAULT_WRAPPER_COOLDOWN_S = 600.0
DEFAULT_API_WRAPPER_BASE_URL = "https://apiwrapper.onrender.com"
DEFAULT_API_WRAPPER_MODEL = "fleet"
API_WRAPPER_VIRTUAL_MODELS: tuple[str, ...] = (
    "fleet",
    "web",
    "fast",
    "deep",
    "code",
    "vision",
)
# Tek AI girdi sınırı: system + user, UTF-16 kod birimi dahil.
MAX_AI_INPUT_CHARS = 9_000
API_WRAPPER_MAX_INPUT_CHARS = MAX_AI_INPUT_CHARS
MAX_CHAT_PROMPT_CHARS = MAX_AI_INPUT_CHARS
API_WRAPPER_MAX_OUTPUT_TOKENS = 2_048

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


@dataclass(frozen=True, slots=True)
class AIAttemptRecord:
    """Tek bir sağlayıcı denemesinin özet kaydı (gizli anahtar içermez)."""

    provider: str
    model: str | None
    ok: bool
    outcome: str
    http_status: int | None
    wait_events: int
    elapsed_s: float
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class AIAskResult:
    """Sıralı AI istemci zincirinin kesin sonucu."""

    ok: bool
    text: str | None
    provider: str | None
    model: str | None
    fallback_to_normal_alarm: bool
    total_elapsed_s: float
    attempts: tuple[AIAttemptRecord, ...]


# Geriye dönük isim uyumu
AIClientResult = AIAskResult


class AIProviderClient(Protocol):
    """Zincirdeki her tekil AI sağlayıcısının ortak arayüzü."""

    name: str
    model: str | None

    def ask(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        max_wall_seconds: float | None = None,
    ) -> tuple[str | None, AIAttemptRecord]:
        ...


def _clean_env_value(value: Any) -> str:
    """Render/yerel env değerlerindeki boşluk ve kazara yapıştırılmış tırnakları temizler."""
    if value is None:
        return ""
    s = str(value).strip()
    while len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1].strip()
    return s.strip()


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


def _build_timeout(
    *,
    connect_timeout: float,
    read_timeout: float,
    write_timeout: float = DEFAULT_WRITE_TIMEOUT_S,
    pool_timeout: float = DEFAULT_POOL_TIMEOUT_S,
) -> httpx.Timeout:
    return httpx.Timeout(
        connect=float(connect_timeout),
        read=float(read_timeout),
        write=float(write_timeout),
        pool=float(pool_timeout),
    )


def _validated_read_timeout(override: float | None, default: float) -> float:
    """Çağrı başına okuma sessizliği sınırı; verilmezse istemci varsayılanı."""
    if override is None:
        return float(default)
    value = float(override)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("read_timeout pozitif sonlu olmalı")
    return value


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
        from .chat_state import AIChatState, AIModelOption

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


MAX_CHAT_PROMPT_TOKENS = 131_000
MAX_CHAT_COMPLETION_TOKENS = 2_048
DEFAULT_CHAT_COMPLETION_TOKENS = 2_048


class ModelCatalogError(RuntimeError):
    """`/models` başarısızlığı; sır veya ham yanıt metni taşımaz."""

    def __init__(self, outcome: str, http_status: int | None = None) -> None:
        super().__init__(outcome)
        self.outcome = str(outcome)
        self.http_status = http_status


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


def _chat_content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        pieces: list[str] = []
        for part in content:
            if isinstance(part, str):
                pieces.append(part)
            elif isinstance(part, Mapping):
                text = part.get("text")
                if isinstance(text, str):
                    pieces.append(text)
        return "".join(pieces)
    return ""


def _shorten_chat_text(text: str, keep_chars: int) -> str:
    if keep_chars >= len(text):
        return text
    if keep_chars <= 0:
        return ""
    marker = "\n[… eski/uzun bölüm kısaltıldı …]\n"
    if keep_chars <= len(marker):
        return text[-keep_chars:]
    remaining = keep_chars - len(marker)
    head = remaining // 2
    tail = remaining - head
    return text[:head] + marker + (text[-tail:] if tail else "")


def _fit_api_wrapper_input(prompt: str, system: str | None) -> tuple[str, str | None]:
    """/v1/ask için toplam sınırı doğrula; rol talimatlarını sessizce kesme."""
    from .budget import utf16_len

    system_text = str(system or "")
    prompt_text = str(prompt)
    total = utf16_len(system_text) + utf16_len(prompt_text)
    if total > API_WRAPPER_MAX_INPUT_CHARS:
        raise ValueError(
            f"AI girdisi sınırı aşıldı: {total} UTF-16 birim > "
            f"{API_WRAPPER_MAX_INPUT_CHARS}; girdi gönderilmedi."
        )
    return prompt_text, system_text or None


def _shorten_chat_text_to_utf16(text: str, max_units: int) -> str:
    """Head/tail korumasını koruyarak metni UTF-16 birim tavanına indir."""
    from .budget import utf16_len

    if max_units <= 0:
        return ""
    if utf16_len(text) <= max_units:
        return text
    low, high = 0, len(text)
    best = ""
    while low <= high:
        middle = (low + high) // 2
        candidate = _shorten_chat_text(text, middle)
        if utf16_len(candidate) <= max_units:
            best = candidate
            low = middle + 1
        else:
            high = middle - 1
    return best


def fit_chat_messages(
    messages: Sequence[Mapping[str, Any]],
    *,
    max_chars: int = MAX_CHAT_PROMPT_CHARS,
    max_tokens: int = MAX_CHAT_PROMPT_TOKENS,
) -> list[dict[str, str]]:
    """Mesajları sadeleştirir ve en eski bağlamı/uzun içeriği kısaltarak bütçeye sığdırır."""
    from .budget import estimate_tokens

    allowed_roles = {"system", "user", "assistant"}
    normalized: list[dict[str, str]] = []
    for message in messages:
        if not isinstance(message, Mapping):
            continue
        role = str(message.get("role") or "").strip().lower()
        if role not in allowed_roles:
            continue
        content = _chat_content_text(message.get("content"))
        if content:
            normalized.append({"role": role, "content": content})
    if not normalized:
        raise ValueError("En az bir sohbet mesajı gerekli")

    char_cap = max(1, int(max_chars))
    token_cap = max(1, int(max_tokens))

    from .budget import utf16_len

    def _char_size(items: Sequence[Mapping[str, str]]) -> int:
        return sum(utf16_len(item["role"]) + utf16_len(item["content"]) + 4 for item in items)

    def _fits(items: Sequence[Mapping[str, str]]) -> bool:
        total = _char_size(items)
        joined = "\n".join(item["content"] for item in items)
        return total <= char_cap and estimate_tokens(joined) <= token_cap

    while not _fits(normalized):
        # Drop oldest non-system context first, preserving the current turn.
        removable = next(
            (i for i in range(1, len(normalized) - 1)
             if normalized[i]["role"] != "system"),
            None,
        )
        if removable is not None:
            normalized.pop(removable)
            continue

        # If the current turn/system prompt alone is too large, shorten the
        # largest body while preserving its beginning and end.
        # Compact older conversational context first, preserving the system
        # contract. If no older non-system turn exists, shorten the current turn.
        candidates = [
            i for i in range(len(normalized) - 1)
            if normalized[i]["role"] != "system"
        ]
        if not candidates:
            candidates = [
                i for i, item in enumerate(normalized)
                if item["role"] != "system"
            ] or list(range(len(normalized)))
        target_index = max(candidates, key=lambda i: len(normalized[i]["content"]))
        target = normalized[target_index]
        total = _char_size(normalized)
        joined = "\n".join(item["content"] for item in normalized)
        if total > char_cap:
            target_units = utf16_len(target["content"])
            allowed_units = max(0, char_cap - (total - target_units))
            reserve = min(512, max(1, char_cap // 4))
            if target["role"] != "system" and allowed_units < reserve:
                # An oversized system instruction must not consume the entire
                # allowance and erase the current user turn.
                system_indexes = [i for i, item in enumerate(normalized) if item["role"] == "system"]
                if system_indexes:
                    system_index = max(system_indexes, key=lambda i: utf16_len(normalized[i]["content"]))
                    system_message = normalized[system_index]
                    system_cap = max(1, char_cap - reserve - len(system_message["role"]) - 4)
                    if utf16_len(system_message["content"]) > system_cap:
                        system_message["content"] = _shorten_chat_text_to_utf16(
                            system_message["content"], system_cap
                        )
                        continue
            target["content"] = _shorten_chat_text_to_utf16(target["content"], allowed_units)
        else:
            estimated = estimate_tokens(joined)
            if estimated <= token_cap:
                break
            keep_units = max(0, utf16_len(target["content"]) - max(1, len(joined) - token_cap * 3))
            target["content"] = _shorten_chat_text_to_utf16(target["content"], keep_units)
        if not target["content"] and len(normalized) > 1:
            if target["role"] == "system":
                normalized.pop(target_index)
            elif target_index < len(normalized) - 1:
                normalized.pop(target_index)
            else:
                raise ValueError("Güncel sohbet turu karakter bütçesine sığmıyor")

    # Final UTF-16 cap is authoritative. Reduce message bodies (rather than
    # silently dropping the current turn) if surrogate-heavy text crossed it.
    while _char_size(normalized) > char_cap:
        over = _char_size(normalized) - char_cap
        target_index = max(range(len(normalized)), key=lambda i: utf16_len(normalized[i]["content"]))
        target = normalized[target_index]
        body_units = utf16_len(target["content"])
        if body_units <= over:
            if len(normalized) == 1:
                raise ValueError("Sohbet mesajı karakter bütçesine sığmıyor")
            normalized.pop(target_index)
            continue
        target["content"] = _shorten_chat_text_to_utf16(target["content"], body_units - over)
    return normalized


def _chat_messages_as_prompt(messages: Sequence[Mapping[str, Any]]) -> tuple[str | None, str]:
    """Gemini yedeğine taşımak için sohbeti system + rol etiketli metne indirger."""
    systems: list[str] = []
    transcript: list[str] = []
    for message in messages:
        role = str(message.get("role") or "user")
        content = _chat_content_text(message.get("content"))
        if not content:
            continue
        if role == "system":
            systems.append(content)
        else:
            label = "Kullanıcı" if role == "user" else "Asistan"
            transcript.append(f"{label}:\n{content}")
    return ("\n\n".join(systems) or None, "\n\n".join(transcript))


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
        from .chat_state import AIChatState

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
        from .chat_state import AIModelOption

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
            from .chat_state import AIChatState
            try:
                chosen_model = AIChatState.validate_model_id(chosen_model)
            except ValueError:
                return _record("invalid_model", "model kimliği geçersiz")

            normalized = fit_chat_messages(messages)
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


class AIClientRouter:
    """ApiWrapper `/v1/ask` -> Gemini #1 -> Gemini #2 yönlendirme zinciri.

    ApiWrapper hata verdiğinde `wrapper_cooldown_seconds` süresince soğumaya
    alınır; yorum/sohbet istekleri bu sırada yedek Gemini istemcilerine geçer.
    Soğuma dolunca bir sonraki istekte ana API yeniden denenir.
    """

    def __init__(
        self,
        providers: Sequence[AIProviderClient],
        *,
        wrapper_cooldown_seconds: float = DEFAULT_WRAPPER_COOLDOWN_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not math.isfinite(wrapper_cooldown_seconds) or wrapper_cooldown_seconds < 0:
            raise ValueError("wrapper_cooldown_seconds sıfır veya pozitif sonlu sayı olmalı")
        self.providers: tuple[AIProviderClient, ...] = tuple(providers)
        self.wrapper_cooldown_seconds = float(wrapper_cooldown_seconds)
        self._clock = clock
        self._cooldown_lock = threading.Lock()
        self._cooldown_until: dict[str, float] = {}

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        wrapper_transport: httpx.BaseTransport | None = None,
        gemini_transport: httpx.BaseTransport | None = None,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        wrapper_protocol: str | None = None,
        wrapper_model: str | None = None,
    ) -> "AIClientRouter":
        source = env if env is not None else os.environ
        configured_protocol = (
            wrapper_protocol
            if wrapper_protocol is not None
            else source.get("AI_WRAPPER_PROTOCOL", "ask")
        )
        protocol = _clean_env_value(configured_protocol).lower() or "ask"
        if protocol not in {"chat", "ask"}:
            raise ValueError("AI_WRAPPER_PROTOCOL yalnızca 'ask' veya 'chat' olabilir")

        def _get(key: str, default: str = "") -> str:
            return _clean_env_value(source.get(key, default))

        providers: list[AIProviderClient] = []

        eff_wrapper_transport = wrapper_transport if wrapper_transport is not None else transport
        eff_gemini_transport = gemini_transport if gemini_transport is not None else transport

        # 1) Birincil ApiWrapper: varsayılan sözleşme /v1/ask SSE; chat modu açık geçiş içindir.
        wrapper_url = _get("AI_WRAPPER_BASE_URL") or DEFAULT_API_WRAPPER_BASE_URL
        wrapper_key = _get("AI_WRAPPER_API_KEY")
        if wrapper_url and wrapper_key:
            if protocol == "ask":
                model_value = (
                    wrapper_model
                    if wrapper_model is not None
                    else _get("AI_WRAPPER_MODEL", DEFAULT_API_WRAPPER_MODEL)
                )
                model = _validate_api_wrapper_model(model_value)
                providers.append(
                    ApiWrapperClient(
                        wrapper_url,
                        wrapper_key,
                        model=model,
                        name="api_wrapper",
                        transport=eff_wrapper_transport,
                        clock=clock,
                    )
                )
            else:
                providers.append(
                    ChatCompletionsClient(
                        wrapper_url,
                        wrapper_key,
                        name="api_wrapper",
                        transport=eff_wrapper_transport,
                        clock=clock,
                    )
                )

        cooldown_raw = _get("AI_WRAPPER_COOLDOWN_SN")
        cooldown_s = DEFAULT_WRAPPER_COOLDOWN_S
        if cooldown_raw:
            try:
                parsed_cd = float(cooldown_raw)
                if math.isfinite(parsed_cd) and parsed_cd >= 0:
                    cooldown_s = parsed_cd
            except ValueError:
                cooldown_s = DEFAULT_WRAPPER_COOLDOWN_S

        gemini_base = _get("GEMINI_BASE_URL") or DEFAULT_GEMINI_BASE_URL
        gemini_model = _get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL

        # 2) Yedek 1: Ücretsiz Gemini #1
        gem_key_1 = _get("GEMINI_API_KEY_1") or _get("GEMINI_API_KEY")
        if gem_key_1:
            providers.append(
                GeminiFreeClient(
                    gem_key_1,
                    model=gemini_model,
                    name="gemini_free_1",
                    base_url=gemini_base,
                    transport=eff_gemini_transport,
                    clock=clock,
                )
            )

        # 3) Yedek 2: Ücretsiz Gemini #2
        gem_key_2 = _get("GEMINI_API_KEY_2")
        if gem_key_2 and gem_key_2 != gem_key_1:
            providers.append(
                GeminiFreeClient(
                    gem_key_2,
                    model=gemini_model,
                    name="gemini_free_2",
                    base_url=gemini_base,
                    transport=eff_gemini_transport,
                    clock=clock,
                )
            )

        return cls(providers, wrapper_cooldown_seconds=cooldown_s, clock=clock)

    def provider_names(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.providers)

    def _should_cooldown(self, provider: Any) -> bool:
        return bool(
            self.wrapper_cooldown_seconds > 0
            and getattr(provider, "cooldown_on_failure", isinstance(provider, ApiWrapperClient))
        )

    def _cooldown_remaining(self, provider_name: str, now: float | None = None) -> float:
        cur = self._clock() if now is None else now
        with self._cooldown_lock:
            until = self._cooldown_until.get(provider_name, 0.0)
            if until <= cur:
                self._cooldown_until.pop(provider_name, None)
                return 0.0
            return round(max(0.0, until - cur), 3)

    def _trip_cooldown(self, provider: Any) -> None:
        if not self._should_cooldown(provider):
            return
        with self._cooldown_lock:
            self._cooldown_until[provider.name] = self._clock() + self.wrapper_cooldown_seconds

    def _clear_cooldown(self, provider: Any) -> None:
        with self._cooldown_lock:
            self._cooldown_until.pop(provider.name, None)

    def reset_cooldowns(self) -> None:
        with self._cooldown_lock:
            self._cooldown_until.clear()

    def cooldown_status(self) -> dict[str, float]:
        now = self._clock()
        out: dict[str, float] = {}
        with self._cooldown_lock:
            expired = [k for k, until in self._cooldown_until.items() if until <= now]
            for k in expired:
                self._cooldown_until.pop(k, None)
            for k, until in self._cooldown_until.items():
                out[k] = round(max(0.0, until - now), 1)
        return out

    def ask(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_wall_seconds_per_provider: float | None = None,
        max_total_seconds: float | None = None,
        task_model: str | None = None,
        read_timeout: float | None = None,
    ) -> AIAskResult:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt boş olamaz")
        _fit_api_wrapper_input(prompt, system)
        if max_total_seconds is not None and (not math.isfinite(max_total_seconds) or max_total_seconds <= 0):
            raise ValueError("max_total_seconds sonlu ve pozitif olmalı")
        if max_wall_seconds_per_provider is not None and (
            not math.isfinite(max_wall_seconds_per_provider) or max_wall_seconds_per_provider <= 0
        ):
            raise ValueError("max_wall_seconds_per_provider sonlu ve pozitif olmalı")
        _validated_read_timeout(read_timeout, 1.0)

        started = self._clock()
        attempts: list[AIAttemptRecord] = []

        for provider in self.providers:
            now = self._clock()
            if max_total_seconds is not None and (now - started) >= max_total_seconds:
                break

            rem_cd = self._cooldown_remaining(provider.name, now)
            if rem_cd > 0:
                attempts.append(
                    AIAttemptRecord(
                        provider=provider.name,
                        model=provider.model,
                        ok=False,
                        outcome="cooldown_skip",
                        http_status=None,
                        wait_events=0,
                        elapsed_s=0.0,
                        detail=f"soğumada ({int(round(rem_cd))}s kaldı)",
                    )
                )
                continue

            budget = max_wall_seconds_per_provider
            if max_total_seconds is not None:
                remaining = max_total_seconds - (now - started)
                if remaining <= 0:
                    break
                budget = remaining if budget is None else min(budget, remaining)

            try:
                options: dict[str, Any] = {}
                if task_model and isinstance(provider, ApiWrapperClient):
                    options["model"] = task_model
                if read_timeout is not None and isinstance(
                        provider, (ApiWrapperClient, ChatCompletionsClient, GeminiFreeClient)):
                    options["read_timeout"] = read_timeout
                text, rec = provider.ask(
                    prompt,
                    system=system,
                    max_wall_seconds=budget,
                    **options,
                )
            except Exception as exc:  # noqa: BLE001 - unexpected client failure must not block Gemini
                text = None
                rec = AIAttemptRecord(
                    provider=provider.name,
                    model=getattr(provider, "model", None),
                    ok=False,
                    outcome="client_error",
                    http_status=None,
                    wait_events=0,
                    elapsed_s=round(max(0.0, self._clock() - now), 3),
                    detail=type(exc).__name__,
                )
            attempts.append(rec)

            if rec.ok and text and (max_total_seconds is None or self._clock() - started < max_total_seconds):
                self._clear_cooldown(provider)
                return AIAskResult(
                    ok=True,
                    text=text,
                    provider=provider.name,
                    model=rec.model,
                    fallback_to_normal_alarm=False,
                    total_elapsed_s=round(max(0.0, self._clock() - started), 3),
                    attempts=tuple(attempts),
                )

            if not rec.ok:
                self._trip_cooldown(provider)

        return AIAskResult(
            ok=False,
            text=None,
            provider=None,
            model=None,
            fallback_to_normal_alarm=True,
            total_elapsed_s=round(max(0.0, self._clock() - started), 3),
            attempts=tuple(attempts),
        )

    def chat(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        max_tokens: int = DEFAULT_CHAT_COMPLETION_TOKENS,
        max_wall_seconds_per_provider: float | None = None,
        max_total_seconds: float | None = None,
    ) -> AIAskResult:
        """Sohbet turunu sırayla çalıştır; ana API akışında kesinti olursa Gemini yedekle."""
        normalized = fit_chat_messages(messages, max_chars=MAX_AI_INPUT_CHARS - 256)
        if max_total_seconds is not None and (
            not math.isfinite(max_total_seconds) or max_total_seconds <= 0
        ):
            raise ValueError("max_total_seconds sonlu ve pozitif olmalı")
        if max_wall_seconds_per_provider is not None and (
            not math.isfinite(max_wall_seconds_per_provider) or max_wall_seconds_per_provider <= 0
        ):
            raise ValueError("max_wall_seconds_per_provider sonlu ve pozitif olmalı")

        started = self._clock()
        attempts: list[AIAttemptRecord] = []
        partial_text: str | None = None
        system, prompt = _chat_messages_as_prompt(normalized)
        from .budget import utf16_len
        flattened_total = utf16_len(system or "") + utf16_len(prompt)
        if flattened_total > MAX_AI_INPUT_CHARS:
            raise ValueError(
                f"AI sohbet girdisi sınırı aşıldı: {flattened_total} UTF-16 birim > "
                f"{MAX_AI_INPUT_CHARS}; sağlayıcı çağrılmadı."
            )

        for provider in self.providers:
            now = self._clock()
            if max_total_seconds is not None and now - started >= max_total_seconds:
                break
            remaining_cooldown = self._cooldown_remaining(provider.name, now)
            if remaining_cooldown > 0:
                attempts.append(AIAttemptRecord(
                    provider=provider.name,
                    model=getattr(provider, "model", None),
                    ok=False,
                    outcome="cooldown_skip",
                    http_status=None,
                    wait_events=0,
                    elapsed_s=0.0,
                    detail=f"soğumada ({int(round(remaining_cooldown))}s kaldı)",
                ))
                continue

            budget = max_wall_seconds_per_provider
            if max_total_seconds is not None:
                remaining = max_total_seconds - (now - started)
                budget = remaining if budget is None else min(budget, remaining)
            try:
                chat_fn = getattr(provider, "chat", None)
                if callable(chat_fn):
                    text, record = chat_fn(
                        normalized,
                        model=model,
                        on_delta=on_delta,
                        max_tokens=max_tokens,
                        max_wall_seconds=budget,
                    )
                else:
                    text, record = provider.ask(
                        prompt,
                        system=system,
                        max_wall_seconds=budget,
                    )
                    if record.ok and text and on_delta is not None:
                        try:
                            on_delta(text)
                        except Exception as exc:  # noqa: BLE001 - UI edit hatası AI yanıtını düşürmez
                            logger.warning("AI akış görüntüleme callback'i başarısız (%s)", type(exc).__name__)
            except Exception as exc:  # noqa: BLE001 - tek sağlayıcı hatası sıradaki yedeği engellemez
                record = AIAttemptRecord(
                    provider=provider.name,
                    model=getattr(provider, "model", None),
                    ok=False,
                    outcome="client_error",
                    http_status=None,
                    wait_events=0,
                    elapsed_s=round(max(0.0, self._clock() - now), 3),
                    detail=type(exc).__name__,
                )
                text = None
            attempts.append(record)

            within_budget = max_total_seconds is None or self._clock() - started < max_total_seconds
            if record.ok and text and within_budget:
                self._clear_cooldown(provider)
                return AIAskResult(
                    ok=True,
                    text=text,
                    provider=provider.name,
                    model=record.model,
                    fallback_to_normal_alarm=False,
                    total_elapsed_s=round(max(0.0, self._clock() - started), 3),
                    attempts=tuple(attempts),
                )

            if not record.ok:
                self._trip_cooldown(provider)
            # Akış başladıktan sonra başka sağlayıcıya geçmek aynı Telegram
            # mesajına iki farklı yanıtı birleştirirdi; kesilmiş parçayı koru.
            if text:
                partial_text = text
                break
        return AIAskResult(
            ok=False,
            text=partial_text,
            provider=None,
            model=None,
            fallback_to_normal_alarm=True,
            total_elapsed_s=round(max(0.0, self._clock() - started), 3),
            attempts=tuple(attempts),
        )

    def ask_bundle(
        self,
        bundle: Mapping[str, Any],
        *,
        parse_response: bool = True,
        min_words: int = API_MIN_WORDS,
        max_words: int = API_MAX_WORDS,
        itiraz_izinli: bool = True,
        max_wall_seconds_per_provider: float | None = None,
        max_total_seconds: float | None = None,
        task_model: str | None = None,
        read_timeout: float | None = None,
        reserve_fallback_time: bool = False,
        accept_unstructured: bool = False,
        alarm_output: bool = False,
    ) -> dict[str, Any]:
        """`build_api_prompt()` çıktısını gönderir; doğrulama başarısızsa sıradaki yedek sağlayıcıyı dener."""
        if alarm_output and accept_unstructured:
            raise ValueError("Canlı alarm çıktısında yapısız yanıt kabul edilemez")
        usr_prompt = str(bundle["user"])
        sys_prompt = str(bundle.get("system") or "") or None
        allowed_levels = bundle.get("allowed_levels")
        close_values = bundle.get("close_values")
        if not usr_prompt.strip():
            raise ValueError("prompt boş olamaz")
        _fit_api_wrapper_input(usr_prompt, sys_prompt)
        if max_total_seconds is not None and (not math.isfinite(max_total_seconds) or max_total_seconds <= 0):
            raise ValueError("max_total_seconds sonlu ve pozitif olmalı")
        if max_wall_seconds_per_provider is not None and (
            not math.isfinite(max_wall_seconds_per_provider) or max_wall_seconds_per_provider <= 0
        ):
            raise ValueError("max_wall_seconds_per_provider sonlu ve pozitif olmalı")
        _validated_read_timeout(read_timeout, 1.0)

        if not parse_response:
            result = self.ask(
                usr_prompt,
                system=sys_prompt,
                max_wall_seconds_per_provider=max_wall_seconds_per_provider,
                max_total_seconds=max_total_seconds,
                task_model=task_model,
                read_timeout=read_timeout,
            )
            return {
                "ok": result.ok,
                "result": result,
                "client_result": result,
                "parsed": None,
                "fallback_to_normal_alarm": result.fallback_to_normal_alarm,
            }

        started = self._clock()
        attempts: list[AIAttemptRecord] = []
        last_parsed: dict[str, Any] | None = None

        for index, provider in enumerate(self.providers):
            now = self._clock()
            if max_total_seconds is not None and (now - started) >= max_total_seconds:
                break

            rem_cd = self._cooldown_remaining(provider.name, now)
            if rem_cd > 0:
                attempts.append(
                    AIAttemptRecord(
                        provider=provider.name,
                        model=provider.model,
                        ok=False,
                        outcome="cooldown_skip",
                        http_status=None,
                        wait_events=0,
                        elapsed_s=0.0,
                        detail=f"soğumada ({int(round(rem_cd))}s kaldı)",
                    )
                )
                continue

            budget = max_wall_seconds_per_provider
            if max_total_seconds is not None:
                remaining = max_total_seconds - (now - started)
                if remaining <= 0:
                    break
                if reserve_fallback_time:
                    # Keep a slice for each later eligible provider. Recompute
                    # after fast failures so unused time goes to the next one.
                    eligible = 1 + sum(
                        self._cooldown_remaining(later.name, now) <= 0
                        for later in self.providers[index + 1:]
                    )
                    remaining /= eligible
                budget = remaining if budget is None else min(budget, remaining)

            try:
                options: dict[str, Any] = {}
                if task_model and isinstance(provider, ApiWrapperClient):
                    options["model"] = task_model
                if read_timeout is not None and isinstance(
                        provider, (ApiWrapperClient, ChatCompletionsClient, GeminiFreeClient)):
                    options["read_timeout"] = read_timeout
                text, rec = provider.ask(
                    usr_prompt,
                    system=sys_prompt,
                    max_wall_seconds=budget,
                    **options,
                )
            except Exception as exc:  # noqa: BLE001 - unexpected provider failure must not block fallback
                text = None
                rec = AIAttemptRecord(
                    provider=provider.name,
                    model=getattr(provider, "model", None),
                    ok=False,
                    outcome="client_error",
                    http_status=None,
                    wait_events=0,
                    elapsed_s=round(max(0.0, self._clock() - now), 3),
                    detail=type(exc).__name__,
                )

            if max_total_seconds is not None and (self._clock() - started) >= max_total_seconds:
                attempts.append(rec)
                if not rec.ok:
                    self._trip_cooldown(provider)
                break

            if not rec.ok or not text:
                attempts.append(rec)
                self._trip_cooldown(provider)
                continue

            self._clear_cooldown(provider)
            if alarm_output:
                metadata = bundle.get("metadata") if isinstance(bundle.get("metadata"), Mapping) else {}
                parsed = parse_alarm_ai_response(
                    text,
                    allowed_levels=allowed_levels,
                    close_values=close_values,
                    allow_kap_section=bool(metadata.get("kap_rules_included")),
                )
            else:
                parsed = parse_ai_response(
                    text, min_words=min_words, max_words=max_words, itiraz_izinli=itiraz_izinli,
                    allowed_levels=allowed_levels,
                    close_values=close_values,
                    accept_unstructured=accept_unstructured,
                )
            last_parsed = parsed

            if parsed["ok_for_telegram"] and not (accept_unstructured and is_explicit_refusal(text)):
                if accept_unstructured and parsed["validation"].get("fatal_warnings"):
                    logger.info("AI yanıtı biçim uyarısıyla kabul edildi (%s): %s", provider.name,
                                ", ".join(parsed["validation"]["fatal_warnings"]))
                attempts.append(rec)
                result = AIAskResult(
                    ok=True,
                    text=text,
                    provider=provider.name,
                    model=rec.model,
                    fallback_to_normal_alarm=False,
                    total_elapsed_s=round(max(0.0, self._clock() - started), 3),
                    attempts=tuple(attempts),
                )
                return {
                    "ok": True,
                    "result": result,
                    "client_result": result,
                    "parsed": parsed,
                    "fallback_to_normal_alarm": False,
                }

            val = parsed["validation"]
            err_msg = val.get("error") or ", ".join(val.get("fatal_warnings") or val.get("warnings") or ["gecersiz"])
            attempts.append(
                AIAttemptRecord(
                    provider=rec.provider,
                    model=rec.model,
                    ok=False,
                    outcome="refused" if accept_unstructured and is_explicit_refusal(text) else "validation_failed",
                    http_status=rec.http_status,
                    wait_events=rec.wait_events,
                    elapsed_s=rec.elapsed_s,
                    detail=str(err_msg)[:200],
                )
            )

        result = AIAskResult(
            ok=False,
            text=None,
            provider=None,
            model=None,
            fallback_to_normal_alarm=True,
            total_elapsed_s=round(max(0.0, self._clock() - started), 3),
            attempts=tuple(attempts),
        )
        return {
            "ok": False,
            "result": result,
            "client_result": result,
            "parsed": last_parsed,
            "fallback_to_normal_alarm": True,
        }
