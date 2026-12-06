# -*- coding: utf-8 -*-
"""Sakin (kısa) günlük özet ve gün sonu mesajları — ağsız testler."""
from __future__ import annotations

from datetime import datetime

import pytest

from config import ISTANBUL_TZ
from reporting import sakin

SIMDI = ISTANBUL_TZ.localize(datetime(2026, 12, 3, 20, 12))


def _f(stock, tf, pattern, state, q=80, contraction=None, break_dir=None, kritik=None):
    return {"stock": stock, "stock_name": stock, "timeframe": tf, "pattern_name": pattern,
            "state": state, "quality": q, "confidence_score": q, "contraction": contraction,
            "break_dir": break_dir, "critical_price": kritik}


def _gunluk_ornek():
    aktif = [
        _f("SMRTG", "1d", "Simetrik Üçgen", "KIRILIM_TEYITLI", 78, break_dir=-1),
        _f("EKGYO", "2h", "Alçalan Üçgen", "KIRILIM_TEYITLI", 77, break_dir=-1),
        _f("SAHOL", "1d", "Alçalan Üçgen", "RETEST_BASARILI", 87, break_dir=-1),
        _f("CIMSA", "4h", "Alçalan Üçgen", "RETEST_BASARILI", 83, break_dir=1),
        _f("EGEEN", "4h", "Alçalan Üçgen", "RETEST_BASARILI", 75, break_dir=-1),
        _f("OTKAR", "2h", "Alçalan Üçgen", "SIKISMA_GUCLENIYOR", 87, contraction=0.89),
        _f("AKSEN", "1d", "Alçalan Kama", "SIKISMA_GUCLENIYOR", 78, contraction=0.84),
        _f("PGSUS", "2h", "Simetrik Üçgen", "SIKISMA_GUCLENIYOR", 76, contraction=0.81),
        _f("THYAO", "1h", "Yükselen Üçgen", "OLGUNLASIYOR", 70),
    ]
    ozet = {"kirilim_teyitli_olay_sayisi": 23, "retest_basarili_olay_sayisi": 20,
            "kirilim_gecersizlesti_olay_sayisi": 10, "tam_tarama_guncel": True,
            "son_basarili_tam_tarama": SIMDI.replace(hour=20, minute=11).isoformat()}
    piyasa = {"XU100": {"fiyat": 10888.20, "degisim": -1.98},
              "XAUUSD": {"fiyat": 3788.10, "degisim": 2.95},
              "XAGUSD": {"fiyat": 46.56, "degisim": 5.24}}
    movers = {"yukselen": [{"sembol": "PGSUS", "degisim": 0.73}, {"sembol": "GUBRF", "degisim": 0.70}],
              "dusen": [{"sembol": "TUPRS", "degisim": -7.31}, {"sembol": "CWENE", "degisim": -5.27}]}
    izleme = [{"stock": f"S{i}", "timeframe": "1d", "pattern_name": "Üçgen", "state": "SIKISMA_GUCLENIYOR",
               "quality": 80, "contraction": 0.6, "critical_price": 10 + i} for i in range(12)]
    return aktif, ozet, piyasa, movers, izleme


def test_gunluk_ozet_sakin_kisa_ve_karar_odakli():
    aktif, ozet, piyasa, movers, izleme = _gunluk_ornek()
    metin = sakin.gunluk_ozet_sakin(
        aktif, ozet, piyasa=piyasa, movers=movers, izleme=izleme, izleme_toplam=23,
        sessiz_iptal=15, sikisma_min=0.8, simdi=SIMDI)
    satirlar = metin.split("\n")
    assert len(satirlar) <= sakin.SATIR_TAVANI, metin
    assert satirlar[0] == "📋 Günlük Özet · 03 Ara 20:12"
    assert "Bugün: 23 teyitli · 20 retest · 10 geçersizleşme" in satirlar
    assert "Piyasa: XU100 10888,20 ↓%1,98" in metin
    assert "Hareket: ↑ PGSUS %0,73 · ↓ TUPRS %7,31" in metin
    assert "✅ Teyitli kırılım (2)" in metin
    assert "🎯 Retest başarılı (3)" in metin
    assert "⚡ Sıkışanlar (3)" in metin
    assert "İzleme listesi: 23 aday → /formasyonlar" in metin
    assert "Not: 15 teyit iptali anlık bildirilmedi" in metin
    assert "Son tam tarama: 20:11 ✓" in metin
    assert metin.rstrip().endswith("📌 yatırım tavsiyesi değildir")
    # Teşhis ve tekrar eden ayrıntı YOK: izleme adayları tek tek yazılmaz.
    assert "Gün içi izleme adayları" not in metin
    assert "VAKBN" not in metin
    assert "daralma %89" in metin


