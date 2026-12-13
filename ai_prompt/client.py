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

from .commentary import (
    API_MAX_WORDS,
    API_MIN_WORDS,
    is_explicit_refusal,
    parse_ai_response,
    parse_alarm_ai_response,
)


# Eski adlar aynı nesnelere bağlıdır; uygulama sahip modüllerdedir.
from .providers.types import (
    AIAttemptRecord,
    AIAskResult,
    AIClientResult,
    AIProviderClient,
    ModelCatalogError,
)

from .providers.support import (
    _clean_env_value,
    _build_timeout,
    _validated_read_timeout,
    logger,
    DEFAULT_CONNECT_TIMEOUT_S,
    DEFAULT_READ_TIMEOUT_S,
    DEFAULT_WRITE_TIMEOUT_S,
    DEFAULT_POOL_TIMEOUT_S,
    DEFAULT_WRAPPER_COOLDOWN_S,
    DEFAULT_API_WRAPPER_BASE_URL,
    DEFAULT_API_WRAPPER_MODEL,
    API_WRAPPER_VIRTUAL_MODELS,
    MAX_AI_INPUT_CHARS,
    API_WRAPPER_MAX_INPUT_CHARS,
    MAX_CHAT_PROMPT_CHARS,
    API_WRAPPER_MAX_OUTPUT_TOKENS,
    DEFAULT_GEMINI_BASE_URL,
    DEFAULT_GEMINI_MODEL,
    MAX_CHAT_PROMPT_TOKENS,
    MAX_CHAT_COMPLETION_TOKENS,
    DEFAULT_CHAT_COMPLETION_TOKENS,
)

from .messages import (
    _chat_content_text,
    _shorten_chat_text,
    _fit_api_wrapper_input,
    _shorten_chat_text_to_utf16,
    fit_chat_messages,
    _chat_messages_as_prompt,
)

from .providers.wrapper import (
    _normalize_wrapper_ask_url,
    _validate_api_wrapper_model,
    ApiWrapperClient,
)

from .providers.chat import (
    _normalize_chat_api_base_url,
    _openai_delta_text,
    ChatCompletionsClient,
)

from .providers.gemini import (
    _extract_gemini_text,
    GeminiFreeClient,
)

from .router import (
    AIClientRouter,
)
