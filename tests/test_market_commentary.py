from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import httpx
import pandas as pd
import pytest

import config
from config import ISTANBUL_TZ
from market_commentary.formatting import (
    TELEGRAM_REPORT_LIMIT,
    format_daily_report_message,
    format_weekly_report_message,
)
from market_commentary.market_data import build_market_snapshot
from market_commentary.news import ExaSearchClient, _queries, search_market_news
from market_commentary.runtime import collect_market_data, run_scheduled_commentary_cycle
from market_commentary.service import (
    generate_daily_commentary,
    generate_latest_weekly_commentary,
    generate_weekly_commentary,
)
from market_commentary.store import (
    MarketCommentaryOnlyWriter,
    MarketCommentaryRepository,
    daily_store_key,
    iso_week_id,
)


def _local(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return ISTANBUL_TZ.localize(datetime(year, month, day, hour, minute))


def _ohlcv_frame(index, closes=None) -> pd.DataFrame:
    if closes is None:
        closes = [100.0 + i for i in range(len(index))]
    closes = pd.Series(closes, index=index, dtype="float64")
    opens = closes - 0.25
    return pd.DataFrame(
        {
            "open": opens,
            "high": closes + 1.0,
            "low": opens - 1.0,
            "close": closes,
            "volume": [100.0 + i for i in range(len(index))],
        },
        index=index,
    )


def _provider_info(symbol: str) -> dict:
    ticker = {"XAUUSD": "XAUUSD=X", "XAGUSD": "XAGUSD=X", "XU100": "XU100.IS"}[symbol]
    return {
        "daily": {"provider": "yahoo", "provider_symbol": ticker, "fallback": False},
        "hourly": {"provider": "yahoo", "provider_symbol": ticker, "fallback": False},
    }


class _FakeRouter:
    providers = ["test-provider"]

    def __init__(self, text: str):
        self.text = text
        self.prompts: list[tuple[str, dict]] = []

    def ask(self, prompt: str, **kwargs):
        self.prompts.append((prompt, kwargs))
        return SimpleNamespace(
            ok=True,
            text=self.text,
            provider="test-provider",
            model="fixture-model",
            total_elapsed_s=0.25,
        )


class _FakeRemote:
    writable = True

    def __init__(self):
        self.rows = {}
        self.writes = []

    def get_many(self, keys):
        return {key: self.rows[key] for key in keys if key in self.rows}

    def upsert(self, key, payload):
        self.rows[key] = dict(payload)
        self.writes.append(key)
        return True


class _OneGoldNewsSearcher:
    def search(self, query, **kwargs):
        if "altın" not in query:
            return []
        return [
            {
                "title": "Altın piyasasında güncel gelişme",
                "url": "https://news.example.com/markets/gold",
                "snippet": "Güvenilir güncel piyasa özeti.",
                "published_at": "2026-12-01T15:30:00Z",
                "score": 0.95,
            }
        ]


def test_metals_use_only_completed_daily_and_hourly_bars_and_atr_percent(monkeypatch):
    import data

    def no_bist_calendar(*_args, **_kwargs):
        pytest.fail("Metal candles must not use the BIST session calendar")

    monkeypatch.setattr(data, "tamamlanmis_mumlar", no_bist_calendar)
    daily_index = pd.date_range("2026-11-02", periods=30, freq="D", tz=ISTANBUL_TZ)
    daily = _ohlcv_frame(daily_index)
    hourly_index = pd.DatetimeIndex(
        [_local(2026, 12, 1, 19), _local(2026, 12, 1, 20), _local(2026, 12, 1, 21)]
    )
    hourly = _ohlcv_frame(hourly_index, [128.0, 129.0, 130.0])
    ticker = "XAUUSD=X"
    daily.attrs.update(veri_kaynagi="yahoo", provider_symbol=ticker)
    hourly.attrs.update(veri_kaynagi="yahoo", provider_symbol=ticker)

    snapshot = build_market_snapshot(
        "XAUUSD",
        daily,
        hourly,
        as_of=_local(2026, 12, 1, 20, 20),
        provider_info=_provider_info("XAUUSD"),
    )

    assert snapshot["last_completed_daily"]["timestamp"].startswith("2026-11-30")
    assert snapshot["last_completed_hourly"]["timestamp"].startswith("2026-12-01T19:00")
    assert snapshot["last_completed_hourly"]["completed_at"].startswith("2026-12-01T20:00")
    indicators = snapshot["indicators"]
    assert indicators["atr14"] > 0
    assert indicators["atr14_pct"] == pytest.approx(
        indicators["atr14"] / snapshot["last_completed_daily"]["close"] * 100
    )
    assert snapshot["sources"]["daily"]["provider_symbol"] == ticker


def test_xu100_uses_the_existing_bist_completed_bar_policy(monkeypatch):
    import data

    calls = []

    def completed_bist_bars(frame, timeframe, now=None):
        calls.append(timeframe)
        offset = pd.Timedelta(hours=18, minutes=30) if timeframe == "1d" else pd.Timedelta(hours=1)
        return frame.loc[frame.index + offset <= pd.Timestamp(now)]

    monkeypatch.setattr(data, "tamamlanmis_mumlar", completed_bist_bars)
    daily_index = pd.DatetimeIndex([_local(2026, 11, 30), _local(2026, 12, 1)])
    hourly_index = pd.DatetimeIndex([_local(2026, 12, 1, 16, 30), _local(2026, 12, 1, 17, 30)])
    snapshot = build_market_snapshot(
        "XU100",
        _ohlcv_frame(daily_index, [10_000, 10_100]),
        _ohlcv_frame(hourly_index, [10_080, 10_090]),
        as_of=_local(2026, 12, 1, 18, 20),
        provider_info=_provider_info("XU100"),
    )

    assert calls == ["1d", "1h"]
    assert snapshot["last_completed_daily"]["timestamp"].startswith("2026-11-30")
    assert snapshot["last_completed_hourly"]["timestamp"].startswith("2026-12-01T16:30")


def test_exa_search_requires_a_key_and_reports_provider_without_network():
    result = search_market_news(
        _local(2026, 12, 1, 20, 20),
        exa_api_key="",
        clock=lambda: _local(2026, 12, 1, 20, 21),
    )

    assert result["status"] == "not_configured"
    assert result["provider"] == "exa"
    assert result["error_codes"] == ["missing_api_key"]
    assert result["results"] == []


def test_exa_news_filters_stale_future_and_nonofficial_kap_results():
    class Searcher:
        def __init__(self):
            self.calls = []

        def search(self, query, **kwargs):
            self.calls.append((query, kwargs))
            if kwargs.get("include_domains"):
                return [
                    {
                        "title": "KAP bildirimi",
                        "url": "https://www.kap.org.tr/tr/Bildirim/123",
                        "snippet": "Resmi şirket açıklaması.",
                        "published_at": "2026-12-01T15:00:00Z",
                        "score": 0.9,
                    },
                    {
                        "title": "Taklit KAP",
                        "url": "https://kap.org.tr.attacker.invalid/filing",
                        "snippet": "Resmi görünmeye çalışan alan adı.",
                        "published_at": "2026-12-01T15:00:00Z",
                        "score": 1.0,
                    },
                ]
            if "altın" in query:
                return [
                    {
                        "title": "Altın haberi",
                        "url": "https://news.example.com/gold",
                        "snippet": "Güncel haber.",
                        "published_at": "2026-12-01T16:00:00Z",
                        "score": 0.8,
                    },
                    {
                        "title": "Gelecek tarihli haber",
                        "url": "https://news.example.com/future",
                        "snippet": "Henüz yayımlanmamış.",
                        "published_at": "2026-12-01T19:00:00Z",
                        "score": 1.0,
                    },
                    {
                        "title": "Yayın tarihi doğrulanamayan haber",
                        "url": "https://news.example.com/undated",
                        "snippet": "Tarih alanı yok; güncel olduğu varsayılmamalı.",
                        "score": 0.7,
                    },
                ]
            if "gümüş" in query:
                return [
                    {
                        "title": "Bayat gümüş haberi",
                        "url": "https://news.example.com/old-silver",
                        "snippet": "Arama penceresinden eski.",
                        "published_at": "2026-11-30T15:00:00Z",
                        "score": 0.9,
                    }
                ]
            return []

    searcher = Searcher()
    news = search_market_news(
        _local(2026, 12, 1, 20, 20),
        exa_api_key="fixture-key",
        searcher=searcher,
        clock=lambda: _local(2026, 12, 1, 20, 21),
    )

    assert news["status"] == "ok"
    assert news["provider"] == "exa"
    assert len(searcher.calls) == len(_queries())
    kap_calls = [call for call in searcher.calls if call[1].get("include_domains")]
    assert len(kap_calls) == 1
    assert kap_calls[0][1]["include_domains"] == ("kap.org.tr",)
    assert kap_calls[0][1]["category"] is None
    assert kap_calls[0][1]["start_published_date"] == "2026-11-30T17:20:00Z"
    assert kap_calls[0][1]["end_published_date"] == "2026-12-01T17:20:00Z"
    assert all(
        call[1]["category"] == "news"
        for call in searcher.calls
        if not call[1].get("include_domains")
    )

    gold_queries = [
        item for item in _queries() if item["asset"] == "XAUUSD" and item["kind"] == "news"
    ]
    silver_queries = [
        item for item in _queries() if item["asset"] == "XAGUSD" and item["kind"] == "news"
    ]
    assert len(gold_queries) >= 3 and len(silver_queries) >= 3
    assert all("include_domains" not in item for item in (*gold_queries, *silver_queries))
    assert any("war" in item["query"].lower() or "savaş" in item["query"].lower() for item in gold_queries)
    assert any("oil" in item["query"].lower() or "petrol" in item["query"].lower() for item in gold_queries)
    assert any("industrial demand" in item["query"].lower() for item in silver_queries)

    urls = {item["url"] for item in news["results"]}
    assert "https://news.example.com/gold" in urls
    assert "https://www.kap.org.tr/tr/Bildirim/123" in urls
    assert "https://news.example.com/future" not in urls
    assert "https://news.example.com/old-silver" not in urls
    assert not any("attacker" in url for url in urls)
    undated = next(item for item in news["results"] if item["url"].endswith("/undated"))
    assert undated["publication_time_verified"] is False
    assert [item["source_id"] for item in news["results"]] == [
        f"N{i}" for i in range(1, len(news["results"]) + 1)
    ]


def test_exa_client_sends_secret_in_header_and_cleans_results():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "<b>Aktif</b>\n şirket bildirimi",
                        "url": "https://kap.org.tr/tr/Bildirim/1",
                        "highlights": ["<p>Başlık &amp; kısa içerik.</p>"],
                        "publishedDate": "2026-12-01T12:00:00Z",
                        "score": 0.75,
                    },
                    {
                        "title": "Güvensiz bağlantı",
                        "url": "http://plain.example.org/story",
                        "highlights": ["Bu satır döndürülmemeli."],
                    },
                ]
            },
        )

    client = ExaSearchClient(
        "fixture-secret",
        transport=httpx.MockTransport(handler),
    )
    try:
        results = client.search(
            "BIST KAP",
            include_domains=("kap.org.tr",),
            max_results=9,
            start_published_date="2026-11-30T00:00:00Z",
            end_published_date="2026-12-01T12:00:00Z",
        )
    finally:
        client.close()

    assert seen["url"] == "https://api.exa.ai/search"
    assert "fixture-secret" not in seen["url"]
    assert "fixture-secret" not in json.dumps(seen["payload"])
    assert seen["headers"]["x-api-key"] == "fixture-secret"
    assert seen["payload"]["type"] == "auto"
    assert seen["payload"]["category"] == "news"
    assert seen["payload"]["numResults"] == 9
    assert seen["payload"]["includeDomains"] == ["kap.org.tr"]
    assert seen["payload"]["startPublishedDate"] == "2026-11-30T00:00:00Z"
    assert seen["payload"]["endPublishedDate"] == "2026-12-01T12:00:00Z"
    assert seen["payload"]["contents"] == {"highlights": True}
    assert results == [
        {
            "title": "Aktif şirket bildirimi",
            "url": "https://kap.org.tr/tr/Bildirim/1",
            "domain": "kap.org.tr",
            "snippet": "Başlık & kısa içerik.",
            "published_at": "2026-12-01T12:00:00Z",
            "score": 0.75,
        }
    ]


