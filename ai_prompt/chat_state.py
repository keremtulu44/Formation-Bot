"""Telegram AI sohbetinin model seçimi ve sınırlı geçmiş durumu.

Durum yalnızca süreç belleğinde tutulur; gizli bilgi içermez. Kataloğu ilgili
istemci sağlar: ApiWrapper için public sanal alias'lar yereldir; eski chat
uyumluluğunda katalog `/models` ucundan gelebilir. Bu modül sağlayıcı hesabı
veya model listesi seçmez.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence


MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
MAX_HISTORY_MESSAGES = 20  # en fazla 10 tam tur


@dataclass(frozen=True, slots=True)
class AIModelOption:
    id: str
    label: str

    @classmethod
    def from_api(cls, item: Mapping[str, Any]) -> "AIModelOption | None":
        model_id = str(item.get("id") or "").strip()
        if not MODEL_ID_RE.fullmatch(model_id):
            return None
        label = str(item.get("name") or item.get("display_name") or model_id).strip()
        # Telegram buton metni kısa kalsın; gerçek id durum metninde de gösterilir.
        if len(label) > 60:
            label = label[:57].rstrip() + "…"
        return cls(id=model_id, label=label or model_id)


@dataclass(slots=True)
class AIConversation:
    active: bool = False
    history: list[dict[str, str]] = field(default_factory=list)
    lock: threading.RLock = field(default_factory=threading.RLock)


class AIChatState:
    """Model kataloğu/seçimi ve sohbet başına sınırlı konuşma geçmişi."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._models: tuple[AIModelOption, ...] = ()
        self._models_revision = 0
        self._selected_model: str | None = None
        self._conversations: dict[str, AIConversation] = {}

    @staticmethod
    def validate_model_id(model_id: Any) -> str:
        candidate = str(model_id or "").strip()
        if not MODEL_ID_RE.fullmatch(candidate):
            raise ValueError("Model kimliği geçersiz; yalnız harf, rakam, nokta, iki nokta, tire ve alt çizgi kullanılabilir.")
        return candidate

    def set_models(self, models: Sequence[AIModelOption]) -> tuple[AIModelOption, ...]:
        clean = tuple(model for model in models if isinstance(model, AIModelOption))
        with self._lock:
            if clean != self._models:
                self._models_revision += 1
            self._models = clean
            # Yalnız ilk keşifte varsayılanı seç. Kullanıcının alias seçimi dahil
            # açık tercihini katalog yenilenince sessizce değiştirme.
            if self._selected_model is None and clean:
                self._selected_model = clean[0].id
            return self._models

    def models(self) -> tuple[AIModelOption, ...]:
        with self._lock:
            return self._models

    def models_revision(self) -> int:
        with self._lock:
            return self._models_revision

    def model_at(self, index: int, revision: int) -> AIModelOption:
        with self._lock:
            if int(revision) != self._models_revision:
                raise ValueError("Model listesi yenilendi; /sohbet ile güncel listeyi açın.")
            if not 0 <= int(index) < len(self._models):
                raise ValueError("Model seçimi geçersiz; /sohbet ile listeyi yenileyin.")
            return self._models[int(index)]

    def selected_model(self) -> str | None:
        with self._lock:
            return self._selected_model

    def select_model(self, model_id: Any, *, require_catalog: bool = False) -> str:
        candidate = self.validate_model_id(model_id)
        with self._lock:
            if require_catalog and candidate not in {model.id for model in self._models}:
                raise ValueError("Bu model mevcut model listesinde bulunmuyor; listeyi yenileyin.")
            self._selected_model = candidate
        return candidate

    def conversation(self, chat_id: Any) -> AIConversation:
        key = str(chat_id or "").strip()
        if not key:
            raise ValueError("Sohbet kimliği boş olamaz")
        with self._lock:
            return self._conversations.setdefault(key, AIConversation())

    def start(self, chat_id: Any) -> None:
        self.conversation(chat_id).active = True

    def stop(self, chat_id: Any) -> None:
        self.conversation(chat_id).active = False

    def is_active(self, chat_id: Any) -> bool:
        return self.conversation(chat_id).active

    def clear_history(self, chat_id: Any) -> None:
        conversation = self.conversation(chat_id)
        with conversation.lock:
            conversation.history.clear()

    def messages_for_turn(
        self,
        chat_id: Any,
        user_text: str,
        *,
        system: str,
    ) -> list[dict[str, str]]:
        conversation = self.conversation(chat_id)
        with conversation.lock:
            return ([{"role": "system", "content": str(system)}]
                    + [dict(message) for message in conversation.history]
                    + [{"role": "user", "content": str(user_text)}])

    def commit_turn(self, chat_id: Any, user_text: str, assistant_text: str) -> None:
        conversation = self.conversation(chat_id)
        with conversation.lock:
            conversation.history.extend((
                {"role": "user", "content": str(user_text)},
                {"role": "assistant", "content": str(assistant_text)},
            ))
            if len(conversation.history) > MAX_HISTORY_MESSAGES:
                conversation.history[:] = conversation.history[-MAX_HISTORY_MESSAGES:]

    def reset(self) -> None:
        """Test/administration hook: bütün süreç içi seçim ve sohbetleri boşaltır."""
        with self._lock:
            self._models = ()
            self._models_revision = 0
            self._selected_model = None
            self._conversations.clear()
