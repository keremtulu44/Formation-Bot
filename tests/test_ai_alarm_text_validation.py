import pytest

from ai_prompt.alarm_validation import validate_alarm_text


@pytest.mark.parametrize(
    ("symbol", "direction", "price", "support", "classic_note"),
    [
        ("ALARK", "aşağı", "108,455", "105,20", "Klasik beklenti yukarı ↑;"),
        ("TAVHL", "down", "288,74", "281,50", "Klasik beklenti yukarı ↑;"),
    ],
)
def test_down_break_header_and_classic_expectation_can_coexist_with_proven_numbers(
    symbol, direction, price, support, classic_note
):
    text = (
        f"🤖 {symbol} · 2 saat · Yükselen Üçgen (Kırılım Teyitli ↓)\n"
        f"Kapanış {price}; {classic_note} gerçek tetik yönü aşağı. "
        f"{support} desteği event packet'inde kayıtlıdır."
    )
    issues = validate_alarm_text(
        direction=direction,
        text=text,
        numeric_sources={"timeframe": "2 saat", "close_price": price, "support_level": support},
    )

    assert issues == ()


def test_up_and_unknown_header_direction_are_checked_fail_closed():
    opposite = validate_alarm_text(
        direction="down",
        text="🤖 ALARK · Kırılım ↓↑\nYorum",
    )
    unknown_with_arrow = validate_alarm_text(
        direction=None,
        text="🤖 TAVHL · Formasyon ↑\nYorum",
    )
    unknown_without_arrow = validate_alarm_text(
        direction=None,
        text="🤖 TAVHL · Formasyon\nYön bilinmiyor.",
    )

    assert [issue.code for issue in opposite] == ["header_direction_mismatch"]
    assert [issue.code for issue in unknown_with_arrow] == ["header_direction_unverified"]
    assert unknown_without_arrow == ()


def test_unproven_numbers_are_reported_with_line_number_and_source_numbers_pass():
    text = "🤖 ALARK · 2 saat · Kırılım ↓\nKapanış 108,455; direnç 120,00."
    issues = validate_alarm_text(
        direction="down",
        text=text,
        numeric_sources={"timeframe": "2 saat", "close_price": "108.455"},
    )

    assert [(issue.code, issue.line) for issue in issues] == [("unproven_number", 2)]
    assert "120,00" in issues[0].detail


def test_empty_text_is_reported_and_validator_does_not_mutate_input():
    body = "🤖 TAVHL · Kırılım ↑"
    issues = validate_alarm_text(direction="up", text="  ", numeric_sources={"x": [1]})

    assert [issue.code for issue in issues] == ["empty_text"]
    assert body == "🤖 TAVHL · Kırılım ↑"