def test_repository_merges_remote_copy_and_limits_remote_writer_scope(tmp_path):
    raw_remote = _FakeRemote()
    scoped_remote = MarketCommentaryOnlyWriter(raw_remote)
    repository = MarketCommentaryRepository(
        tmp_path,
        remote_reader=scoped_remote,
        remote_writer=scoped_remote,
    )
    report = {
        "report_id": "daily:2026-12-01",
        "date": "2026-12-01",
        "as_of": "2026-12-01T20:20:00+03:00",
        "commentary": "Yerel sürüm",
    }

    saved = repository.save_daily(report)
    assert saved == {"ok": True, "local": True, "remote": True}
    assert repository.load_daily(date(2026, 12, 1))["commentary"] == "Yerel sürüm"
    assert raw_remote.writes == [daily_store_key("2026-12-01")]

    newer = {**report, "as_of": "2026-12-01T21:00:00+03:00", "commentary": "Uzak sürüm"}
    scoped_remote.upsert(daily_store_key("2026-12-01"), newer)
    assert repository.load_daily("2026-12-01")["commentary"] == "Uzak sürüm"
    assert repository.list_daily_reports(date(2026, 12, 1), date(2026, 12, 1))[0]["commentary"] == "Uzak sürüm"

    with pytest.raises(ValueError, match="yalnız market-commentary"):
        scoped_remote.upsert("state:heartbeat", {"alive": True})
    with pytest.raises(ValueError, match="yalnız market-commentary"):
        scoped_remote.get_many(["state:karne_defteri"])


