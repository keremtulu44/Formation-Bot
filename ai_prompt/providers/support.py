from __future__ import annotations

import logging
import math
from typing import Any
import httpx

logger = logging.getLogger("ai_prompt.client")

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

MAX_AI_INPUT_CHARS = 9_000

API_WRAPPER_MAX_INPUT_CHARS = MAX_AI_INPUT_CHARS

MAX_CHAT_PROMPT_CHARS = MAX_AI_INPUT_CHARS

API_WRAPPER_MAX_OUTPUT_TOKENS = 2_048

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def _clean_env_value(value: Any) -> str:
    """Render/yerel env değerlerindeki boşluk ve kazara yapıştırılmış tırnakları temizler."""
    if value is None:
        return ""
    s = str(value).strip()
    while len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1].strip()
    return s.strip()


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

MAX_CHAT_PROMPT_TOKENS = 131_000

MAX_CHAT_COMPLETION_TOKENS = 2_048

DEFAULT_CHAT_COMPLETION_TOKENS = 2_048
