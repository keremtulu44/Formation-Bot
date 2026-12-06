# -*- coding: utf-8 -*-
"""Beklenti notu AI yanıtları (ai_prompt/not_yorumu.py) — doğrulama ve karar."""
from __future__ import annotations

import pytest

from ai_prompt import not_yorumu as ny


class _Sonuc:
    def __init__(self, text):
        self.text = text


class _Router:
    def __init__(self, text="", ok=True, hata=None, saglayici=True):
        self.providers = ["sahte"] if saglayici else []
        self.text = text
        self.ok = ok
        self.hata = hata
        self.cagrilar = []

    def ask_bundle(self, payload, **kw):
        self.cagrilar.append((payload, kw))
        if self.hata:
            raise self.hata
        return {"ok": self.ok, "result": _Sonuc(self.text)}


# ------------------------------------------------------------------ dogrula
def test_iki_cumle_gecerli():
    metin = "Veri: 312,40 üstü kapanış henüz gelmedi. Fiyat 308,10'da, 20 mum ortalamasının altında."
    assert ny.dogrula(metin) == metin


def test_uc_cumle_reddedilir():
    assert ny.dogrula("Bir. İki. Üç.") is None


def test_ondalik_ve_kisaltma_cumle_bolmez():
    assert ny.dogrula("Hacim 1.5x ile geldi. Kapanış 312.40 üstünde.") is not None


def test_kelime_siniri():
    assert ny.dogrula(" ".join(["kelime"] * 40) + ".") is not None
    assert ny.dogrula(" ".join(["kelime"] * 41) + ".") is None


def test_yasak_yonlendirme_reddedilir():
    assert ny.dogrula("Hemen al, hedef fiyat 320.") is None
    assert ny.dogrula("Bu bir alım fırsatı.") is None


def test_sorumluluk_metni_reddedilir():
    assert ny.dogrula("Bu yatırım tavsiyesi değildir.") is None


def test_tablo_ve_ham_enum_reddedilir():
    assert ny.dogrula("| a | b |\n| 1 | 2 |") is None
    assert ny.dogrula("Durum KIRILIM_TEYITLI oldu.") is None


def test_bos_ve_tip_hatalari():
    assert ny.dogrula("") is None
    assert ny.dogrula("   \n ") is None
    assert ny.dogrula(None) is None
    assert ny.dogrula(123) is None
    assert ny.dogrula(["a"]) is None


def test_markdown_temizlenir_ve_bosluklar_teklesir():
    assert ny.dogrula("**Veri:**   yok.\nFiyat  1,00'da.") == "Veri: yok. Fiyat 1,00'da."


def test_sinirlar_ozellestirilebilir():
    assert ny.dogrula("Bir. İki. Üç.", max_cumle=3) is not None
    assert ny.dogrula("Bir iki üç.", max_kelime=2) is None


# ------------------------------------------------------------------- _sor
def test_sor_router_yoksa_none():
    assert ny._sor("sistem", "kullanici", router=_Router(saglayici=False)) is None
    assert ny._sor("sistem", "kullanici", router=None) is None


def test_sor_hata_ve_basarisiz_yanit():
    assert ny._sor("s", "k", router=_Router(hata=RuntimeError("zaman aşımı"))) is None
    assert ny._sor("s", "k", router=_Router(text="Bir cümle.", ok=False)) is None


def test_sor_kwargs():
    router = _Router(text="Tek cümle.")
    assert ny._sor("sistem", "kullanici", router=router, toplam_sn=11, saglayici_sn=7) == "Tek cümle."
    payload, kw = router.cagrilar[0]
    assert payload == {"system": "sistem", "user": "kullanici"}
    assert kw["parse_response"] is False
    assert kw["max_total_seconds"] == 11
    assert kw["max_wall_seconds_per_provider"] == 7
    assert kw["read_timeout"] == 7


# --------------------------------------------------------------- giris_ozeti
def test_giris_ozeti_gecerli_yanit():
    router = _Router("Veri: hacim 1,2x. Kapanış 20 mum ortalamasının üstünde.")
    metin = ny.giris_ozeti(sembol="THYAO", not_metni="312 üstü kapanış", kesit="kesit",
                           giris_fiyati=310.0, router=router)
    assert metin.startswith("Veri:")
    sistem, kullanici = router.cagrilar[0][0]["system"], router.cagrilar[0][0]["user"]
    assert "En fazla 2 cümle" in sistem
    assert "SEMBOL: THYAO" in kullanici
    assert "GİRİŞ FİYATI: 310,00" in kullanici
    assert "312 üstü kapanış" in kullanici


