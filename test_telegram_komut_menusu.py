# -*- coding: utf-8 -*-
"""Telegram komut menüsü + menü düğmesi eşitlemesi (ağ yok, sahte API)."""
from __future__ import annotations

import json

import pytest

import acilis_metinleri as metinler
import telegram_komut_menusu as M


class SahteAPI:
    """`kanal_acilis.TelegramAPI.cagri` sözleşmesini taklit eder."""

    def __init__(self, komutlar=None, dugme=None, hata=None):
        self.cagrilar: list[tuple[str, dict]] = []
        self.komutlar = dict(komutlar or {})      # scope type -> liste | Exception
        self.dugme = dict(dugme or {})            # chat_id -> dict | Exception
        self.hata = dict(hata or {})              # method -> mesaj

    def cagri(self, method, **params):
        self.cagrilar.append((method, params))
        if method in self.hata:
            raise RuntimeError(self.hata[method])
        if method == "getMyCommands":
            scope = params.get("scope") or {}
            deger = self.komutlar.get(scope.get("type"), [])
            if isinstance(deger, Exception):
                raise deger
            return deger
        if method == "getChatMenuButton":
            deger = self.dugme.get(params.get("chat_id"), {"type": "commands"})
            if isinstance(deger, Exception):
                raise deger
            return deger
        if method in {"setMyCommands", "setChatMenuButton"}:
            return True
        raise AssertionError(f"beklenmeyen metot: {method}")

    def metotlar(self):
        return [m for m, _ in self.cagrilar]

    def yazmalar(self, method):
        return [p for m, p in self.cagrilar if m == method]


def _istenen(scope_tipi, ciftler):
    return M.komut_yukle(ciftler)


# --- 1) Tanım kuralları ------------------------------------------------------

def test_komut_yukle_gecerli_listeyi_telegram_yukune_cevirir():
    assert M.komut_yukle([("menu", "Ana menü"), ("durum", "Durum")]) == [
        {"command": "menu", "description": "Ana menü"},
        {"command": "durum", "description": "Durum"},
    ]


@pytest.mark.parametrize("ad", ["", "Menu", "sıkışanlar", "a" * 33, "ha-lf", "boşluk var"])
def test_komut_yukle_gecersiz_adi_reddeder(ad):
    with pytest.raises(M.MenuHatasi):
        M.komut_yukle([(ad, "açıklama")])


@pytest.mark.parametrize("aciklama", ["", "x" * (M.ACIKLAMA_SINIRI + 1)])
def test_komut_yukle_aciklama_sinirini_uygular(aciklama):
    with pytest.raises(M.MenuHatasi):
        M.komut_yukle([("menu", aciklama)])


def test_komut_yukle_tekrar_ve_sinir():
    with pytest.raises(M.MenuHatasi):
        M.komut_yukle([("menu", "bir"), ("menu", "iki")])
    with pytest.raises(M.MenuHatasi):
        M.komut_yukle([])
    with pytest.raises(M.MenuHatasi):
        M.komut_yukle([(f"k{i}", "x") for i in range(M.KOMUT_SINIRI + 1)])


def test_tanimlar_telegram_kurallarina_uyar_ve_dm_ozel_komut_sizmaz():
    for ciftler in (metinler.VARSAYILAN_KOMUT_MENUSU, metinler.PUBLIC_ADMIN_KOMUT_MENUSU,
                    metinler.DM_KOMUT_MENUSU):
        M.komut_yukle(ciftler)  # hata fırlatmaz
    varsayilan = {ad for ad, _ in metinler.VARSAYILAN_KOMUT_MENUSU}
    public = {ad for ad, _ in metinler.PUBLIC_ADMIN_KOMUT_MENUSU}
    dm = {ad for ad, _ in metinler.DM_KOMUT_MENUSU}
    assert not {"ai", "piyasa", "sohbet", "test"} & (varsayilan | public)
    assert {"ai", "piyasa", "sohbet", "test"} <= dm
    assert {"start", "menu", "durum", "yardim"} <= varsayilan
    assert {"start", "menu"} <= dm
    assert public <= dm | {"iptal"}          # grup listesi DM'de de bulunur
    assert not {"tara", "grafik"} & public    # ağır komutlar gruba girmez
    assert {"tara", "grafik"} <= dm


