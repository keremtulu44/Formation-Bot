"""v3 "karar → kanıt → eşik" AI bildirim biçimlendirme ve doğrulama testleri.

Sözleşme (2026-12-09):
  🧭 KARAR (zorunlu) / 📊 KANIT (zorunlu) / ⚖️ İTİRAZ (koşullu) / 📌 Eşikler (zorunlu)

Bu testler üç şeyi kilitler:
  1. Yapı: başlıklar sırayla, boş bölüm yok, eski başlıklar kanonik ada çekilir.
  2. Üslup: kelime aralığı, tablo/yatırım uyarısı/edebi dolgu/tekrar yasakları.
  3. **Eşik kaynağı**: modelin uydurduğu fiyat seviyesi ölümcül hatadır
     (`uydurulmus_seviye`) — seviye uydurma artık sessizce geçemez.
"""
import pytest

from ai_prompt import (
    API_MAX_WORDS,
    API_MIN_WORDS,
    API_TARGET_MAX_WORDS,
    API_TARGET_MIN_WORDS,
    format_ai_commentary,
    parse_ai_response,
    validate_ai_commentary,
)

_IKI_BOLUM = (
    "🧭 KARAR\n"
    "410,75 üst bandı kırıldı ↑, kapanış 412,30 ile bandın üstünde; hacim de kırılımı\n"
    "destekliyor, bu yüzden kırılım teyitli sayılıyor.\n\n"
    "📊 KANIT\n"
    "• Yapı: 1s ve 2s yukarı yönlü, 1g yapı kontrol edilemedi.\n"
    "• Hacim: 4s RVOL 2,05× — kırılım hacimle geldi, teyit güçlü.\n"
    "• Bölge: kapanış +OB 400,00–408,00 üstünde kaldı; bölge destek işlevinde.\n\n"
    "📌 Eşikler\n"
    "• Bozulma: 4s kapanış 410,75 altı — kırılım geçersizleşir, banda dönüş başlar."
)


def _itirazli(metin: str = "Hacim teyidi yok. Yapı henüz dönmedi.") -> str:
    bas, kanit, esik = _IKI_BOLUM.split("\n\n")
    return f"{bas}\n\n{kanit}\n\n⚖️ İTİRAZ\n{metin}\n\n{esik}"


# ── yapı ────────────────────────────────────────────────────────────────────

def test_plain_and_markdown_headings_are_normalized_without_rewriting_body():
    source = (
        "**KARAR**\r\n"
        "4s Simetrik Üçgen yukarı kırıldı; 1s ve 2s yapı yukarı, 1g yapı aşağı geçişte.\r\n\r\n"
        "## Kanıt:\r\n"
        "410,75–423,50 +OB ilk destek.\r\n\r\n"
        "### Eşikler\r\n"
        "410,75 altı 4s kapanış kırılımı geçersizleştirir."
    )
    assert format_ai_commentary(source) == (
        "🧭 KARAR\n"
        "4s Simetrik Üçgen yukarı kırıldı; 1s ve 2s yapı yukarı, 1g yapı aşağı geçişte.\n\n"
        "📊 KANIT\n"
        "410,75–423,50 +OB ilk destek.\n\n"
        "📌 Eşikler\n"
        "410,75 altı 4s kapanış kırılımı geçersizleştirir."
    )


def test_legacy_headings_are_pulled_to_canonical_names():
    """Sağlayıcı eski rehberi hatırlarsa kart yine de tek biçime gelir."""
    legacy = (
        "🧭 Genel Tablo\n"
        "4s yapı yukarı döndü.\n\n"
        "📍 Kritik Denge ve Seviyeler\n"
        "390,00 Stabil destek ana zemin."
    )
    sonuc = format_ai_commentary(legacy)
    assert sonuc == (
        "🧭 KARAR\n4s yapı yukarı döndü.\n\n📌 Eşikler\n390,00 Stabil destek ana zemin."
    )


