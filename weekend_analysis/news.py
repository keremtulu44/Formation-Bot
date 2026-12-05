"""Exa genel BIST gündemi: saat sınırı ve kaynak doğrulamalı araştırma.

Sonuç içerikleri güvenilmeyen dış metindir. Bu modül KAP şirket eşlemesi yapmaz.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from market_commentary.news import ExaSearchClient, _normalize_result

QUERY = 'Borsa İstanbul BIST Türkiye piyasaları gündem ekonomi düzenleme fon soruşturma faiz haberleri'


def search_bist_news(as_of: datetime, *, api_key: str = '', searcher: Any = None,
                     now: datetime | None = None, max_age_days: int = 30) -> dict:
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError('Kesit saat dilimi içermeli')
    if not 1 <= max_age_days <= 90:
        raise ValueError('Haber aralığı 1–90 gün olmalı')
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None or clock.utcoffset() is None:
        raise ValueError('Şimdiki zaman saat dilimi içermeli')
    cutoff = as_of.astimezone(timezone.utc)
    clock = clock.astimezone(timezone.utc)
    base = {'provider': 'exa', 'as_of': cutoff.isoformat(), 'retrieved_at': clock.isoformat(),
            'results': [], 'status': 'unavailable'}
    # Bugün aranmış sayfaların geçmiş içeriği o tarih için doğrulanamaz.
    if cutoff > clock or clock - cutoff > timedelta(days=7):
        return {**base, 'status': 'historical_search_not_verified'}
    if searcher is None and not str(api_key).strip():
        return {**base, 'status': 'not_configured'}
    own = searcher is None
    try:
        if own:
            searcher = ExaSearchClient(api_key)
        oldest = cutoff - timedelta(days=max_age_days)
        rows = searcher.search(QUERY, max_results=6, category='news',
                               start_published_date=oldest.isoformat(),
                               end_published_date=cutoff.isoformat())
        if not isinstance(rows, list):
            return {**base, 'status': 'invalid_response'}
        seen, results = set(), []
        for item in rows:
            if not isinstance(item, dict):
                continue
            normalized = _normalize_result(item, {'asset':'BIST','kind':'news','topic':'general','query':QUERY},
                                           cutoff_utc=cutoff, oldest_utc=oldest,
                                           retrieved_at=clock.isoformat())
            if not normalized or not normalized['publication_time_verified'] or normalized['url'] in seen:
                continue
            seen.add(normalized['url'])
            normalized['source_id'] = f'N{len(results)+1}'
            # Limit prompt size, preserve source URL and publication time.
            normalized['snippet'] = normalized['snippet'][:350]
            results.append(normalized)
            if len(results) == 4:
                break
        return {**base, 'status': 'available' if results else 'no_verified_results', 'results': results}
    except Exception:  # noqa: BLE001 - no provider errors or secrets leak into report
        return {**base, 'status': 'search_failed'}
    finally:
        if own and searcher is not None:
            searcher.close()
