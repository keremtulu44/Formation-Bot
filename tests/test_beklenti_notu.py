# -*- coding: utf-8 -*-
"""Beklenti notu servisi (bot/notes_service.py) ve Supabase aynası."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from bot import notes_service as ns
from config import ISTANBUL_TZ
from state import persistence as sp
from state.notes import (
    DURUM_ACIK,
    DURUM_OLDU,
    DURUM_OLMADI,
    DURUM_SURESI_DOLDU,
    NotDefteri,
)

_GERCEK_UZAK_KAYDET = ns._uzak_kaydet                      # fixture yamalı; gerçek yol bu
def _ist(yil, ay, gun, saat, dakika=0):
    """pytz ile DOĞRU ofset (+03:00); `tzinfo=ISTANBUL_TZ` LMT (+01:56) verir."""
    return ISTANBUL_TZ.localize(datetime(yil, ay, gun, saat, dakika))


PER = _ist(2026, 12, 3, 10)       # Perşembe, seans açık
CUM = _ist(2026, 12, 4, 10)       # Cuma
PAZ = _ist(2026, 12, 5, 10)       # Cumartesi


class _Sonuc:
    def __init__(self, text):
        self.text = text


class _Router:
    def __init__(self, text="", ok=True, hata=None):
        self.providers = ["sahte"]
        self.text = text
        self.ok = ok
        self.hata = hata
        self.cagrilar = []

    def ask_bundle(self, payload, **kw):
        self.cagrilar.append(payload)
        if self.hata:
            raise self.hata
        return {"ok": self.ok, "result": _Sonuc(self.text)}


class _Deque:
    """Saatlik + günlük serisi olan sahte veri yöneticisi."""

    def __init__(self, saatlik=None, gunluk=None, hata=False):
        self.saatlik = saatlik if saatlik is not None else _saatlik()
        self.gunluk = gunluk if gunluk is not None else _gunluk()
        self.hata = hata

    def to_dataframe(self, sembol):
        if self.hata:
            raise RuntimeError("veri yok")
        return self.saatlik

    def to_gunluk_dataframe(self, sembol):
        if self.hata:
            raise RuntimeError("veri yok")
        return self.gunluk


def _saatlik(kapanislar=None, baslangic="2026-12-03 09:30"):
    kapanislar = kapanislar or [300.0 + i for i in range(30)]
    idx = pd.date_range(baslangic, periods=len(kapanislar), freq="1h", tz=ISTANBUL_TZ)
    return pd.DataFrame({
        "open": kapanislar, "high": [c + 1 for c in kapanislar], "low": [c - 1 for c in kapanislar],
        "close": kapanislar, "volume": [1000.0] * len(kapanislar),
    }, index=idx)


def _gunluk(kapanislar=None, baslangic="2026-10-01"):
    kapanislar = kapanislar or [300.0 + 0.1 * i for i in range(40)]
    idx = pd.date_range(baslangic, periods=len(kapanislar), freq="D", tz=ISTANBUL_TZ)
    return pd.DataFrame({"close": kapanislar}, index=idx)


@pytest.fixture(autouse=True)
def defter(tmp_path, monkeypatch):
    d = NotDefteri(data_dir=str(tmp_path))
    ns.defter_ayarla(d)
    monkeypatch.setattr(ns, "_uzak_kaydet", lambda: None)
    monkeypatch.setattr(ns, "_kesit_metni", lambda *a, **k: "KESİT")
    yield d
    ns.defter_ayarla(None)


# ------------------------------------------------------------------- takvim
def test_ufuk_gun_ayristirilir():
    gun, kalan, kaynak = ns.ufuk_ayristir("3 gün içinde 312,40 üstü kapanış bekliyorum", PER)
    assert (gun, kalan, kaynak) == (3, "içinde 312,40 üstü kapanış bekliyorum", "3 gün")


def test_ufuk_islem_gunu_hafta_ay():
    assert ns.ufuk_ayristir("2 işlem günü içinde", PER)[0] == 2
    assert ns.ufuk_ayristir("2 hafta içinde", PER)[0] == 10
    assert ns.ufuk_ayristir("1 ay içinde", PER)[0] == 20


def test_ufuk_yoksa_varsayilan():
    gun, kalan, kaynak = ns.ufuk_ayristir("312,40 üstü kapanış bekliyorum", PER)
    assert gun == 3
    assert kalan == "312,40 üstü kapanış bekliyorum"
    assert kaynak == "varsayılan 3 gün"


def test_ufuk_sifir_reddedilir():
    with pytest.raises(ValueError):
        ns.ufuk_ayristir("0 gün içinde", PER)


def test_ufuk_tarih_ayristirilir():
    gun, kalan, kaynak = ns.ufuk_ayristir("15 Aralık'ta toparlanma bekliyorum", PER)
    assert kalan == "toparlanma bekliyorum"
    assert kaynak == "15 Ara"
    assert 5 <= gun <= 9          # 4 Ara .. 15 Ara arası işlem günleri


def test_ufuk_gecmis_tarih_gelecek_yila_kayar():
    gun, _, kaynak = ns.ufuk_ayristir("1 Ocak toparlanma", PER)
    assert kaynak == "1 Oca"
    assert gun > 15


def test_bitis_seans_acikken_bugunu_sayar():
    assert ns.bitis_tarihi_hesapla(PER, 3) == date(2026, 12, 7)      # Per, Cum, Pzt


def test_bitis_seans_kapaliysa_yarindan_baslar():
    aksam = PER.replace(hour=19)
    assert ns.bitis_tarihi_hesapla(aksam, 3) == date(2026, 12, 8)    # Cum, Pzt, Sal


def test_bitis_hafta_sonu_sonraki_islem_gununden_baslar():
    assert ns.bitis_tarihi_hesapla(PAZ, 1) == date(2026, 12, 7)


def test_bitis_sinirlar():
    assert ns.bitis_tarihi_hesapla(PER, 0) == ns.bitis_tarihi_hesapla(PER, 1)
    assert (ns.bitis_tarihi_hesapla(PER, 500) - PER.date()).days <= 90


# ------------------------------------------------------------------ koşullar
@pytest.mark.parametrize("metin,beklenen", [
    ("312,40 üstü kapanış", ("ustu", 312.4, "1d")),
    ("305 altı kapanış", ("alti", 305.0, "1d")),
    ("4s 305 altı", ("alti", 305.0, "4h")),
    ("2s 12.5 üzerinde", ("ustu", 12.5, "2h")),
])
def test_seviye_kosulu(metin, beklenen):
    assert ns.seviye_kosulu(metin) == beklenen


@pytest.mark.parametrize("metin", ["haber bekliyorum", "312,40", "üstü", "0 üstü"])
def test_seviye_kosulu_yok(metin):
    assert ns.seviye_kosulu(metin) is None


def test_erken_kontrol_kosul_saglandi():
    kayit = {"sembol": "THYAO", "metin": "312,40 üstü kapanış", "giris_zamani": PER.isoformat()}
    gunluk = _gunluk([300.0] * 14 + [315.0], baslangic="2026-11-20")   # son bar 04 Ara
    zaman, kapanis = ns.erken_kontrol(kayit, CUM, _Deque(gunluk=gunluk))
    assert kapanis == 315.0
    assert zaman.startswith("04 Ara")


def test_erken_kontrol_kosul_saglanmadi():
    kayit = {"sembol": "THYAO", "metin": "312,40 üstü kapanış", "giris_zamani": PER.isoformat()}
    assert ns.erken_kontrol(kayit, CUM, _Deque(gunluk=_gunluk([300.0] * 15, baslangic="2026-11-20"))) is None
    assert ns.erken_kontrol(kayit, CUM, None) is None


def test_erken_kontrol_veri_hatasinda_none():
    kayit = {"sembol": "THYAO", "metin": "305 altı", "giris_zamani": PER.isoformat()}
    assert ns.erken_kontrol(kayit, CUM, _Deque(hata=True)) is None


# ------------------------------------------------------------------ komutlar
def test_not_olustur_kaydeder_ve_ai_ozeti_ekler():
    router = _Router("Veri: hacim 1,2x. Kapanış 20 mum ortalamasının üstünde.")
    cevap = ns.not_olustur("THYAO 3 gün içinde 312,40 üstü kapanış bekliyorum",
                           now=PER, deque_manager=_Deque(), router=router)
    assert "✍️ Kaydedildi · THYAO · 03 Ara 10:00 · hatırlatma 07 Ara 18:45 (3 işlem günü)" in cevap
    assert "Giriş fiyatı: 329,00" in cevap
    assert "🤖 Veri: hacim 1,2x." in cevap
    assert cevap.endswith("📌 yatırım tavsiyesi değildir")
    kayit = ns._defter().kayitlar()[0]
    assert kayit["durum"] == DURUM_ACIK
    assert kayit["ufuk_islem_gunu"] == 3
    assert kayit["giris_fiyati"] == 329.0
    assert kayit["ai_ozet"].startswith("Veri:")
    assert kayit["hatirlatma_zamani"].startswith("2026-12-07T18:45")


def test_not_olustur_ai_hatasinda_yine_kaydeder():
    cevap = ns.not_olustur("THYAO yükseliş bekliyorum", now=PER, deque_manager=_Deque(),
                           router=_Router(hata=OSError("ağ")))
    assert "🤖 Veri özeti üretilemedi; not kaydedildi." in cevap
    assert ns._defter().kayitlar()[0]["ai_ozet"] == ""


def test_not_olustur_kullanimsiz_ve_gecersiz_sembol():
    assert "Kullanım: /not SEMBOL" in ns.not_olustur("THYAO", now=PER)
    assert "tarama evrenindeki bir BIST hissesi değil" in ns.not_olustur("XYZABC bir şey", now=PER)
    assert "tarama evrenindeki bir BIST hissesi değil" in ns.not_olustur("XU100 yükselir", now=PER)


def test_not_olustur_kisa_ve_uzun_metin():
    assert "çok kısa" in ns.not_olustur("THYAO ab", now=PER)
    assert "en fazla 300 karakter" in ns.not_olustur("THYAO " + "x" * 400, now=PER)


def test_not_olustur_gecmis_ozeti():
    ns.not_olustur("THYAO ilk beklenti", now=PER, deque_manager=_Deque(), router=_Router("Bir."))
    d = ns._defter()
    d.guncelle(1, durum=DURUM_OLDU)
    cevap = ns.not_olustur("THYAO ikinci beklenti", now=PER, deque_manager=_Deque(),
                           router=_Router("İki."))
    assert "Daha önce: 1 beklenti, 1'i oldu." in cevap


def test_not_olustur_acik_not_siniri(monkeypatch):
    monkeypatch.setattr(ns.config, "NOT_MAKS_ACIK", 2)
    ns.not_olustur("THYAO birinci beklenti", now=PER, deque_manager=_Deque(), router=_Router("Bir."))
    ns.not_olustur("BIMAS ikinci beklenti", now=PER, deque_manager=_Deque(), router=_Router("İki."))
    cevap = ns.not_olustur("ASELS üçüncü beklenti", now=PER, deque_manager=_Deque(), router=_Router("Üç."))
    assert "En fazla 2 açık not var" in cevap
    assert len(ns._defter().kayitlar()) == 2


def test_not_olustur_ai_kapali(monkeypatch):
    monkeypatch.setattr(ns.config, "NOT_AI", False)
    cevap = ns.not_olustur("THYAO yükseliş", now=PER, deque_manager=_Deque(), router=None)
    assert "🤖" not in cevap


def test_notlari_listele_bos_ve_dolu():
    assert "Henüz beklenti notun yok" in ns.notlari_listele()
    ns.not_olustur("THYAO 3 gün içinde 312 üstü", now=PER, deque_manager=_Deque(),
                   router=_Router("Bir."))
    metin = ns.notlari_listele()
    assert "✍️ Beklenti notların (1 açık)" in metin
    assert "#1 THYAO · 03 Ara → 07 Ara · açık" in metin
    assert '"3 gün içinde 312 üstü"' in metin    # not TAM saklanır; ufuk tarihlerde görünür


def test_not_sonuc_ve_sil():
    ns.not_olustur("THYAO yükseliş", now=PER, deque_manager=_Deque(), router=_Router("Bir."))
    assert "Kullanım" in ns.not_sonuc_ayarla("1", now=CUM)
    assert "sayı olmalı" in ns.not_sonuc_ayarla("abc oldu", now=CUM)
    assert "'oldu' ya da 'olmadı'" in ns.not_sonuc_ayarla("1 belki", now=CUM)
    assert "yok" in ns.not_sonuc_ayarla("9 oldu", now=CUM)
    assert "işaretlendi" in ns.not_sonuc_ayarla("1 olmadı", now=CUM)
    assert ns._defter().getir(1)["durum"] == DURUM_OLMADI
    assert "yok" in ns.not_sil("9")
    assert "silindi" in ns.not_sil("#1")
    assert ns._defter().kayitlar() == []


# --------------------------------------------------------------- hatırlatma
def _not_ekle(metin="312,40 üstü kapanış", *, now=PER, gun=3, fiyat=310.0):
    d = ns._defter()
    bitis = ns.bitis_tarihi_hesapla(now, gun)
    return d.ekle(
        sembol="THYAO", metin=metin, giris_zamani=now.isoformat(), giris_fiyati=fiyat,
        ufuk_islem_gunu=gun, bitis_tarihi=bitis.isoformat(),
        hatirlatma_zamani=ISTANBUL_TZ.localize(
            datetime.combine(bitis, ns.HATIRLATMA_SAATI)).isoformat(),
    )


def test_hatirlatma_ai_oldu_derse_not_kapanir():
    _not_ekle()
    now = _ist(2026, 12, 7, 18, 45)
    saatlik = _saatlik([310.0] * 20 + [314.0, 315.0, 316.0])
    mesajlar = ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(saatlik=saatlik),
                                      router=_Router("Oldu: kapanış 312,40 üstünde."))
    assert len(mesajlar) == 1
    assert "⏰ Not hatırlatması · THYAO" in mesajlar[0]
    assert "Fiyat: 310,00 → 316,00 (%+1,9)" in mesajlar[0]
    assert "🤖 Oldu: kapanış 312,40 üstünde." in mesajlar[0]
    kayit = ns._defter().getir(1)
    assert kayit["durum"] == DURUM_OLDU
    assert kayit["hatirlatildi"] is True
    assert kayit["sonuc_fiyati"] == 316.0
    # Aynı gün ikinci çağrı mesaj üretmez.
    assert ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(saatlik=saatlik),
                                  router=_Router("Oldu: x.")) == []


def test_hatirlatma_ai_olmadı_derse():
    _not_ekle()
    now = _ist(2026, 12, 7, 18, 45)
    mesajlar = ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(),
                                      router=_Router("Olmadı: fiyat geriledi."))
    assert "🤖 Olmadı: fiyat geriledi." in mesajlar[0]
    assert ns._defter().getir(1)["durum"] == DURUM_OLMADI


def test_hatirlatma_ai_karar_veremezse_not_acik_kalir():
    _not_ekle()
    now = _ist(2026, 12, 7, 18, 45)
    mesajlar = ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(),
                                      router=_Router("Karar veremedim: yön belirtilmemiş."))
    assert "🤖 Karar veremedim" in mesajlar[0]
    kayit = ns._defter().getir(1)
    assert kayit["durum"] == DURUM_SURESI_DOLDU      # açık ama bir daha sormaz
    assert ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(),
                                  router=_Router("Oldu: x.")) == []


def test_hatirlatma_ai_hatasinda_not_acik_kalir():
    _not_ekle()
    now = _ist(2026, 12, 7, 18, 45)
    mesajlar = ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(),
                                      router=_Router(hata=TimeoutError("zaman aşımı")))
    assert "AI kararı üretilemedi; not açık kaldı" in mesajlar[0]
    assert ns._defter().getir(1)["durum"] == DURUM_SURESI_DOLDU


def test_hatirlatma_zamani_gelmeden_mesaj_yok():
    _not_ekle()
    erken = _ist(2026, 12, 7, 18, 44)
    assert ns.gunluk_not_kontrolu(now=erken, deque_manager=_Deque(), router=_Router("Oldu: x.")) == []
    assert ns._defter().getir(1)["durum"] == DURUM_ACIK


def test_hatirlatma_fiyat_verisi_yoksa():
    _not_ekle()
    now = _ist(2026, 12, 7, 18, 45)
    mesajlar = ns.gunluk_not_kontrolu(now=now, deque_manager=None, router=_Router("Oldu: x."))
    assert "Fiyat verisi alınamadı." in mesajlar[0]


def test_erken_gerceklesme_tek_mesaj():
    _not_ekle(metin="312,40 üstü kapanış")
    now = _ist(2026, 12, 4, 18, 45)
    gunluk = _gunluk([300.0] * 14 + [315.0], baslangic="2026-11-20")
    mesajlar = ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(gunluk=gunluk),
                                      router=_Router("Oldu: x."))
    assert len(mesajlar) == 1
    assert "⏰ Notun gerçekleşti · THYAO" in mesajlar[0]
    assert "Kapanış 315,00" in mesajlar[0]
    assert ns._defter().getir(1)["durum"] == DURUM_OLDU
    assert ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(gunluk=gunluk),
                                  router=_Router("Oldu: x.")) == []


def test_erken_kontrol_gunluk_kontrolde_ai_uzerine_yazmaz():
    _not_ekle(metin="312,40 üstü kapanış")
    now = _ist(2026, 12, 4, 18, 45)
    ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(gunluk=_gunluk([300.0] * 14 + [315.0],
                                                                        baslangic="2026-11-20")),
                           router=_Router("Olmadı: asla çağrılmamalı."))
    assert "asla çağrılmamalı" not in (ns._defter().getir(1)["ai_sonuc"] or "")


# --------------------------------------------------------------------- karne
def test_haftalik_not_ozeti():
    assert ns.haftalik_not_ozeti(PER) == ""
    assert ns.not_ozeti_metni(PER) == ""
    d = ns._defter()
    d.ekle(sembol="THYAO", metin="312 üstü", giris_zamani=PER.isoformat(), simdi=PER.isoformat())
    d.ekle(sembol="BIMAS", metin="540 üstü", giris_zamani=PER.isoformat(), simdi=PER.isoformat())
    d.guncelle(2, durum=DURUM_OLDU)
    d.ekle(sembol="ASELS", metin="90 üstü", giris_zamani=PER.isoformat(), simdi=PER.isoformat())
    d.guncelle(3, durum=DURUM_OLMADI)
    eski = PER - timedelta(days=9)
    d.ekle(sembol="TUPRS", metin="eski", giris_zamani=eski.isoformat(), simdi=eski.isoformat())
    metin = ns.haftalik_not_ozeti(PER)
    assert "✍️ Beklentilerin (son 7 gün)" in metin
    assert "3 kayıt · 1 oldu · 1 olmadı · 1 açık" in metin
    assert "TUPRS" not in metin
    ozet = ns.not_ozeti_metni(PER)
    assert 'THYAO: "312 üstü" → açık' in ozet
    assert 'BIMAS: "540 üstü" → oldu' in ozet


# ------------------------------------------------------------- uzak ayna
class _Store:
    def __init__(self, veri=None, writable=True, hata=False):
        self.veri = veri or {}
        self.writable = writable
        self.hata = hata
        self.yazilan = {}

    def get_many(self, anahtarlar):
        if self.hata:
            raise RuntimeError("ağ")
        return {k: self.veri.get(k) for k in anahtarlar}

    def upsert(self, anahtar, deger):
        if self.hata:
            raise RuntimeError("ağ")
        self.yazilan[anahtar] = deger
        return True


def test_ayna_kaydet_ve_yukle(tmp_path):
    d = NotDefteri(data_dir=str(tmp_path))
    d.ekle(sembol="THYAO", metin="312 üstü", giris_zamani=PER.isoformat())
    store = _Store()
    assert sp.not_defteri_kaydet(d, store) is True
    assert "state:beklenti_notlari" in store.yazilan
    assert store.yazilan["state:beklenti_notlari"]["kayitlar"][0]["sembol"] == "THYAO"

    yeni = NotDefteri(data_dir=str(tmp_path / "baska"))
    assert sp.not_defteri_yukle(yeni, _Store(store.yazilan)) == 1
    assert yeni.kayitlar()[0]["metin"] == "312 üstü"


def test_ayna_hatalari_sessiz():
    d = NotDefteri(data_dir="/tmp/yok-boyle-bir-dizin-not-testi")
    assert sp.not_defteri_yukle(d, None) == 0
    assert sp.not_defteri_kaydet(d, None) is False
    assert sp.not_defteri_yukle(d, _Store(hata=True)) == 0
    assert sp.not_defteri_kaydet(d, _Store(hata=True)) is False
    assert sp.not_defteri_kaydet(d, _Store(writable=False)) is False
    assert sp.not_defteri_yukle(d, _Store({"state:beklenti_notlari": "bozuk"})) == 0


# ----------------------------------------------------------- dar ayna cephe
class _HamStore:
    def __init__(self, veri=None, writable=True, hata=False):
        self.veri = veri or {}
        self.writable = writable
        self.hata = hata
        self.okunan = []
        self.yazilan = []

    def get_many(self, anahtarlar):
        self.okunan.append(list(anahtarlar))
        if self.hata:
            raise RuntimeError("ağ")
        return {k: self.veri.get(k) for k in anahtarlar}

    def upsert(self, anahtar, deger):
        self.yazilan.append(anahtar)
        if self.hata:
            raise RuntimeError("ağ")
        return True


def test_cephe_yalniz_not_anahtarini_okur():
    from state import notes_mirror as nm

    ham = _HamStore({"state:beklenti_notlari": {"kayitlar": []}})
    cephe = nm.NotesOnlyStore(ham)
    assert cephe.get_many(["state:beklenti_notlari"]) == {"state:beklenti_notlari": {"kayitlar": []}}
    assert ham.okunan == [["state:beklenti_notlari"]]
    assert cephe.get_many(["state:son_tarama"]) == {}
    assert len(ham.okunan) == 1                              # yabancı anahtar alt store'a gitmedi
    assert cephe.get_many(["state:beklenti_notlari", "state:karne_defteri"]) == {
        "state:beklenti_notlari": {"kayitlar": []}}
    assert ham.okunan[-1] == ["state:beklenti_notlari"]


def test_cephe_yalniz_not_anahtarini_yazar():
    from state import notes_mirror as nm

    ham = _HamStore()
    cephe = nm.NotesOnlyStore(ham)
    assert cephe.upsert("state:beklenti_notlari", {"a": 1}) is True
    assert ham.yazilan == ["state:beklenti_notlari"]
    assert cephe.upsert("state:son_tarama", {"a": 1}) is False
    assert ham.yazilan == ["state:beklenti_notlari"]      # yabancı anahtar denenmedi


def test_cephe_salt_okunur_ve_hata_durumu():
    from state import notes_mirror as nm

    assert nm.NotesOnlyStore(_HamStore(writable=False)).upsert("state:beklenti_notlari", {}) is False
    assert nm.NotesOnlyStore(_HamStore(hata=True)).upsert("state:beklenti_notlari", {}) is False
    assert nm.NotesOnlyStore(_HamStore(hata=True)).get_many(["state:beklenti_notlari"]) is None
    assert nm.NotesOnlyStore(_HamStore()).get_many([]) == {}


def test_yazici_kurulumu_ve_onbellegi(monkeypatch):
    from state import notes_mirror as nm

    cagrilar = []

    class _Sahte:
        writable = True

        @classmethod
        def from_env(cls, read_only=False):
            cagrilar.append(read_only)
            return cls()

    import supabase_store

    monkeypatch.setattr(supabase_store, "SupabaseStore", _Sahte)
    nm.sifirla()
    yazici = nm.not_yazici()
    assert isinstance(yazici, nm.NotesOnlyStore)
    assert cagrilar == [False]
    assert nm.not_yazici() is yazici                       # ikinci çağrı yeniden kurmaz
    assert cagrilar == [False]
    nm.sifirla()


def test_yazici_supabase_yoksa_none(monkeypatch):
    from state import notes_mirror as nm

    class _Yok:
        @classmethod
        def from_env(cls, read_only=False):
            return None

    import supabase_store

    monkeypatch.setattr(supabase_store, "SupabaseStore", _Yok)
    nm.sifirla()
    assert nm.not_yazici() is None
    nm.sifirla()


def test_uzak_store_secimi(monkeypatch):
    import main
    from state import notes_mirror as nm

    genel = _HamStore(writable=False)
    yazici = nm.NotesOnlyStore(_HamStore())
    monkeypatch.setattr(main, "_supabase_store_ref", genel)
    monkeypatch.setattr(nm, "not_yazici", lambda: yazici)
    monkeypatch.setattr(ns.config, "NOT_UZAK_YAZMA", True)
    assert ns._uzak_store() is yazici
    monkeypatch.setattr(ns.config, "NOT_UZAK_YAZMA", False)
    assert ns._uzak_store() is genel
    monkeypatch.setattr(ns.config, "NOT_UZAK_YAZMA", True)
    monkeypatch.setattr(nm, "not_yazici", lambda: None)
    assert ns._uzak_store() is genel


def test_not_olustur_uzak_aynaya_yazar(monkeypatch):
    import main
    from state import notes_mirror as nm

    ham = _HamStore()
    monkeypatch.setattr(main, "_supabase_store_ref", None)
    monkeypatch.setattr(nm, "not_yazici", lambda: nm.NotesOnlyStore(ham))
    monkeypatch.setattr(ns, "_uzak_kaydet", _GERCEK_UZAK_KAYDET)  # gerçek yazım yolu
    ns.not_olustur("THYAO yükseliş bekliyorum", now=PER, deque_manager=_Deque(),
                   router=_Router("Bir."))
    assert ham.yazilan == ["state:beklenti_notlari", "state:beklenti_notlari"]
    assert ham.yazilan.count("state:beklenti_notlari") == 2      # kayıt + AI özeti


def test_hatirlatma_zamani_istanbul_ofsetiyle_kaydedilir():
    kayit = _not_ekle()
    assert kayit["hatirlatma_zamani"] == "2026-12-07T18:45:00+03:00"
    assert ns._zaman(kayit["hatirlatma_zamani"]).hour == 18


def test_veri_kesiti_talimat_kismini_atr():
    kompakt = ("Ana TF ağırlıklı görüş ver.\n"
               "Şu üç başlığı sırayla kullan: 🧭 Mevcut durum / 🔎 Bağlam. 120–180 kelime.\n\n"
               "GRAFİK VERİSİ | THYAO | kesit 03.12 18:45\n"
               "1H GRAFİK\nKapanış=276,46.\n")
    kesit = ns._veri_kesiti(kompakt)
    assert kesit.startswith("GRAFİK VERİSİ | THYAO")
    assert "120–180 kelime" not in kesit
    assert "Kapanış=276,46." in kesit
    assert ns._veri_kesiti("başlıksız metin") == "başlıksız metin"
    assert ns._veri_kesiti(None) == ""


def test_kisa_kesit_yedegi():
    df = _saatlik([300.0 + i for i in range(30)])
    kesit = ns._kisa_kesit(df)
    assert "Son kapanışlar:" in kesit
    assert "20 mum ortalaması" in kesit
    assert ns._kisa_kesit(None) == "(veri yok)"


def test_not_kontrolu_sure_butcesi(monkeypatch):
    """Bütçe aşılınca kalan notlar açık kalır ve mesaj üretilmez."""
    _not_ekle()
    d = ns._defter()
    d.ekle(sembol="BIMAS", metin="540 üstü", giris_zamani=PER.isoformat(),
           hatirlatma_zamani=_ist(2026, 12, 7, 18, 45).isoformat())
    d.ekle(sembol="ASELS", metin="90 üstü", giris_zamani=PER.isoformat(),
           hatirlatma_zamani=_ist(2026, 12, 7, 18, 45).isoformat())
    saat = {"n": 0}

    class _YavasRouter(_Router):
        def ask_bundle(self, payload, **kw):
            saat["n"] += 1
            _time.sleep(0.05)
            return super().ask_bundle(payload, **kw)

    import time as _time
    now = _ist(2026, 12, 7, 18, 45)
    mesajlar = ns.gunluk_not_kontrolu(now=now, deque_manager=_Deque(),
                                      router=_YavasRouter("Oldu: x."), maks_sn=0.08)
    assert len(mesajlar) == 2                      # üçüncü not bütçe dolunca atlandı
    assert ns._defter().getir(3)["durum"] == DURUM_ACIK


def test_defter_kapanmis_eski_kayitlari_budar(tmp_path):
    d = NotDefteri(data_dir=str(tmp_path))
    for i in range(12):
        d.ekle(sembol="THYAO", metin=f"not {i}", giris_zamani=PER.isoformat())
    for i in range(1, 11):
        d.guncelle(i, durum=DURUM_OLDU)
    assert d.buda(saklama_adet=3) == 7
    kalan = [k["id"] for k in d.kayitlar()]
    assert kalan == [8, 9, 10, 11, 12]        # en yeni 3 kapanmış + 2 açık
    assert d.getir(12)["durum"] == DURUM_ACIK
    assert d.buda(saklama_adet=3) == 0
