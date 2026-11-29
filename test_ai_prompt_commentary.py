"""İki başlıklı net AI bildirim biçimlendirme ve doğrulama testleri."""
import pytest

from ai_prompt import API_MAX_WORDS, format_ai_commentary, parse_ai_response, validate_ai_commentary


def test_plain_and_markdown_headings_are_normalized_without_rewriting_body():
    source = (
        "**Genel Tablo**\r\n"
        "4s Simetrik Üçgen yukarı kırıldı; 1s ve 2s yapı yukarı, 1g yapı aşağı geçişte.\r\n\r\n"
        "## Kritik Denge ve Seviyeler:\r\n"
        "410,75–423,50 +OB ilk destek; 410,75 altı 4s kapanış kırılımı geçersizleştirir."
    )
    assert format_ai_commentary(source) == (
        "🧭 Genel Tablo\n"
        "4s Simetrik Üçgen yukarı kırıldı; 1s ve 2s yapı yukarı, 1g yapı aşağı geçişte.\n\n"
        "📍 Kritik Denge ve Seviyeler\n"
        "410,75–423,50 +OB ilk destek; 410,75 altı 4s kapanış kırılımı geçersizleştirir."
    )


def test_formatted_text_is_idempotent():
    text = (
        "🧭 Genel Tablo\n"
        "4s yapı yukarı döndü; son mum hacmi ortalamanın üzerinde.\n\n"
        "📍 Kritik Denge ve Seviyeler\n"
        "390,00 Stabil destek ana zemin; 410,75 altı kapanış görünümü bozar."
    )
    assert format_ai_commentary(format_ai_commentary(text)) == text


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "başlangıç\nGenel Tablo\na\nKritik Denge ve Seviyeler\nb",
        "Kritik Denge ve Seviyeler\na\nGenel Tablo\nb",
        "Genel Tablo\nsadece tek bolum",
        "Genel Tablo\n\nKritik Denge ve Seviyeler\nb",
        "Genel Tablo\na\nGenel Tablo\na2\nKritik Denge ve Seviyeler\nb",
        "Genel Tablo: tek satirda govde\nKritik Denge ve Seviyeler\nb",
    ],
)
def test_malformed_output_is_not_silently_rewritten(bad):
    with pytest.raises(ValueError):
        format_ai_commentary(bad)


def test_body_is_not_markdown_stripped_or_financially_reinterpreted():
    text = "Genel Tablo\n**Dikkat:** 100,00\nKritik Denge ve Seviyeler\n95,00 altı kapanış"
    assert "**Dikkat:** 100,00" in format_ai_commentary(text)


def test_word_limit_literary_fluff_and_safety_guardrails():
    assert API_MAX_WORDS == 120

    # 95 kelimelik net, sıfır-edebiyat metin geçer ve uyarı üretmez
    crisp = (
        "🧭 Genel Tablo\n"
        + " ".join(["durum"] * 45)
        + "\n\n📍 Kritik Denge ve Seviyeler\n"
        + " ".join(["seviye"] * 40)
    )
    res_ok = validate_ai_commentary(crisp)
    assert res_ok["valid_structure"] is True
    assert res_ok["ok_for_telegram"] is True
    assert res_ok["warnings"] == []

    # 120 kelime sınırı geçer, 121 kelime fatal `cok_uzun` olur
    for total_words, expected_ok in ((120, True), (121, False)):
        # Başlıklar toplam 8 kelime ("🧭", "Genel", "Tablo", "📍", "Kritik", "Denge", "ve", "Seviyeler")
        body_words = total_words - 8
        candidate = (
            "🧭 Genel Tablo\n"
            + " ".join(["mum"] * (body_words - 5))
            + "\n\n📍 Kritik Denge ve Seviyeler\n"
            + " ".join(["destek"] * 5)
        )
        parsed = parse_ai_response(candidate)
        assert parsed["validation"]["word_count"] == total_words
        assert parsed["ok_for_telegram"] is expected_ok

    # Edebi dolgu dili uyarı olarak işaretlenir
    fluff = (
        "🧭 Genel Tablo\n"
        "4s kırılım ivmeyi destekliyor ancak 1g yapı tek yönlü iyimserliği dengeliyor; "
        "son mumda hacim düşük kaldı ve üst bölge ilk sınav alanı olarak öne çıkıyor.\n\n"
        "📍 Kritik Denge ve Seviyeler\n"
        "410,75 altı kapanış kırılım tezini bozar; altta 390,00 Stabil desteği ana zemin."
    )
    res_fluff = validate_ai_commentary(fluff)
    assert "edebi_dolgu_dili" in res_fluff["warnings"]