def test_menu_komutlari_bot_tarafindan_islenir():
    """Menüde yazan her komut gerçekten çalışıyor olmalı (hayalet komut yok)."""
    from bot.commands import TELEGRAM_KOMUTLARI

    yazilan = {ad for ciftler in (metinler.VARSAYILAN_KOMUT_MENUSU,
                                  metinler.PUBLIC_ADMIN_KOMUT_MENUSU,
                                  metinler.DM_KOMUT_MENUSU) for ad, _ in ciftler}
    # `/iptal` dinleyicide özel olarak ele alınır (akış iptali), tabloda yoktur.
    assert yazilan - {"iptal"} <= set(TELEGRAM_KOMUTLARI)
    assert "iptal" in yazilan


def test_grup_menusundeki_her_komut_publicte_gercekten_calisir():
    """Menüde yazan ama grupta reddedilen komut kalmasın (menü ↔ kapı kayması)."""
    from bot.commands import _public_komut_adlari

    public_adlar = _public_komut_adlari()
    for ad, _ in metinler.PUBLIC_ADMIN_KOMUT_MENUSU:
        assert ad in public_adlar, f"/{ad} grup menüsünde ama public kapıda yok"
    for ad, _ in metinler.VARSAYILAN_KOMUT_MENUSU:
        assert ad in public_adlar, f"/{ad} varsayılan menüde ama public kapıda yok"


def test_kapsam_listesi_dm_yalniz_sayisal_kimlikte_kurulur():
    etiketler = [e for e, _, _ in M.kapsam_listesi("12345678")]
    assert etiketler == ["varsayilan", "grup_yoneticileri", "sahip_dm"]
    assert M.kapsam_listesi("12345678")[-1][1] == {"type": "chat", "chat_id": 12345678}
    assert [e for e, _, _ in M.kapsam_listesi("@kullanici")] == ["varsayilan", "grup_yoneticileri"]
    assert [e for e, _, _ in M.kapsam_listesi("-100123")] == ["varsayilan", "grup_yoneticileri"]
    assert [e for e, _, _ in M.kapsam_listesi("")] == ["varsayilan", "grup_yoneticileri"]


# --- 2) Eşitleme --------------------------------------------------------------

def test_senkronize_et_ayniysa_hicbir_sey_yazmaz():
    api = SahteAPI(
        komutlar={
            "default": _istenen("default", metinler.VARSAYILAN_KOMUT_MENUSU),
            "all_chat_administrators": _istenen("admin", metinler.PUBLIC_ADMIN_KOMUT_MENUSU),
            "chat": _istenen("dm", metinler.DM_KOMUT_MENUSU),
        },
        dugme={None: {"type": "commands"}, 12345678: {"type": "default"}},
    )
    sonuc = M.senkronize_et(api, "12345678")
    assert sonuc["komutlar"] == {"varsayilan": "ayni", "grup_yoneticileri": "ayni", "sahip_dm": "ayni"}
    assert sonuc["menu_butonu"] == {"varsayilan": "ayni", "sahip_dm": "ayni"}
    assert "setMyCommands" not in api.metotlar()
    assert "setChatMenuButton" not in api.metotlar()
    # Yalnız okuma: 3 kapsam + 2 düğme.
    assert api.metotlar().count("getMyCommands") == 3
    assert api.metotlar().count("getChatMenuButton") == 2


def test_senkronize_et_farkta_yazar_ve_dm_kapsami_dogru():
    api = SahteAPI(
        komutlar={"default": [{"command": "eski", "description": "eski"}],
                  "all_chat_administrators": [], "chat": None},
        dugme={None: {"type": "web_app", "text": "Uygulama", "web_app": {"url": "https://x"}},
               12345678: {"type": "web_app", "text": "Uygulama", "web_app": {"url": "https://x"}}},
    )
    sonuc = M.senkronize_et(api, "12345678")
    assert sonuc["komutlar"] == {"varsayilan": "yazildi", "grup_yoneticileri": "yazildi",
                                 "sahip_dm": "okunamadi_yazildi"}
    assert sonuc["menu_butonu"] == {"varsayilan": "yazildi", "sahip_dm": "yazildi"}
    yazmalar = api.yazmalar("setMyCommands")
    assert [p["scope"] for p in yazmalar] == [
        {"type": "default"}, {"type": "all_chat_administrators"}, {"type": "chat", "chat_id": 12345678}]
    assert yazmalar[0]["commands"] == _istenen("default", metinler.VARSAYILAN_KOMUT_MENUSU)
    assert yazmalar[2]["commands"] == _istenen("dm", metinler.DM_KOMUT_MENUSU)
    assert api.yazmalar("setChatMenuButton") == [
        {"menu_button": {"type": "commands"}},
        {"chat_id": 12345678, "menu_button": {"type": "commands"}},
    ]


