"""v3 karar/kanıt/eşik çıktısı, 140 kelime tavanı ve TF kapanış sırası."""
import pytest

from ai_prompt import API_MAX_WORDS, parse_ai_response
from ai_prompt.api_messages import _build_system_prompt
from ai_prompt.budget import API_STANDARD_BUDGET, utf16_len
from ai_prompt.commentary import format_telegram_ai_body, validate_ai_commentary
from notification_delivery import DeliveryOutbox, _olay_zamani
from test_ai_live_integration import OVERLONG_AI_REPLY, VALID_AI_REPLY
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


