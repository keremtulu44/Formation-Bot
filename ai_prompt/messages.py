from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from .providers.support import API_WRAPPER_MAX_INPUT_CHARS, MAX_CHAT_PROMPT_CHARS, MAX_CHAT_PROMPT_TOKENS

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
        target_index = max(candidates, key=lambda i: utf16_len(normalized[i]["content"]))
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
                    system_cap = max(1, char_cap - reserve - utf16_len(system_message["role"]) - 4)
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
            # Token estimate is char-based (len/3.4); reduce proportionally in UTF-16 units.
            target_units = utf16_len(target["content"])
            over_ratio = max(0.0, 1.0 - (token_cap / max(1, estimated)))
            keep_units = max(0, target_units - max(1, math.ceil(target_units * over_ratio)))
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
