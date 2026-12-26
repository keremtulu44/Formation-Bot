# -*- coding: utf-8 -*-
"""Beklenti notu uzak aynası — dar yazıcı cephe.

Bot Supabase'i varsayılan olarak SALT OKUNUR açar (bkz. bot/app.py). Notlar ise
Render'ın geçici diskinde tutulur; deploy/uyku sonrası silinmemeleri için tek bir
anahtarın (`state:beklenti_notlari`) yazılması gerekir. Bu cephe aynı sözleşmeyi
`notification_delivery.DeliveryOnlyStore` gibi uygular: başka hiçbir anahtar
okunamaz/yazılamaz ve altındaki store salt okunursa yazım sessizce reddedilir.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, Optional

from state.paths import NOTLAR_SUPABASE_KEY
from config import shutdown_requested

logger = logging.getLogger(__name__)

ANAHTAR = NOTLAR_SUPABASE_KEY

_YAZICI: Optional["NotesOnlyStore"] = None
_KURULDU = False


class NotesOnlyStore:
    """Yalnız not anahtarını okuyan/yazan dar cephe."""

    def __init__(self, store: Any):
        self._store = store

    @property
    def writable(self) -> bool:
        return bool(getattr(self._store, "writable", False))

    def get_many(self, store_keys: Iterable[str]) -> Optional[Dict[str, Any]]:
        if shutdown_requested():
            return None
        anahtarlar = [k for k in (store_keys or []) if k == ANAHTAR]
        reddedilen = [k for k in (store_keys or []) if k != ANAHTAR]
        if reddedilen:
            logger.error("Not aynası izinsiz anahtar okumasını reddetti: %s", reddedilen)
        if not anahtarlar:
            return {}
        try:
            satirlar = self._store.get_many(anahtarlar)
        except Exception as exc:  # noqa: BLE001 - ağ hatası yerel notu bozmaz
            logger.debug("Not aynası okunamadı: %s", exc)
            return None
        return satirlar if isinstance(satirlar, dict) else None

    def upsert(self, store_key: str, payload: Any) -> bool:
        if shutdown_requested():
            return False
        if store_key != ANAHTAR:
            logger.error("Not aynası izinsiz anahtar yazımını reddetti: %s", store_key)
            return False
        if not self.writable:
            logger.debug("Not aynası salt okunur; yerel kayıt korundu")
            return False
        try:
            return bool(self._store.upsert(store_key, payload))
        except Exception as exc:  # noqa: BLE001 - ağ hatası yerel notu kaybettirmez
            logger.debug("Not aynası yazılamadı: %s", exc)
            return False


def not_yazici() -> Optional[NotesOnlyStore]:
    """Yazılabilir not aynası; ortamda Supabase yoksa None (bir kez denenir)."""
    global _YAZICI, _KURULDU
    if shutdown_requested():
        return None
    if not _KURULDU:
        _KURULDU = True
        try:
            from supabase_store import SupabaseStore

            ham = SupabaseStore.from_env(read_only=False)
            if ham is not None and getattr(ham, "writable", False):
                _YAZICI = NotesOnlyStore(ham)
        except Exception as exc:  # noqa: BLE001 - ayna kurulamazsa notlar yerelde kalır
            logger.debug("Not aynası kurulamadı: %s", exc)
    return _YAZICI


def sifirla() -> None:
    """Testler için önbelleği sıfırlar."""
    global _YAZICI, _KURULDU
    _YAZICI = None
    _KURULDU = False
