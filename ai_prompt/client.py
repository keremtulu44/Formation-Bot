"""AI API istemci katmanı: ApiWrapper (birincil, soğuma korumalı) -> 2× Gemini (yedek) -> normal alarm.

Sorumluluk sınırı:
  - Canlı bot döngüsüne, taramaya veya Telegram'a kendiliğinden bağlanmaz.
  - Ek ağır SDK bağımlılığı istemez; kurulu `httpx` ile hafif çalışır.
  - ApiWrapper sözleşmesine birebir uyar:
      * Yalnızca `POST {BASE_URL}/v1/ask` çağrılır (başka uç çağrılmaz).
      * `Authorization: Bearer {API_KEY}` ve `Content-Type: application/json`.
      * Gövde: `{"prompt": ...}` + isteğe bağlı `"system"` ve `"model"`.
      * HTTP 200 SSE satırları okunur: yalnız `data:` satırları JSON çözülür;
        boş satırlar ve `:` yorum satırları yok sayılır; yalnız `status`
        (`wait`, `done`, `problem`) alanına bakılır.
      * Bağlanma zaman aşımı 10 sn, okuma sessizlik zaman aşımı 45 sn.
      * `problem` veya bağlantı/sunucu hatası alınan soru ApiWrapper'a TEKRAR
        GÖNDERİLMEZ; ApiWrapper sıkıştırılmaması için `wrapper_cooldown_seconds`
        (varsayılan 600 sn) boyunca soğumaya alınır ve istekler doğrudan yedek
        zincire (`gemini_free_1` -> `gemini_free_2` -> normal alarm) geçer.
      * Soğuma süresi dolduğunda bir sonraki soruda zincir yine en baştan
        (`ApiWrapper`) denenir; başarılı olursa soğuma temizlenir.
  - Doğrulama duyarlı yedekleme:
      * `ask_bundle(...)` çağrısında bir sağlayıcı biçim/uzunluk/güvenlik kuralına
        uymayan metin döndürürse süre bütçesi dahilinde sıradaki yedek sağlayıcı denenir.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence

import httpx

from secrets_redaction import redact_sensitive_text

from .commentary import API_MAX_WORDS, API_MIN_WORDS, parse_ai_response

DEFAULT_CONNECT_TIMEOUT_S = 10.0
DEFAULT_READ_TIMEOUT_S = 45.0
DEFAULT_WRITE_TIMEOUT_S = 15.0
DEFAULT_POOL_TIMEOUT_S = 10.0
DEFAULT_WRAPPER_COOLDOWN_S = 600.0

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
    if not raw or not raw.startswith(("http://", "https://")):
        raise ValueError("ApiWrapper BASE_URL geçerli bir http(s) adresi olmalı")
    if raw.endswith("/v1/ask"):
        return raw
    if raw.endswith("/v1"):
        return f"{raw}/ask"
    return f"{raw}/v1/ask"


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


class ApiWrapperClient:
    """ApiWrapper `/v1/ask` SSE istemcisi (kurallara birebir uyumlu)."""

    cooldown_on_failure: bool = True

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        model: str | None = None,
        name: str = "api_wrapper",
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT_S,
        read_timeout: float = DEFAULT_READ_TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ask_url = _normalize_wrapper_ask_url(base_url)
        key = _clean_env_value(api_key)
        if not key:
            raise ValueError("ApiWrapper API_KEY boş olamaz")
        self._api_key = key
        clean_model = _clean_env_value(model)
        self.model = clean_model or None
        self.name = str(name or "api_wrapper")
        self.connect_timeout = float(connect_timeout)
        self.read_timeout = float(read_timeout)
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
    ) -> tuple[str | None, AIAttemptRecord]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt boş olamaz")
        if max_wall_seconds is not None and float(max_wall_seconds) <= 0:
            raise ValueError("max_wall_seconds pozitif olmalı")

        chosen_model = (
            str(model).strip()
            if model and str(model).strip()
            else self.model
        )
        payload: dict[str, str] = {"prompt": prompt}
        if system and str(system).strip():
            payload["system"] = str(system)
        if chosen_model:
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
            min(self.read_timeout, float(max_wall_seconds))
            if max_wall_seconds is not None
            else self.read_timeout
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
            return _fail("read_timeout", f"{int(self.read_timeout)}s okuma sessizliği")
        except httpx.ConnectTimeout:
            return _fail("connect_timeout", f"{int(self.connect_timeout)}s bağlanma zaman aşımı")
        except httpx.HTTPError as exc:
            return _fail("connection_error", type(exc).__name__)
        finally:
            if should_close:
                client.close()


def _extract_gemini_text(body: Mapping[str, Any]) -> str | None:
    candidates = body.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return None
    first = candidates[0]
    if not isinstance(first, Mapping):
        return None
    content = first.get("content")
    if not isinstance(content, Mapping):
        return None
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts:
        return None
    chunks: list[str] = []
    for part in parts:
        if not isinstance(part, Mapping):
            continue
        if part.get("thought") is True:
            continue
        piece = part.get("text")
        if isinstance(piece, str) and piece:
            chunks.append(piece)
    combined = "".join(chunks).strip()
    return combined or None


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
    ) -> tuple[str | None, AIAttemptRecord]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt boş olamaz")
        if max_wall_seconds is not None and float(max_wall_seconds) <= 0:
            raise ValueError("max_wall_seconds pozitif olmalı")

        chosen_model = str(model).strip() if model and str(model).strip() else self.model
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
            min(self.read_timeout, float(max_wall_seconds))
            if max_wall_seconds is not None
            else self.read_timeout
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


class AIClientRouter:
    """Sıralı AI istemci yönlendiricisi: ApiWrapper (soğuma korumalı) -> Gemini #1 -> Gemini #2 -> normal alarm.

    ApiWrapper hata verdiğinde yorulmaması / sıkıştırılmaması için `wrapper_cooldown_seconds`
    süresince soğumaya alınır ve istekler doğrudan yedek Gemini sağlayıcılarına gider.
    Soğuma süresi dolduğunda zincir yeniden ApiWrapper'ı dener; başarılı olursa soğuma kalkar.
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
    ) -> "AIClientRouter":
        source = env if env is not None else os.environ

        def _get(key: str, default: str = "") -> str:
            return _clean_env_value(source.get(key, default))

        providers: list[AIProviderClient] = []

        eff_wrapper_transport = wrapper_transport if wrapper_transport is not None else transport
        eff_gemini_transport = gemini_transport if gemini_transport is not None else transport

        # 1) Birincil: ApiWrapper (/v1/ask) — model otomatik (gövdede gönderilmez)
        wrapper_url = _get("AI_WRAPPER_BASE_URL")
        wrapper_key = _get("AI_WRAPPER_API_KEY")
        if wrapper_url and wrapper_key:
            providers.append(
                ApiWrapperClient(
                    wrapper_url,
                    wrapper_key,
                    model=None,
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
    ) -> AIAskResult:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt boş olamaz")
        if max_total_seconds is not None and (not math.isfinite(max_total_seconds) or max_total_seconds <= 0):
            raise ValueError("max_total_seconds sonlu ve pozitif olmalı")
        if max_wall_seconds_per_provider is not None and (
            not math.isfinite(max_wall_seconds_per_provider) or max_wall_seconds_per_provider <= 0
        ):
            raise ValueError("max_wall_seconds_per_provider sonlu ve pozitif olmalı")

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

            text, rec = provider.ask(
                prompt,
                system=system,
                max_wall_seconds=budget,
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

    def ask_bundle(
        self,
        bundle: Mapping[str, Any],
        *,
        parse_response: bool = True,
        min_words: int = API_MIN_WORDS,
        max_words: int = API_MAX_WORDS,
        max_wall_seconds_per_provider: float | None = None,
        max_total_seconds: float | None = None,
    ) -> dict[str, Any]:
        """`build_api_prompt()` çıktısını gönderir; doğrulama başarısızsa sıradaki yedek sağlayıcıyı dener."""
        usr_prompt = str(bundle["user"])
        sys_prompt = str(bundle.get("system") or "") or None
        if not usr_prompt.strip():
            raise ValueError("prompt boş olamaz")
        if max_total_seconds is not None and (not math.isfinite(max_total_seconds) or max_total_seconds <= 0):
            raise ValueError("max_total_seconds sonlu ve pozitif olmalı")
        if max_wall_seconds_per_provider is not None and (
            not math.isfinite(max_wall_seconds_per_provider) or max_wall_seconds_per_provider <= 0
        ):
            raise ValueError("max_wall_seconds_per_provider sonlu ve pozitif olmalı")

        if not parse_response:
            result = self.ask(
                usr_prompt,
                system=sys_prompt,
                max_wall_seconds_per_provider=max_wall_seconds_per_provider,
                max_total_seconds=max_total_seconds,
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

            text, rec = provider.ask(
                usr_prompt,
                system=sys_prompt,
                max_wall_seconds=budget,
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
            parsed = parse_ai_response(text, min_words=min_words, max_words=max_words)
            last_parsed = parsed

            if parsed["ok_for_telegram"]:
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
                    outcome="validation_failed",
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
