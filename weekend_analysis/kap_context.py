"""İlgili şirketler için mevcut KAP arşivinden kesit zamanlı salt okunur bağlam."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re

from kap.runtime import alarm_kap_baglami_oku, kap_arsiv_yolu
from market_commentary.news import _host, _parse_published


def collect_kap(symbols: list[str], *, as_of: datetime, archive: Path | None = None,
                enabled: bool = False) -> dict:
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError('Saat dilimli KAP kesiti gerekli')
    if len(symbols) != 2 or len(set(symbols)) != 2 or any(not re.fullmatch(r'[A-Z0-9]{2,12}', s) for s in symbols):
        raise ValueError('İki geçerli sembol gerekli')
    if not enabled:
        return {'status':'disabled','results':[]}
    path = Path(archive) if archive is not None else kap_arsiv_yolu()
    if not path.is_file():
        return {'status':'unavailable','results':[]}
    results=[]; failed=False
    for symbol in symbols:
        try:
            answer = alarm_kap_baglami_oku(symbol, as_of, arsiv_yolu=path, max_age_gun=7, force=True)
            if not isinstance(answer, dict):
                failed=True; continue
            if answer.get('durum') != 'var':
                # Arşivde yok, tüm KAP'ta yok demek değildir.
                results.append({'symbol':symbol,'status':'no_archive_match'}); continue
            context=answer['baglam']
            published=_parse_published(context.get('yayin_zamani'))
            url=context.get('kaynak','')
            host=_host(url)
            if not published or published > as_of or not host or not (host=='kap.org.tr' or host.endswith('.kap.org.tr')):
                failed=True; continue
            results.append({'symbol':symbol,'status':'available','published_at':published.isoformat(),
                            'url':url,'title':str(context.get('konu',''))[:100],
                            'snippet':str(context.get('olay',''))[:350]})
        except Exception:  # noqa: BLE001 - dış servis ve arşiv arızası gizli ayrıntı taşır
            failed=True
    return {'status':'partial' if failed else 'available','results':results}