def test_gunluk_ozet_sakin_madde_sinirini_uygular():
    aktif = [_f(f"S{i}", "1h", "Üçgen", "KIRILIM_TEYITLI", 90 - i, break_dir=1) for i in range(7)]
    metin = sakin.gunluk_ozet_sakin(aktif, {}, simdi=SIMDI, madde_siniri=3)
    assert "✅ Teyitli kırılım (7)" in metin
    assert metin.count("• ↑ S") == 3
    assert "… 4 tane daha" in metin
    # En yüksek kaliteli üçü görünür.
    assert "S0 1s" in metin and "S1 1s" in metin and "S2 1s" in metin
    assert "S3 1s" not in metin and "S6 1s" not in metin
    assert "\n\n\n" not in metin          # çift boş satır yok


def test_gunluk_ozet_sakin_guncel_tarama_yoksa_eski_kayitlari_gizler():
    aktif, ozet, piyasa, movers, izleme = _gunluk_ornek()
    ozet = dict(ozet, tam_tarama_guncel=False)
    metin = sakin.gunluk_ozet_sakin(aktif, ozet, piyasa=piyasa, simdi=SIMDI)
    assert "Teyitli kırılım" not in metin
    assert "Güncel tam tarama yok; eski formasyonlar gösterilmedi." in metin
    assert "⚠️ Bugün güncel tam tarama yok" in metin


def test_gunluk_ozet_sakin_bos_ve_bozuk_girdide_cokmez():
    assert sakin.gunluk_ozet_sakin([], None, simdi=SIMDI).split("\n")[0].startswith("📋")
    metin = sakin.gunluk_ozet_sakin(
        [None, "x", {"stock_name": None, "state": None, "contraction": "bozuk"}],
        {"kirilim_teyitli_olay_sayisi": "x"}, piyasa={"XU100": {"fiyat": None, "degisim": "y"}},
        movers={"yukselen": [{"sembol": "A", "degisim": None}]}, acil=[{"veri": None}, {}],
        izleme_toplam="çok", simdi=SIMDI)
    assert "📌 yatırım tavsiyesi değildir" in metin


def test_gunluk_ozet_sakin_acil_kuyrugu_kisa_yazar():
    acil = [{"veri": {"stock_name": "SMRTG", "timeframe": "1d", "pattern_name": "Simetrik Üçgen",
                     "state": "KIRILIM_TEYITLI"}} for _ in range(5)]
    metin = sakin.gunluk_ozet_sakin([], {}, acil=acil, simdi=SIMDI, madde_siniri=2)
    assert "📬 Kapanışta bekleyen teyitli (5)" in metin
    assert metin.count("• SMRTG 1g Simetrik Üçgen") == 2
    assert "… 3 tane daha" in metin


