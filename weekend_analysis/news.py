"""ApiWrapper web modelinden BIST gündemi için doğrulanmamış adaylar.

Dış metinler güvenilmezdir; tarih/URL biçimini denetlemek, sayfanın veya
arama işleminin gerçekten var olduğunu doğrulamaz. KAP şirket eşlemesi yapılmaz.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import config
from ai_prompt.client import _clean_env_value
from market_commentary.news import WEB_PROVIDER, ApiWrapperWebClient, _normalize_result

logger = logging.getLogger(__name__)

QUERY = 'Borsa İstanbul BIST Türkiye piyasaları gündem ekonomi düzenleme fon soruşturma faiz haberleri'


def search_bist_news(as_of: datetime, *, wrapper_api_key: str | None = None,
                     wrapper_base_url: str | None = None, searcher: Any = None,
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
    base = {'provider': WEB_PROVIDER, 'as_of': cutoff.isoformat(), 'retrieved_at': clock.isoformat(),
            'results': [], 'status': 'unavailable', 'search_verified': False}
    # Bugün üretilmiş yanıtlar eski kesit için tarihsel kanıt sayılamaz.
    if cutoff > clock or clock - cutoff > timedelta(days=7):
        return {**base, 'status': 'historical_search_not_verified'}
    key = _clean_env_value(config.AI_WRAPPER_API_KEY if wrapper_api_key is None else wrapper_api_key)
    if searcher is None and not key:
        return {**base, 'status': 'not_configured'}
    own = searcher is None
    try:
        if own:
            searcher = ApiWrapperWebClient(key, base_url=wrapper_base_url)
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
            if not normalized or not normalized['publication_time_in_range'] or normalized['url'] in seen:
                continue
            seen.add(normalized['url'])
            normalized['source_id'] = f'N{len(results)+1}'
            normalized['snippet'] = normalized['snippet'][:350]
            results.append(normalized)
            if len(results) == 4:
                break
        # Even a parseable in-range date does not make this verified evidence.
        return {**base, 'status': 'unverified' if results else 'unverified_empty', 'results': results}
    except Exception:  # noqa: BLE001 - provider errors may contain credentials
        return {**base, 'status': 'search_failed'}
    finally:
        if own and searcher is not None:
            try:
                searcher.close()
            except Exception as exc:  # noqa: BLE001 - cleanup should not erase the result
                logger.debug("ApiWrapper web istemcisi kapatılamadı (%s)", type(exc).__name__)
