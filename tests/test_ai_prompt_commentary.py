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


# ── ⚖️ En Güçlü İtiraz (isteğe bağlı üçüncü bölüm, en fazla 2 cümle) ────────

_IKI_BASLIK = (
    "🧭 Genel Tablo\n"
    "4s Simetrik Üçgen yukarı kırıldı; 1s ve 2s yapı yukarı, 1g yapı aşağı geçişte. "
    "Son mum hacmi ortalamanın 1,3 katı.\n\n"
    "📍 Kritik Denge ve Seviyeler\n"
    "410,75–423,50 +OB ilk destek; 410,75 altı 4s kapanış kırılımı geçersizleştirir."
)


def _itirazli(itiraz: str) -> str:
    return f"{_IKI_BASLIK}\n\n⚖️ En Güçlü İtiraz\n{itiraz}"


def test_iki_baslikli_yanit_degismez():
    sonuc = validate_ai_commentary(_IKI_BASLIK)
    assert sonuc["valid_structure"] is True
    assert sonuc["ok_for_telegram"] is True
    assert sonuc["warnings"] == []
    assert sonuc["formatted"] == _IKI_BASLIK


def test_itiraz_iki_cumleyle_kabul_edilir():
    itiraz = "Kırılım hacimle gelmedi (1,0x). Üstel OB bölgesi 39,10'da; hedefin çoğu ilk dirençte."
    sonuc = validate_ai_commentary(_itirazli(itiraz))
    assert sonuc["ok_for_telegram"] is True
    assert sonuc["warnings"] == []
    assert sonuc["formatted"].endswith(f"⚖️ En Güçlü İtiraz\n{itiraz}")
    # Başlık takma adları da kanonik başlığa çekilir.
    takma = validate_ai_commentary(_IKI_BASLIK + "\n\n**İtiraz**\n" + itiraz)
    assert "⚖️ En Güçlü İtiraz" in takma["formatted"]


def test_itiraz_uc_cumleye_uzarsa_ikiye_kisaltilir():
    itiraz = "Hacim teyidi yok. Yapı henüz dönmedi. Stabil direnç 39,10'da."
    sonuc = validate_ai_commentary(_itirazli(itiraz))
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_kisaltildi" in sonuc["warnings"]
    govde = sonuc["formatted"].split("⚖️ En Güçlü İtiraz\n", 1)[1]
    assert govde == "Hacim teyidi yok. Yapı henüz dönmedi."


def test_ondalik_ve_kisaltma_cumle_bolmez():
    itiraz = "Kırılım 1.5x hacimle geldi ama OB 39,10'da. Yapı 4s'te henüz dönmedi."
    sonuc = validate_ai_commentary(_itirazli(itiraz))
    assert "itiraz_kisaltildi" not in sonuc["warnings"]
    assert sonuc["formatted"].endswith(itiraz)


def test_itiraz_kelime_sinirini_asarsa_bolum_dusurulur():
    itiraz = " ".join(["gerekçe"] * 20) + ". " + " ".join(["ayrıntı"] * 20) + "."
    sonuc = validate_ai_commentary(_itirazli(itiraz))
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_atildi" in sonuc["warnings"]
    assert "⚖️" not in sonuc["formatted"]
    assert sonuc["formatted"] == _IKI_BASLIK


def test_toplam_kelime_siniri_asilirsa_once_itiraz_duser():
    uzun = _IKI_BASLIK + "\n\n⚖️ En Güçlü İtiraz\nHacim teyidi yok. Yapı henüz dönmedi."
    # İki ana bölüm 120 kelimeyi tek başına aşmıyor, itirazla birlikte aşıyor.
    sonuc = validate_ai_commentary(uzun, max_words=len(uzun.split()) - 3)
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_atildi" in sonuc["warnings"]
    assert sonuc["formatted"] == _IKI_BASLIK
    # Ana metin tek başına sınırı aşıyorsa eski kural: düz karta düş.
    olumcul = validate_ai_commentary(uzun, max_words=10)
    assert olumcul["ok_for_telegram"] is False
    assert "cok_uzun" in olumcul["fatal_warnings"]


def test_itiraz_kapaliysa_bolum_dusurulur():
    sonuc = validate_ai_commentary(_itirazli("Hacim teyidi yok. Yapı henüz dönmedi."), itiraz_izinli=False)
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_atildi" in sonuc["warnings"]
    assert sonuc["formatted"] == _IKI_BASLIK
    ayristir = parse_ai_response(_itirazli("Hacim teyidi yok. Yapı henüz dönmedi."), itiraz_izinli=False)
    assert "⚖️" not in ayristir["visible_text"]


def test_itiraz_sonda_olmazsa_yapi_gecersiz():
    for kotu in (
        "⚖️ En Güçlü İtiraz\nHacim yok.\n\n" + _IKI_BASLIK,
        _IKI_BASLIK.split("\n\n")[0] + "\n\n⚖️ En Güçlü İtiraz\nHacim yok.\n\n📍 Kritik Denge ve Seviyeler\n410,75 altı kapanış.",
    ):
        with pytest.raises(ValueError):
            format_ai_commentary(kotu)


def test_itiraz_bolumu_bos_olamaz():
    with pytest.raises(ValueError):
        format_ai_commentary(_IKI_BASLIK + "\n\n⚖️ En Güçlü İtiraz\n")


def test_sistem_istemi_itiraz_bayragini_izler():
    from ai_prompt.api_messages import ITIRAZ_INSTRUCTION, _build_system_prompt

    acik = _build_system_prompt("text_only", include_itiraz=True)
    kapali = _build_system_prompt("text_only", include_itiraz=False)
    assert ITIRAZ_INSTRUCTION in acik
    assert "⚖️ En Güçlü İtiraz" in acik
    assert "En fazla 2 cümle" in acik
    assert "⚖️" not in kapali
    # Eski istem birebir korunur.
    assert "Şu iki başlığı sırayla" in kapali


def test_config_varsayilani_ve_servis_baglantisi():
    import inspect

    import config
    from ai_prompt import service

    assert config.AI_ITIRAZ is True
    kaynak = inspect.getsource(service._generate_ai_commentary_for_packet)
    assert "include_itiraz=bool(getattr(config, \"AI_ITIRAZ\", True))" in kaynak
    assert "itiraz_izinli=bool(getattr(config, \"AI_ITIRAZ\", True))" in kaynak