def test_gun_sonu_sakin_sayilar_ve_en_iyi_adaylar():
    kayitlar = [
        _f("CIMSA", "4h", "Alçalan Üçgen", "RETEST_BASARILI", 83, kritik=38.08),
        _f("EKGYO", "2h", "Alçalan Üçgen", "KIRILIM_TEYITLI", 77, kritik=15.83),
        _f("XAUUSD", "1h", "Yükselen Üçgen", "RETEST_BEKLENIYOR", 86, kritik=3694.66),
        _f("EGEEN", "2h", "Alçalan Üçgen", "SIKISMA_GUCLENIYOR", 91, kritik=4160.22),
        _f("SAHOL", "1d", "Alçalan Üçgen", "RETEST_BASARILI", 87, kritik=79.54),
        _f("THYAO", "1h", "Yükselen Üçgen", "OLGUNLASIYOR", 60),
        _f("GARAN", "2h", "Simetrik Üçgen", "KIRILIM_ADAYI", 84),
    ]
    durum = {"son_tarama_durumu": "tamamlandi", "son_tarama_hissesi": 57,
             "son_tarama_beklenen_hisse": 57}
    metin = sakin.gun_sonu_sakin(durum, kayitlar, [f"H{i}" for i in range(57)], simdi=SIMDI, adet=5)
    satirlar = metin.split("\n")
    assert len(satirlar) <= sakin.SATIR_TAVANI, metin
    assert satirlar[0] == "🌙 Gün Sonu · 03 Ara 20:12"
    assert "Tarama: 57/57 sembol · 7 formasyon" in metin
    assert "2 kırılım · 3 retest · 1 sıkışma" in metin
    assert "En iyi 5 aday" in metin
    assert metin.count("\n1. ") == 1 and metin.count("\n5. ") == 1
    assert "6." not in metin
    assert "Tam panel: /panel · Tüm adaylar: /formasyonlar" in metin
    # Slot ızgarası, cache etiketi, fetch ve huni YOK.
    for yasak in ("SLOTLAR", "cache mum etiketi", "fetch", "Huni", "eşik"):
        assert yasak not in metin


def test_gun_sonu_sakin_basarili_ve_bos_durum():
    metin = sakin.gun_sonu_sakin({"son_tarama_durumu": "basarisiz"}, [], ["A", "B"], simdi=SIMDI)
    assert "⚠️ Son tarama eksik/başarısız" in metin
    assert "Bugün formasyon kaydı yok" in metin
    assert "En iyi" not in metin


def test_gun_sonu_sakin_kritik_fiyat_yoksa_satir_kisalmaz():
    kayitlar = [_f("THYAO", "1h", "Üçgen", "KIRILIM_TEYITLI", 80, kritik=None)]
    metin = sakin.gun_sonu_sakin({}, kayitlar, ["THYAO"], simdi=SIMDI, adet=3)
    assert "1. THYAO 1s Üçgen" in metin
    assert "—" not in metin.split("En iyi")[1]


def test_config_varsayilanlari():
    import config

    assert config.OZET_SAKIN is True
    assert config.OZET_SAKIN_MADDE == 3
    assert config.OZET_SAKIN_ADAY == 5


def test_gun_sonu_aday_sayisi_configten_okunur(monkeypatch):
    """`main` yalnız `import config` yaptığı için ayar config'ten gelmeli."""
    import bot.commands as komutlar
    import config

    monkeypatch.setattr(config, "OZET_SAKIN_ADAY", 2, raising=True)
    cagrilan = {}

    def _sahte(durum, formations, aktif_hisseler, *, adet=5, **kwargs):
        cagrilan["adet"] = adet
        return "kısa"

    monkeypatch.setattr("reporting.sakin.gun_sonu_sakin", _sahte)
    assert komutlar._gun_sonu_sakin_mesaji() == "kısa"
    assert cagrilan["adet"] == 2


def test_app_sakin_bicimi_bagliyor():
    """Açılış kodu her iki mesajda da sakin biçimi seçebilmeli."""
    import inspect

    import bot.app as app

    kaynak = inspect.getsource(app.main_loop)
    assert "gunluk_ozet_sakin" in kaynak
    assert "_gun_sonu_sakin_mesaji" in kaynak
    assert "config.OZET_SAKIN" in kaynak
    # Eski uzun biçim kapatılınca hâlâ erişilebilir olmalı.
    assert "notifier.format_daily_summary" in kaynak
    assert '_panel_raporu("", tamamlandi=True)' in kaynak
