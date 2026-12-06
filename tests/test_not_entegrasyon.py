# -*- coding: utf-8 -*-
"""Beklenti notu / genişlik / sicil bağlantıları: komutlar, menü, karne, özet."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest

import config
import main
from acilis_metinleri import (
    DM_KOMUT_MENUSU,
    PUBLIC_ADMIN_KOMUT_MENUSU,
    VARSAYILAN_KOMUT_MENUSU,
)
from bot import commands as cmd
from bot import notes_service as ns
from bot import summary as sm
from config import ISTANBUL_TZ
from karne import KarneDefteri
from state.notes import NotDefteri

YENI_KOMUTLAR = ("not", "notlar", "not_sonuc", "not_sil", "genislik", "bolgeler")
SIMDI = ISTANBUL_TZ.localize(datetime(2026, 12, 3, 18, 45))


class _Sonuc:
    def __init__(self, text):
        self.text = text


class _Router:
    def __init__(self, text):
        self.providers = ["sahte"]
        self.text = text
        self.cagrilar = []

    def ask_bundle(self, payload, **kw):
        self.cagrilar.append(payload)
        return {"ok": True, "result": _Sonuc(self.text)}


def _seri(kapanislar):
    idx = pd.date_range("2026-12-01 10:00", periods=len(kapanislar), freq="1h", tz=ISTANBUL_TZ)
    return pd.DataFrame({
        "open": kapanislar, "high": [c + 0.2 for c in kapanislar],
        "low": [c - 0.2 for c in kapanislar], "close": kapanislar,
        "volume": [1000.0] * len(kapanislar),
    }, index=idx)


# --------------------------------------------------------------- komut/menü
def test_komutlar_kayitli_ve_dm_ozel():
    for ad in YENI_KOMUTLAR:
        assert ad in cmd.TELEGRAM_KOMUTLARI
        assert cmd.TELEGRAM_KOMUTLARI[ad] in cmd._DM_ONLY_KOMUT_ISLEYICILERI
        assert ad not in cmd._public_komut_adlari()


def test_dinleyici_son_savunma_hatti_dm_ozel_tutuyor():
    import telegram_commands

    for ad in YENI_KOMUTLAR:
        assert ad in telegram_commands.DM_ONLY_KOMUTLARI


def test_komutlar_public_menude_yok_dm_menude_var():
    dm = {ad for ad, _ in DM_KOMUT_MENUSU}
    public = {ad for ad, _ in PUBLIC_ADMIN_KOMUT_MENUSU} | {ad for ad, _ in VARSAYILAN_KOMUT_MENUSU}
    for ad in YENI_KOMUTLAR:
        assert ad in dm
        assert ad not in public


def test_yardim_metni_yeni_komutlari_anlatir():
    for ad in YENI_KOMUTLAR:
        assert f"/{ad}" in cmd.KOMUT_YARDIM


def test_not_kapaliysa_komut_bilgi_verir(monkeypatch):
    monkeypatch.setattr(config, "NOT_AKTIF", False)
    assert "NOT_AKTIF=0" in cmd._komut_not("THYAO bir şey")


def test_genislik_kapaliysa_komut_bilgi_verir(monkeypatch):
    monkeypatch.setattr(config, "GENISLIK_AKTIF", False)
    assert "GENISLIK_AKTIF=0" in cmd._komut_genislik("")


def test_genislik_komutu_veri_yoksa_bilgi_verir(monkeypatch):
    class _Bos:
        def to_gunluk_dataframe(self, sembol):
            raise RuntimeError("yok")

    monkeypatch.setattr(main, "_deque_manager_ref", _Bos())
    assert "Günlük kapanış verisi henüz yok" in cmd._komut_genislik("")


def test_genislik_komutu_ozet_uretir(monkeypatch):
    idx = pd.date_range("2026-01-01", periods=250, freq="D", tz="UTC")
    artan = pd.DataFrame({"close": [100.0 + i for i in range(250)]}, index=idx)
    azalan = pd.DataFrame({"close": [400.0 - i for i in range(250)]}, index=idx)

    class _Deque:
        def to_gunluk_dataframe(self, sembol):
            return artan if sembol == "THYAO" else azalan

    monkeypatch.setattr(main, "_deque_manager_ref", _Deque())
    monkeypatch.setattr(main, "ACTIVE_STOCKS", ["THYAO", "BIMAS"])
    metin = cmd._komut_genislik("")
    assert "📐 Piyasa genişliği" in metin
    assert "• 200 günlük ortalamanın üstünde: 1/2 (%50)" in metin
    assert metin.endswith("Toplam 2 hisse")


# --------------------------------------------------------------- sakin özet
def test_bolgeler_komutu_ve_kapali_bayrak(monkeypatch):
    idx = pd.date_range("2026-01-01", periods=60, freq="D", tz="UTC")
    artan = pd.DataFrame({"close": [100.0 + i for i in range(60)]}, index=idx)
    azalan = pd.DataFrame({"close": [200.0 - i for i in range(60)]}, index=idx)

    class _Deque:
        def to_gunluk_dataframe(self, sembol):
            return artan if sembol == "GARAN" else azalan

    monkeypatch.setattr(main, "_deque_manager_ref", _Deque())
    monkeypatch.setattr(main, "ACTIVE_STOCKS", ["GARAN", "THYAO"])
    metin = cmd._komut_bolgeler("")
    assert metin.splitlines() == [
        "🗺️ Bölge haritası · 20 günlük ortalamanın üstündeki hisse",
        "Bankacılık 1/1 · gün +0,6%",          # (159-158)/158
        "Havacılık 0/1 · gün -0,7%",           # (141-142)/142
    ]
    monkeypatch.setattr(config, "GENISLIK_AKTIF", False)
    assert "GENISLIK_AKTIF=0" in cmd._komut_bolgeler("")


def test_bolgeler_komutu_veri_yoksa_bilgi_verir(monkeypatch):
    class _Bos:
        def to_gunluk_dataframe(self, sembol):
            raise RuntimeError("yok")

    monkeypatch.setattr(main, "_deque_manager_ref", _Bos())
    assert "Günlük kapanış verisi henüz yok" in cmd._komut_bolgeler("")


def test_sakin_ozet_genislik_satirini_ekler():
    from reporting.sakin import gunluk_ozet_sakin

    metin = gunluk_ozet_sakin([], {}, simdi=SIMDI, genislik="Genişlik: 20g %40 (57 hisse)")
    assert "Genişlik: 20g %40 (57 hisse)" in metin
    assert "\n\n\n" not in metin


def test_sakin_ozet_genislik_yoksa_degismez():
    from reporting.sakin import gunluk_ozet_sakin

    assert "Genişlik" not in gunluk_ozet_sakin([], {}, simdi=SIMDI, genislik="  ")


# ------------------------------------------------------------------- karne
@pytest.fixture
def karne_defteri(tmp_path, monkeypatch):
    defter = KarneDefteri(data_dir=str(tmp_path))
    df = _seri([100.0, 100.5, 101.0, 101.5])
    defter.kirilim_kaydet(
        stock="THYAO", tf="1h", pattern="Üçgen", state="KIRILIM_TEYITLI", dir=1,
        entry=100.0, atr=1.0, quality=0.8, bar_zamani=df.index[0], now=SIMDI)
    monkeypatch.setattr(main, "_karne_seri_saglayici", lambda dm: (lambda s, tf: df))
    monkeypatch.setattr(main, "_karne_al", lambda: defter)
    monkeypatch.setattr(main, "_karne_dolu", lambda d, n: True)
    notlar = NotDefteri(data_dir=str(tmp_path / "notlar"))
    notlar.ekle(sembol="THYAO", metin="312 üstü", giris_zamani=SIMDI.isoformat(),
                simdi=SIMDI.isoformat())
    monkeypatch.setattr(ns, "_defter", lambda: notlar)
    return defter


def test_karne_ekleri_sicil_ve_not_ekler(karne_defteri, monkeypatch):
    monkeypatch.setattr(config, "HAFTALIK_DERS_AI", False)
    metin = sm._haftalik_karne_ekle(SIMDI, None, zorla=True)
    assert "📊 Sonra ne oldu (son 4 hafta · 3 bar)" in metin
    assert "Teyitli kırılım: 1 kayıt · korunan %100" in metin
    assert "✍️ Beklentilerin (son 7 gün)" in metin
    assert "Haftanın dersi" not in metin


def test_karne_ekleri_haftanin_dersi(karne_defteri, monkeypatch):
    from ai_prompt import not_yorumu as ny

    router = _Router("Kırılımların tamamı korundu. Notlarda yön belirtmek işe yarıyor.")
    monkeypatch.setattr(ny, "_varsayilan_router", lambda: router)
    metin = sm._haftalik_karne_ekle(SIMDI, None, zorla=True)
    assert "🤖 Haftanın dersi: Kırılımların tamamı korundu." in metin
    assert "Teyitli kırılım: 1 kayıt, korunan 1" in router.cagrilar[0]["user"]


def test_karne_ekleri_ai_hatasinda_ders_yok(karne_defteri, monkeypatch):
    from ai_prompt import not_yorumu as ny

    monkeypatch.setattr(ny, "_varsayilan_router", lambda: None)
    metin = sm._haftalik_karne_ekle(SIMDI, None, zorla=True)
    assert "Haftanın dersi" not in metin
    assert "📊 Sonra ne oldu" in metin


def test_karne_ekleri_sicil_kapali(karne_defteri, monkeypatch):
    monkeypatch.setattr(config, "SICIL_AKTIF", False)
    monkeypatch.setattr(config, "HAFTALIK_DERS_AI", False)
    metin = sm._haftalik_karne_ekle(SIMDI, None, zorla=True)
    assert "📊 Sonra ne oldu" not in metin
    assert "✍️ Beklentilerin" in metin


def test_karne_ekleri_not_yoksa_sicil_yine_gelir(karne_defteri, monkeypatch):
    monkeypatch.setattr(ns, "_defter", lambda: NotDefteri(data_dir="/tmp/yok-boyle-dizin-karne"))
    monkeypatch.setattr(config, "HAFTALIK_DERS_AI", False)
    metin = sm._haftalik_karne_ekle(SIMDI, None, zorla=True)
    assert "✍️ Beklentilerin" not in metin
    assert "📊 Sonra ne oldu" in metin


def test_yardim_metni_sinir_payi_birakiyor():
    """Yardım metni mobil sarmadan sonra 3900'ü aşmamalı (sınır 4000).

    2026-12-03'te beş yeni komut eklenince sarmalanmış metin 4001 karaktere
    çıktı ve Telegram'a giden yardım sessizce kesiliyordu. Pay bırakmak, bir
    sonraki komut eklemesinde aynı hatayı erken yakalar.
    """
    from telegram_commands import kirp, metni_sigdir

    wrapped = metni_sigdir(cmd.KOMUT_YARDIM, guvenlik=1.0)
    assert len(wrapped) <= 3900, f"Yardım metni {len(wrapped)} karakter; kısaltın"
    assert kirp(wrapped) == wrapped
    for ad in YENI_KOMUTLAR:
        assert f"/{ad}" in wrapped.lower()


def test_bolgeler_endeks_ve_makroyu_saymaz(monkeypatch):
    idx = pd.date_range("2026-01-01", periods=60, freq="D", tz="UTC")
    artan = pd.DataFrame({"close": [100.0 + i for i in range(60)]}, index=idx)

    class _Deque:
        def to_gunluk_dataframe(self, sembol):
            return artan

    monkeypatch.setattr(main, "_deque_manager_ref", _Deque())
    monkeypatch.setattr(main, "ACTIVE_STOCKS", ["GARAN", "XU100", "USDTRY", "BRENT"])
    metin = cmd._komut_bolgeler("")
    assert metin.splitlines() == [
        "🗺️ Bölge haritası · 20 günlük ortalamanın üstündeki hisse",
        "Bankacılık 1/1 · gün +0,6%",
    ]
