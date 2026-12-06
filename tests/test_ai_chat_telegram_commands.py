"""`/sohbet` handler: live catalog, selected state, aliases and chat mode."""
from __future__ import annotations

from types import SimpleNamespace

import ai_prompt
from ai_prompt import AIModelOption
from telegram_commands import TelegramReply, TelegramStreamReply


CHAT_ID = "1857000000"


def test_sohbet_loads_catalog_selects_model_and_routes_unprefixed_text(monkeypatch):
    from bot.commands import TELEGRAM_KOMUTLARI
    import main as main_mod

    monkeypatch.setattr(main_mod, "_notifier_ref", SimpleNamespace(chat_id=CHAT_ID))
    models = (AIModelOption("fleet", "Fleet"),)
    state = {"active": False, "selected": None, "cleared": False}
    refreshes = []

    def get_models(*, force_refresh=False):
        refreshes.append(force_refresh)
        if state["selected"] is None:
            state["selected"] = models[0].id
        return models

    def start(chat_id):
        assert chat_id == CHAT_ID
        refreshes.append("start_refresh")
        state["active"] = True
        if state["selected"] is None:
            state["selected"] = models[0].id
        return models

    def select(model_id, *, require_catalog=False):
        state["selected"] = model_id
        return model_id

    def select_index(index, revision):
        assert (index, revision) == (0, 7)
        state["selected"] = models[index].id
        return state["selected"]

    def chat_active(chat_id):
        return chat_id == CHAT_ID and state["active"]

    def run_turn(chat_id, text, *, on_delta=None):
        assert chat_id == CHAT_ID
        assert text == "Serbest mesaj"
        if on_delta:
            on_delta("Yanıt")
        return SimpleNamespace(ok=True, text="Yanıt")

    monkeypatch.setattr(ai_prompt, "get_ai_chat_models", get_models)
    monkeypatch.setattr(ai_prompt, "start_ai_chat", start)
    monkeypatch.setattr(ai_prompt, "selected_ai_chat_model", lambda: state["selected"])
    monkeypatch.setattr(ai_prompt, "ai_chat_model_revision", lambda: 7)
    monkeypatch.setattr(ai_prompt, "select_ai_chat_model", select)
    monkeypatch.setattr(ai_prompt, "select_ai_chat_model_index", select_index)
    monkeypatch.setattr(ai_prompt, "ai_chat_is_active", chat_active)
    monkeypatch.setattr(ai_prompt, "run_ai_chat_turn", run_turn)
    monkeypatch.setattr(ai_prompt, "clear_ai_chat_history", lambda _chat: state.update(cleared=True))
    monkeypatch.setattr(ai_prompt, "stop_ai_chat", lambda _chat: state.update(active=False))

    command = TELEGRAM_KOMUTLARI["sohbet"]
    opened = command("")
    assert isinstance(opened, TelegramReply)
    assert state["active"] is True
    assert state["selected"] == "fleet"
    assert "/models: fleet" in opened.text
    buttons = [button for row in opened.reply_markup["inline_keyboard"] for button in row]
    assert {button["callback_data"] for button in buttons} >= {"ai:model:7:0", "ai:refresh", "ai:close"}
    assert refreshes == ["start_refresh"]

    selected = command.callback("ai:model:7:0")
    assert isinstance(selected, TelegramReply)
    assert "Model seçildi: fleet" in selected.text

    # Servis alias'ı model listesine sabitlenmeden seçilebilir; sonraki payload'a
    # aynı seçilmiş id'nin gitmesi run_ai_chat_turn sorumluluğudur.
    command("model max")
    assert state["selected"] == "max"
    stream = command.text_handler("Serbest mesaj")
    assert isinstance(stream, TelegramStreamReply)
    pieces = []
    assert stream.stream(pieces.append) == "Yanıt"
    assert pieces == ["Yanıt"]