def test_giris_ozeti_veri_yok_kurali_sistemde():
    router = _Router("Bu konuda verim yok. Fiyat 310,00'dan 314,50'ye geldi.")
    metin = ny.giris_ozeti(sembol="THYAO", not_metni="haber bekliyorum", kesit="(veri yok)",
                           router=router)
    assert "verim yok" in metin
    assert "Bu konuda verim yok." in router.cagrilar[0][0]["system"]


def test_giris_ozeti_uzun_yanit_reddedilir():
    router = _Router("Bir. İki. Üç. Dört.")
    assert ny.giris_ozeti(sembol="THYAO", not_metni="x", kesit="", router=router) is None


def test_giris_ozeti_fiyat_bilinmiyorsa():
    router = _Router("Tek cümle.")
    ny.giris_ozeti(sembol="THYAO", not_metni="x", kesit="", giris_fiyati=None, router=router)
    assert "GİRİŞ FİYATI: bilinmiyor" in router.cagrilar[0][0]["user"]


# -------------------------------------------------------------- sonuc_karari
@pytest.mark.parametrize("yanit,durum", [
    ("Oldu: 312,40 üstü kapanış geldi.", "oldu"),
    ("Olmadı: fiyat 305'e geriledi.", "olmadi"),
    ("Olmadı: fiyat 305'e geriledi.", "olmadi"),
    ("Karar veremedim: not yön belirtmiyor.", None),
])
def test_sonuc_karari_ayristirma(yanit, durum):
    router = _Router(yanit)
    gelen, metin = ny.sonuc_karari(sembol="THYAO", not_metni="312 üstü", giris_fiyati=310.0,
                                   simdi_fiyati=313.0, yol_metni="yol", router=router)
    assert gelen == durum
    assert metin == yanit


def test_sonuc_karari_belirsiz_yanit():
    router = _Router("Fiyat biraz oynadı.")
    assert ny.sonuc_karari(sembol="THYAO", not_metni="x", giris_fiyati=1.0, simdi_fiyati=1.1,
                           yol_metni="", router=router) == (None, None)


def test_sonuc_karari_kural_ihlali():
    router = _Router("Oldu: bir. İki. Üç.")
    assert ny.sonuc_karari(sembol="THYAO", not_metni="x", giris_fiyati=1.0, simdi_fiyati=1.1,
                           yol_metni="", router=router) == (None, None)


def test_sonuc_karari_sistem_kurali():
    router = _Router("Oldu: kapanış üstte.")
    ny.sonuc_karari(sembol="THYAO", not_metni="x", giris_fiyati=1.0, simdi_fiyati=1.1,
                    yol_metni="giriş 1,00; şimdi 1,10", router=router)
    sistem = router.cagrilar[0][0]["system"]
    assert 'İlk kelime yalnız "Oldu:" veya "Olmadı:"' in sistem
    assert "Karar veremedim:" in sistem
    assert "FİYAT YOLU: giriş 1,00; şimdi 1,10" in router.cagrilar[0][0]["user"]


# ------------------------------------------------------------- haftalik_ders
def test_haftalik_ders_gecerli():
    router = _Router("Kırılımların %61'i korunuyor. Retest tarafı daha güvenilir görünüyor.")
    metin = ny.haftalik_ders(istatistik="Teyitli kırılım: 41 kayıt", not_ozeti="THYAO: x → oldu",
                             router=router)
    assert metin.startswith("Kırılımların")
    kullanici = router.cagrilar[0][0]["user"]
    assert "Teyitli kırılım: 41 kayıt" in kullanici
    assert "THYAO: x → oldu" in kullanici


def test_haftalik_ders_veri_yoksa_sorulmaz():
    router = _Router("Bir şey.")
    assert ny.haftalik_ders(istatistik="", not_ozeti="", router=router) is None
    assert router.cagrilar == []


def test_haftalik_ders_ai_hatasinda_none():
    assert ny.haftalik_ders(istatistik="x", not_ozeti="", router=_Router(hata=OSError("ağ"))) is None
    assert ny.haftalik_ders(istatistik="x", not_ozeti="", router=_Router(text="Bir. İki. Üç.")) is None