def test_daily_report_compares_prior_day_and_prior_week_and_rejects_fake_citation(tmp_path):
    repository = MarketCommentaryRepository(tmp_path)
    previous_day = {
        "report_id": "daily:2026-11-30",
        "date": "2026-11-30",
        "as_of": "2026-11-30T20:20:00+03:00",
        "commentary": "Önceki gün altın görünümü dengeliydi.",
        "snapshots": {},
    }
    previous_week = {
        "report_id": "weekly:2026-W48",
        "week_id": "2026-W48",
        "commentary": "Önceki hafta temkinli duruş korunmuştu.",
    }
    repository.save_daily(previous_day)
    repository.save_weekly(previous_week)

    daily_index = pd.date_range("2026-11-02", periods=30, freq="D", tz=ISTANBUL_TZ)
    hourly_index = pd.DatetimeIndex([_local(2026, 12, 1, 19), _local(2026, 12, 1, 20)])
    frames = {
        "XAUUSD": _ohlcv_frame(daily_index),
        "XAGUSD": _ohlcv_frame(daily_index, [25.0 + i * 0.1 for i in range(30)]),
        "XU100": pd.DataFrame(),
    }
    hourly = {
        "XAUUSD": _ohlcv_frame(hourly_index, [128.0, 129.0]),
        "XAGUSD": _ohlcv_frame(hourly_index, [28.0, 28.1]),
        "XU100": pd.DataFrame(),
    }
    commentary = (
        "## XAUUSD\nGünlük veri ölçülü. [N1]\n"
        "## XAGUSD\nGümüş verisi sınırlı.\n"
        "## XU100\nEndeks verisi bulunamadı.\n"
        "## DÜNDEN BUGÜNE\n30.11 raporundaki temkin korunuyor; önceki hafta da dikkate alındı.\n"
        "## İZLENECEKLER / RİSK\nYeni teyit beklenmeli."
    )
    router = _FakeRouter(commentary)
    as_of = _local(2026, 12, 1, 20, 20)
    outcome = generate_daily_commentary(
        frames,
        hourly,
        as_of=as_of,
        provider_info={"XAUUSD": _provider_info("XAUUSD"), "XAGUSD": _provider_info("XAGUSD")},
        repository=repository,
        router=router,
        searcher=_OneGoldNewsSearcher(),
        exa_api_key="fixture-key",
        clock=lambda: as_of,
    )

    assert outcome["ok"] is True
    report = outcome["report"]
    assert report["previous_report_date"] == "2026-11-30"
    assert report["weekly_context_week"] == "2026-W48"
    assert report["snapshots"]["XU100"]["status"] == "unavailable"
    assert report["snapshots"]["XAUUSD"]["last_completed_daily"]["timestamp"].startswith("2026-11-30")
    assert "Önceki gün altın görünümü" in router.prompts[0][0]
    assert "Önceki hafta temkinli duruş" in router.prompts[0][0]
    assert "publication_time_verified" in router.prompts[0][1]["system"]
    assert "fiyat/yön tahmini" in router.prompts[0][1]["system"]
    assert repository.load_daily("2026-12-01")["commentary"] == commentary

    fake_router = _FakeRouter(commentary.replace("[N1]", "[N999]"))
    rejected = generate_daily_commentary(
        frames,
        hourly,
        as_of=_local(2026, 12, 2, 20, 20),
        provider_info={"XAUUSD": _provider_info("XAUUSD"), "XAGUSD": _provider_info("XAGUSD")},
        repository=repository,
        router=fake_router,
        searcher=_OneGoldNewsSearcher(),
        exa_api_key="fixture-key",
        clock=lambda: _local(2026, 12, 2, 20, 20),
    )
    assert rejected["ok"] is False
    assert rejected["reason"] == "validation:unknown_citation"


