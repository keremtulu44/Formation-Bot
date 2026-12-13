"""BIST-Man KAP alarm bağlamı ve geriye uyum yüzeyi.

Özgün birleştirilmiş kaynak parsing, models, routing, resolver, client,
companies, fundamentals, packet, archive_context ve collector modüllerindedir.
Eski adlar burada aynı nesnelere bağlanır (KAP-01–06).

Görev ayrımı:
  - Arka planda: `KapCollectorService(db_yolu, universe=...).run_forever()`
    KAP listesini ortak okur, tek hisse ve tam cümle kanıtını doğrular, SQLite
    (WAL) arşivine gerçek gözlem saatiyle (`known_at`) sessizce yazar.
    Alarm üretmez, mesaj göndermez, ikinci AI çağrısı açmaz.
  - Grafik alarmı tetiklendiğinde: `kap_baglami_ekle(istek, db_yolu, hisse, alarm_zamani)`
    arşivi salt okunur sorgular; uygun kanıt varsa mevcut yorum isteğine ekler.

Dış bağımlılık: yalnız Python 3.11+ standart kütüphanesi ve `httpx`.
"""

from __future__ import annotations

import asyncio
import hashlib
import html as html_lib
import json
import logging
import math
import random
import re
import sqlite3
import threading
import unicodedata
from collections import Counter
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, DecimalException, InvalidOperation
from difflib import SequenceMatcher
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Literal, Protocol, runtime_checkable

try:
    import httpx
except ModuleNotFoundError:  # pragma: no cover - yalnız ağsız/minimal kurulumda
    httpx = None  # type: ignore[assignment]

__all__ = [
    "DEFAULT_MAX_AGE",
    "AlarmArchive",
    "ReviewedReading",
    "open_archive",
    "kap_baglami_ekle",
    "KapCollectorService",
    "ScanReport",
    "EvidenceProposal",
    "EvidenceReviewer",
    "extract_verified_evidence",
    "ingest_feed",
    "sync_once",
    "KapClient",
    "KapError",
    "KapParseError",
    "KapUnavailable",
    "CompanyEntry",
    "CompanyMapError",
    "fetch_companies",
    "parse_companies",
    "build_company_resolver",
    "select_primary_ticker",
    "TickerResolver",
    "DisclosureStub",
    "DisclosureDetail",
    "FundamentalRow",
    "PublishedRow",
    "ArchiveCandidate",
    "PacketHeld",
    "build_packet",
    "make_candidate",
    "parse_light",
    "parse_detail",
    "parse_history",
    "body_text",
]


# KAP-01: eski adlar aynı nesnelere bağlanır; özgün parser gövdeleri kap/parsing altında.
from .parsing.text import (
    _TR_MAP,
    _LEGAL_SUFFIX,
    _NON_WORD,
    _ASCII_FOLD,
    _SPACES,
    SYMBOL_RE,
    _TITLE_SYMBOL_SPLIT,
    _ALWAYS_ABBREV,
    _CORP_ABBREV_RE,
    _DOTTED_INITIALISM_RE,
    _LAST_DOT_WORD_RE,
    _SINGLE_INITIAL_RE,
    _ORDINAL_END_RE,
    _ORDINAL_NEXT_RE,
    _SENT_PUNCT_WS,
    _first_alpha,
    is_abbreviation_break,
    split_clauses,
    symbols_in_title,
    tr_lower,
    name_norm,
)

from .parsing.dates import (
    TRT,
    _YMD,
    _DMY_DT,
    _DMY_D,
    _DMY_DASH,
    _RELATIVE,
    UnparsableDate,
    _to_utc,
    parse_kap_datetime,
    try_parse_kap_datetime,
    to_trt,
)

from .parsing.money import (
    MAGNITUDE,
    CURRENCY,
    _NUM,
    _MAG,
    _CUR,
    _unit_key,
    _CURRENCY_BY_KEY,
    MONEY_RE,
    _GROUPED,
    _EN_GROUPED,
    _TR_DECIMAL,
    _AMBIGUOUS_COMMA_THOUSAND,
    _EN_DECIMAL,
    _PLAIN,
    Money,
    _parse_number,
    find_amounts,
    best_amount,
)

# KAP-02: geçmiş/kanıt parser adları aynı nesnelere bağlanır.
from .parsing.history import (
    KNOWN_CLASSES,
    _RE_ROW,
    _RE_CELL,
    _RE_TAG,
    _RE_CHECKBOX_ID,
    _RE_TRUNCATED,
    _RE_DATETIME,
    _RE_RELATIVE,
    _RE_TABLE,
    KapTableError,
    HistoryRow,
    html_to_text,
    _drop_elements_with_class,
    _RE_FIELD_MARKER,
    _RE_PLACEHOLDER,
    body_text,
    parse_related,
    parse_when,
    _clean_title,
    _class_of,
    _cell_texts,
    _index_of,
    parse_history,
    summarize,
)

from .parsing.evidence import (
    _OTHER_BASIS,
    _CONTRACT_BACKGROUND,
    _OWN_SHARE,
    _KDV_NOTE,
    _PRICE_BEFORE,
    _DESC_TOKEN,
    _PRICE_AFTER,
    _ISSUER_SUBJECT,
    _THIRD_PARTY_ONLY,
    _NON_SALE_CONTRACT,
    _SIGNATURE,
    ContractKind,
    _NEGATED_QUALIFICATION,
    _QUALIFICATION,
    _STOPPAGE_AFFIRMATIVE,
    _STOPPAGE_CONTRADICTION,
    _SOURCE_DENIAL,
    _READING_NEGATION,
    _is_sale_match,
    issuer_signature,
    sale_qualified,
    stoppage_confirmed,
    stoppage_contradicted,
    polarity_inverted,
    EventAmount,
    event_amount,
)