def test_formatted_text_is_idempotent():
    assert format_ai_commentary(format_ai_commentary(_IKI_BOLUM)) == _IKI_BOLUM


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "başlangıç\nKARAR\na\nKANIT\nb\nEşikler\nc",
        "Eşikler\nc\nKARAR\na\nKANIT\nb",
        "KARAR\nsadece tek bolum",
        "KARAR\n\nKANIT\nb\nEşikler\nc",
        "KARAR\na\nKARAR\na2\nKANIT\nb\nEşikler\nc",
        "KARAR: govde ayni satirda\nKANIT\nb\nEşikler\nc",
        # İtiraz, KANIT ile Eşikler arasında olmalı; sonda olmaz.
        "KARAR\na\nKANIT\nb\nEşikler\nc\n⚖️ İTİRAZ\nd",
    ],
)
def test_malformed_output_is_not_silently_rewritten(bad):
    with pytest.raises(ValueError):
        format_ai_commentary(bad)


def test_body_is_not_markdown_stripped_or_financially_reinterpreted():
    text = "KARAR\n**Dikkat:** 100,00\nKANIT\n95,00 altı kapanış\nEşikler\n• 90,00"
    assert "**Dikkat:** 100,00" in format_ai_commentary(text)


def test_bos_bolum_govdesi_reddedilir():
    with pytest.raises(ValueError):
        format_ai_commentary(_IKI_BOLUM + "\n\n⚖️ İTİRAZ\n")


# ── uzunluk ve üslup ────────────────────────────────────────────────────────

def test_word_limits():
    assert (API_MIN_WORDS, API_TARGET_MIN_WORDS, API_TARGET_MAX_WORDS, API_MAX_WORDS) == (
        25, 60, 110, 140
    )


def test_crisp_text_passes_without_warnings():
    res = validate_ai_commentary(_IKI_BOLUM)
    assert res["valid_structure"] is True
    assert res["ok_for_telegram"] is True
    assert res["warnings"] == []
    assert API_TARGET_MIN_WORDS <= res["word_count"] <= API_TARGET_MAX_WORDS


def test_140_kelime_kesin_ust_sinir():
    """Sınır 140: 140 kabul, 141 ölümcül `cok_uzun`."""
    bas = "🧭 KARAR\n" + " ".join(["mum"] * 20)
    kanit = "📊 KANIT\n• " + " ".join(["hacim"] * 20)
    esik = "📌 Eşikler\n• " + " ".join(["destek"] * 20)
    cand = f"{bas}\n\n{kanit}\n\n{esik}"
    toplam = len(cand.split())
    for target, beklenen in ((140, True), (141, False)):
        dolgu = " ".join(["seviye"] * (target - toplam))
        metin = f"{bas}\n\n{kanit} {dolgu}\n\n{esik}" if dolgu else cand
        parsed = parse_ai_response(metin)
        assert parsed["validation"]["word_count"] == target
        assert parsed["ok_for_telegram"] is beklenen


def test_edebi_dolgu_dili_uyari_uretir():
    fluff = (
        "🧭 KARAR\n"
        "4s kırılım ivmeyi destekliyor ancak 1g yapı tek yönlü iyimserliği dengeliyor.\n\n"
        "📊 KANIT\n"
        "• Son mumda hacim düşük kaldı ve üst bölge ilk sınav alanı olarak öne çıkıyor.\n\n"
        "📌 Eşikler\n"
        "• 410,75 altı kapanış kırılım tezini bozar."
    )
    assert "edebi_dolgu_dili" in validate_ai_commentary(fluff)["warnings"]


def test_yasak_kaliplar_olumcul():
    tablo = _IKI_BOLUM.replace("• Hacim", "| TF | RVOL |\n| 4s | 2,05 |\n• Hacim")
    assert "tablo_iceriyor" in validate_ai_commentary(tablo)["fatal_warnings"]
    uyari = _IKI_BOLUM + " Yatırım tavsiyesi değildir."
    assert "genel_yatirim_uyarisi" in validate_ai_commentary(uyari)["warnings"]
    kesin = _IKI_BOLUM.replace("kırılım teyitli", "kesinlikle yükselecek")
    assert "yasak_tavsiye_veya_kesin_tahmin" in validate_ai_commentary(kesin)["fatal_warnings"]
    ham = _IKI_BOLUM.replace("kırılım teyitli", "KIRILIM_TEYITLI")
    assert "ic_jargon_veya_ham_enum" in validate_ai_commentary(ham)["fatal_warnings"]