def test_weekly_synthesis_carries_previous_week_and_cited_urls(tmp_path):
    repository = MarketCommentaryRepository(tmp_path)
    previous_week = {
        "report_id": "weekly:2026-W48",
        "week_id": "2026-W48",
        "commentary": "Önceki haftanın risk dengesi.",
    }
    repository.save_weekly(previous_week)
    source = {
        "source_id": "N1",
        "asset": "XAUUSD",
        "kind": "news",
        "title": "Güncel altın haberi",
        "url": "https://news.example.com/gold",
        "domain": "news.example.com",
        "snippet": "Kaynak özeti.",
        "published_at": "2026-11-30T10:00:00Z",
    }
    reports = [
        {
            "report_id": "daily:2026-11-30",
            "date": "2026-11-30",
            "commentary": "Pazartesi görünümü.",
            "snapshots": {},
            "news": {"status": "ok", "results": [source]},
        },
        {
            "report_id": "daily:2026-12-01",
            "date": "2026-12-01",
            "commentary": "Salı görünümü.",
            "snapshots": {},
            "news": {"status": "ok", "results": [source]},
        },
    ]
    text = (
        "## HAFTANIN ÖZETİ\nGünler arası değişim sınırlı. [D2026-11-30-N1]\n"
        "## XAUUSD\nKaynaklı görünüm.\n## XAGUSD\nVeri sınırlı.\n"
        "## XU100\nKAP açıklaması endeks geneline mal edilemez.\n"
        "## GELECEK HAFTA: İZLENECEKLER\nTakvim izlenecek.\n"
        "## RİSK / KARŞI KANIT\nÖnceki hafta ile karşı kanıt değerlendirildi."
    )
    router = _FakeRouter(text)
    outcome = generate_weekly_commentary(
        reports,
        week_id="2026-W49",
        previous_week=previous_week,
        as_of=_local(2026, 12, 4, 20, 20),
        repository=repository,
        router=router,
    )

    assert outcome["ok"] is True
    weekly = outcome["report"]
    assert weekly["daily_report_dates"] == ["2026-11-30", "2026-12-01"]
    assert weekly["previous_week_id"] == "2026-W48"
    assert weekly["source_refs"][0]["source_id"] == "D2026-11-30-N1"
    assert "Önceki haftanın risk dengesi" in router.prompts[0][0]
    assert "ileri fiyat/yön tahmini" in router.prompts[0][1]["system"]

    message = format_weekly_report_message(weekly)
    assert "https://news.example.com/gold" in message
    assert len(message) <= TELEGRAM_REPORT_LIMIT