def test_okuma_hatasi_yazmayi_engellemez_yazma_hatasi_diger_kapsami_bozmaz():
    class IlkYazmaPatlar(SahteAPI):
        def cagri(self, method, **params):
            if method == "setMyCommands" and not any(m == "setMyCommands" for m, _ in self.cagrilar):
                self.cagrilar.append((method, params))
                raise RuntimeError("Telegram reddetti")
            return super().cagri(method, **params)

    api = IlkYazmaPatlar(komutlar={"default": RuntimeError("ağ"), "chat": RuntimeError("ağ")})
    sonuc = M.menuleri_senkronize_et(api, "12345678")
    # İlk yazma hatası sonraki kapsamları durdurmaz; okunamayan kapsam yine de yazılır.
    assert sonuc == {"varsayilan": "yazilamadi", "grup_yoneticileri": "yazildi",
                     "sahip_dm": "okunamadi_yazildi"}
    assert api.metotlar().count("setMyCommands") == 3


def test_menu_butonu_okunamazsa_yazilmaz():
    api = SahteAPI(dugme={None: RuntimeError("ağ"), 12345678: RuntimeError("ağ")})
    assert M.menu_butonu_senkronize_et(api, "12345678") == {"varsayilan": "okunamadi",
                                                           "sahip_dm": "okunamadi"}
    assert "setChatMenuButton" not in api.metotlar()


def test_menu_butonu_ayarla_yalniz_desteklenen_tipler():
    api = SahteAPI()
    assert M.menu_butonu_ayarla(api) is True
    assert api.yazmalar("setChatMenuButton") == [{"menu_button": {"type": "commands"}}]
    with pytest.raises(M.MenuHatasi):
        M.menu_butonu_ayarla(api, tur="web_app")


# --- 3) Açılış eşitlemesi -----------------------------------------------------

def test_acilista_senkronize_et_kapaliysa_aga_cikmaz():
    api = SahteAPI()
    assert M.acilista_senkronize_et("123:ABC", "1", env={"TELEGRAM_KOMUT_MENUSU_OTO": "0"},
                                    api=api) == {"durum": "kapali"}
    assert api.cagrilar == []


def test_acilista_senkronize_et_token_yoksa_aga_cikmaz():
    assert M.acilista_senkronize_et("", "1", env={}) == {"durum": "token_yok"}


def test_acilista_senkronize_et_varsayilan_acik():
    api = SahteAPI(komutlar={"default": [], "all_chat_administrators": [], "chat": []},
                   dugme={None: {"type": "commands"}, 12345678: {"type": "default"}})
    sonuc = M.acilista_senkronize_et("123:ABC", "12345678", env={}, api=api)
    assert sonuc["durum"] == "ok"
    assert sonuc["komutlar"]["varsayilan"] == "yazildi"
    assert M.oto_aktif({}) is True
    assert M.oto_aktif({"TELEGRAM_KOMUT_MENUSU_OTO": "hayır"}) is False


def test_acilista_senkronize_et_hata_firlatmaz():
    class Patlayan:
        def cagri(self, method, **params):
            raise RuntimeError("ağ yok")

    # Ağ yokken hata fırlatılmaz; hiçbir kapsam yazılamadığı için durum "hata".
    sonuc = M.acilista_senkronize_et("123:ABC", "1", env={}, api=Patlayan())
    assert sonuc["durum"] == "hata"
    assert set(sonuc["komutlar"].values()) == {"yazilamadi"}


def test_acilista_senkronize_et_kismi_basarisizlikta_ok():
    api = SahteAPI(komutlar={"default": _istenen("default", metinler.VARSAYILAN_KOMUT_MENUSU),
                             "all_chat_administrators": [], "chat": []},
                   dugme={None: {"type": "commands"}, 12345678: {"type": "default"}})
    sonuc = M.acilista_senkronize_et("123:ABC", "12345678", env={}, api=api)
    assert sonuc["durum"] == "ok"
    assert sonuc["komutlar"] == {"varsayilan": "ayni", "grup_yoneticileri": "yazildi",
                                 "sahip_dm": "yazildi"}


