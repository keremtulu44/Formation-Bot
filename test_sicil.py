# -*- coding: utf-8 -*-
"""Kırılım sicili (reporting/sicil.py) — "sonra ne oldu" ölçümü."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import pytest

from config import ISTANBUL_TZ
from reporting.sicil import kirilim_sicili, sicil_metni, sicil_ozeti

SIMDI = ISTANBUL_TZ.localize(datetime(2026, 12, 3, 19, 0))


def _seri(kapanislar, *, baslangic="2026-12-01 10:00", spread=0.2):
    idx = pd.date_range(baslangic, periods=len(kapanislar), freq="1h", tz=ISTANBUL_TZ)
    return pd.DataFrame({
        "open": kapanislar,
        "high": [c + spread for c in kapanislar],
        "low": [c - spread for c in kapanislar],
        "close": kapanislar,
        "volume": [1000.0] * len(kapanislar),
    }, index=idx)


def _kirilim(bar_time, *, yon=1, entry=100.0, atr=1.0, stock="THYAO", tf="1h",
             stable_id="sid-1", kayit_zaman=SIMDI):
    return {
        "tip": "kirilim", "stock": stock, "tf": tf, "state": "KIRILIM_TEYITLI",
        "pattern": "Üçgen", "dir": yon, "entry": entry, "atr": atr,
        "bar_time": bar_time.isoformat(), "kayit_zaman": kayit_zaman.isoformat(),
        "stable_id": stable_id,
    }


def _olay(bar_time, *, state="RETEST_BASARILI", stock="THYAO", tf="1h",
          stable_id="sid-1", kayit_zaman=SIMDI):
    return {
        "tip": "olay", "stock": stock, "tf": tf, "state": state,
        "bar_time": bar_time.isoformat(), "kayit_zaman": kayit_zaman.isoformat(),
        "stable_id": stable_id,
    }


def _saglayici(seriler):
    def saglayici(stock, tf):
        return seriler.get((stock, tf))
    return saglayici


def test_korunan_kayit_sayilir():
    df = _seri([100.0, 100.5, 101.0, 101.5])
    kayit = _kirilim(df.index[0])
    sonuc = kirilim_sicili([kayit], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["teyitli"]["n"] == 1
    assert sonuc["teyitli"]["korunan"] == 1
    assert sonuc["teyitli"]["iptal"] == 0
    assert sonuc["teyitli"]["notr"] == 0


def test_stop_olan_kayit_iptal_sayilir():
    # 1.0 x ATR stop: 100 - 1 = 99; ikinci barın altı 98.3 -> stop.
    df = _seri([100.0, 98.5, 99.0, 99.2])
    kayit = _kirilim(df.index[0])
    sonuc = kirilim_sicili([kayit], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["teyitli"]["n"] == 1
    assert sonuc["teyitli"]["iptal"] == 1
    assert sonuc["teyitli"]["korunan"] == 0


def test_yone_donmeyen_kayit_notr_sayilir():
    df = _seri([100.0, 100.2, 99.8, 99.5], spread=0.1)
    kayit = _kirilim(df.index[0])
    sonuc = kirilim_sicili([kayit], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["teyitli"]["notr"] == 1
    assert sonuc["teyitli"]["n"] == 1


def test_ileri_bari_olmayan_kayit_paydaya_girmez():
    df = _seri([100.0, 100.5, 101.0])
    kayit = _kirilim(df.index[-1])
    sonuc = kirilim_sicili([kayit], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["teyitli"]["n"] == 0
    assert sonuc["teyitli"]["bekleyen"] == 1


def test_serisi_olmayan_kayit_olculemedi_sayilir():
    kayit = _kirilim(SIMDI)
    sonuc = kirilim_sicili([kayit], _saglayici({}), now=SIMDI)
    assert sonuc["teyitli"]["olculemedi"] == 1
    assert sonuc["teyitli"]["n"] == 0


def test_saglayici_hatasi_olcumu_dusurmez():
    def patlayan(stock, tf):
        raise RuntimeError("deque yok")

    sonuc = kirilim_sicili([_kirilim(SIMDI)], patlayan, now=SIMDI)
    assert sonuc["teyitli"]["olculemedi"] == 1


def test_pencere_disi_kayitlar_sayilmaz():
    df = _seri([100.0, 100.5, 101.0, 101.5])
    eski = _kirilim(df.index[0], kayit_zaman=SIMDI - timedelta(weeks=6))
    sonuc = kirilim_sicili([eski], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["teyitli"]["n"] == 0
    assert sonuc["teyitli"]["olculemedi"] == 0


def test_retest_bagli_kirilimdan_yon_alir():
    df = _seri([100.0, 100.5, 101.0, 101.5, 102.0, 102.5])
    kirilim = _kirilim(df.index[0], stable_id="sid-9")
    retest = _olay(df.index[2], stable_id="sid-9")
    sonuc = kirilim_sicili([kirilim, retest], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["retest"]["n"] == 1
    assert sonuc["retest"]["korunan"] == 1
    assert sonuc["retest_baglantisiz"] == 0
    assert sonuc["teyitli"]["n"] == 1


def test_baglantisiz_retest_olculmez():
    df = _seri([100.0, 100.5, 101.0, 101.5])
    retest = _olay(df.index[1], stable_id="yok")
    sonuc = kirilim_sicili([retest], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["retest"]["n"] == 0
    assert sonuc["retest_baglantisiz"] == 1


def test_retest_yonu_ters_kirilimda_iptal_olur():
    # Kırılım aşağı (dir=-1): retest barından sonra yukarı giderse stop olur.
    df = _seri([100.0, 100.0, 101.5, 102.0, 102.5], spread=0.2)
    kirilim = _kirilim(df.index[0], yon=-1, stable_id="sid-2")
    retest = _olay(df.index[1], stable_id="sid-2")
    sonuc = kirilim_sicili([kirilim, retest], _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["retest"]["n"] == 1
    assert sonuc["retest"]["iptal"] == 1


def test_4s_kaydi_kendi_zaman_diliminde_olculur():
    # 1s seri 3 gün; 4s kaydı kova başlangıcında. 3 bar = 12 saatlik hareket.
    idx = []
    for gun in ("2026-12-01", "2026-12-02", "2026-12-03"):
        idx.extend(pd.date_range(f"{gun} 09:30", periods=8, freq="1h", tz=ISTANBUL_TZ))
    kapanis = [100.0 + 0.1 * i for i in range(len(idx))]
    df = pd.DataFrame({
        "open": kapanis, "high": [c + 0.2 for c in kapanis], "low": [c - 0.2 for c in kapanis],
        "close": kapanis, "volume": [1000.0] * len(idx),
    }, index=pd.DatetimeIndex(idx))
    kayit = _kirilim(df.index[0], tf="4h")
    cagrilan = []

    def saglayici(stock, tf):
        cagrilan.append(tf)
        return df

    sonuc = kirilim_sicili([kayit], saglayici, now=SIMDI)
    assert cagrilan == ["4h"]
    assert sonuc["teyitli"]["n"] == 1
    assert sonuc["teyitli"]["korunan"] == 1


def test_metni_bos_doner_yeterli_kayit_yoksa():
    assert sicil_metni(None) == ""
    assert sicil_metni({}) == ""
    assert sicil_metni({"teyitli": {"n": 0}, "retest": {"n": 0}}) == ""
    assert sicil_ozeti({"teyitli": {"n": 0}, "retest": {"n": 0}}) == ""


def test_metni_sayilari_ve_ufku_gosterir():
    istatistik = {
        "teyitli": {"n": 41, "korunan": 25, "iptal": 9, "notr": 7, "bekleyen": 2},
        "retest": {"n": 18, "korunan": 13, "iptal": 3, "notr": 2, "bekleyen": 0},
        "hafta": 4, "horizon": 3, "retest_baglantisiz": 0,
    }
    metin = sicil_metni(istatistik)
    assert "📊 Sonra ne oldu (son 4 hafta · 3 bar)" in metin
    assert "Teyitli kırılım: 41 kayıt · korunan %61 · iptal %22 · nötr %17 · 2 bekliyor" in metin
    assert "Retest başarılı: 18 kayıt · korunan %72 · iptal %17 · nötr %11" in metin
    ozet = sicil_ozeti(istatistik)
    assert "Teyitli kırılım: 41 kayıt, korunan 25, iptal 9" in ozet
    assert "Retest başarılı: 18 kayıt" in ozet


def test_bozuk_kayitlar_atlanir():
    df = _seri([100.0, 100.5, 101.0, 101.5])
    kayitlar = [None, "metin", {"tip": "kirilim"}, _kirilim(df.index[0])]
    sonuc = kirilim_sicili(kayitlar, _saglayici({("THYAO", "1h"): df}), now=SIMDI)
    assert sonuc["teyitli"]["n"] == 1


@pytest.mark.parametrize("hafta,horizon", [(0, 0), (None, None)])
def test_sifir_ve_none_varsayilana_duser(hafta, horizon):
    df = _seri([100.0, 100.5, 101.0, 101.5])
    sonuc = kirilim_sicili([_kirilim(df.index[0])], _saglayici({("THYAO", "1h"): df}),
                           now=SIMDI, hafta=hafta, horizon=horizon)
    assert sonuc["hafta"] == 4
    assert sonuc["horizon"] == 3


def test_negatif_degerler_en_az_bire_clamp_edilir():
    df = _seri([100.0, 100.5, 101.0, 101.5])
    sonuc = kirilim_sicili([_kirilim(df.index[0])], _saglayici({("THYAO", "1h"): df}),
                           now=SIMDI, hafta=-2, horizon=-3)
    assert sonuc["hafta"] == 1
    assert sonuc["horizon"] == 1