def test_weekly_picker_does_not_call_current_partial_week_a_weekly_summary(tmp_path):
    repository = MarketCommentaryRepository(tmp_path)
    repository.save_daily(
        {
            "report_id": "daily:2026-11-30",
            "date": "2026-11-30",
            "as_of": "2026-11-30T20:20:00+03:00",
            "commentary": "Bu haftanın ilk günlük raporu.",
        }
    )
    router = _FakeRouter("Bu yanıt kullanılmamalı.")

    outcome = generate_latest_weekly_commentary(
        as_of=_local(2026, 12, 2, 20, 20),
        repository=repository,
        router=router,
    )

    assert outcome == {"ok": False, "reason": "no_daily_reports"}
    assert router.prompts == []


_COMMENTARY_CLOSE = config.MARKET_COMMENTARY_TIME
_FRIDAY_BEFORE_COMMENTARY_CLOSE = _local(
    2026, 12, 4, _COMMENTARY_CLOSE.hour, _COMMENTARY_CLOSE.minute
) - timedelta(minutes=1)
_FRIDAY_AT_COMMENTARY_CLOSE = _local(
    2026, 12, 4, _COMMENTARY_CLOSE.hour, _COMMENTARY_CLOSE.minute
)


@pytest.mark.parametrize(
    ("as_of", "expected_week"),
    [
        (_local(2026, 11, 30, 20, 30), "2026-W48"),  # Monday: prior week
        (_local(2026, 12, 3, 20, 30), "2026-W48"),  # Thursday: still partial
        (_FRIDAY_BEFORE_COMMENTARY_CLOSE, "2026-W48"),
        (_FRIDAY_AT_COMMENTARY_CLOSE, "2026-W49"),
        (_local(2026, 12, 5, 12), "2026-W49"),  # Saturday: Friday has completed W49
        (_local(2026, 12, 6, 12), "2026-W49"),  # Sunday: same completed trading week
        (_local(2026, 12, 7, 12), "2026-W49"),  # Monday: previous ISO week
        (
            _local(2027, 1, 1, _COMMENTARY_CLOSE.hour, _COMMENTARY_CLOSE.minute),
            "2026-W53",
        ),
        (_local(2027, 1, 2, 12), "2026-W53"),
        (_local(2027, 1, 4, 12), "2026-W53"),
    ],
)
def test_weekly_picker_uses_last_completed_trading_week_at_date_boundaries(
    tmp_path, as_of, expected_week
):
    repository = MarketCommentaryRepository(tmp_path)
    current_monday = as_of.date() - timedelta(days=as_of.date().weekday())
    first_day = current_monday - timedelta(days=7)
    cursor = first_day
    while cursor <= as_of.date():
        current_day_closed = (
            cursor < as_of.date()
            or (
                cursor == as_of.date()
                and cursor.weekday() < 5
                and as_of.time().replace(tzinfo=None) >= _COMMENTARY_CLOSE
            )
        )
        if cursor.weekday() < 5 and current_day_closed:
            repository.save_daily(
                {
                    "report_id": f"daily:{cursor.isoformat()}",
                    "date": cursor.isoformat(),
                    "as_of": f"{cursor.isoformat()}T20:20:00+03:00",
                    "commentary": f"Arşivlenmiş günlük görünüm: {cursor.isoformat()}.",
                    "snapshots": {},
                    "news": {"status": "empty", "results": []},
                }
            )
        cursor += timedelta(days=1)

    weekly_text = (
        "## HAFTANIN ÖZETİ\nHaftanın değişimi sınırlı.\n"
        "## XAUUSD\nAltın için kanıtlar karışık.\n"
        "## XAGUSD\nGümüş için veri sınırlı.\n"
        "## XU100\nEndeks için temkin korunuyor.\n"
        "## GELECEK HAFTA: İZLENECEKLER\nTakvim izlenecek.\n"
        "## RİSK / KARŞI KANIT\nYeni teyit beklenmeli."
    )
    outcome = generate_latest_weekly_commentary(
        as_of=as_of,
        repository=repository,
        router=_FakeRouter(weekly_text),
    )

    assert outcome["ok"] is True
    assert outcome["report"]["week_id"] == expected_week
    assert all(
        iso_week_id(date.fromisoformat(day)) == expected_week
        for day in outcome["report"]["daily_report_dates"]
    )
    # Mirrors /piyasa hafta's date-bounded archive lookup, including weekends.
    assert repository.latest_weekly(as_of=as_of.date())["week_id"] == expected_week


