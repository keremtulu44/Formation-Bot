"""Telegram AI sohbeti: DM kapısı, model callback'i ve tek mesaj üstünde akış."""
from __future__ import annotations

import time

from telegram_commands import (
    API_BASE,
    TelegramCommandListener,
    TelegramReply,
    TelegramStreamReply,
)

CHAT_ID = "1857000000"
BOT_TOKEN = "111:AAA"


class FakeResponse:
    status_code = 200

    def __init__(self, body=None):
        self.body = body or {"ok": True}

    def json(self):
        return self.body


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, json=None, timeout=None):
        payload = dict(json or {})
        self.calls.append((url, payload))
        if url.endswith("/sendMessage"):
            return FakeResponse({"ok": True, "result": {"message_id": 777}})
        return FakeResponse({"ok": True, "result": True})

    def for_method(self, method):
        suffix = f"/bot{BOT_TOKEN}/{method}"
        return [(url, payload) for url, payload in self.calls if url.endswith(suffix)]


def _message_update(update_id, text, *, chat_id=CHAT_ID, chat_type="private"):
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id,
            "date": int(time.time()),
            "chat": {"id": int(chat_id), "type": chat_type},
            "text": text,
        },
    }


def _callback_update(update_id, data, *, chat_id=CHAT_ID, user_id=CHAT_ID):
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cb-{update_id}",
            "from": {"id": int(user_id), "is_bot": False},
            "data": data,
            "message": {
                "message_id": 777,
                "date": int(time.time()),
                "chat": {"id": int(chat_id), "type": "private"},
            },
        },
    }


def test_stream_edits_the_same_telegram_message_and_redacts_api_secret(monkeypatch):
    monkeypatch.setenv("AI_WRAPPER_API_KEY", "never-show-this-secret")
    session = FakeSession()

    def stream(on_delta):
        on_delta("A" * 100)
        time.sleep(0.85)
        on_delta(" and final content")
        return "A" * 100 + " and final content never-show-this-secret"

    handler = lambda _arg: TelegramStreamReply("🤖 Sohbet · fleet", stream)
    listener = TelegramCommandListener(
        BOT_TOKEN, CHAT_ID, {"sohbet": handler}, session=session,
    )
    reply = listener.handle_update(_message_update(1, "/sohbet"))
    assert "Yanıt hazırlanıyor" in reply
    listener.wait_for_streams(timeout=3)

    sent = session.for_method("sendMessage")
    edits = session.for_method("editMessageText")
    assert len(sent) == 1
    assert len(edits) >= 2  # canlı ara güncelleme + son yanıt
    assert sent[0][1]["chat_id"] == CHAT_ID
    assert all(payload["chat_id"] == CHAT_ID and payload["message_id"] == 777
               for _, payload in edits)
    assert any("A" * 80 in payload["text"] for _, payload in edits)
    assert "never-show-this-secret" not in " ".join(payload["text"] for _, payload in edits)
    assert "final content" in edits[-1][1]["text"]


def test_dynamic_model_callback_edits_existing_message_and_is_owner_dm_only():
    session = FakeSession()

    class Handler:
        def __call__(self, _arg):
            return TelegramReply("models", {"inline_keyboard": []})

        def callback(self, data):
            return TelegramReply(f"selected {data}", {"inline_keyboard": []})

    listener = TelegramCommandListener(BOT_TOKEN, CHAT_ID, {"sohbet": Handler()}, session=session)
    result = listener.handle_update(_callback_update(2, "ai:model:1:0"))
    assert result == "selected ai:model:1:0"
    edits = session.for_method("editMessageText")
    assert len(edits) == 1
    assert edits[0][1]["message_id"] == 777
    assert edits[0][1]["text"] == result
    assert session.for_method("sendMessage") == []

    denied = FakeSession()
    listener = TelegramCommandListener(BOT_TOKEN, CHAT_ID, {"sohbet": Handler()}, session=denied)
    assert listener.handle_update(_callback_update(3, "ai:model:1:0", chat_id="9999999999",
                                                  user_id="9999999999")) is None
    assert denied.for_method("editMessageText") == []
    assert denied.for_method("sendMessage") == []


def test_unprefixed_text_only_reaches_active_chat_handler_in_owner_dm():
    session = FakeSession()
    received = []

    class Handler:
        def __call__(self, _arg):
            return "opened"

        def text_handler(self, text):
            received.append(text)
            return None

    listener = TelegramCommandListener(BOT_TOKEN, CHAT_ID, {"sohbet": Handler()}, session=session)
    # The handler decides whether the chat state is active; non-command text is
    # still routed only from the configured private owner DM.
    listener.handle_update(_message_update(4, "hello"))
    assert received == ["hello"]

    group = _message_update(5, "group hello", chat_id="-1001234567890", chat_type="supergroup")
    assert listener.handle_update(group) is None
    assert received == ["hello"]
