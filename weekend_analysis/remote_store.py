"""Yalnız hafta sonu kararlarına dar yetkili, insert-only Supabase adaptörü.

SupabaseStore'un salt-okunur kısıtını aşmaz. Kullanıcı opt-in olmadan örneklenmez.
Güvenilir sonuç için INSERT sonrası uzak veri okunup özet eşleşmesi doğrulanır.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from weekend_analysis.followup import validate_decision

TABLE='weekend_decisions'


def _key(card_id: str) -> str:
    if not isinstance(card_id, str) or not card_id or len(card_id)>128:
        raise ValueError('Geçersiz karar kimliği')
    return hashlib.sha256(card_id.encode('utf-8')).hexdigest()


class WeekendDecisionStore:
    def __init__(self, store: Any):
        self._store=store

    def read(self, card_id: str) -> dict | None:
        response=self._store.request_table(TABLE,'GET',params={'select':'id,content,digest',
                                             'id':f'eq.{_key(card_id)}','limit':1})
        if response is None:
            raise OSError('Uzak karar okunamadı')
        try:
            rows=response.json()
            if not isinstance(rows,list) or len(rows)>1:
                raise ValueError('Uzak cevap geçersiz')
            if not rows:
                return None
            card=rows[0]['content']
            _, digest=validate_decision(card)
            if rows[0]['id'] != _key(card_id) or card['id'] != card_id or rows[0]['digest'] != digest:
                raise ValueError('Uzak karar bütünlüğü bozuk')
            return card
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError('Uzak cevap geçersiz') from exc

    def insert(self, card: dict) -> str:
        if not getattr(self._store,'writable',False):
            raise PermissionError('Uzak karar yazımı kapalı')
        _, digest=validate_decision(card)
        # INSERT ON CONFLICT DO NOTHING: benzer kimlikle veri asla güncellenmez.
        response=self._store.request_table(TABLE,'POST',params={'on_conflict':'id'},
                    headers={'Prefer':'resolution=ignore-duplicates,return=minimal'},
                    json={'id':_key(card['id']),'content':card,'digest':digest})
        if response is None:
            # Ağ/5xx sırasında sunucu yazmış olabilir; doğrulanana kadar başarılı sayma.
            raise OSError('Uzak yazım doğrulanamadı')
        saved=self.read(card['id'])
        if saved is None:
            raise OSError('Uzak yazım okunarak doğrulanamadı')
        _, saved_digest=validate_decision(saved)
        if saved_digest != digest:
            raise ValueError('Aynı kimlikle farklı karar zaten mevcut')
        return digest
