"""Alarm AI düşüş nedenleri başarıyla karıştırılmamalı."""
from unittest.mock import Mock

import pandas as pd

import ai_prompt.service as service


def test_missing_input_records_reason(monkeypatch):
    monkeypatch.setattr(service.config, "ai_yorum_enabled", lambda: True)
    monkeypatch.setattr(service.config, "ai_yorum_dm_enabled", lambda: True)
    notes = []
    monkeypatch.setattr(service, "_note_alarm_outcome", notes.append)
    assert not service.enrich_alarm_with_ai({}, df_1h=None, router=object())
    assert notes == [{"reason": "insufficient_1h"}]


def test_format_failure_is_not_counted_as_success(monkeypatch):
    monkeypatch.setattr(service.config, "ai_yorum_enabled", lambda: True)
    monkeypatch.setattr(service.config, "ai_yorum_dm_enabled", lambda: True)
    monkeypatch.setattr(service, "generate_ai_commentary_for_frames", lambda *a, **k: {
        "ok": True, "visible_text": "bad"
    })
    monkeypatch.setattr(service, "format_ai_alarm_message", Mock(side_effect=ValueError("bad")))
    notes = []
    monkeypatch.setattr(service, "_note_alarm_outcome", notes.append)
    alert = {"stock_name": "BIMAS"}
    assert not service.enrich_alarm_with_ai(alert, df_1h=pd.DataFrame({"close": [1]}), router=object())
    assert alert["ai_yorum_durum"] == "format_error"
    assert notes == [{"reason": "format_error"}]
