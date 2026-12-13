"""Deterministic, non-routing checks for clean AI alarm text.

The validator is intentionally opt-in: it reports direction/header and numeric
provenance issues but does not suppress, rewrite, or deliver an alarm. Numeric
matching is a conservative lexical check against caller-supplied source facts;
it cannot establish that a source fact was interpreted correctly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping

from alarms.alarm_event_contract import normalize_direction


_NUMBER_RE = re.compile(
    r"(?<![\w])[-+]?\d+(?:[.,]\d+)*(?:\s*(?:%|×|x|TL|₺|dk|bar|g))?(?![\w])",
    re.IGNORECASE,
)
_SUFFIX_RE = re.compile(r"\s*(?:%|×|x|TL|₺|dk|bar|g)$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class AlarmTextIssue:
    code: str
    detail: str
    line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail, "line": self.line}


def _decimal_options(value: Any) -> set[Decimal]:
    """Parse Turkish/English formatted numbers, retaining grouping ambiguity safely."""
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, (int, float, Decimal)):
        try:
            number = Decimal(str(value))
            return {number} if number.is_finite() else set()
        except (InvalidOperation, ValueError):
            return set()

    text = _SUFFIX_RE.sub("", str(value).strip()).replace(" ", "")
    if not text:
        return set()
    sign = ""
    if text[:1] in {"+", "-"}:
        sign, text = text[0], text[1:]
    if not text or not re.fullmatch(r"\d+(?:[.,]\d+)*", text):
        return set()

    variants: set[str] = set()
    if "." in text and "," in text:
        decimal_sep = "." if text.rfind(".") > text.rfind(",") else ","
        group_sep = "," if decimal_sep == "." else "."
        variants.add(text.replace(group_sep, "").replace(decimal_sep, "."))
    elif "." in text or "," in text:
        sep = "." if "." in text else ","
        pieces = text.split(sep)
        # A single 3-digit suffix may be either a decimal or a thousands group.
        if len(pieces) == 2 and len(pieces[1]) == 3:
            variants.add("".join(pieces))
        variants.add(".".join(pieces))
    else:
        variants.add(text)

    parsed: set[Decimal] = set()
    for variant in variants:
        try:
            number = Decimal(sign + variant)
            if number.is_finite():
                parsed.add(number.normalize())
        except InvalidOperation:
            continue
    return parsed


def _iter_source_values(value: Any) -> Iterable[Any]:
    if isinstance(value, Mapping):
        for nested in value.values():
            yield from _iter_source_values(nested)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for nested in value:
            yield from _iter_source_values(nested)
    else:
        yield value


def _source_number_index(numeric_sources: Mapping[str, Any]) -> dict[Decimal, set[str]]:
    index: dict[Decimal, set[str]] = {}
    for source_name, raw in numeric_sources.items():
        for value in _iter_source_values(raw):
            # String facts can contain a rendered range, e.g. "108,5–110,0".
            options = _decimal_options(value)
            if not options and isinstance(value, str):
                for match in _NUMBER_RE.finditer(value):
                    options.update(_decimal_options(match.group(0)))
            for number in options:
                index.setdefault(number.normalize(), set()).add(str(source_name))
    return index


def validate_alarm_text(
    *,
    direction: Any,
    text: str,
    numeric_sources: Mapping[str, Any] | None = None,
) -> tuple[AlarmTextIssue, ...]:
    """Report mismatched heading direction and unproven numeric mentions.

    Direction is checked on the first non-empty line only. This permits the
    body to contrast actual breakout direction with classic pattern expectation.
    Unknown event direction requires a heading without directional arrows.
    """
    issues: list[AlarmTextIssue] = []
    lines = str(text or "").splitlines()
    header_line = next(((index + 1, line.strip()) for index, line in enumerate(lines) if line.strip()), None)
    expected = normalize_direction(direction)
    if header_line is None:
        issues.append(AlarmTextIssue("empty_text", "Alarm metni boş."))
    else:
        line_number, header = header_line
        has_up, has_down = "↑" in header, "↓" in header
        if expected == "up" and (not has_up or has_down):
            issues.append(AlarmTextIssue("header_direction_mismatch", "Başlık oku event yönüyle uyumsuz.", line_number))
        elif expected == "down" and (not has_down or has_up):
            issues.append(AlarmTextIssue("header_direction_mismatch", "Başlık oku event yönüyle uyumsuz.", line_number))
        elif expected == "unknown" and (has_up or has_down):
            issues.append(AlarmTextIssue("header_direction_unverified", "Yön bilinmiyorken başlığa yön oku eklenmiş.", line_number))

    allowed = _source_number_index(numeric_sources or {})
    for line_number, line in enumerate(lines, start=1):
        for match in _NUMBER_RE.finditer(line):
            token = match.group(0)
            options = _decimal_options(token)
            matched_sources = sorted({source for number in options for source in allowed.get(number, set())})
            if not matched_sources:
                issues.append(AlarmTextIssue(
                    "unproven_number", f"Kaynak numeric fact ile eşleşmeyen sayı: {token.strip()!r}.", line_number
                ))
    return tuple(issues)