def test_ayni_tf_etiketi_ikiden_fazla_tekrarlanamaz():
    tekrar = (
        "🧭 KARAR\n1s yukarı, 1s teyitli, 1s hacimli.\n\n"
        "📊 KANIT\n• Yapı: 1s ve 4s yukarı.\n\n"
        "📌 Eşikler\n• Bozulma: 4s kapanış 410,75 altı."
    )
    assert "tekrar_etiketi" in validate_ai_commentary(tekrar)["warnings"]
    # Eşik satırındaki TF etiketi tekrar sayılmaz (farklı bilgi taşır).
    temiz = (
        "🧭 KARAR\n1s ve 2s yukarı; 4s kırılım teyitli.\n\n"
        "📊 KANIT\n• Hacim: 1s 2,05×."
    )
    assert "tekrar_etiketi" not in validate_ai_commentary(temiz)["warnings"]


# ── eşik kaynağı: uydurulmuş seviye ─────────────────────────────────────────

def test_veri_disindaki_seviye_olumcul_uyari_uretir():
    metin = _IKI_BOLUM.replace("410,75 altı", "405,10 altı")
    res = validate_ai_commentary(metin, allowed_levels=[410.75, 400.0, 408.0, 412.3])
    assert res["ok_for_telegram"] is False
    assert "uydurulmus_seviye" in res["fatal_warnings"]
    # Ayrıntı tanılama için tutulur, kullanıcıya gösterilmez.
    assert any(w.startswith("uydurulmus_seviye:") for w in res["warnings"])


def test_izinli_seviyeler_ve_kapanis_gecer():
    res = validate_ai_commentary(
        _IKI_BOLUM, allowed_levels=[410.75, 400.0, 408.0, 412.3]
    )
    assert res["ok_for_telegram"] is True
    assert "uydurulmus_seviye" not in res["warnings"]


def test_kapanis_fiyati_izinli_sayilir():
    metin = _IKI_BOLUM.replace("kapanış 412,30", "kapanış 409,91")
    # 409,91 yalnız kapanış olarak verilirse yazılabilir.
    res = validate_ai_commentary(
        metin, allowed_levels=[410.75, 400.0, 408.0], close_values=[409.91]
    )
    assert res["ok_for_telegram"] is True


def test_yuzde_ve_carpan_fiyat_sayilmaz():
    metin = _IKI_BOLUM.replace("• Hacim: 4s 2,05×", "• Hacim: 4s 2,05× (%7,0 artış)")
    res = validate_ai_commentary(metin, allowed_levels=[410.75, 400.0, 408.0, 412.3])
    assert "uydurulmus_seviye" not in res["warnings"]


def test_esnek_kabulde_bile_uydurulmus_seviye_gecmez():
    metin = _IKI_BOLUM.replace("410,75 altı", "405,10 altı")
    parsed = parse_ai_response(
        metin, allowed_levels=[410.75, 400.0, 408.0, 412.3], accept_unstructured=True
    )
    assert parsed["ok_for_telegram"] is False


# ── ⚖️ İTİRAZ ───────────────────────────────────────────────────────────────

def test_itirazli_yanit_degismez():
    metin = _itirazli()
    sonuc = validate_ai_commentary(metin)
    assert sonuc["valid_structure"] is True
    assert sonuc["ok_for_telegram"] is True
    assert sonuc["warnings"] == []
    assert sonuc["formatted"] == metin


def test_itiraz_takma_adi_kanonik_basliga_cekilir():
    takma = _itirazli().replace("⚖️ İTİRAZ", "⚖️ En Güçlü İtiraz")
    assert "⚖️ İTİRAZ" in validate_ai_commentary(takma)["formatted"]


