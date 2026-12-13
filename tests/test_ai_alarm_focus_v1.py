from __future__ import annotations

from ai_prompt.api_messages import build_api_prompt
from ai_prompt.commentary import format_alarm_commentary, parse_alarm_ai_response
from scripts.diagnostics.alarm_senaryolari import SENARYOLAR, build_senaryo


CONCISE_REPLY = """🧠 BAĞLAM
Kısa zaman dilimindeki tetik destek buluyor; daha uzun yapı henüz aynı yöne dönmedi. Bu nedenle olay, geniş trend değişiminden çok yerel bir hareket olabilir.

⚠️ İZLENECEK
Ana zaman diliminde kapanış teyidi oluşmadan üst yapının değiştiği varsayılmamalı."""


def test_alarm_response_accepts_plain_prose_with_only_required_sections():
    parsed = parse_alarm_ai_response(CONCISE_REPLY, allowed_levels=[30.0], close_values=[29.5])

    assert parsed["ok_for_telegram"] is True
    assert parsed["validation"]["warnings"] == []
    assert parsed["visible_text"].startswith("🧠 BAĞLAM\n")
    assert "⚠️ İZLENECEK" in parsed["visible_text"]


def test_alarm_response_can_include_verified_kap_section_and_canonicalizes_headings():
    raw = (
        "Başlamadan\n"
        + CONCISE_REPLY.replace("🧠 BAĞLAM", "# Bağlam")
        .replace("⚠️ İZLENECEK", "## Risk")
        + "\n\n🏢 KAP / MALİ\nDoğrulanmış sözleşme bildirimi mevcut; açıklanan ciro oranı kâr gerçekleşmesi değildir."
    )
    # Prose must start at the first heading; removing a prefix keeps the parser strict.
    raw = raw.removeprefix("Başlamadan\n")
    parsed = parse_alarm_ai_response(
        raw, allowed_levels=[30.0], close_values=[29.5], allow_kap_section=True,
    )

    assert parsed["ok_for_telegram"] is True
    assert "🧠 BAĞLAM" in parsed["visible_text"]
    assert "⚠️ İZLENECEK" in parsed["visible_text"]
    assert "🏢 KAP / MALİ" in parsed["visible_text"]
    assert format_alarm_commentary(parsed["visible_text"]) == parsed["visible_text"]

    unverified_kap = parse_alarm_ai_response(raw, allowed_levels=[30.0], close_values=[29.5])
    assert unverified_kap["ok_for_telegram"] is False
    assert "dogrulanmamis_kap_bolumu" in unverified_kap["validation"]["fatal_warnings"]


def test_alarm_response_rejects_unstructured_and_unproven_prices():
    unstructured = parse_alarm_ai_response("Grafik yukarı görünüyor.")
    fabricated = parse_alarm_ai_response(
        CONCISE_REPLY + "\nDirenç 234,56 üzerinde kapanış bekleniyor.",
        allowed_levels=[30.0],
        close_values=[29.5],
    )

    assert unstructured["ok_for_telegram"] is False
    assert "gecersiz_yapi" in unstructured["validation"]["fatal_warnings"]
    assert fabricated["ok_for_telegram"] is False
    assert "uydurulmus_seviye" in fabricated["validation"]["fatal_warnings"]


def test_alarm_prompt_is_event_focused_and_does_not_send_chart_replay_dump():
    sample = build_senaryo(SENARYOLAR[0])
    bundle = build_api_prompt(
        sample["packet"],
        trigger=sample["trigger"],
        alarm_focus=True,
        compact_context=True,
    )

    assert bundle["response_contract"] == "alarm_focus_v1"
    assert bundle["expected_sections"] == ("🧠 BAĞLAM", "⚠️ İZLENECEK", "🏢 KAP / MALİ")
    assert bundle["metadata"]["alarm_focus"] is True
    assert bundle["user_size"] < 2_000
    assert "<alarm_olayi>" in bundle["user"]
    assert "<grafikler>" not in bundle["user"]
    assert "<replay" not in bundle["user"]
    assert "<mtf_ozet>" not in bundle["user"]
    assert "RVOL her TF'te" in bundle["system"]
    assert "yön listesini başka sözcüklerle tekrarlama" in bundle["system"]


def test_alarm_prompt_sends_verified_kap_context_but_does_not_claim_unavailable_financials():
    sample = build_senaryo(SENARYOLAR[0])
    kap = {
        "hisse": sample["packet"]["symbol"],
        "durum": "var",
        "baglam": {
            "konu": "satis_sozlesmesi",
            "olay": "Şirket yeni bir tedarik sözleşmesi imzaladı.",
            "yayin_zamani": sample["packet"]["as_of"],
            "seans_durumu": "seans_ici",
            "onemi": "Bedelin son 12 aylık ciroya oranı %11,4; bu bir kâr tahmini değildir.",
        },
    }
    bundle = build_api_prompt(
        sample["packet"], trigger=sample["trigger"], alarm_focus=True,
        compact_context=True, kap_context=kap,
    )

    assert '<ek_baglam ad="kap_baglam">' in bundle["user"]
    assert "%11,4" in bundle["user"]
    assert "🏢 KAP / MALİ başlığı" in bundle["system"]
    assert "gerçek satır kalemleri yoksa mali sağlık yorumu uydurma" in bundle["system"]


def test_alarm_response_accepts_dot_decimal_allowed_price_and_rejects_thousands_ambiguity():
    text = """🧠 BAĞLAM
Dört saatlik kırılım kısa yapı ile uyumlu görünüyor; bu durum ana tetik yönünü destekliyor. Üst zaman diliminde belirgin terslik görünmüyor.

⚠️ İZLENECEK
Kapanış teyidi zayıflarsa hareketin kapsamı sınırlı kalabilir. Günlük veri belirlenemediği için ek kanıt gerekli."""
    ok = parse_alarm_ai_response(text, allowed_levels=[31.80], close_values=[31.50])
    assert ok["ok_for_telegram"] is True

    # Nokta-ondalık izinli fiyat yanlışlıkla "uydurulmuş" sayılmamalı.
    with_dot = parse_alarm_ai_response(
        text.replace("Günlük veri belirlenemediği için ek kanıt gerekli.", "Seviye 31.80 üzeri tutarsa bağlam korunur."),
        allowed_levels=[31.80],
        close_values=[31.50],
    )
    assert with_dot["ok_for_telegram"] is True
    assert not any(w.startswith("uydurulmus_seviye") for w in with_dot["validation"]["warnings"])

    # Binlik biçiminde yazılmış uydurma değer kabul edilmemeli.
    fabricated = parse_alarm_ai_response(
        text.replace("Günlük veri belirlenemediği için ek kanıt gerekli.", "Seviye 3180 üzeri tutarsa bağlam korunur."),
        allowed_levels=[31.80],
        close_values=[31.50],
    )
    assert fabricated["ok_for_telegram"] is False
    assert "uydurulmus_seviye" in fabricated["validation"]["fatal_warnings"]


def test_alarm_response_rejects_dash_bullet_list():
    text = """🧠 BAĞLAM
Dört saatlik kırılım kısa yapı ile uyumlu görünüyor.
- üst zaman dilimi destekliyor

⚠️ İZLENECEK
Kapanış teyidi zayıflarsa hareketin kapsamı sınırlı kalabilir. Günlük veri belirlenemediği için ek kanıt gerekli."""
    parsed = parse_alarm_ai_response(text, allowed_levels=[31.80], close_values=[31.50])
    assert parsed["ok_for_telegram"] is False
    assert "liste_bicimi" in parsed["validation"]["fatal_warnings"]
