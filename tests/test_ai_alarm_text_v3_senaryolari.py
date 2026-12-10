"""Beş sentetik alarm senaryosunda olay-odaklı kısa düzyazı sözleşmesi."""
from __future__ import annotations

import pytest

from ai_prompt.commentary import parse_alarm_ai_response
from ai_prompt.service import format_ai_alarm_message
from scripts.diagnostics.alarm_orinek_metinleri import ORNEKLER
from scripts.diagnostics.alarm_senaryolari import SENARYOLAR, build_senaryo


@pytest.fixture(scope="module")
def senaryolar():
    return {senaryo.key: build_senaryo(senaryo) for senaryo in SENARYOLAR}


def test_bes_senaryo_ve_bes_ornek_metin_var():
    assert len(SENARYOLAR) == 5
    assert set(ORNEKLER) == {senaryo.key for senaryo in SENARYOLAR}


@pytest.mark.parametrize("senaryo", SENARYOLAR, ids=[s.key for s in SENARYOLAR])
def test_sentetik_veri_parserdan_gecer_ve_karar_uretir(senaryo):
    veri = build_senaryo(senaryo)
    karar = veri["karar"]
    # Parser veriyi kabul etti ve formasyonu tanıdı.
    assert veri["packet"]["timeframes"][senaryo.tf]["status"] == "available"
    assert karar.pattern == senaryo.pattern_name
    # Karar yönü tetikleyiciyle aynı.
    assert karar.direction == senaryo.direction
    # Kapanış ve kırılan seviye gerçek veriden geldi.
    assert karar.close is not None and karar.close > 0
    assert karar.level is not None and karar.level > 0
    # Eşik üretildiyse yalnız izinli seviyelerden.
    izinli = {level.price for level in karar.allowed_levels}
    for esik in karar.thresholds:
        assert esik.price in izinli
        assert esik.kind in {"bozulma", "devam", "teyit"}


@pytest.mark.parametrize("senaryo", SENARYOLAR, ids=[s.key for s in SENARYOLAR])
def test_ornek_metinler_uyarisiz_gecer(senaryo, senaryolar):
    karar = senaryolar[senaryo.key]["karar"]
    sonuc = parse_alarm_ai_response(
        ORNEKLER[senaryo.key],
        allowed_levels=[level.price for level in karar.allowed_levels],
        close_values=[karar.close],
    )
    assert sonuc["validation"]["valid_structure"] is True
    assert sonuc["ok_for_telegram"] is True
    assert sonuc["validation"]["warnings"] == [], sonuc["validation"]["warnings"]
    assert 25 <= sonuc["validation"]["word_count"] <= 100


@pytest.mark.parametrize("senaryo", SENARYOLAR, ids=[s.key for s in SENARYOLAR])
def test_ornek_metinler_yeni_basliklari_ve_karar_cumlesini_tasir(senaryo, senaryolar):
    metin = ORNEKLER[senaryo.key]
    assert metin.startswith("🧠 BAĞLAM\n")
    assert "⚠️ İZLENECEK" in metin
    assert "🧭 KARAR" not in metin and "📌 Eşikler" not in metin
    assert "TL" not in metin
    assert not any(token in metin for token in ("KIRILIM_TEYITLI", "RVOL", "+OB", "−OB"))


@pytest.mark.parametrize("senaryo", SENARYOLAR, ids=[s.key for s in SENARYOLAR])
def test_telegram_karti_yeni_bicimde_teslim_edilir(senaryo, senaryolar):
    karar = senaryolar[senaryo.key]["karar"]
    sonuc = parse_alarm_ai_response(
        ORNEKLER[senaryo.key],
        allowed_levels=[level.price for level in karar.allowed_levels],
        close_values=[karar.close],
    )
    mesaj = format_ai_alarm_message(
        {
            "stock_name": senaryo.symbol,
            "timeframe": senaryo.tf,
            "pattern_name": senaryo.pattern_name,
            "state": senaryo.state,
            "direction": senaryo.direction,
            "candle_close_price": karar.close,
            "bar_metni": "25 Eyl 14:00–18:00",
        },
        sonuc["visible_text"],
        alarm_focus=True,
    )
    assert mesaj.startswith(f"🤖 {senaryo.symbol} ·")
    assert "🧠 BAĞLAM" in mesaj and "⚠️ İZLENECEK" in mesaj
    assert "\n• " not in mesaj
    assert mesaj.rstrip().endswith("yatırım tavsiyesi değildir")
    # Eski karmaşık başlıklar yok.
    assert "Genel Tablo" not in mesaj
    assert "Kritik Denge" not in mesaj


def test_ornek_metinler_birbirinden_farkli_senaryolari_anlatir(senaryolar):
    """Beş örnek, beş ayrı karar durumunu temsil etmeli (kopyala-yapıştır değil)."""
    metinler = [ORNEKLER[key] for key in ORNEKLER]
    assert len(set(metinler)) == 5
    # Üç farklı durum (teyitli / aday / retest) + farklı yapı-hacim profilleri.
    durumlar = {senaryolar[s.key]["karar"].state_tr for s in SENARYOLAR}
    assert len(durumlar) == 3
    yonler = {senaryolar[s.key]["karar"].direction for s in SENARYOLAR}
    assert yonler == {"yukarı", "aşağı"}
