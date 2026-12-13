"""Summary time parsing and diff presentation; no state, queue or worker ownership.

Dependencies are read from the calling module at call time for legacy patches.
"""
from __future__ import annotations


def _parse_summary_hours(_context):
    """SUMMARY_HOURS env'ini İstanbul saatine çevir (09:55,18:45)."""
    try:
        saatler = []
        for ham in _context._pkg.SUMMARY_HOURS.split(','):
            ham = ham.strip()
            if not ham:
                continue
            h, m = ham.split(':')
            saatler.append(_context.dt_time(int(h), int(m)))
        return saatler or [_context.dt_time(18, 45)]
    except (AttributeError, TypeError, ValueError, OverflowError):
        return [_context.dt_time(18, 45)]


def _parse_deferred_alert_digest_time(_context):
    """Kapanış özeti en erken son otomatik tarama sonrasına (18:45) ayarlanır."""
    try:
        h, m = _context._pkg.DEFERRED_ALERT_DIGEST_TIME.split(':')
        saat = _context.dt_time(int(h), int(m))
        if saat < _context.dt_time(18, 45):
            _context._pkg.logger.warning("DEFERRED_ALERT_DIGEST_TIME son taramadan önce; 18:45'e alındı")
            return _context.dt_time(18, 45)
        return saat
    except Exception:
        _context._pkg.logger.warning('DEFERRED_ALERT_DIGEST_TIME geçersiz; 18:45 kullanılacak')
        return _context.dt_time(18, 45)


def _parse_post_close_analysis_time(_context):
    """Gün sonu tam tarama saatini İstanbul yerel saati olarak çöz."""
    try:
        hour, minute = _context._pkg.POST_CLOSE_ANALYSIS_TIME.strip().split(':', 1)
        return _context.dt_time(int(hour), int(minute))
    except (AttributeError, TypeError, ValueError):
        _context._pkg.logger.warning('POST_CLOSE_ANALYSIS_TIME geçersiz; 20:00 kullanılacak')
        return _context.dt_time(20, 0)


def _format_post_close_diff_report(_context, new_event_keys, active_formations=None):
    """V2: 18:45 özeti sonrasında oluşan yeni teyit/geçersizleşmeler için kısa fark raporu."""
    keys = [str(k) for k in new_event_keys or [] if k]
    if not keys:
        return ''
    pattern_lookup = {}
    for item in active_formations or []:
        if not isinstance(item, dict):
            continue
        st = str(item.get('stock_name') or item.get('stock') or '').strip().upper()
        tf = str(item.get('timeframe') or '').strip().lower()
        pat = str(item.get('pattern_name') or '').strip()
        if st and tf and pat:
            pattern_lookup[st, tf] = pat
    satirlar = []
    gorulen = set()
    for raw_key in sorted(keys):
        parcalar = raw_key.split('|')
        if len(parcalar) < 4:
            continue
        stock, tf, ident, state_key = (parcalar[0], parcalar[1], parcalar[2], parcalar[3])
        dedup_k = (stock, tf, ident, state_key)
        if dedup_k in gorulen:
            continue
        gorulen.add(dedup_k)
        etiket = _context._pkg._POST_CLOSE_DIFF_LABELS.get(state_key, state_key)
        pat = pattern_lookup.get((stock, tf))
        orta = f' · {pat}' if pat else ''
        satirlar.append(f'• {stock} {tf}{orta} · {etiket}')
    if not satirlar:
        return ''
    return f'🌙 GÜN SONU ANALİZİ · 18:45 Sonrası Fark ({len(satirlar)} gelişme)\n' + '\n'.join(satirlar)