def test_itiraz_uc_cumleye_uzarsa_ikiye_kisaltilir():
    sonuc = validate_ai_commentary(
        _itirazli("Hacim teyidi yok. Yapı henüz dönmedi. Stabil direnç 39,10'da.")
    )
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_kisaltildi" in sonuc["warnings"]
    govde = sonuc["formatted"].split("⚖️ İTİRAZ\n", 1)[1].split("\n\n")[0]
    assert govde == "Hacim teyidi yok. Yapı henüz dönmedi."


def test_ondalik_ve_kisaltma_cumle_bolmez():
    itiraz = "Kırılım 1.5x hacimle geldi ama OB 39,10'da. Yapı 4s'te henüz dönmedi."
    sonuc = validate_ai_commentary(_itirazli(itiraz))
    assert "itiraz_kisaltildi" not in sonuc["warnings"]
    assert itiraz in sonuc["formatted"]


def test_itiraz_kelime_sinirini_asarsa_bolum_dusurulur():
    itiraz = " ".join(["gerekçe"] * 20) + ". " + " ".join(["ayrıntı"] * 20) + "."
    sonuc = validate_ai_commentary(_itirazli(itiraz))
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_atildi" in sonuc["warnings"]
    assert "⚖️" not in sonuc["formatted"]
    assert sonuc["formatted"] == _IKI_BOLUM


def test_toplam_kelime_siniri_asilirsa_once_itiraz_duser():
    uzun = _itirazli()
    sonuc = validate_ai_commentary(uzun, max_words=len(uzun.split()) - 3)
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_atildi" in sonuc["warnings"]
    assert sonuc["formatted"] == _IKI_BOLUM
    # Ana metin tek başına sınırı aşıyorsa düz karta düşer.
    olumcul = validate_ai_commentary(uzun, max_words=10)
    assert olumcul["ok_for_telegram"] is False
    assert "cok_uzun" in olumcul["fatal_warnings"]


def test_itiraz_kapaliysa_bolum_dusurulur():
    sonuc = validate_ai_commentary(_itirazli(), itiraz_izinli=False)
    assert sonuc["ok_for_telegram"] is True
    assert "itiraz_atildi" in sonuc["warnings"]
    assert sonuc["formatted"] == _IKI_BOLUM
    ayristir = parse_ai_response(_itirazli(), itiraz_izinli=False)
    assert "⚖️" not in ayristir["visible_text"]


# ── sistem istemi bağlantısı ────────────────────────────────────────────────

def test_sistem_istemi_itiraz_bayragini_izler():
    from ai_prompt.api_messages import ITIRAZ_INSTRUCTION, _build_system_prompt

    acik = _build_system_prompt("text_only", include_itiraz=True)
    kapali = _build_system_prompt("text_only", include_itiraz=False)
    assert ITIRAZ_INSTRUCTION in acik
    assert "⚖️ İTİRAZ" in ITIRAZ_INSTRUCTION
    assert "En fazla 2 cümle" in ITIRAZ_INSTRUCTION
    # İtiraz kapatıldığında talimatın kendi gövdesindeki isteğe bağlı satır kalır
    # ama ek bölüm yönergesi eklenmez.
    assert ITIRAZ_INSTRUCTION not in kapali
    assert "EK BÖLÜM — İTİRAZ" not in kapali
    assert "🧭 KARAR" in kapali
    assert "📌 Eşikler" in kapali


def test_config_varsayilani_ve_servis_baglantisi():
    import inspect

    import config
    from ai_prompt import service

    assert config.AI_ITIRAZ is True
    kaynak = inspect.getsource(service._generate_ai_commentary_for_packet)
    assert "include_itiraz=bool(getattr(config, \"AI_ITIRAZ\", True))" in kaynak
    assert "itiraz_izinli=bool(getattr(config, \"AI_ITIRAZ\", True))" in kaynak
