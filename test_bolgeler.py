# -*- coding: utf-8 -*-
"""Bölge haritası (reporting/bolgeler.py) — sektör bazında 20 günlük genişlik."""
from __future__ import annotations

import pandas as pd
import pytest

import config
from reporting.bolgeler import (
    DIGER,
    SEKTOR_HARITASI,
    bolge_hesapla,
    bolge_metni,
    bolge_satiri,
)


def _gunluk(kapanislar):
    idx = pd.date_range("2026-01-01", periods=len(kapanislar), freq="D", tz="UTC")
    return pd.DataFrame({"close": kapanislar}, index=idx)


def _artan(n=60, taban=100.0, adim=0.1):
    return [taban + adim * i for i in range(n)]


def _azalan(n=60, tepe=100.0, adim=0.1):
    return [tepe - adim * i for i in range(n)]


def test_varsayilan_evrenin_tamami_siniflandirilmis():
    hisseler = [s for s in config.BIST_50 if config.sembol_turu(s) == "hisse"]
    assert hisseler
    eksik = [s for s in hisseler if s not in SEKTOR_HARITASI]
    assert eksik == [], f"Sektör haritasına eklenmeli: {eksik}"


def test_sektorler_guclu_ve_zayif_ayrilir():
    cerceveler = {
        "GARAN": _gunluk(_artan()), "AKBNK": _gunluk(_artan()),
        "THYAO": _gunluk(_azalan()), "PGSUS": _gunluk(_azalan()),
    }
    sonuc = bolge_hesapla(cerceveler)
    assert [k["sektor"] for k in sonuc] == ["Bankacılık", "Havacılık"]
    assert sonuc[0]["n"] == 2 and sonuc[0]["ustunde"] == 2 and sonuc[0]["pay"] == 1.0
    assert sonuc[1]["ustunde"] == 0 and sonuc[1]["pay"] == 0.0
    assert sonuc[0]["gunluk_ort"] > 0 > sonuc[1]["gunluk_ort"]


def test_gunluk_degisim_son_iki_kapanistan():
    cerceveler = {"BIMAS": _gunluk([100.0] * 30 + [102.0])}
    sonuc = bolge_hesapla(cerceveler)
    assert sonuc[0]["gunluk_ort"] == pytest.approx(2.0)


def test_kisa_seri_sayilmaz():
    cerceveler = {"BIMAS": _gunluk(_artan(10)), "ARCLK": _gunluk(_artan(60))}
    sonuc = bolge_hesapla(cerceveler)
    assert len(sonuc) == 1
    assert sonuc[0]["sektor"] == "Dayanıklı Tüketim"


def test_bilinmeyen_sembol_diger_kovasina_duser():
    sonuc = bolge_hesapla({"ZZZZ": _gunluk(_artan())})
    assert sonuc[0]["sektor"] == DIGER


def test_bozuk_cerceveler_atlanir():
    cerceveler = {"BIMAS": None, "ARCLK": pd.DataFrame(), "SISE": pd.DataFrame({"open": [1.0]}),
                  "EREGL": _gunluk(_artan())}
    sonuc = bolge_hesapla(cerceveler)
    assert [k["sektor"] for k in sonuc] == ["Demir-Çelik"]


def test_esit_payda_gunluk_degisime_gore_siralanir():
    cerceveler = {
        "GARAN": _gunluk(_artan(adim=0.5)), "AKBNK": _gunluk(_artan(adim=0.1)),
        "THYAO": _gunluk(_azalan()),
    }
    sonuc = bolge_hesapla(cerceveler)
    assert sonuc[0]["sektor"] == "Bankacılık"
    assert sonuc[1]["sektor"] == "Havacılık"


def test_metin_bicimi():
    istatistik = [
        {"sektor": "Bankacılık", "n": 8, "ustunde": 5, "pay": 0.625, "gunluk_ort": 0.84},
        {"sektor": "Teknoloji", "n": 5, "ustunde": 1, "pay": 0.2, "gunluk_ort": -1.25},
    ]
    metin = bolge_metni(istatistik)
    assert metin.splitlines() == [
        "🗺️ Bölge haritası · 20 günlük ortalamanın üstündeki hisse",
        "Bankacılık 5/8 · gün +0,8%",
        "Teknoloji 1/5 · gün -1,2%",       # -1,25 → tek ondalıkta -1,2
    ]


def test_metni_veri_yoksa_bos():
    assert bolge_metni(None) == ""
    assert bolge_metni([]) == ""
    assert bolge_metni([{"sektor": "X", "n": 0}]) == ""
    assert bolge_hesapla({}) == []
    assert bolge_hesapla(None) == []


def test_ozel_periyot():
    cerceveler = {"BIMAS": _gunluk(_artan(60))}
    assert bolge_hesapla(cerceveler, periyot=50)[0]["n"] == 1
    assert bolge_hesapla(cerceveler, periyot=80) == []
    assert "50 günlük" in bolge_metni(bolge_hesapla(cerceveler, periyot=50), periyot=50)


class _SahteDeque:
    def __init__(self, seriler, patlayan=()):
        self.seriler = seriler
        self.patlayan = set(patlayan)

    def to_gunluk_dataframe(self, sembol):
        if sembol in self.patlayan:
            raise RuntimeError("yok")
        return self.seriler.get(sembol)


def test_satir_tek_sembol_hatasinda_bozulmaz():
    dm = _SahteDeque({"GARAN": _gunluk(_artan()), "THYAO": _gunluk(_azalan())},
                     patlayan={"ASELS"})
    metin = bolge_satiri(dm, ["GARAN", "ASELS", "THYAO"])
    assert metin.splitlines()[1] == "Bankacılık 1/1 · gün +0,1%"
    assert metin.splitlines()[2].startswith("Havacılık 0/1")


def test_satir_deque_yoksa_bos():
    assert bolge_satiri(None, ["GARAN"]) == ""
    assert bolge_satiri(_SahteDeque({}), []) == ""
