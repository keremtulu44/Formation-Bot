"""Alarm denetimi: v3 karar/kanıt/eşik çıktısı, 140 kelime tavanı ve TF kapanış sırası."""
import json

import pytest

from ai_prompt import API_MAX_WORDS, build_api_prompt, parse_ai_response, parse_alarm_ai_response
from ai_prompt.api_messages import _build_system_prompt
from ai_prompt.budget import API_STANDARD_BUDGET, utf16_len
from ai_prompt.commentary import format_telegram_ai_body, validate_ai_commentary
from ai_prompt.service import enrich_alarm_with_ai, format_ai_alarm_message
from notification_delivery import DeliveryOutbox, _olay_zamani
from test_ai_live_integration import (
    OVERLONG_AI_REPLY,
    VALID_AI_REPLY,
    VALID_ALARM_AI_REPLY,
    _load_bimas_1h_frame,
    _mock_router_wrapper_ok,
    _sample_alert_data,
)
from test_notification_delivery import _bar, alert, owner


def test_unified_system_prompt_enforces_decision_sections_zero_fluff_and_140_word_cap():
    for modality in ("text_only", "multimodal"):
        system = _build_system_prompt(modality, include_kap_rules=True)
        assert "🧭 KARAR" in system
        assert "📊 KANIT" in system
        assert "📌 Eşikler" in system
        assert "60–110 kelime" in system and "140" in system
        assert "SIFIR EDEBİYAT, SIFIR TEKRAR" in system
        assert "CHoCH" in system and "BOS" in system
        assert "<karar_verisi>" in system
        assert utf16_len(system) <= API_STANDARD_BUDGET.system_hard_max


def test_word_limit_does_not_slice_sentences_and_rejects_over_140_words():
    assert API_MAX_WORDS == 140
    assert parse_ai_response(VALID_AI_REPLY)["ok_for_telegram"]
    parsed = parse_ai_response(OVERLONG_AI_REPLY)
    assert not parsed["ok_for_telegram"]
    assert "cok_uzun" in parsed["validation"]["warnings"]
    assert parsed["visible_text"].endswith("olarak duruyor.")  # yarım cümle kesme yok


def test_blank_paragraphs_cannot_hide_words_or_unsafe_directives():
    text = (
        "KARAR\nilk paragraf\n\n"
        + "durum " * 140
        + "\n\nKANIT\n• ara madde\n\nEşikler\nhemen al"
    )
    checked = validate_ai_commentary(text, min_words=1, max_words=140)
    assert "cok_uzun" in checked["warnings"]
    assert "yasak_tavsiye_veya_kesin_tahmin" in checked["warnings"]
    assert not parse_ai_response(text)["ok_for_telegram"]


def test_enrichment_sends_human_direction_and_breakout_levels_in_trigger(monkeypatch):
    import ai_prompt.service as service

    bundles = []

    def capture(*args, **kwargs):
        bundle = build_api_prompt(*args, **kwargs)
        bundles.append(bundle)
        return bundle

    monkeypatch.setattr(service, "build_api_prompt", capture)
    payload = _sample_alert_data()
    assert enrich_alarm_with_ai(
        payload,
        df_1h=_load_bimas_1h_frame(),
        as_of="2026-09-25 18:05+03:00",
        router=_mock_router_wrapper_ok(VALID_ALARM_AI_REPLY),
    )
    assert bundles[0]["metadata"]["has_trigger"] is True
    assert bundles[0]["metadata"]["compact_context"] is True
    # Alarm paketi yalnızca tetik olayını ve ona göreli bağlamı taşır.
    assert bundles[0]["response_contract"] == "alarm_focus_v1"
    assert "Tetik: 4s" in bundles[0]["user"]
    assert "Kırılım teyitli" in bundles[0]["user"]
    assert "yön yukarı" in bundles[0]["user"]
    assert "Tetik TF kapanışı:" in bundles[0]["user"]
    assert "<alarm_olayi>" in bundles[0]["user"]
    assert "<karar_verisi>" not in bundles[0]["user"]


