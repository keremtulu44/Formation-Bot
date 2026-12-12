from __future__ import annotations

import math
import os
import threading
import time
from typing import Any, Callable, Mapping, Sequence
import httpx
from .commentary import (
    API_MAX_WORDS,
    API_MIN_WORDS,
    is_explicit_refusal,
    parse_ai_response,
    parse_alarm_ai_response,
)
from .providers.types import AIAttemptRecord, AIAskResult, AIProviderClient
from .providers.support import (
    _clean_env_value,
    _validated_read_timeout,
    logger,
    DEFAULT_WRAPPER_COOLDOWN_S,
    DEFAULT_API_WRAPPER_BASE_URL,
    DEFAULT_API_WRAPPER_MODEL,
    MAX_AI_INPUT_CHARS,
    DEFAULT_GEMINI_BASE_URL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_CHAT_COMPLETION_TOKENS,
)
from .messages import _fit_api_wrapper_input, fit_chat_messages, _chat_messages_as_prompt
from .providers.wrapper import _validate_api_wrapper_model, ApiWrapperClient
from .providers.chat import ChatCompletionsClient
from .providers.gemini import GeminiFreeClient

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