def test_daily_formatter_keeps_cited_source_urls_under_telegram_limit():
    sources = [
        {
            "source_id": f"N{i}",
            "title": f"Kaynak başlığı {i}",
            "domain": "news.example.com",
            "kind": "news",
            "topic": "geopolitics_energy" if i == 1 else "macro_rates_fx",
            "publication_time_verified": i != 1,
            "published_at": "2026-12-01T15:00:00Z",
            "url": f"https://news.example.com/story/{i}/" + ("x" * 150),
        }
        for i in range(1, 5)
    ]
    commentary = "\n".join(
        ["## XAUUSD", "## XAGUSD", "## XU100", "## DÜNDEN BUGÜNE", "## RİSK"]
    ) + "\n" + ("Görünüm ihtiyatlı. " * 100) + " " + " ".join(f"[N{i}]" for i in range(1, 5))
    report = {
        "date": "2026-12-01",
        "as_of": "2026-12-01T20:20:00+03:00",
        "commentary": commentary,
        "snapshots": {},
        "news": {
            "status": "ok",
            "retrieved_at": "2026-12-01T20:21:00+03:00",
            "results": sources,
        },
    }

    message = format_daily_report_message(report)
    assert len(message) <= TELEGRAM_REPORT_LIMIT
    for source in sources:
        assert source["url"] in message
    assert "jeopolitik · savaş/enerji" in message
    assert "yayın zamanı doğrulanamadı" in message


