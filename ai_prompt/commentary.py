"""AI yanıt biçimlendirme ve doğrulama katmanı (iki başlıklı net bildirim standardı)."""
from __future__ import annotations

import re
from typing import Any

HEADINGS = (
    ("🧭 Genel Tablo", ("genel tablo", "görünüm", "gorunum", "mevcut durum")),
    (
        "📍 Kritik Denge ve Seviyeler",
        (
            "kritik denge ve seviyeler",
            "kritik seviyeler ve denge",
            "kritik seviyeler",
            "izlenecek bölgeler",
            "izlenecek bolgeler",
        ),
    ),
)

API_MIN_WORDS = 25
API_TARGET_MIN_WORDS = 90
API_TARGET_MAX_WORDS = 100
API_MAX_WORDS = 120

_HEADING_DECORATION = re.compile(r"^[#>*\-\s🧭🔎🕯️📍📊📌]+|[*:：\-\s]+$")
_WORD_RE = re.compile(r"\S+")
_MARKDOWN_TABLE_RE = re.compile(r"(?m)^\s*\|.+\|\s*$")
_DISCLAIMER_RE = re.compile(
    r"yatırım\s+tavsiyesi\s+değildir|\bytd\b",
    re.IGNORECASE,
)
_FORBIDDEN_DIRECTIVE_RE = re.compile(
    r"\b(?:kesinlikle\s+(?:yükselecek|düşecek)|kesin\s+(?:yükseliş|düşüş)|"
    r"hedef\s+fiyat|stop[\s\-]?loss|zarar\s+kes|alım\s+fırsatı|satım\s+fırsatı|"
    r"hemen\s+(?:al|sat))\b",
    re.IGNORECASE,
)
_RAW_ENUM_OR_JARGON_RE = re.compile(
    r"\b(?:STATE_[A-Z_]+|PARTICIPATION_[A-Z_]+|ABSORPTION_[A-Z_]+|"
    r"KIRILIM_[A-Z_]+|RETEST_[A-Z_]+|FORMASYON_[A-Z_]+|"
    r"epizot(?:u|lar|larda|ların)?|checkpoint)\b"
)
_LITERARY_FLUFF_RE = re.compile(
    r"(?:tek\s+yönlü\s+iyimserliği\s+dengel|"
    r"ivmeyi\s+destekl|"
    r"tezini\s+bozar|"
    r"sınav\s+alanı|"
    r"temkinli\s+okunmalı|"
    r"göz\s+kırpıyor|"
    r"güç\s+topluyor|"
    r"nefes\s+alıyor)",
    re.IGNORECASE,
)


