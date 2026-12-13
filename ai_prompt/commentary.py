"""AI yanıtlarını biçimlendirme ve doğrulama katmanı.

Sohbet/manuel analizler, eski akışla uyumlu v3 `karar → kanıt → eşik`
şemasını kullanır. Canlı alarm bunun yerine ayrı, katı ve kısa düz metin
sözleşmesini (`🧠 BAĞLAM` / `⚠️ İZLENECEK` / isteğe bağlı doğrulanmış
`🏢 KAP / MALİ`) kullanır; yapısız veya geçersiz alarm yanıtı reddedilerek
mevcut düz karta düşülür.

Sohbet/manuel v3 sözleşmesi (2026-12-09 kararı):

    🧭 KARAR        (zorunlu)  tek cümle hüküm + tek cümle gerekçe
    📊 KANIT        (zorunlu)  3–4 kısa madde: yapı, hacim, bölge, KAP
    ⚖️ İTİRAZ       (koşullu)  kurulumu bozan tek en güçlü neden, ≤2 cümle
    📌 Eşikler      (zorunlu)  bozulma / devam kapanış seviyeleri, yalnız veriden

Her iki sözleşme de uydurulmuş fiyat/seviye ve yatırım yönlendirmesini
reddeder; sohbet/manuel biçim esnekliği canlı alarma taşınmaz.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re
from typing import Any, Iterable

from .karar import allowed_price_tokens, close_tokens, tf_kisa  # noqa: F401  (yeniden dışa aktarım)

HEADINGS = (
    ("🧭 KARAR", ("karar", "genel tablo", "görünüm", "gorunum", "mevcut durum")),
    ("📊 KANIT", ("kanit", "kanıt", "gerekçe", "gerekce", "veri", "kanıtlar")),
    ("⚖️ İTİRAZ", ("itiraz", "en güçlü itiraz", "en guclu itiraz", "karşı itiraz", "karsi itiraz",
                   "en güçlü karşı argüman")),
    ("📌 Eşikler", ("esikler", "eşikler", "eşik", "esik", "kritik denge ve seviyeler",
                    "kritik seviyeler", "izlenecek bölgeler", "izlenecek bolgeler")),
)

API_MIN_WORDS = 25
API_TARGET_MIN_WORDS = 60
API_TARGET_MAX_WORDS = 110
API_MAX_WORDS = 140
#: İtiraz bölümü "çok kısa" olmalı: en fazla 2 cümle ve en fazla 36 kelime.
ITIRAZ_MAX_CUMLE = 2
ITIRAZ_MAX_KELIME = 36
#: Aynı TF etiketi ve aynı fiyat en fazla bu kadar tekrar edebilir.
MAX_TF_REPEAT = 2

_HEADING_DECORATION = re.compile(r"^[#>*\-\s🧭🔎🕯️📍📊📌⚖️]+|[*:：\-\s]+$")
_WORD_RE = re.compile(r"\S+")
_MARKDOWN_TABLE_RE = re.compile(r"(?m)^\s*\|.+\|\s*$")
_DASHED_BULLET_RE = re.compile(r"(?m)^\s*[•●▪·\-*]\s*")
_DISCLAIMER_RE = re.compile(r"yatırım\s+tavsiyesi\s+değildir|\bytd\b", re.IGNORECASE)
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
#: v3: "belirleyici", "kritik önemde", "görünüm bozulur" gibi boş hükümler yasak.
_LITERARY_FLUFF_RE = re.compile(
    r"(?:tek\s+yönlü\s+iyimserliği\s+dengel|ivmeyi\s+destekl|tezini\s+bozar|"
    r"sınav\s+alanı|temkinli\s+okunmalı|göz\s+kırpıyor|güç\s+topluyor|nefes\s+alıyor|"
    r"belirleyici|kritik\s+önemde|dikkat\s+çekici|genel\s+tabloda|"
    r"görünümü\s+bozacak|görünüm\s+bozulur)",
    re.IGNORECASE,
)
# Sıra önemli: önce Türkçe binlik grubu (1.234,56), sonra nokta-ondalık (31.80),
# son olarak düz tam sayı / virgül-ondalık (31,80). İlk alternatif binlik grubu
# şart koşar (+); aksi halde "31.80" gibi nokta-ondalıklar "31"e kırpılır.
_PRICE_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+\.\d+|\d+(?:,\d+)?)")
_CONFIG_WORDS = re.compile(
    r"\b(?:AI_WRAPPER|TELEGRAM_|GEMINI_|\.env|PromptBudget|system prompt)\b", re.IGNORECASE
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


def _section_token(heading: str) -> str:
    """`🧭 KARAR` -> `KARAR`; itiraz/eşikler ASCII karşılaştırma anahtarı."""
    token = _HEADING_DECORATION.sub("", heading.strip())
    for source, target in (("İ", "I"), ("ı", "i"), ("ş", "s"), ("Ş", "S"), ("E", "E")):
        token = token.replace(source, target)
    return token.replace(" ", "")


#: Sıra karşılaştırması Türkçe büyük/küçük harf duyarsız yapılır:
#: `_section_token("📌 Eşikler")` -> `ESIKLER`; sabit de o biçimde tutulur.
_ESIKLER = _section_token(HEADINGS[3][0]).upper()   # "ESIKLER"
_ITIRAZ = _section_token(HEADINGS[2][0]).upper()    # "ITIRAZ"
_KARAR = _section_token(HEADINGS[0][0]).upper()
_KANIT = _section_token(HEADINGS[1][0]).upper()
#: Kabul edilen başlık sıraları. Üçüncü küme eski iki başlıklı biçimdir
#: (`Genel Tablo` + `Kritik Denge`): sağlayıcı eski rehberi hatırlarsa alarm
#: düz karta düşmesin; KANIT eksikliği uyarı olarak raporlanır.
_REQUIRED_ORDER = {
    (_KARAR, _KANIT, _ESIKLER),
    (_KARAR, _KANIT, _ITIRAZ, _ESIKLER),
    (_KARAR, _ESIKLER),
}


def parse_commentary_sections(text: str) -> list[tuple[str, str]]:
    """Başlıkları ayrıştır: KARAR, KANIT, (İTİRAZ), Eşikler sırasıyla."""
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    lines = normalized.split("\n")
    positions: list[tuple[int, int]] = []
    for line_no, line in enumerate(lines):
        matched = _match_heading(line)
        if matched is not None:
            positions.append((line_no, matched))

    tokens = tuple(_section_token(HEADINGS[idx][0]).upper() for _line, idx in positions)
    if tokens not in _REQUIRED_ORDER:
        raise ValueError(
            "AI yorumu beklenen başlıkları sırayla içermiyor "
            "(🧭 KARAR / 📊 KANIT [/ ⚖️ İTİRAZ] / 📌 Eşikler)"
        )
    if any(lines[i].strip() for i in range(positions[0][0])):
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
    """Başlık satırlarını kanonik başlıklara dönüştürür; gövdeye dokunmaz."""
    sections = parse_commentary_sections(text)
    return "\n\n".join(f"{heading}\n{body}" for heading, body in sections)


def _collapse_section_paragraphs(body: str) -> str:
    """Paragrafları tek akışa indirger (KARAR/İTİRAZ düz metin kalır)."""
    paragraphs = [
        " ".join(line.strip() for line in chunk.split("\n") if line.strip())
        for chunk in re.split(r"\n\s*\n", body.strip())
        if chunk.strip()
    ]
    return " ".join(paragraphs)


def _bullet_lines(body: str) -> list[str]:
    """KANIT/Eşikler gövdesini madde satırlarına çevirir (Telegram'da okunur)."""
    lines = [line.strip() for line in body.split("\n") if line.strip()]
    if not lines:
        return []
    cleaned = [_DASHED_BULLET_RE.sub("", line).strip() for line in lines]
    # Model tek paragraf yazdıysa madde zorlanmaz; cümle akışı korunur.
    return cleaned if len(cleaned) > 1 else [cleaned[0]]


def format_telegram_ai_body(text: str) -> str:
    """Kanonik başlıkları ve satır akışını Telegram kartı için düzenler.

    KARAR/İTİRAZ tek blok düz metindir; KANIT ve Eşikler madde satırlarını
    korur (her satır başına `• ` eklenir) — böylece telefonda taranabilir olur.
    """
    sections = parse_commentary_sections(text)
    out: list[str] = []
    for heading, body in sections:
        token = _section_token(heading).upper()
        if token in {"KANIT", _ESIKLER}:
            bullets = _bullet_lines(body)
            if len(bullets) > 1:
                rendered = "\n".join(f"• {line}" for line in bullets)
            else:
                rendered = _collapse_section_paragraphs(body)
        else:
            rendered = _collapse_section_paragraphs(body)
        out.append(f"{heading}\n{rendered}")
    return "\n\n".join(out)


def _cumlelere_bol(body: str) -> list[str]:
    """Gövdeyi cümlelere ayırır; ondalık (`1.5x`) ve kısaltmalar bölünmez."""
    duz = " ".join(body.split())
    parcalar = re.split(r"(?<=[.!?…])\s+", duz)
    return [p.strip() for p in parcalar if p.strip()]


def _itiraz_kisalt(body: str) -> tuple[str, bool]:
    """İtirazı en fazla `ITIRAZ_MAX_CUMLE` cümleye indirir; kısaltma olduysa True."""
    cumleler = _cumlelere_bol(body)
    if len(cumleler) <= ITIRAZ_MAX_CUMLE:
        return " ".join(cumleler), False
    return " ".join(cumleler[:ITIRAZ_MAX_CUMLE]), True


def _birlestir(sections: list[tuple[str, str]]) -> str:
    return "\n\n".join(f"{heading}\n{body}" for heading, body in sections)


def _normalize_decimal(token: str) -> set[Decimal]:
    """Türkçe/İngilizce sayı metnini Decimal varyantlarına çevirir."""
    text = token.strip().replace("−", "-").replace(" ", "")
    if not text:
        return set()
    out: set[Decimal] = set()
    if "," in text:
        # Türkçe biçim: nokta binlik, virgül ondalık.
        try:
            value = Decimal(text.replace(".", "").replace(",", "."))
        except InvalidOperation:
            return out
        if value.is_finite():
            out.add(value.normalize())
        return out

    if "." in text:
        parts = text.split(".")
        last = parts[-1]
        # "1.234" / "12.345.678" gibi 3-haneli binlik grupları belirsizdir.
        if (
            len(last) == 3
            and len(parts) > 1
            and all(len(p) == 3 for p in parts[1:-1])
            and 1 <= len(parts[0]) <= 3
        ):
            for candidate in (text, text.replace(".", "")):
                try:
                    value = Decimal(candidate)
                except InvalidOperation:
                    continue
                if value.is_finite():
                    out.add(value.normalize())
            return out
        # Nokta ondalık: 31.80 / 100.5 / 1234.56
        try:
            value = Decimal(text)
        except InvalidOperation:
            return out
        if value.is_finite():
            out.add(value.normalize())
        return out

    try:
        value = Decimal(text)
    except InvalidOperation:
        return out
    if value.is_finite():
        out.add(value.normalize())
    return out


def _prices_in(text: str) -> list[tuple[str, Decimal]]:
    """Metindeki fiyat adaylarını çıkarır.

    Fiyat sayılmayanlar: yüzde (`%7,0`), çarpan (`3,52×` / `3.52x`), sıra
    numarası (`1.`) ve bağlaçsız minik tam sayılar (TF etiketi, madde sayısı).
    Böylece "1s 3,52×" gibi ifadeler "1" ve "3,52" diye seviye sayılmaz.
    """
    out: list[tuple[str, Decimal]] = []
    for match in _PRICE_RE.finditer(text or ""):
        token = match.group(1)
        start, end = match.start(), match.end()
        head = text[max(0, start - 2): start]
        tail = text[end: end + 3]
        if head.endswith("%") or tail[:1] in {"%", "×", "x", "X", "/"}:
            continue
        if tail.lstrip().startswith("×"):
            continue
        if tail[:1] == "." and not re.match(r"\d", tail[1:2] or ""):
            continue          # "1." gibi sıra numarası
        values = _normalize_decimal(token)
        if len(values) == 1:
            value = next(iter(values))
            if value == value.to_integral_value() and 0 <= value <= 10:
                continue      # TF etiketi / madde sayısı: fiyat değil
        for value in values:
            out.append((token, value))
    return out


_TF_LABEL_RE = re.compile(r"\b(1s|2s|4s|1g)\b")
#: Yapı/hacim satırları TF'yi zaten bir kez sayar; eşik satırları ("4s kapanış
#: 24,86 üzeri") farklı bilgi taşır ve tekrar sayılmaz.
_TF_COUNT_SKIP = re.compile(r"^\s*[•●▪·\-*]?\s*(?:bozulma|devam|teyit|eşik)\s*:", re.IGNORECASE)


def _tf_mentions(text: str, main_tf: str | None) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line in (text or "").split("\n"):
        if not line.strip() or line.strip().startswith("📌") or _TF_COUNT_SKIP.search(line):
            continue
        for label in _TF_LABEL_RE.findall(line):
            counts[label] = counts.get(label, 0) + 1
    return counts


def validate_ai_commentary(
    text: str,
    *,
    min_words: int = API_MIN_WORDS,
    max_words: int = API_MAX_WORDS,
    itiraz_izinli: bool = True,
    allowed_levels: Iterable[Any] | None = None,
    main_tf: str | None = None,
    close_values: Iterable[Any] | None = None,
) -> dict[str, Any]:
    """AI çıktısını yapı, uzunluk, tekrar, üslup ve **eşik kaynağı** açısından doğrular.

    `allowed_levels` verilirse (karar verisinden gelen fiyatlar) metindeki her
    fiyat bu kümeyle eşleşmelidir; eşleşmeyen fiyat `uydurulmus_seviye` üretir ve
    ölümcüldür (kart düz karta düşer). Seviye uydurma sessizce geçemez.
    """
    raw = text or ""
    word_count = len(_WORD_RE.findall(raw))
    warnings: list[str] = []

    try:
        sections = parse_commentary_sections(raw)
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

    if len(sections) == 4:
        if not itiraz_izinli:
            sections = [sections[0], sections[1], sections[3]]
            warnings.append("itiraz_atildi")
        else:
            govde, kisaltildi = _itiraz_kisalt(sections[2][1])
            if kisaltildi:
                warnings.append("itiraz_kisaltildi")
            if len(_WORD_RE.findall(govde)) > ITIRAZ_MAX_KELIME:
                sections = [sections[0], sections[1], sections[3]]
                warnings.append("itiraz_atildi")
            else:
                sections[2] = (sections[2][0], govde)

    if len(sections) == 2:
        warnings.append("kanit_eksik")   # eski iki başlıklı biçim: kabul, not düşülür

    formatted = _birlestir(sections)
    formatted_words = len(_WORD_RE.findall(formatted))
    if formatted_words > max_words:
        # Toplam sınır aşılıyorsa önce itiraz düşer; ana metin sınırı ayrı denetlenir.
        if len(sections) == 4:
            sections = [sections[0], sections[1], sections[3]]
            formatted = _birlestir(sections)
            formatted_words = len(_WORD_RE.findall(formatted))
            warnings.append("itiraz_atildi")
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
    if _CONFIG_WORDS.search(formatted):
        warnings.append("yapilandirma_sizintisi")

    # v3: tekrar denetimi — aynı TF etiketi en fazla MAX_TF_REPEAT.
    tf_counts = _tf_mentions(formatted, main_tf)
    if any(count > MAX_TF_REPEAT for count in tf_counts.values()):
        warnings.append("tekrar_etiketi")
    if re.search(r"\b(?:aynı şekilde|yine de\b.*\byine de|tekrar tekrar)\b", formatted, re.IGNORECASE):
        warnings.append("tekrar_etiketi")

    # v3: eşik kaynağı — metindeki fiyatlar izinli kümede olmalı.
    if allowed_levels is not None:
        allowed: set[Decimal] = set()
        for item in allowed_levels:
            values = item if isinstance(item, (list, tuple, set)) else [item]
            for value in values:
                if value is None or isinstance(value, bool):
                    continue
                for variant in (_normalize_decimal(str(value)),
                                _normalize_decimal(f"{float(value):.2f}")):
                    allowed.update(variant)
        for item in (close_values or ()):
            for variant in (_normalize_decimal(str(item)),
                            _normalize_decimal(f"{float(item):.2f}")):
                allowed.update(variant)
        if allowed:
            by_token: dict[str, list[Decimal]] = {}
            for token, value in _prices_in(formatted):
                by_token.setdefault(token, []).append(value)
            unproven = [
                token for token, numbers in by_token.items()
                if not any(
                    abs(number - known) <= Decimal("0.0051")
                    for number in numbers for known in allowed
                )
            ]
            if unproven:
                warnings.append("uydurulmus_seviye")
                detail = sorted(set(unproven))[:5]
                if detail:
                    warnings.append("uydurulmus_seviye:" + ",".join(detail))

    fatal_set = {
        "cok_uzun",
        "tablo_iceriyor",
        "yasak_tavsiye_veya_kesin_tahmin",
        "ic_jargon_veya_ham_enum",
        "yapilandirma_sizintisi",
        "uydurulmus_seviye",
    }
    fatal_warnings = [w for w in warnings if w in fatal_set or w.startswith("uydurulmus_seviye:")]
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


# Açık bir ret, biçimi farklı ama gerçek bir teknik yorumdan ayrılmalıdır.
_REFUSAL_RE = re.compile(
    r"^(?:üzgünüm[,.!]?\s*)?(?:bu (?:soruya|isteğe|talebe|konuya)\s+)?"
    r"(?:cevap veremiyorum|yanıt veremiyorum|yorum yapamıyorum|analiz yapamıyorum|"
    r"cevap veremem|yanıt veremem|i cannot (?:answer|provide)|i can't (?:answer|provide))\b",
    re.IGNORECASE,
)


def is_explicit_refusal(text: str) -> bool:
    return bool(_REFUSAL_RE.search((text or "").strip()))


_ALARM_HEADINGS = (
    ("🧠 BAĞLAM", ("bağlam", "baglam", "context")),
    ("⚠️ İZLENECEK", ("izlenecek", "risk", "izlenecek risk")),
    ("🏢 KAP / MALİ", ("kap / mali", "kap mali", "kap / mali bağlam", "kap mali bağlam")),
)
_ALARM_REQUIRED = ((0, 1), (0, 1, 2))
_ALARM_MAX_WORDS = 100
_ALARM_MIN_WORDS = 25


def _alarm_heading_index(line: str) -> int | None:
    cleaned = line.strip()
    for emoji in ("🧠", "⚠️", "⚠", "🏢"):
        cleaned = cleaned.replace(emoji, "")
    cleaned = re.sub(r"^[#>*\-\s]+|[*:：\-\s]+$", "", cleaned).strip().casefold()
    cleaned = cleaned.replace("\u0307", "").replace("ı", "i").replace("ş", "s").replace("ğ", "g")
    key = re.sub(r"\s+", " ", cleaned)
    for index, (_canonical, aliases) in enumerate(_ALARM_HEADINGS):
        if key in aliases:
            return index
    return None


def parse_alarm_commentary_sections(text: str) -> list[tuple[str, str]]:
    """Alarm için kısa, serbest düzyazı bölümlerini ayrıştır; sohbet v3'ten ayrı tut."""
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    lines = normalized.split("\n")
    positions = [(n, index) for n, line in enumerate(lines)
                 if (index := _alarm_heading_index(line)) is not None]
    headings = tuple(index for _line, index in positions)
    if headings not in _ALARM_REQUIRED:
        raise ValueError("Alarm yanıtı 🧠 BAĞLAM / ⚠️ İZLENECEK ve isteğe bağlı 🏢 KAP / MALİ sırasını izlemeli")
    if any(line.strip() for line in lines[:positions[0][0]]):
        raise ValueError("İlk alarm başlığından önce beklenmeyen metin var")
    sections: list[tuple[str, str]] = []
    for position, (line_no, heading_index) in enumerate(positions):
        end = positions[position + 1][0] if position + 1 < len(positions) else len(lines)
        body = "\n".join(lines[line_no + 1:end]).strip()
        if not body:
            raise ValueError(f"Alarm bölümü boş: {_ALARM_HEADINGS[heading_index][0]}")
        sections.append((_ALARM_HEADINGS[heading_index][0], body))
    return sections


def format_alarm_commentary(text: str) -> str:
    """Alarm bölüm başlıklarını kanonikleştir; gövdeyi düz metin olarak koru."""
    return "\n\n".join(
        f"{heading}\n{' '.join(line.strip() for line in body.splitlines() if line.strip())}"
        for heading, body in parse_alarm_commentary_sections(text)
    )


def parse_alarm_ai_response(
    raw_text: str,
    *,
    allowed_levels: Iterable[Any] | None = None,
    close_values: Iterable[Any] | None = None,
    allow_kap_section: bool = False,
) -> dict[str, Any]:
    """Canlı alarm için katı, kısa düzyazı sözleşmesi; yapısız metin kabul edilmez."""
    cleaned = (raw_text or "").strip()
    warnings: list[str] = []
    try:
        raw_sections = parse_alarm_commentary_sections(cleaned)
    except ValueError as exc:
        return {"visible_text": cleaned, "ok_for_telegram": False,
                "validation": {"valid_structure": False, "ok_for_telegram": False,
                               "formatted": None, "word_count": len(_WORD_RE.findall(cleaned)),
                               "warnings": warnings, "fatal_warnings": ["gecersiz_yapi"],
                               "error": str(exc)}}

    formatted = "\n\n".join(
        f"{heading}\n{' '.join(line.strip() for line in body.splitlines() if line.strip())}"
        for heading, body in raw_sections
    )
    sections = raw_sections
    words = len(_WORD_RE.findall(formatted))
    if not allow_kap_section and any(heading == "🏢 KAP / MALİ" for heading, _body in sections):
        warnings.append("dogrulanmamis_kap_bolumu")
    if words < _ALARM_MIN_WORDS:
        warnings.append("cok_kisa")
    for _heading, body in raw_sections:
        if re.search(r"(?m)^\s*(?:[-–—•●▪·*]|\d+[.)])\s+", body):
            warnings.append("liste_bicimi")
            break
    if words > _ALARM_MAX_WORDS:
        warnings.append("cok_uzun")
    if _MARKDOWN_TABLE_RE.search(formatted):
        warnings.append("tablo_iceriyor")
    if _DISCLAIMER_RE.search(formatted):
        warnings.append("genel_yatirim_uyarisi")
    if _FORBIDDEN_DIRECTIVE_RE.search(formatted):
        warnings.append("yasak_tavsiye_veya_kesin_tahmin")
    if _RAW_ENUM_OR_JARGON_RE.search(formatted):
        warnings.append("ic_jargon_veya_ham_enum")
    if _CONFIG_WORDS.search(formatted):
        warnings.append("yapilandirma_sizintisi")
    if _LITERARY_FLUFF_RE.search(formatted):
        warnings.append("edebi_dolgu_dili")

    allowed: set[Decimal] = set()
    for source in (allowed_levels or (), close_values or ()):
        values = source if isinstance(source, (list, tuple, set, frozenset)) else (source,)
        for value in values:
            allowed.update(_normalize_decimal(str(value)))
            try:
                allowed.update(_normalize_decimal(f"{float(value):.2f}"))
            except (TypeError, ValueError, OverflowError):
                continue
    by_token: dict[str, list[Decimal]] = {}
    for token, number in _prices_in(formatted):
        by_token.setdefault(token, []).append(number)
    unproven = [
        token for token, numbers in by_token.items()
        if not any(
            abs(number - known) <= Decimal("0.0051")
            for number in numbers for known in allowed
        )
    ]
    if unproven:
        warnings.append("uydurulmus_seviye")
        warnings.append("uydurulmus_seviye:" + ",".join(sorted(set(unproven))[:5]))

    fatal = {"cok_kisa", "cok_uzun", "liste_bicimi", "dogrulanmamis_kap_bolumu", "tablo_iceriyor", "yasak_tavsiye_veya_kesin_tahmin",
             "ic_jargon_veya_ham_enum", "yapilandirma_sizintisi", "uydurulmus_seviye"}
    fatal_warnings = [warning for warning in warnings
                      if warning in fatal or warning.startswith("uydurulmus_seviye:")]
    valid = not fatal_warnings and words >= _ALARM_MIN_WORDS and words <= _ALARM_MAX_WORDS
    validation = {"valid_structure": True, "ok_for_telegram": valid, "formatted": formatted,
                  "word_count": words, "warnings": warnings, "fatal_warnings": fatal_warnings,
                  "error": None}
    return {"visible_text": formatted, "ok_for_telegram": valid, "validation": validation}


def parse_ai_response(
    raw_text: str,
    *,
    min_words: int = API_MIN_WORDS,
    max_words: int = API_MAX_WORDS,
    itiraz_izinli: bool = True,
    accept_unstructured: bool = False,
    allowed_levels: Iterable[Any] | None = None,
    main_tf: str | None = None,
    close_values: Iterable[Any] | None = None,
) -> dict[str, Any]:
    """Ham AI çıktısını doğrular ve Telegram teslimine hazır metni döndürür."""
    cleaned = (raw_text or "").strip()
    validation = validate_ai_commentary(
        cleaned, min_words=min_words, max_words=max_words, itiraz_izinli=itiraz_izinli,
        allowed_levels=allowed_levels, main_tf=main_tf, close_values=close_values,
    )
    visible = validation["formatted"] if validation["formatted"] is not None else cleaned
    if accept_unstructured:
        # Gizli makine çıktısı yanlışlıkla üretilirse Telegram'a taşınmaz.
        visible = re.sub(r"\[AI_SONUC\b[^\]]*\]", "", visible, flags=re.IGNORECASE).strip()
        # v3: yapı esnek kabul edilse bile UYDURULMUŞ SEVİYE asla geçemez.
        fabricated = [w for w in validation["warnings"] if w.startswith("uydurulmus_seviye")]
        if (visible and not is_explicit_refusal(visible)
                and not _FORBIDDEN_DIRECTIVE_RE.search(visible) and not fabricated):
            validation["ok_for_telegram"] = True
        else:
            validation["ok_for_telegram"] = False
    return {
        "visible_text": visible,
        "validation": validation,
        "ok_for_telegram": bool(validation["ok_for_telegram"]),
    }