def test_collect_market_data_paces_custom_fetchers_and_uses_cache_fallback():
    class Pacer:
        def __init__(self):
            self.labels = []

        @contextmanager
        def request(self, label):
            self.labels.append(label)
            yield

    class Cache:
        def to_gunluk_dataframe(self, _symbol):
            return _ohlcv_frame(pd.DatetimeIndex([_local(2026, 11, 30)]))

        def to_dataframe(self, _symbol):
            return _ohlcv_frame(pd.DatetimeIndex([_local(2026, 12, 1, 19)]))

    pacer = Pacer()
    daily_frames, hourly_frames, sources = collect_market_data(
        Cache(),
        pacer=pacer,
        fetch_daily=lambda _symbol: None,
        fetch_hourly=lambda _symbol, period="5d": None,
    )

    assert len(pacer.labels) == 6
    assert set(daily_frames) == {"XAUUSD", "XAGUSD", "XU100"}
    assert all(frame is not None for frame in daily_frames.values())
    assert all(frame is not None for frame in hourly_frames.values())
    assert all(
        sources[symbol]["daily"]["provider"] == "cache"
        for symbol in ("XAUUSD", "XAGUSD", "XU100")
    )
    assert all(
        sources[symbol]["hourly"]["provider_symbol"] == "bilinmiyor"
        for symbol in ("XAUUSD", "XAGUSD", "XU100")
    )


def test_default_fetchers_forward_pacer_context_to_each_provider_candidate(monkeypatch):
    import data.fetch as fetch

    calls = []
    frame = pd.DataFrame()

    def fake_chain(stock, period, timeframe, **kwargs):
        calls.append((stock, period, timeframe, kwargs))
        return frame, False, ""

    marker = object()
    monkeypatch.setattr(fetch, "_veri_zinciri", fake_chain)
    assert fetch.fetch_yfinance_1d("XAUUSD", request_context=marker) is frame
    assert fetch.fetch_yfinance_1h("XAUUSD", request_context=marker) is frame
    assert [call[2] for call in calls] == ["1d", "1h"]
    assert all(call[3]["request_context"] is marker for call in calls)


def test_scheduled_cycle_can_deliver_archived_report_without_ai_or_exa(tmp_path, monkeypatch):
    import market_commentary.runtime as runtime
    import state.persistence as persistence

    repository = MarketCommentaryRepository(tmp_path)
    report = {
        "report_id": "daily:2026-12-01",
        "date": "2026-12-01",
        "as_of": "2026-12-01T20:25:00+03:00",
        "commentary": "Arşivlenmiş kaynaklı rapor.",
    }
    repository.save_daily(report)
    delivered = []
    monkeypatch.setattr(persistence, "gonderim_durumu_yukle", lambda: {})
    monkeypatch.setattr(
        runtime,
        "deliver_daily_report",
        lambda saved, notifier: (delivered.append((saved, notifier)) is None, ""),
    )
    notifier = SimpleNamespace(enabled=True)

    result = run_scheduled_commentary_cycle(
        as_of=_local(2026, 12, 1, 20, 30),
        repository=repository,
        notifier=notifier,
        ai_ready=False,
        exa_api_key="",
    )

    assert result["ok"] is True
    assert result["daily_delivered"] is True
    assert delivered == [(report, notifier)]
    assert result["daily_generation"] is None


def test_scheduled_cycle_does_not_send_pre_close_archive_as_daily_close(
    tmp_path, monkeypatch
):
    import market_commentary.runtime as runtime
    import state.persistence as persistence

    repository = MarketCommentaryRepository(tmp_path)
    target = _local(
        2026, 12, 1, _COMMENTARY_CLOSE.hour, _COMMENTARY_CLOSE.minute
    )
    early_report = {
        "report_id": "daily:2026-12-01",
        "date": "2026-12-01",
        "as_of": (target - timedelta(minutes=1)).isoformat(),
        "commentary": "Ön kapanış raporu.",
    }
    repository.save_daily(early_report)
    monkeypatch.setattr(persistence, "gonderim_durumu_yukle", lambda: {})
    delivered = []
    monkeypatch.setattr(
        runtime,
        "deliver_daily_report",
        lambda report, notifier: (delivered.append((report, notifier)) or True, ""),
    )

    result = run_scheduled_commentary_cycle(
        as_of=target + timedelta(minutes=10),
        repository=repository,
        notifier=SimpleNamespace(enabled=True),
        ai_ready=False,
        exa_api_key="",
    )

    assert result["daily_delivered"] is False
    assert delivered == []