def _heading_key(line: str) -> str:
    cleaned = _HEADING_DECORATION.sub("", line.strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = cleaned.replace("İ", "i").replace("I", "ı")
    return cleaned.casefold().replace("\u0307", "")


def _match_heading(line: str) -> int | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 72:
        return None
    key = _heading_key(stripped)
    for idx, (_canonical, aliases) in enumerate(HEADINGS):
        if key in aliases:
            return idx
    return None


def parse_commentary_sections(text: str) -> list[tuple[str, str]]:
    """İki ana başlığı (`🧭 Genel Tablo`, `📍 Kritik Denge ve Seviyeler`) ayrıştır."""
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    lines = normalized.split("\n")
    positions: list[tuple[int, int]] = []
    for line_no, line in enumerate(lines):
        matched = _match_heading(line)
        if matched is not None:
            positions.append((line_no, matched))

    expected = list(range(len(HEADINGS)))
    if [idx for _, idx in positions] != expected:
        raise ValueError(
            "AI yorumu beklenen iki başlığı sırayla içermiyor "
            "(🧭 Genel Tablo / 📍 Kritik Denge ve Seviyeler)"
        )
    if any(lines[ i ].strip() for i in range(positions[0][0])):
        raise ValueError("İlk başlıktan önce beklenmeyen metin var")

    sections: list[tuple[str, str]] = []
    for pos_idx, (line_no, heading_idx) in enumerate(positions):
        end_line = positions[pos_idx + 1][0] if pos_idx + 1 < len(positions) else len(lines)
        body_lines = lines[line_no + 1 : end_line]
        while body_lines and not body_lines[0].strip():
            body_lines.pop(0)
        while body_lines and not body_lines[-1].strip():
            body_lines.pop()
        body = "\n".join(body_lines)
        if not body.strip():
            raise ValueError(f"Boş bölüm gövdesi: {HEADINGS[heading_idx][0]}")
        sections.append((HEADINGS[heading_idx][0], body))
    return sections


def format_ai_commentary(text: str) -> str:
    """Başlık satırlarını kanonik iki başlığa dönüştürür; gövde metnine dokunmaz."""
    sections = parse_commentary_sections(text)
    return "\n\n".join(f"{heading}\n{body}" for heading, body in sections)


def _collapse_section_paragraphs(body: str) -> str:
    paragraphs = [
        " ".join(line.strip() for line in chunk.split("\n") if line.strip())
        for chunk in re.split(r"\n\s*\n", body.strip())
        if chunk.strip()
    ]
    return " ".join(paragraphs)


def format_telegram_ai_body(text: str) -> str:
    """Kanonik iki başlığı ve sıkı paragraf akışını Telegram kartı için düzenler."""
    sections = parse_commentary_sections(text)
    return "\n\n".join(
        f"{heading}\n{_collapse_section_paragraphs(body)}"
        for heading, body in sections
    )


def validate_ai_commentary(
    text: str,
    *,
    min_words: int = API_MIN_WORDS,
    max_words: int = API_MAX_WORDS,
) -> dict[str, Any]:
    """AI çıktısının başlık yapısını, kelime sınırını ve güvenlik kurallarını doğrular."""
    raw = text or ""
    word_count = len(_WORD_RE.findall(raw))
    warnings: list[str] = []

    try:
        formatted = format_ai_commentary(raw)
    except ValueError as exc:
        return {
            "valid_structure": False,
            "ok_for_telegram": False,
            "formatted": None,
            "word_count": word_count,
            "warnings": warnings,
            "fatal_warnings": ["gecersiz_yapi"],
            "error": str(exc),
        }

    # Kelime sayısını kanonik başlıklar hariç mi dahil mi? Tutarlılık için biçimlenmiş metin üzerinden ölç.
    formatted_words = len(_WORD_RE.findall(formatted))
    if formatted_words < min_words:
        warnings.append("cok_kisa")
    if formatted_words > max_words:
        warnings.append("cok_uzun")
    if _MARKDOWN_TABLE_RE.search(formatted):
        warnings.append("tablo_iceriyor")
    if _DISCLAIMER_RE.search(formatted):
        warnings.append("genel_yatirim_uyarisi")
    if _FORBIDDEN_DIRECTIVE_RE.search(formatted):
        warnings.append("yasak_tavsiye_veya_kesin_tahmin")
    if _RAW_ENUM_OR_JARGON_RE.search(formatted):
        warnings.append("ic_jargon_veya_ham_enum")
    if _LITERARY_FLUFF_RE.search(formatted):
        warnings.append("edebi_dolgu_dili")

    fatal_set = {
        "cok_uzun",
        "tablo_iceriyor",
        "yasak_tavsiye_veya_kesin_tahmin",
        "ic_jargon_veya_ham_enum",
    }
    fatal_warnings = [w for w in warnings if w in fatal_set]
    ok_for_telegram = not fatal_warnings and formatted_words > 0

    return {
        "valid_structure": True,
        "ok_for_telegram": ok_for_telegram,
        "formatted": formatted,
        "word_count": formatted_words,
        "warnings": warnings,
        "fatal_warnings": fatal_warnings,
        "error": None,
    }


def parse_ai_response(
    raw_text: str,
    *,
    min_words: int = API_MIN_WORDS,
    max_words: int = API_MAX_WORDS,
) -> dict[str, Any]:
    """Ham AI çıktısını doğrular ve Telegram teslimine hazır metni döndürür."""
    cleaned = (raw_text or "").strip()
    validation = validate_ai_commentary(cleaned, min_words=min_words, max_words=max_words)
    visible = validation["formatted"] if validation["formatted"] is not None else cleaned
    return {
        "visible_text": visible,
        "validation": validation,
        "ok_for_telegram": bool(validation["ok_for_telegram"]),
    }