def test_alarm_commentary_over_100_words_is_rejected_without_truncation():
    overlong = (
        "🧠 BAĞLAM\n" + "olay " * 60
        + "\n\n⚠️ İZLENECEK\n" + "sınırlama " * 60
    )
    parsed = parse_alarm_ai_response(overlong)
    assert parsed["ok_for_telegram"] is False
    assert "cok_uzun" in parsed["validation"]["fatal_warnings"]

    payload = _sample_alert_data()
    assert enrich_alarm_with_ai(
        payload,
        df_1h=_load_bimas_1h_frame(),
        as_of="2026-09-25 18:05+03:00",
        router=_mock_router_wrapper_ok(overlong),
    ) is False
    assert "ai_yorum_mesaji" not in payload
    assert payload["ai_yorum_durum"] == "validation_failed"


@pytest.mark.parametrize("destination", ["dm", "public"])
@pytest.mark.parametrize("confirmation_open,confirmation_close", [("15:30", "16:30"), ("16:30", "17:30")])
def test_later_or_same_close_retest_not_blocked_by_earlier_open(
    tmp_path, destination, confirmation_open, confirmation_close,
):
    box = DeliveryOutbox(owner([]), tmp_path)
    confirmation = alert(tf="1h", identity="first", bar=_bar(box, saat=confirmation_open))
    confirmation["bar_kapanis"] = _bar(box, saat=confirmation_close)
    retest = alert(tf="4h", identity="second", state="RETEST_BASARILI",
                   bar=_bar(box, saat="13:30"))
    retest["bar_kapanis"] = _bar(box, saat="17:30")
    if destination == "dm":
        box.state["rows"].append({"data": confirmation, "created": box.now().isoformat()})
        duplicate = box.is_story_duplicate
    else:
        box.remember_public(confirmation)
        box = DeliveryOutbox(owner([]), tmp_path)
        assert box.state["public"][0]["data"]["bar_kapanis"] == confirmation["bar_kapanis"]
        duplicate = box.public_duplicate
    assert not duplicate(retest)
    retest["bar_time"] = _bar(box, saat="09:30")
    retest["bar_kapanis"] = _bar(box, saat="13:30")
    assert duplicate(retest)
    retest["bar_kapanis"] = _bar(box, saat=confirmation_close)
    retest["state"] = "KIRILIM_TEYITLI"
    assert duplicate(retest)


def test_event_time_uses_istanbul_day_and_legacy_fallback():
    assert _olay_zamani({"bar_kapanis": "2026-11-26T22:00:00Z"}).isoformat() == "2026-11-27T01:00:00+03:00"
    legacy = {"bar_time": "2026-11-27T13:30:00+03:00", "bar_kapanis": "bad"}
    assert _olay_zamani(legacy).hour == 13
    assert _olay_zamani({"timestamp": legacy["bar_time"]}).hour == 13


def test_telegram_ai_body_collapses_inner_blank_lines_and_rejects_missing_heading():
    text = (
        "**KARAR**\nKırılım aşağı.\n\n1g yapı yukarı geçişte.\n\n"
        "## Kanıt:\n288,25 üzeri kapanış görünümü geçersizleştirir.\n\n"
        "• Hacim normal.\n\n### Eşikler\n• 267,75 +OB ilk destek."
    )
    assert format_telegram_ai_body(text) == (
        "🧭 KARAR\nKırılım aşağı. 1g yapı yukarı geçişte.\n\n"
        "📊 KANIT\n• 288,25 üzeri kapanış görünümü geçersizleştirir.\n"
        "• Hacim normal.\n\n"
        "📌 Eşikler\n• 267,75 +OB ilk destek."
    )
    with pytest.raises(ValueError):
        format_telegram_ai_body("KARAR\nEksik ikinci başlık")


@pytest.mark.parametrize("tf,label", [("1h", "1 saat"), ("2h", "2 saat"), ("4h", "4 saat"), ("1d", "Günlük")])
def test_compact_alarm_is_readable_prose_for_dm_and_public(tf, label):
    from notifier.api import _ai_duzyazi_mesaji_mi, _metin_govdesi

    payload = _sample_alert_data()
    payload["timeframe"] = tf
    parsed = parse_ai_response(VALID_AI_REPLY)
    message = format_ai_alarm_message(payload, parsed["visible_text"])
    assert f"🤖 BIMAS · {label} ·" in message
    assert "Kapanış: 421,50 TL" in message
    assert payload["bar_metni"] in message
    assert message.count("🧭 KARAR") == message.count("📊 KANIT") == message.count("📌 Eşikler") == 1
    assert "423,50 altı" in message
    assert "AI_SONUC" not in message
    assert message.endswith("yatırım tavsiyesi değildir")
    assert _ai_duzyazi_mesaji_mi(message)
    assert _metin_govdesi(message) == message
