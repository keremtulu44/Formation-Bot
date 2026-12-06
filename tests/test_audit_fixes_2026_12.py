# -*- coding: utf-8 -*-
"""2026-12-06 kapsamlı denetim regresyon testleri."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import pytest

import ileri_test
import karne
import live_state
import oneri
import secrets_redaction
import tutarlilik
from ai_prompt.client import GeminiFreeClient
from ai_prompt.service import _current_secret_values
from bot.notes_service import ufuk_ayristir
from bot.stabil_service import _bars_since_last_sent
from reporting.format import panel_sembol
from state import formation_history
from state.notes import NotDefteri
from weekend_analysis import followup


_IST = ZoneInfo("Europe/Istanbul")


class _SahteAktif:
    def __init__(self, ad="Yükselen Kama", ust=100.0, alt=95.0):
        self.pattern_name = ad
        self.frozen_upper_boundary_at_break = ust
        self.frozen_lower_boundary_at_break = alt


class _SahteSnap:
    def __init__(self):
        self.active = _SahteAktif()
        self.break_dir = 1
        self.state = "KIRILIM_TEYITLI"


class _SahteMotor:
    def process(self, _df, **_kw):
        return _SahteSnap()


def test_tutarlilik_denetle_naive_ve_aware_tz_uyusmazligi():
    """datetime.tz_localize/tz_convert AttributeError yutulmamalı."""
    # Naive bar + tz-aware index (UTC)
    idx_utc = pd.date_range("2026-10-15T07:00:00Z", periods=120, freq="h")
    df_utc = pd.DataFrame(
        {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5}, index=idx_utc
    )
    son_bar_ist = idx_utc[-1].tz_convert("Europe/Istanbul").tz_localize(None)
    kayit_naive = {
        "sembol": "THYAO",
        "tf": "1h",
        "desen": "Yükselen Kama",
        "yon": 1,
        "giris": 100.0,
        "durum": "KIRILIM_TEYITLI",
        "bar": son_bar_ist.isoformat(),
    }
    res1 = tutarlilik.denetle(kayit_naive, df_utc, motor_kur=lambda _tf: _SahteMotor())
    assert res1["sonuc"] == "ayni", res1

    # Aware bar (+03:00) + naive Istanbul index
    idx_naive = idx_utc.tz_convert("Europe/Istanbul").tz_localize(None)
    df_naive = df_utc.copy()
    df_naive.index = idx_naive
    kayit_aware = dict(kayit_naive, bar=idx_utc[-1].tz_convert("Europe/Istanbul").isoformat())
    res2 = tutarlilik.denetle(kayit_aware, df_naive, motor_kur=lambda _tf: _SahteMotor())
    assert res2["sonuc"] == "ayni", res2


def test_tutarlilik_gunluk_naive_simdi_ve_aware_bar_cokmez():
    """gunluk() naive simdi ile aware bar karşılaştırırken TypeError vermemeli."""
    idx = pd.date_range("2026-10-15T10:00:00+03:00", periods=120, freq="h")
    df = pd.DataFrame(
        {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5}, index=idx
    )
    kayit = {
        "sembol": "THYAO",
        "tf": "1h",
        "desen": "Yükselen Kama",
        "yon": 1,
        "giris": 100.0,
        "durum": "KIRILIM_TEYITLI",
        "bar": idx[-1].isoformat(),
    }
    simdi_naive = datetime(2026, 10, 20, 15, 0)
    rapor = tutarlilik.gunluk(
        [kayit],
        getir=lambda _s, _t: df,
        simdi=simdi_naive,
        motor_kur=lambda _tf: _SahteMotor(),
    )
    assert rapor["kontrol"] == 1
    assert rapor["ayni"] == 1


def test_live_state_varsayilan_zaman_istanbul_aware():
    """Render (UTC) sunucuda tarama yaşı +3 saat sapmamalı."""
    ls = live_state.LiveState()
    ls.mark_started()
    ls.begin_scan(beklenen_hisse=1)
    st = ls.status()
    assert datetime.fromisoformat(st["baslangic"]).tzinfo is not None
    assert datetime.fromisoformat(st["son_is_baslangic"]).utcoffset().total_seconds() == 3 * 3600
    ls.finish_scan(son_tarama_hissesi=1)
    st2 = ls.status()
    assert datetime.fromisoformat(st2["son_is_bitis"]).utcoffset().total_seconds() == 3 * 3600
    ls.begin_scan(beklenen_hisse=1)
    ls.fail_scan("deneme")
    st3 = ls.status()
    assert datetime.fromisoformat(st3["son_is_bitis"]).utcoffset().total_seconds() == 3 * 3600


def test_panel_sembol_kirilim_gecersizlesti():
    assert panel_sembol("KIRILIM_GECERSIZLESTI") == "⛔"
    assert panel_sembol("GECERSIZ") == "⛔"
    assert panel_sembol("BASARISIZ_KIRILIM") == "⛔"
    assert panel_sembol("KIRILIM_TEYITLI") == "🚀"
    assert panel_sembol("KIRILIM_BEKLENIYOR") == "🚀"
    assert panel_sembol("RETEST_ONAYLANDI") == "🎯"


def test_not_ufuk_turkce_buyuk_harf_ve_artik_yil():
    now = datetime(2026, 3, 2, 11, 0, tzinfo=_IST)
    gun_nisan, kalan, etiket = ufuk_ayristir("10 NİSAN direnç kırılımı", now)
    assert gun_nisan > 0
    assert kalan == "direnç kırılımı"
    assert "Nis" in etiket

    gun_ekim, kalan2, etiket2 = ufuk_ayristir("15 EKİM bilanço öncesi", now)
    assert gun_ekim > 0
    assert kalan2 == "bilanço öncesi"
    assert "Eki" in etiket2

    # Artık yıl 29 Şubat geçmişse ertesi yıl ValueError Türkçe mesajla döner
    artik_sonra = datetime(2028, 3, 2, 11, 0, tzinfo=_IST)
    with pytest.raises(ValueError, match="Tarih geçersiz"):
        ufuk_ayristir("29 Şubat test", artik_sonra)


def test_not_defteri_birlestir_guncellemede_diske_yazar(tmp_path):
    defter = NotDefteri(str(tmp_path))
    kayit = defter.ekle(
        sembol="THYAO",
        metin="eski",
        giris_zamani="2026-12-01T10:00:00+03:00",
        giris_fiyati=300.0,
        simdi="2026-12-01T10:00:00+03:00",
    )
    assert kayit["id"] == 1
    uzak = {
        "surum": 1,
        "son_id": 1,
        "kayitlar": [{
            **kayit,
            "durum": "tuttu",
            "metin": "guncel",
            "guncelleme": "2026-12-02T10:00:00+03:00",
        }],
    }
    eklenen = defter.birlestir(uzak)
    assert eklenen == 0
    with open(defter.yol, encoding="utf-8") as fh:
        disk = json.load(fh)
    assert disk["kayitlar"][0]["durum"] == "tuttu"
    assert disk["kayitlar"][0]["metin"] == "guncel"


def test_weekend_followup_sqlite_baglantisini_kapatir(tmp_path, monkeypatch):
    acilan = []
    gercek_connect = sqlite3.connect

    class _Izleyici:
        def __init__(self, conn):
            self._conn = conn
            self.kapandi = False

        def close(self):
            self.kapandi = True
            return self._conn.close()

        def __enter__(self):
            self._conn.__enter__()
            return self

        def __exit__(self, *args):
            return self._conn.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self._conn, name)

    def _sarmala(*args, **kwargs):
        iz = _Izleyici(gercek_connect(*args, **kwargs))
        acilan.append(iz)
        return iz

    monkeypatch.setattr(followup.sqlite3, "connect", _sarmala)
    db_path = tmp_path / "decisions.sqlite"
    card = {
        "id": "wk-2026-12-06-THYAO",
        "as_of": "2026-12-04",
        "symbols": ["THYAO"],
        "text": "Hafta sonu izleme notu",
        "conditions": [
            {"symbol": "THYAO", "operator": "above", "level": 305.0, "anchor_close": 300.0}
        ],
    }
    followup.save_decision(db_path, card)
    loaded = followup.load_decision(db_path, card["id"])
    assert loaded is not None and loaded["id"] == card["id"]
    assert len(acilan) == 2 and all(c.kapandi for c in acilan)


def test_gemini_client_models_oneki_temizler():
    istenen_url = []

    def _handler(request: httpx.Request) -> httpx.Response:
        istenen_url.append(str(request.url))
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "tamam"}]}}]},
        )

    client = GeminiFreeClient(
        api_key="test-key",
        model="models/gemini-2.5-flash",
        transport=httpx.MockTransport(_handler),
    )
    assert client.model == "gemini-2.5-flash"
    assert "/models/models/" not in client.endpoint_url
    metin, _rec = client.ask("merhaba", model="models/gemini-2.5-pro")
    assert metin == "tamam"
    assert istenen_url[0].endswith("/models/gemini-2.5-pro:generateContent")


def test_secrets_redaction_ek_basliklar_ve_servis_anahtarlari():
    ornek = (
        "x-api-key: exa_secret_123 "
        "apikey: sb_secret_456 "
        "x-test-key: tst_789 "
        "x-telegram-bot-api-secret-token: wh_000"
    )
    maskeli = secrets_redaction.redact_sensitive_text(ornek)
    for gizli in ("exa_secret_123", "sb_secret_456", "tst_789", "wh_000"):
        assert gizli not in maskeli

    vals = _current_secret_values({
        "EXA_API_KEY": "e1",
        "TELEGRAM_WEBHOOK_SECRET": "w1",
        "TELEGRAM_TEST_KEY": "t1",
    })
    assert set(vals) == {"e1", "w1", "t1"}


def test_ileri_test_ve_stabil_ve_history_istanbul_tz(tmp_path):
    kayit = ileri_test.kayit_olustur({
        "stock_name": "THYAO",
        "timeframe": "1h",
        "pattern_name": "Yükselen Kama",
        "break_dir": 1,
        "critical_price_level": 100.0,
        "timestamp": "2026-10-15T10:00:00",
        "state": "KIRILIM_TEYITLI",
    })
    assert kayit is not None
    assert datetime.fromisoformat(kayit["olusturma"]).tzinfo is not None

    # UTC indeks: 07:00Z == 10:00+03:00 (İstanbul)
    idx_utc = pd.date_range("2026-10-15T07:00:00Z", periods=25, freq="h")
    df_utc = pd.DataFrame(
        {"open": 100.0, "high": 102.0, "low": 99.0, "close": [100.0] * 24 + [105.0]},
        index=idx_utc,
    )
    sonuc = ileri_test.sonuc_hesapla(kayit, df_utc)
    # 10:00 naive İstanbul -> 07:00Z -> tam 24 sonraki bar mevcut olmalı
    assert sonuc is not None and sonuc["yuzde"] == pytest.approx(5.0)

    # _bars_since_last_sent: 06:30Z == 09:30 İstanbul (naive)
    idx_4h = pd.DatetimeIndex([
        pd.Timestamp("2026-10-15 09:30:00"),
        pd.Timestamp("2026-10-15 13:30:00"),
        pd.Timestamp("2026-10-15 17:30:00"),
    ])
    df_4h = pd.DataFrame({"close": [1.0, 2.0, 3.0]}, index=idx_4h)
    assert _bars_since_last_sent(df_4h, "2026-10-15T06:30:00+00:00") == 2

    # formation_history._simdi tz-aware İstanbul
    assert datetime.fromisoformat(formation_history._simdi()).tzinfo is not None

    # oneri.tekrar_mi aware UTC vs naive İstanbul
    oneri.kaydet(
        {
            "metin": "deneme",
            "durum": "onaylandi",
            "cevap_zamani": datetime(2026, 10, 15, 7, 0, tzinfo=timezone.utc).isoformat(),
        },
        data_dir=str(tmp_path),
    )
    assert oneri.tekrar_mi(
        "deneme",
        data_dir=str(tmp_path),
        simdi=datetime(2026, 10, 15, 11, 0),
    ) is True

    # karne naive now ile dedup/buda/aralikta çökmez
    kd = karne.KarneDefteri(str(tmp_path))
    assert kd.formasyon_kaydet("THYAO", "1h", "Simetrik Üçgen", "KIRILIM_TEYITLI", 80.0,
                               "2026-10-15T10:00:00+03:00", now=datetime(2026, 10, 15, 10, 5)) is True
    assert kd.formasyon_kaydet("THYAO", "1h", "Simetrik Üçgen", "KIRILIM_TEYITLI", 80.0,
                               "2026-10-15T10:00:00+03:00", now=datetime(2026, 10, 15, 10, 10)) is False
    assert len(kd.aralikta(datetime(2026, 10, 15, 0, 0), datetime(2026, 10, 15, 23, 59))) == 1
    assert kd.buda(now=datetime(2026, 10, 16, 0, 0)) == 0
