"""Exa-backed web-news search adapter for market commentary.

The AI model does not browse on its own. Search happens here; only results with
validated HTTPS source URLs and preserved publication timestamps reach the report.
"""
from __future__ import annotations

import html
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit

import httpx
import pandas as pd

from config import ISTANBUL_TZ

logger = logging.getLogger(__name__)
EXA_SEARCH_URL = "https://api.exa.ai/search"
_MAX_SNIPPET_CHARS = 700
_MAX_TITLE_CHARS = 180


class ExaSearchError(RuntimeError):
    """Arama yanıtı hatalı; hata metni anahtar veya ham yanıt taşımaz."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = str(code)


def _clean_text(value: Any, limit: int) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max(0, int(limit))]


def _parse_published(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed.tzinfo is None:
        # Kaynak saat dilimi vermediyse zamanı UTC varsaymak yerine gelecek/eskilik
        # kapısında kullanma; ham yayın damgası kaynak listesinde korunur.
        return None
    return parsed.astimezone(timezone.utc)


def _host(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme.lower() != "https" or not host or parsed.username or parsed.password:
            return None
        return host
    except ValueError:
        return None


class ExaSearchClient:
    """Exa ``/search`` JSON API client using the server-side ``x-api-key`` header."""

    def __init__(
        self,
        api_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout_seconds: float = 12.0,
    ) -> None:
        key = str(api_key or "").strip().strip('"').strip("'")
        if not key:
            raise ValueError("EXA_API_KEY boş olamaz")
        timeout = httpx.Timeout(
            connect=min(5.0, float(timeout_seconds)),
            read=float(timeout_seconds),
            write=min(5.0, float(timeout_seconds)),
            pool=min(5.0, float(timeout_seconds)),
        )
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
            headers={"x-api-key": key},
        )

    def close(self) -> None:
        self._client.close()

    def search(
        self,
        query: str,
        *,
        max_results: int = 3,
        category: str | None = "news",
        include_domains: Sequence[str] | None = None,
        start_published_date: str | None = None,
        end_published_date: str | None = None,
    ) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {
            "query": str(query).strip(),
            "type": "auto",
            "numResults": min(100, max(1, int(max_results))),
            "contents": {"highlights": True},
        }
        if category:
            payload["category"] = str(category).strip()
        domains = [str(domain).strip().lower() for domain in (include_domains or ()) if str(domain).strip()]
        if domains:
            payload["includeDomains"] = domains
        if start_published_date:
            payload["startPublishedDate"] = str(start_published_date)
        if end_published_date:
            payload["endPublishedDate"] = str(end_published_date)
        try:
            response = self._client.post(EXA_SEARCH_URL, json=payload)
            if response.status_code != 200:
                raise ExaSearchError(f"http_{response.status_code}")
            body = response.json()
        except ExaSearchError:
            raise
        except httpx.TimeoutException as exc:
            raise ExaSearchError("timeout") from exc
        except httpx.HTTPError as exc:
            raise ExaSearchError("network_error") from exc
        except ValueError as exc:
            raise ExaSearchError("invalid_json") from exc
        if not isinstance(body, Mapping) or not isinstance(body.get("results"), list):
            raise ExaSearchError("invalid_payload")

        results: list[dict[str, Any]] = []
        for row in body["results"]:
            if not isinstance(row, Mapping):
                continue
            url = str(row.get("url") or "").strip()
            host = _host(url)
            title = _clean_text(row.get("title"), _MAX_TITLE_CHARS)
            highlights = row.get("highlights")
            if isinstance(highlights, list):
                snippet_source = " ".join(str(item) for item in highlights if item)
            else:
                snippet_source = highlights or row.get("text") or row.get("summary")
            snippet = _clean_text(snippet_source, _MAX_SNIPPET_CHARS)
            if not host or not title or not snippet:
                continue
            raw_published = _clean_text(
                row.get("publishedDate") or row.get("published_date"), 80
            ) or None
            results.append({
                "title": title,
                "url": url,
                "domain": host,
                "snippet": snippet,
                "published_at": raw_published,
                "score": _safe_score(row.get("score")),
            })
        return results


def _safe_score(value: Any) -> float | None:
    try:
        score = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return score if 0 <= score <= 1 and score == score else None


def _queries() -> tuple[dict[str, Any], ...]:
    """Araştırmayı farklı makro ve sektörel katalizörlere ayır; yalnız KAP sorgusu kısıtlıdır."""
    return (
        {
            "asset": "XAUUSD",
            "kind": "news",
            "topic": "macro_rates_fx",
            "query": (
                "XAUUSD ons altın spot gold güncel haber dolar DXY ABD tahvil getirileri "
                "reel faiz Fed faiz kararı enflasyon merkez bankası altın alımları ETF akışları"
            ),
        },
        {
            "asset": "XAUUSD",
            "kind": "news",
            "topic": "geopolitics_energy",
            "query": (
                "XAUUSD altın gold safe haven güncel haber savaş çatışma jeopolitik risk "
                "yaptırım petrol ham petrol enerji arz şoku"
            ),
        },
        {
            "asset": "XAUUSD",
            "kind": "news",
            "topic": "supply_demand",
            "query": (
                "gold altın central bank purchases official reserves ETF flows mining supply "
                "production demand latest news XAUUSD"
            ),
        },
        {
            "asset": "XAGUSD",
            "kind": "news",
            "topic": "macro_geopolitics_energy",
            "query": (
                "XAGUSD ons gümüş silver güncel haber dolar DXY reel faiz Fed enflasyon "
                "savaş çatışma jeopolitik petrol ham petrol"
            ),
        },
        {
            "asset": "XAGUSD",
            "kind": "news",
            "topic": "industrial_demand",
            "query": (
                "XAGUSD gümüş silver industrial demand solar photovoltaic panels electronics "
                "EV electric vehicles China manufacturing latest news"
            ),
        },
        {
            "asset": "XAGUSD",
            "kind": "news",
            "topic": "supply_demand",
            "query": (
                "silver XAGUSD latest news mine supply production inventories recycling "
                "Mexico Peru industrial demand"
            ),
        },
        {
            "asset": "XU100",
            "kind": "news",
            "topic": "macro_energy_flows",
            "query": (
                "BIST 100 XU100 Turkey equities latest inflation CBRT policy rates Turkish lira "
                "dollar oil energy prices foreign investor flows"
            ),
        },
        {
            "asset": "XU100",
            "kind": "news",
            "topic": "market",
            "query": (
                "BIST 100 Türkiye hisse piyasası güncel haber banka şirket endeks sermaye "
                "akımları dış ticaret enflasyon"
            ),
        },
        {
            "asset": "XU100",
            "kind": "kap",
            "topic": "company_disclosures",
            "query": "BIST şirketleri KAP son gün önemli bildirim açıklama",
            "include_domains": ("kap.org.tr",),
        },
    )


def _normalize_result(
    item: Mapping[str, Any],
    query: Mapping[str, Any],
    *,
    cutoff_utc: datetime,
    oldest_utc: datetime,
    retrieved_at: str,
) -> dict[str, Any] | None:
    url = str(item.get("url") or "").strip()
    if len(url) > 300:
        return None
    host = _host(url)
    if host is None:
        return None
    kind = str(query.get("kind") or "news")
    if kind == "kap" and not (host == "kap.org.tr" or host.endswith(".kap.org.tr")):
        return None
    title = _clean_text(item.get("title"), _MAX_TITLE_CHARS)
    snippet = _clean_text(item.get("snippet") or item.get("content"), _MAX_SNIPPET_CHARS)
    if not title or not snippet:
        return None

    raw_published = _clean_text(item.get("published_at") or item.get("published_date"), 80) or None
    published_utc = _parse_published(raw_published)
    # Yayın zamanı varsa gelecekteki veya arama penceresinden eski belgeyi kesitte kullanma.
    if published_utc is not None and (published_utc > cutoff_utc or published_utc < oldest_utc):
        return None
    return {
        "source_id": None,
        "asset": str(query.get("asset") or ""),
        "kind": kind,
        "topic": str(query.get("topic") or "general"),
        "title": title,
        "url": url,
        "domain": host,
        "snippet": snippet,
        "published_at": raw_published,
        "publication_time_verified": published_utc is not None,
        "retrieved_at": retrieved_at,
        "score": _safe_score(item.get("score")),
        "query": str(query.get("query") or ""),
    }


def search_market_news(
    as_of: Any,
    *,
    exa_api_key: str | None = None,
    searcher: Any = None,
    clock=None,
) -> dict[str, Any]:
    """Üç enstrüman + resmi KAP alanı için haber ara; tüm kaynaklara as-of damgası koy."""
    pd_timestamp = pd.Timestamp(as_of)
    if pd_timestamp.tzinfo is None:
        pd_timestamp = pd_timestamp.tz_localize(ISTANBUL_TZ)
    else:
        pd_timestamp = pd_timestamp.tz_convert(ISTANBUL_TZ)
    cutoff_utc = pd_timestamp.to_pydatetime().astimezone(timezone.utc)
    time_range = "week" if pd_timestamp.weekday() == 0 else "day"
    oldest_utc = cutoff_utc - timedelta(days=7 if time_range == "week" else 1)
    retrieved = clock() if callable(clock) else datetime.now(ISTANBUL_TZ)
    retrieved_stamp = pd.Timestamp(retrieved)
    if retrieved_stamp.tzinfo is None:
        retrieved_stamp = retrieved_stamp.tz_localize(ISTANBUL_TZ)
    else:
        retrieved_stamp = retrieved_stamp.tz_convert(ISTANBUL_TZ)
    retrieved_at = retrieved_stamp.isoformat()
    # Exa accepts explicit ISO-8601 publication bounds; mirror the same as-of
    # interval that the local normalizer enforces after the response arrives.
    start_published_date = oldest_utc.isoformat(timespec="seconds").replace("+00:00", "Z")
    end_published_date = cutoff_utc.isoformat(timespec="seconds").replace("+00:00", "Z")

    if searcher is None:
        key = str(exa_api_key or "").strip()
        if not key:
            return {
                "status": "not_configured",
                "provider": "exa",
                "as_of": pd_timestamp.isoformat(),
                "retrieved_at": retrieved_at,
                "time_range": time_range,
                "error_codes": ["missing_api_key"],
                "results": [],
            }
        try:
            searcher = ExaSearchClient(key)
        except (TypeError, ValueError):
            return {
                "status": "not_configured",
                "provider": "exa",
                "as_of": pd_timestamp.isoformat(),
                "retrieved_at": retrieved_at,
                "time_range": time_range,
                "error_codes": ["client_init_failed"],
                "results": [],
            }
        close_searcher = True
    else:
        close_searcher = False

    queries = _queries()
    collected: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        with ThreadPoolExecutor(
            max_workers=min(4, len(queries)), thread_name_prefix="market-news"
        ) as pool:
            pending = {
                pool.submit(
                    searcher.search,
                    query["query"],
                    max_results=3,
                    category="news" if query.get("kind") == "news" else None,
                    include_domains=query.get("include_domains"),
                    start_published_date=start_published_date,
                    end_published_date=end_published_date,
                ): query
                for query in queries
            }
            for future in as_completed(pending):
                query = pending[future]
                try:
                    rows = future.result()
                except Exception as exc:  # noqa: BLE001 - ağ/sağlayıcı hatası raporda görünür
                    code = getattr(exc, "code", type(exc).__name__)
                    errors.append(
                        f"{query['asset']}:{query['topic']}:{str(code)[:60]}"
                    )
                    continue
                if not isinstance(rows, list):
                    errors.append(f"{query['asset']}:{query['topic']}:invalid_results")
                    continue
                for row in rows:
                    if not isinstance(row, Mapping):
                        continue
                    normalized = _normalize_result(
                        row,
                        query,
                        cutoff_utc=cutoff_utc,
                        oldest_utc=oldest_utc,
                        retrieved_at=retrieved_at,
                    )
                    if normalized is not None:
                        collected.append(normalized)
    finally:
        if close_searcher:
            try:
                searcher.close()
            except Exception:  # noqa: BLE001 - arama sonucu kapatma hatası raporu düşürmez
                logger.debug("Exa istemcisi kapatılırken hata oluştu")

    deduped: list[dict[str, Any]] = []
    # Aynı URL birden fazla varlığı etkileyebilir; her varlık için bir kez tut.
    seen_urls: set[tuple[str, str]] = set()
    per_topic: dict[tuple[str, str, str], int] = {}
    for result in sorted(
        collected,
        key=lambda item: (
            item["asset"],
            item["kind"],
            item["topic"],
            -(item.get("score") or 0.0),
            item["title"],
            item["url"],
        ),
    ):
        url_key = (result["asset"], result["url"].rstrip("/").lower())
        group = (result["asset"], result["kind"], result["topic"])
        if url_key in seen_urls or per_topic.get(group, 0) >= 2:
            continue
        seen_urls.add(url_key)
        per_topic[group] = per_topic.get(group, 0) + 1
        deduped.append(result)

    # Deterministik numaralandırma: prompt ve arşivdeki kaynak ID'leri aynı kalır.
    order = {"XAUUSD": 0, "XAGUSD": 1, "XU100": 2}
    deduped.sort(
        key=lambda item: (
            order.get(item["asset"], 9),
            item["kind"] == "kap",
            item["topic"],
            -(item.get("score") or 0.0),
            item["title"],
            item["url"],
        )
    )
    for index, result in enumerate(deduped, start=1):
        result["source_id"] = f"N{index}"

    if errors and deduped:
        status = "partial"
    elif errors:
        status = "error"
    elif deduped:
        status = "ok"
    else:
        status = "empty"
    return {
        "status": status,
        "provider": "exa",
        "as_of": pd_timestamp.isoformat(),
        "retrieved_at": retrieved_at,
        "time_range": time_range,
        "error_codes": errors,
        "results": deduped,
    }
