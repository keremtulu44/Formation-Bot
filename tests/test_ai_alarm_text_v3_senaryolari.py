"""v3 alarm metni: beş senaryo üzerinden uçtan uca metin sözleşmesi testi.

Neden bu dosya var
------------------
Kullanıcı geri bildirimi: canlı alarmlar "yetersiz, okunmaya değer değil,
gereksiz karmaşık". Çözüm olarak önce hedeflenen 3–5 alarm tipinin *örnek
metni* yazıldı (`docs/tasarim/ALARM_METIN_STANDARDI_2026-12-09.md`), sonra
mevcut OHLCV'lerden türetilen sentetik veri üreten senaryo koşumu kuruldu
(`scripts/diagnostics/alarm_senaryolari.py`), sonra talimat ve doğrulayıcı
yeniden yazıldı.

Bu test o zincirin tamamını kilitler:
  1. Sentetik veri gerçek parser'dan (`build_from_frames`) geçer.
  2. Karar iskeleti (`build_karar_verisi`) veriden doğru türetilir.
  3. Örnek metinler yalnızca verideki seviyeleri kullanır (uydurma yok).
  4. Metinler yeni kurallarla uyarısız geçer (uzunluk, tekrar, üslup).
  5. Telegram kartı başlık + `• ` maddeleriyle teslim edilir.
"""
from __future__ import annotations

import pytest

from ai_prompt.commentary import validate_ai_commentary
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
    sonuc = validate_ai_commentary(
        ORNEKLER[senaryo.key],
        allowed_levels=[level.price for level in karar.allowed_levels],
        main_tf=karar.main_tf,
        close_values=[karar.close],
    )
    assert sonuc["valid_structure"] is True
    assert sonuc["ok_for_telegram"] is True
    assert sonuc["warnings"] == [], sonuc["warnings"]
    assert 60 <= sonuc["word_count"] <= 110


@pytest.mark.parametrize("senaryo", SENARYOLAR, ids=[s.key for s in SENARYOLAR])
def test_ornek_metinler_yeni_basliklari_ve_karar_cumlesini_tasir(senaryo, senaryolar):
    metin = ORNEKLER[senaryo.key]
    assert metin.startswith("🧭 KARAR\n")
    assert "📊 KANIT" in metin
    assert "📌 Eşikler" in metin
    # KARAR'ın ilk cümlesi yön oku taşır (↑/↓) — "şuna bak" bilgisi ilk satırda.
    ilk_cumle = metin.split("\n")[1].split(".")[0]
    assert ("↑" in ilk_cumle) or ("↓" in ilk_cumle)
    # Her senaryoda tetik yönü ve seviyesi metinde geçer.
    karar = senaryolar[senaryo.key]["karar"]
    assert f"{karar.level:.2f}".replace(".", ",") in metin


@pytest.mark.parametrize("senaryo", SENARYOLAR, ids=[s.key for s in SENARYOLAR])
def test_telegram_karti_yeni_bicimde_teslim_edilir(senaryo, senaryolar):
    karar = senaryolar[senaryo.key]["karar"]
    sonuc = validate_ai_commentary(
        ORNEKLER[senaryo.key],
        allowed_levels=[level.price for level in karar.allowed_levels],
        main_tf=karar.main_tf,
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
        sonuc["formatted"],
    )
    assert mesaj.startswith(f"🤖 {senaryo.symbol} ·")
    assert "🧭 KARAR" in mesaj and "📌 Eşikler" in mesaj
    # KANIT maddeleri ayrı satırlarda okunur.
    assert "\n• " in mesaj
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