def test_monday_scheduled_cycle_backfills_and_delivers_previous_week_offline(
    tmp_path, monkeypatch
):
    import ai_prompt.service as ai_service
    import state.persistence as persistence

    repository = MarketCommentaryRepository(tmp_path)
    for offset in range(5):
        report_day = date(2026, 11, 30) + timedelta(days=offset)
        repository.save_daily(
            {
                "report_id": f"daily:{report_day.isoformat()}",
                "date": report_day.isoformat(),
                "as_of": f"{report_day.isoformat()}T20:20:00+03:00",
                "commentary": f"Günlük görünüm {report_day.isoformat()}.",
                "snapshots": {},
                "news": {"status": "empty", "results": []},
            }
        )

    weekly_text = (
        "## HAFTANIN ÖZETİ\nHaftalık değişim dengeli.\n"
        "## XAUUSD\nAltın verisi karışık.\n"
        "## XAGUSD\nGümüş verisi sınırlı.\n"
        "## XU100\nEndeks için temkin korunuyor.\n"
        "## GELECEK HAFTA: İZLENECEKLER\nTakvim izlenecek.\n"
        "## RİSK / KARŞI KANIT\nEk teyit gerekli."
    )
    monkeypatch.setattr(ai_service, "get_shared_live_router", lambda: _FakeRouter(weekly_text))
    monkeypatch.setattr(persistence, "gonderim_durumu_yukle", lambda: {})
    monkeypatch.setattr(persistence, "gonderim_durumu_kaydet", lambda _state: True)
    delivered = []

    def send_text(text):
        delivered.append(text)
        return True

    result = run_scheduled_commentary_cycle(
        as_of=_local(2026, 12, 7, 20, 30),
        repository=repository,
        notifier=SimpleNamespace(enabled=True, send_text=send_text),
        ai_ready=True,
        exa_api_key="",  # no daily web search; weekly uses only archived daily reports
    )

    assert result["ok"] is True
    assert result["daily_generation"] is None
    assert result["weekly_generation"]["report"]["week_id"] == "2026-W49"
    assert result["weekly_delivered"] is True
    assert len(delivered) == 1
    assert "HAFTALIK PİYASA SENTEZİ · 2026-W49" in delivered[0]
    assert repository.load_weekly("2026-W49") is not None


def test_disabled_scheduled_cycle_does_not_read_repository(monkeypatch):
    monkeypatch.setattr(config, "MARKET_COMMENTARY_ENABLED", False)

    class ForbiddenRepository:
        def load_daily(self, _day):
            pytest.fail("disabled feature must return before archive reads")

    outcome = run_scheduled_commentary_cycle(
        as_of=_local(2026, 12, 1, 20, 30),
        repository=ForbiddenRepository(),
        notifier=SimpleNamespace(enabled=True),
        ai_ready=True,
        exa_api_key="fixture-key",
    )
    assert outcome == {"ok": False, "reason": "disabled"}


def test_repository_default_date_lookups_use_istanbul_clock(tmp_path, monkeypatch):
    import market_commentary.store as store

    zones = []

    class Clock:
        @staticmethod
        def now(tz):
            zones.append(tz)
            return _local(2026, 12, 1, 1)

    monkeypatch.setattr(store, "datetime", Clock)
    repository = store.MarketCommentaryRepository(tmp_path)

    assert repository.list_daily_reports(remote_lookback_days=1) == []
    assert repository.latest_daily() is None
    assert repository.latest_weekly() is None
    assert zones == [ISTANBUL_TZ, ISTANBUL_TZ, ISTANBUL_TZ]


def test_store_week_id_and_weekly_lookup_use_supplied_istanbul_date(tmp_path):
    repository = MarketCommentaryRepository(tmp_path)
    assert iso_week_id(date(2026, 11, 30)) == "2026-W49"
    repository.save_weekly({
        "week_id": "2026-W49",
        "report_id": "weekly:2026-W49",
        "as_of": "2026-12-04T20:30:00+03:00",
        "commentary": "Cuma raporu",
    })
    assert repository.latest_weekly(as_of=date(2026, 12, 1))["week_id"] == "2026-W49"
