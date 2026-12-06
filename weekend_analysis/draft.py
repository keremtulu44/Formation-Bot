"""AI destekli araştırma taslağı; doğrulama ve insan incelemesi olmadan yayınlanmaz."""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime

import pandas as pd
from data import mum_kapanis_ani

from market_commentary.news import _host, _parse_published
from typing import Any

from research.hafta_sonu_karsilastirma import SYSTEM, build_prompt

HEADINGS = ('TEKNİK', 'İTİRAZ', 'GÜNDEM', 'İZLEME')
_CITATION = re.compile(r'\[((?:N|K)\d+)\]')


def generate_draft(packet: dict, news: dict, *, kap: dict | None = None, router: Any = None) -> dict:
    """Kayıt, gönderim veya geçmiş AI bağlamı kullanmaz; hata sessizce yayınlanmaz."""
    if packet.get('schema') != 'weekend-comparison-research-v1':
        raise ValueError('Bilinmeyen kanıt paketi')
    if news.get('status') not in {'available', 'not_configured', 'search_failed',
                                  'invalid_response', 'no_verified_results', 'unverified', 'unverified_empty',
                                  'historical_search_not_verified'}:
        raise ValueError('Bilinmeyen haber durumu')
    payload = copy.deepcopy(packet)
    close_cutoff = mum_kapanis_ani(pd.Timestamp(packet['as_of'], tz='Europe/Istanbul'), '1d')
    if close_cutoff is None:
        raise ValueError('Karar kapanışı bulunamadı')
    context_cutoff = datetime.fromisoformat(packet['analysis_as_of']) if packet.get('analysis_as_of') else close_cutoff
    if context_cutoff.tzinfo is None or context_cutoff < close_cutoff:
        raise ValueError('Analiz zamanı geçersiz')
    # Web çıktısı yalnız adaydır; URL/tarih biçimi gerçek kaynağı doğrulamaz.
    selected = [{**source, 'publication_time_verified': False, 'content_verified': False}
                for source in (news.get('results') or []) if isinstance(source, dict)]
    if news['status'] not in {'available', 'unverified'} and selected:
        raise ValueError('Erişilemeyen haberde kaynak olamaz')
    if len(selected) > 4:
        raise ValueError('Haber sınırı aşıldı')
    if news['status'] in {'available', 'unverified'}:
        try:
            news_cutoff = datetime.fromisoformat(news['as_of'])
            if news_cutoff.tzinfo is None or news_cutoff > context_cutoff or not selected:
                raise ValueError('Haber kesiti karar zamanına uygun değil')
            for index, source in enumerate(selected, 1):
                published = _parse_published(source.get('published_at'))
                if (source.get('source_id') != f'N{index}' or not _host(source.get('url', ''))
                        or published is None or published > news_cutoff):
                    raise ValueError('Haber kaynağı doğrulanamadı')
        except (KeyError, TypeError) as exc:
            raise ValueError('Haber kaynağı eksik') from exc
    payload['news'] = {'status': news['status'], 'results': selected, 'search_verified': False}
    kap = kap if kap is not None else {'status': 'not_searched', 'results': []}
    if kap.get('status') not in {'not_searched', 'disabled', 'unavailable', 'partial', 'available'}:
        raise ValueError('Bilinmeyen KAP durumu')
    kap_rows = kap.get('results') or []
    if len(kap_rows) > 2 or (kap['status'] in {'not_searched', 'disabled', 'unavailable'} and kap_rows):
        raise ValueError('KAP sonuçları geçersiz')
    stock_symbols = {stock['symbol'] for stock in packet['stocks']}
    kap_sources = []
    for row in kap_rows:
        if row.get('symbol') not in stock_symbols or row.get('status') not in {'available','no_archive_match'}:
            raise ValueError('KAP hisse eşleşmesi geçersiz')
        if row['status'] == 'available':
            published = _parse_published(row.get('published_at'))
            host = _host(row.get('url', ''))
            if (not published or published > context_cutoff or not host
                    or not (host == 'kap.org.tr' or host.endswith('.kap.org.tr'))):
                raise ValueError('KAP zamanı veya kaynağı geçersiz')
            kap_sources.append({**row, 'source_id': f'K{len(kap_sources)+1}'})
    payload['kap'] = {'status': kap['status'], 'results': kap_rows, 'sources': kap_sources}
    try:
        base_prompt = build_prompt(payload)
    except ValueError:
        return {'ok': False, 'reason': 'input_too_long'}
    prompt = base_prompt + ('\n\nBaşlıklar: TEKNİK, İTİRAZ, GÜNDEM, İZLEME. '
              'Haber/KAP kullanırsan yalnız verilen [N1] veya [K1] kaynak kimliğini belirt. '
              'Fiyatlar seans kapanışı, haber/KAP ise analiz zamanı kesitindedir; tarih farkını belirt. '
              'Web adayları ve aramanın gerçekleşmesi doğrulanmamıştır; bunları kesin haber gibi yazma. '
              'Haber erişimi yoksa GÜNDEM bölümünde açıkça belirt. Sayı ve rakam yazma; '
              'fiyatlar ve izleme seviyeleri kodla eklenecek. [N1]/[K1] hariç rakam kullanma. '
              'Maksimum 1200 karakter.')
    if len(prompt) + len(SYSTEM) > 7500:
        return {'ok': False, 'reason': 'input_too_long'}
    if router is None:
        from ai_prompt.service import get_shared_live_router
        router = get_shared_live_router()
    if not getattr(router, 'providers', ()):
        return {'ok': False, 'reason': 'no_ai_provider'}
    try:
        result = router.ask(prompt, system=SYSTEM, task_model='deep',
                            max_wall_seconds_per_provider=420.0, max_total_seconds=420.0)
    except Exception:  # noqa: BLE001 - provider errors may contain secrets
        return {'ok': False, 'reason': 'ai_request_failed'}
    text = getattr(result, 'text', None)
    if not getattr(result, 'ok', False) or not isinstance(text, str) or not text.strip():
        return {'ok': False, 'reason': 'ai_provider_failed'}
    text = text.strip()
    all_sources = [*selected, *kap_sources]
    known = {str(row.get('source_id')) for row in all_sources}
    cited = set(_CITATION.findall(text))
    if (len(text) > 1200 or any(h not in text.upper() for h in HEADINGS)
            or cited - known or re.search(r'\d', _CITATION.sub('', text))):
        return {'ok': False, 'reason': 'invalid_draft'}
    facts = ['\nKANIT (kodla oluşturuldu):']
    for stock in packet['stocks']:
        facts.append(f"{stock['symbol']}: kapanış {stock['close']:.2f} TL · "
                     f"beş seans %{stock['return_5_pct']:.2f} · hacim {stock['volume_ratio_vs_prior_20']:.2f} kat")
    for row in packet.get('watch_plan', []):
        comparison = 'üstünde' if row['operator'] == 'above' else 'altında'
        level = f"{row['level']:.4f}".rstrip('0').rstrip('.')
        basis = {'observed_prior_ob':'geçmiş OB sınırı', 'prior_20_session_range':'önceki 20 seans sınırı',
                 'decision_close_reference':'karar kapanışı'}.get(row.get('basis', {}).get('type'), 'belirtilmeyen referans')
        facts.append(f"{row['symbol']}: {level} TL {comparison} günlük kapanış ({basis})")
    if selected:
        facts.append('Web adayları, aramanın gerçekleşmesi ve yayın tarihleri bağımsız doğrulanmadı.')
    else:
        facts.append('Genel haber araştırması kullanılamadı veya kaynak adayı bulunamadı.')
    if kap['status'] != 'available':
        facts.append('KAP bağlamı eksik veya kullanılamadı.')
    text += '\n' + '\n'.join(facts)
    return {'ok': True, 'text': text, 'provider': getattr(result, 'provider', None),
            'model': getattr(result, 'model', None), 'news_status': news['status'],
            'sources': [{'source_id': s['source_id'], 'url': s['url'],
                         'published_at': s['published_at']} for s in all_sources if s['source_id'] in cited],
            'review_required': True, 'delivered': False}
