"""Kapanış koşullarıyla ayrı, yerel ve değişmez takip kararları.

Yerel dosyanın sunucu yeniden başlatmalarında kalıcılığı dağıtım yapılandırmasına
bağlıdır. Bu modül otomatik yayın, AI hafızası veya Supabase yazması yapmaz.
"""
from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import sqlite3

import pandas as pd
from bist_calendar import SessionStatus, bist_session_for
from data import mum_kapanis_ani


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def validate_decision(card: dict) -> tuple[str, str]:
    """Şemayı ve sayıları doğrula; kanonik metin ile özetini üret."""
    if set(card) != {'id', 'as_of', 'symbols', 'text', 'conditions'}:
        raise ValueError('Karar şeması geçersiz')
    date.fromisoformat(card['as_of'])
    if (not isinstance(card['id'], str) or not card['id'] or len(card['id']) > 128
            or not isinstance(card['text'], str) or not card['text'].strip() or len(card['text']) > 3000
            or not isinstance(card['symbols'], list) or not card['symbols']
            or len(card['symbols']) != len(set(card['symbols']))):
        raise ValueError('Karar kimliği veya içeriği geçersiz')
    if not isinstance(card['conditions'], list) or not card['conditions'] or len(card['conditions']) > 8:
        raise ValueError('İzleme koşulları gerekli')
    for item in card['conditions']:
        if (not isinstance(item, dict) or set(item) != {'symbol', 'operator', 'level', 'anchor_close'}
                or item['symbol'] not in card['symbols'] or item['operator'] not in ('above', 'below')
                or isinstance(item['level'], bool) or not isinstance(item['level'], (int, float))
                or not math.isfinite(item['level']) or item['level'] <= 0
                or isinstance(item['anchor_close'], bool) or not isinstance(item['anchor_close'], (int, float))
                or not math.isfinite(item['anchor_close']) or item['anchor_close'] <= 0):
            raise ValueError('Koşul geçersiz')
    serialized = _canonical(card)
    digest = hashlib.sha256(serialized.encode()).hexdigest()
    return serialized, digest


def save_decision(path: Path, card: dict) -> str:
    """Aynı kimlik/aynı veri idempotent; farklı veri kesinlikle üzerine yazılmaz."""
    serialized, digest = validate_decision(card)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, content TEXT NOT NULL, digest TEXT NOT NULL)')
        db.execute('INSERT OR IGNORE INTO decisions (id,content,digest) VALUES (?,?,?)', (card['id'], serialized, digest))
        existing = db.execute('SELECT digest FROM decisions WHERE id=?', (card['id'],)).fetchone()
        if existing[0] != digest:
            raise ValueError('Aynı kimlikle farklı karar: orijinal korunuyor')
    return digest


def load_decision(path: Path, card_id: str) -> dict | None:
    if not Path(path).is_file():
        return None
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        row = db.execute('SELECT content,digest FROM decisions WHERE id=?', (card_id,)).fetchone()
    if not row:
        return None
    if hashlib.sha256(row[0].encode()).hexdigest() != row[1]:
        raise ValueError('Karar bütünlüğü bozulmuş')
    return json.loads(row[0])


def evaluate(card: dict, frames: dict[str, pd.DataFrame], *, through: date, now: datetime) -> dict:
    """Beş tam seans gerekir; kaynak barlarının tamamlanmışlığı ayrıca caller sorumluluğudur."""
    start = date.fromisoformat(card['as_of'])
    if through < start or through > start + timedelta(days=30):
        raise ValueError('Takip tarihi geçersiz')
    days=[]
    day=start
    while day < through and len(days) < 5:
        day += timedelta(days=1)
        status=bist_session_for(day).status
        if status is SessionStatus.UNKNOWN:
            return {'status':'calendar_unknown', 'conditions':[]}
        if status is SessionStatus.TRADING:
            days.append(day)
    if len(days) < 5:
        return {'status':'incomplete_horizon', 'conditions':[]}
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Şimdiki zaman saat dilimi içermeli')
    close_time = mum_kapanis_ani(pd.Timestamp(days[-1], tz='Europe/Istanbul'), '1d')
    if close_time is None or now < close_time:
        return {'status':'incomplete_horizon', 'conditions':[]}
    out=[]
    for cond in card['conditions']:
        frame = frames.get(cond['symbol'])
        if frame is None or not frame.index.is_unique or not set(days).issubset(frame.index):
            out.append({**cond, 'status':'missing_data'}); continue
        closes = pd.to_numeric(frame.loc[days, 'close'], errors='coerce')
        if not all(math.isfinite(x) and x > 0 for x in closes):
            out.append({**cond, 'status':'invalid_data'}); continue
        # Büyük ölçek kırılması, teyit edilmemiş kurumsal işlem olasılığı.
        if (abs(closes.iloc[0] / cond['anchor_close'] - 1) > .30
                or (closes.pct_change().abs().dropna() > .30).any()):
            out.append({**cond, 'status':'possible_corporate_action'}); continue
        matches = closes > cond['level'] if cond['operator'] == 'above' else closes < cond['level']
        out.append({**cond, 'status':'observed' if matches.any() else 'not_observed',
                    'first_date':str(matches[matches].index[0]) if matches.any() else None,
                    'last_close':float(closes.iloc[-1])})
    return {'status':'complete' if all(x['status'] in ('observed', 'not_observed') for x in out) else 'partial',
            'first_session':str(days[0]), 'last_session':str(days[-1]), 'conditions':out}