# KAP-03: model/protokol ve routing adları aynı nesnelere bağlanır.
from .models import (
    DisclosureStub,
    FundamentalRow,
    DisclosureFeed,
    FundamentalsSource,
    UniverseSource,
    DisclosureDetail,
    ParseResult,
)

from .routing import (
    CLASS_ODA,
    CLASS_FR,
    CLASS_DKB,
    CLASS_DG,
    INDEX_SUBJECT,
    is_index_agenda,
    _CLASS_ALIASES,
    Route,
    _ROUTINE_SUBJECTS,
    _MECHANICAL_PATTERNS,
    _DG_ESCALATE,
    _IMPORTANT_DKB_PATTERNS,
    normalize_class,
    _contains_any,
    route,
    _FUND_MARKERS,
    looks_like_fund,
    should_push,
)

# KAP-04: unvan/kod resolver adları aynı nesnelere bağlanır.
from .resolver import (
    Method,
    DEFAULT_CUTOFF,
    AMBIGUITY_MARGIN,
    Resolution,
    TickerResolver,
    _GENERIC,
    _SECTOR_WORDS,
    _INFLECTION_SUFFIXES,
    MIN_SIGNIFICANT_TOKENS,
    _significant_tokens,
    _token_match,
    _paired_matches,
    _brands_compatible,
    _similarity,
)

# KAP-05: istemci/şirket/finansal/paket adları aynı nesnelere bağlanır.
from .client import (
    BASE_URL,
    LIGHT_PATH,
    DETAIL_PATH,
    MEMBER_HISTORY_PATH,
    USER_AGENT,
    DEFAULT_HEADERS,
    KapError,
    KapParseError,
    KapUnavailable,
    _require_list,
    _tickers_from,
    _text,
    parse_light,
    parse_detail,
    KapClient,
    MAX_RETRY_AFTER,
    _retry_after_seconds,
)

from .companies import (
    BIST_COMPANIES_PATH,
    BIST_COMPANIES_URL,
    _COMPANY_PATTERN,
    _NEXT_FLIGHT_CHUNK,
    _UNESCAPED_COMPANY_PATTERN,
    _PREFERRED_SHARE_CLASS,
    CompanyEntry,
    CompanyMapError,
    _unescape_json_str,
    _collect_matches,
    parse_companies,
    parse_company_map,
    select_primary_ticker,
    build_company_resolver,
    missing_tickers,
    fetch_companies,
    fetch_company_map,
)

from .fundamentals import (
    PublishedRow,
    period_at,
    statement_at,
    Snapshot,
    scoring_snapshot,
)

from .packet import (
    Topic,
    Origin,
    MAX_CHARS,
    IMPLAUSIBLE_RATIO_PCT,
    UNRELIABLE_TTM,
    _revenue_ratio_pct,
    DisclosureItem,
    ArchiveCandidate,
    make_candidate,
    PacketHeld,
    compact_json,
    _sale_context,
    _starts_with_lowercase_word,
    _whole_excerpt,
    build_packet,
)

# KAP-06: arşiv/bağlam ve collector eski adlarla aynı nesnelerdir.
from .archive_context import (
    _TRT_TZ,
    seans_durumu,
    DEFAULT_MAX_AGE,
    SQLITE_BUSY_TIMEOUT_MS,
    _EDITORIAL_HOLDS,
    _PENDING_HOLDS,
    _SCHEMA,
    _INSERT,
    _INSERT_REPLACEMENT,
    _SELECT,
    _SELECT_NEWER_PENDING,
    _SELECT_STATUS,
    _utc,
    _stamp,
    _hash,
    _EQUITY_TICKER_RE,
    _ticker,
    _check_origin,
    _ensure_migrations,
    _has_table,
    ReviewedReading,
    _reading,
    AlarmArchive,
    open_archive,
    kap_baglami_ekle,
)

from .collector import (
    DetailFetcher,
    _TERMINAL_SEEN,
    _NON_EQUITY_SUBJECTS,
    _NON_EQUITY_SUMMARY_MARKERS,
    _LOW_SIGNAL_SUBJECTS,
    _OPAQUE_ISSUERS,
    _SENTENCE_END,
    _MAX_QUOTE_LEN,
    _BOILERPLATE_RE,
    _DECIDED,
    _NEGATED_DECISION_RE,
    _CONTRACT_TERMINATION_RE,
    _TENDER_AWARD_RE,
    _TENDER_DISQUALIFY_RE,
    _CAPITAL_ACTION_RE,
    _DIVIDEND_RE,
    _BUYBACK_RE,
    _BUYBACK_DAILY_TX_RE,
    _REGULATORY_MEASURE_RE,
    _RUMOUR_CLARIFICATION_RE,
    _STRATEGIC_ACTION_RE,
    _INSIDER_DISCLOSURE_RE,
    _TENDER_NOTE,
    EvidenceProposal,
    EvidenceReviewer,
    ScanReport,
    is_non_equity_disclosure,
    is_low_signal_corporate,
    _is_opaque_issuer,
    _iter_sentence_pairs,
    _first_matching,
    extract_verified_evidence,
    _fingerprint,
    _collapse_company_codes,
    _resolve_single_ticker,
    _detail_for_ticker,
    _now_utc,
    ingest_feed,
    _min_dt,
    _compute_watermark,
    sync_once,
    KapCollectorService,
)