def test_kanal_acilis_komutlar_uygula_uc_kapsam_ve_dugme_yazar():
    import kanal_acilis as K

    class SahteOturum:
        def __init__(self):
            self.cagrilar = []

        def post(self, url, json=None, timeout=None):
            method = url.rsplit("/", 1)[-1]
            self.cagrilar.append((method, dict(json or {})))

            class _Yanit:
                status_code = 200

                def json(self):
                    return {"ok": True, "result": {"ok": True}}

            return _Yanit()

    api = K.TelegramAPI("123:ABC", oturum=SahteOturum())
    sonuc = K.komut_menuleri_uygula(api, dm_chat_id="12345678", yazdir=False)
    assert sonuc["dm_yazildi"] is True
    metotlar = [m for m, _ in api._oturum.cagrilar]
    assert metotlar.count("setMyCommands") == 3
    assert metotlar.count("setChatMenuButton") == 2
    kapsamlar = [p["scope"] for m, p in api._oturum.cagrilar if m == "setMyCommands"]
    assert kapsamlar == [{"type": "default"}, {"type": "all_chat_administrators"},
                         {"type": "chat", "chat_id": 12345678}]


def test_main_loop_menuyu_arkaplanda_baslatir():
    """Açılış eşitlemesi daemon thread'de ve hata yutarak başlamalı."""
    import inspect

    import bot.app as app

    kaynak = inspect.getsource(app.main_loop)
    assert "acilista_senkronize_et" in kaynak
    assert "telegram-komut-menusu" in kaynak
    assert "daemon=True" in kaynak


# --- 4) deploy_check: yalnız okuyan menü kontrolü ------------------------------

class _Yanit:
    def __init__(self, sonuc, status=200):
        self.status_code = status
        self._sonuc = sonuc
        self.text = json.dumps({"ok": status == 200, "result": sonuc})

    def json(self):
        return {"ok": self.status_code == 200, "result": self._sonuc}


def _sahte_requests(monkeypatch, komutlar, dugme, hata=None):
    import requests

    def post(url, json=None, timeout=None):
        method = url.rsplit("/", 1)[-1]
        if hata is not None:
            raise RuntimeError(hata)
        if method == "getMyCommands":
            return _Yanit(komutlar.get((json or {}).get("scope", {}).get("type"), []))
        if method == "getChatMenuButton":
            return _Yanit(dugme)
        raise AssertionError(method)

    monkeypatch.setattr(requests, "post", post)


def test_deploy_check_menu_guncelse_ok(monkeypatch, capsys):
    import deploy_check as dc

    _sahte_requests(monkeypatch, {
        "default": M.komut_yukle(metinler.VARSAYILAN_KOMUT_MENUSU),
        "all_chat_administrators": M.komut_yukle(metinler.PUBLIC_ADMIN_KOMUT_MENUSU),
        "chat": M.komut_yukle(metinler.DM_KOMUT_MENUSU),
    }, {"type": "commands"})
    dc.kontrol_komut_menusu("123:ABC", "12345678")
    cikti = capsys.readouterr().out
    assert cikti.count("Komut menüsü güncel") == 3
    assert "Menü düğmesi: komut listesi (commands)" in cikti
    assert "123:ABC" not in cikti          # token asla yazdırılmaz


def test_deploy_check_menu_bos_ve_web_app_uyarir(monkeypatch, capsys):
    import deploy_check as dc

    _sahte_requests(monkeypatch, {}, {"type": "web_app", "text": "Uygulama"})
    dc.kontrol_komut_menusu("123:ABC", "12345678")
    cikti = capsys.readouterr().out
    assert "Komut menüsü boş" in cikti
    assert "Mini App" in cikti
    assert "--komutlar-uygula" in cikti


def test_deploy_check_menu_ag_hatasinda_cokmez(monkeypatch, capsys):
    import deploy_check as dc

    _sahte_requests(monkeypatch, {}, None, hata="ağ yok")
    dc.kontrol_komut_menusu("123:ABC", "12345678")
    cikti = capsys.readouterr().out
    assert "okunamadı" in cikti
    dc.kontrol_komut_menusu("", "1")        # token yok: sessizce döner
