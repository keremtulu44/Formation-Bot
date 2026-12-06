# -*- coding: utf-8 -*-
"""Piyasa genişliği (reporting/genislik.py) — 20/100/200 günlük ortalamalar."""
from __future__ import annotations

import pandas as pd
import pytest

from reporting.genislik import (
    genislik_hesapla,
    genislik_metni,
    genislik_ozeti,
    genislik_satiri,
)


def _gunluk(kapanislar):
    idx = pd.date_range("2026-01-01", periods=len(kapanislar), freq="D", tz="UTC")
    return pd.DataFrame({"close": kapanislar}, index=idx)


def _artan(n, taban=100.0, adim=0.1):
    return [taban + adim * i for i in range(n)]


def _azalan(n, tepe=100.0, adim=0.1):
    return [tepe - adim * i for i in range(n)]


def test_artan_seri_tum_ortalamalarin_ustunde():
    sonuc = genislik_hesapla([_gunluk(_artan(250))])
    for p in (20, 100, 200):
        assert sonuc["periyotlar"][p] == {"ustunde": 1, "toplam": 1}
    assert sonuc["hisse"] == 1


def test_azalan_seri_hicbir_ortalamanin_ustunde_degil():
    sonuc = genislik_hesapla([_gunluk(_azalan(250))])
    for p in (20, 100, 200):
        assert sonuc["periyotlar"][p]["ustunde"] == 0
        assert sonuc["periyotlar"][p]["toplam"] == 1


def test_kisa_seri_uzun_periyoda_girmez():
    sonuc = genislik_hesapla([_gunluk(_artan(50))])
    assert sonuc["periyotlar"][20]["toplam"] == 1
    assert sonuc["periyotlar"][100]["toplam"] == 0
    assert sonuc["periyotlar"][200]["toplam"] == 0
    assert sonuc["hisse"] == 1


def test_20_gunluk_ustu_100_gunluk_alti_mumkun():
    # 100 gün düşüş, son 20 gün toparlanma: 20g üstünde, 100g altında.
    kapanis = _azalan(100, tepe=200.0, adim=1.0) + _artan(20, taban=101.0, adim=0.5)
    sonuc = genislik_hesapla([_gunluk(kapanis)])
    assert sonuc["periyotlar"][20]["ustunde"] == 1
    assert sonuc["periyotlar"][100]["ustunde"] == 0


def test_bozuk_cerceve_atlanir():
    cerceveler = [None, pd.DataFrame(), pd.DataFrame({"open": [1.0]}),
                  pd.DataFrame({"close": [1.0, None, 2.0]}), _gunluk(_artan(30))]
    sonuc = genislik_hesapla(cerceveler)
    # [1.0, None, 2.0] içinde 2 geçerli kapanış var: hisse sayılır ama 20 bara yetmez.
    assert sonuc["hisse"] == 2
    assert sonuc["periyotlar"][20]["toplam"] == 1


def test_sozluk_girdisi_de_calisir():
    sonuc = genislik_hesapla({"THYAO": _gunluk(_artan(30)), "BIMAS": _gunluk(_azalan(30))})
    assert sonuc["hisse"] == 2
    assert sonuc["periyotlar"][20]["ustunde"] == 1
    assert sonuc["periyotlar"][20]["toplam"] == 2


def test_ozel_periyotlar():
    sonuc = genislik_hesapla([_gunluk(_artan(60))], periyotlar=[50, 0, -5])
    assert list(sonuc["periyotlar"]) == [50]
    assert sonuc["periyotlar"][50]["toplam"] == 1


def test_metni_yuzdeleri_gosterir():
    istatistik = {
        "hisse": 57,
        "periyotlar": {
            20: {"ustunde": 23, "toplam": 57},
            100: {"ustunde": 31, "toplam": 57},
            200: {"ustunde": 35, "toplam": 55},
        },
    }
    assert genislik_metni(istatistik) == "Genişlik: 20g %40 · 100g %54 · 200g %64 (57 hisse)"


def test_metni_veri_yoksa_bos():
    assert genislik_metni(None) == ""
    assert genislik_metni({}) == ""
    assert genislik_metni({"periyotlar": {20: {"ustunde": 0, "toplam": 0}}}) == ""
    assert genislik_ozeti(None) == ""
    assert genislik_ozeti({"hisse": 0, "periyotlar": {}}) == ""


def test_ozeti_satirlari():
    istatistik = {"hisse": 2, "periyotlar": {
        20: {"ustunde": 1, "toplam": 2}, 200: {"ustunde": 0, "toplam": 0}}}
    metin = genislik_ozeti(istatistik)
    assert "📐 Piyasa genişliği (günlük kapanış)" in metin
    assert "• 20 günlük ortalamanın üstünde: 1/2 (%50)" in metin
    assert "• 200 günlük ortalama: yeterli veri yok" in metin
    assert metin.endswith("Toplam 2 hisse")


class _SahteDeque:
    def __init__(self, seriler, patlayan=()):
        self.seriler = seriler
        self.patlayan = set(patlayan)

    def to_gunluk_dataframe(self, sembol):
        if sembol in self.patlayan:
            raise RuntimeError("yok")
        return self.seriler.get(sembol)


def test_satir_tek_sembol_hatasinda_bozulmaz():
    dm = _SahteDeque({"THYAO": _gunluk(_artan(250)), "BIMAS": _gunluk(_azalan(250))},
                     patlayan={"ASELS"})
    satir = genislik_satiri(dm, ["THYAO", "ASELS", "BIMAS"])
    assert satir.startswith("Genişlik: 20g %50 · 100g %50 · 200g %50 (2 hisse)")


def test_satir_deque_yoksa_bos():
    assert genislik_satiri(None, ["THYAO"]) == ""
    assert genislik_satiri(_SahteDeque({}), []) == ""


@pytest.mark.parametrize("deger", [[], None, {}])
def test_bos_girdi(deger):
    sonuc = genislik_hesapla(deger)
    assert sonuc["hisse"] == 0
    assert genislik_metni(sonuc) == ""


def test_hisse_sembolleri_endeks_ve_makroyu_ayiklar():
    from reporting.genislik import hisse_sembolleri

    assert hisse_sembolleri(["THYAO", "XU100", "XU30", "BRENT", "USDTRY", "XAUUSD", "bimas"]) == [
        "THYAO", "BIMAS"]
    assert hisse_sembolleri([]) == []
    assert hisse_sembolleri(None) == []


def test_satir_endeksleri_saymaz():
    from reporting.genislik import hisse_sembolleri

    dm = _SahteDeque({"THYAO": _gunluk(_artan(250)), "XU100": _gunluk(_artan(250))})
    satir = genislik_satiri(dm, hisse_sembolleri(["THYAO", "XU100"]))
    assert satir.endswith("(1 hisse)")
