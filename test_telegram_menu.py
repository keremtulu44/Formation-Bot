"""Yan menü (telegram_menu.py + callback yönlendirme) testleri — ağ GEREKMEZ.

Kapsam:
- Klavye biçimi: DM/public ayrımı, callback_data sınırı, 2 sütun düzen
- `callback_coz`: geçerli/geçersiz veri
- DM callback: buton komutu çalışır, sonuç "↩️ Ana menü" butonuyla gider
- Public callback: yönetici değilse çalışmaz, kapalı komut çalışmaz,
  DM'e özel komut (`ai`/`test`) grupta reddedilir
- `/menu` komutu: klavye eklenir (DM tam, public yalnız okuma)
- `callback_query` izlenen güncellemeler arasında
"""

import time

import pytest

import telegram_menu as M
from telegram_commands import (
    IZLENEN_GUNCELLEMELER,
    TelegramCommandListener,
)

CHAT_ID = "1857000000"
GRUP_ID = "-1001234567890"


class SahteYanit:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("JSON gövde yok")
        return self._payload


class SahteSession:
    def __init__(self):
        self.post_cagrilari = []

    def post(self, url, json=None, timeout=None):
        self.post_cagrilari.append((url, dict(json or {})))
        return SahteYanit(200, {"ok": True, "result": {"message_id": 1}})

    def send_message_govdeleri(self):
        return [g for u, g in self.post_cagrilari if u.endswith("/sendMessage")]

    def answer_sayisi(self):
        return sum(1 for u, _ in self.post_cagrilari if u.endswith("/answerCallbackQuery"))


def _callback_guncelleme(update_id, data, chat_id=CHAT_ID, chat_tipi="private",
                         kullanici_id=1857000000, mesaj_id=99):
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cb-{update_id}",
            "from": {"id": kullanici_id, "is_bot": False},
            "data": data,
            "message": {
                "message_id": mesaj_id,
                "date": int(time.time()),
                "chat": {"id": int(chat_id), "type": chat_tipi},
            },
        },
    }


def _dinleyici(session, handlers=None, **kwargs):
    varsayilan = {
        "durum": lambda _a: "durum cevabi",
        "panel": lambda _a: "panel cevabi",
        "menu": lambda _a: M.menu_metni(),
    }
    return TelegramCommandListener(
        token="111:AAA",
        allowed_chat_id=CHAT_ID,
        handlers=handlers if handlers is not None else varsayilan,
        help_text="YARDIM",
        session=session,
        **kwargs,
    )


# --- klavye biçimi -------------------------------------------------------
def test_klavye_dm_public_ayrimi():
    dm = M.menu_klavyesi(public=False)
    pub = M.menu_klavyesi(public=True)
    dm_komutlar = {b["callback_data"] for s in dm["inline_keyboard"] for b in s}
    pub_komutlar = {b["callback_data"] for s in pub["inline_keyboard"] for b in s}
    assert dm_komutlar == {"nav:section:piyasa", "nav:section:hisse", "nav:section:asistan", "nav:section:bilgi"}
    assert pub_komutlar == {"nav:section:piyasa", "nav:section:bilgi"}
    hisse = {b["callback_data"] for s in M.bolum_klavyesi("hisse")["inline_keyboard"] for b in s}
    assert {"nav:begin:ai", "nav:begin:grafik", "nav:begin:tara"} <= hisse
    # Her satır en fazla 2 buton; callback_data 64 bayt sınırında.
    for klavye in (dm, pub):
        for satir in klavye["inline_keyboard"]:
            assert 1 <= len(satir) <= 2
            for buton in satir:
                assert len(buton["callback_data"].encode("utf-8")) <= 64


def test_callback_coz_gecerli_gecersiz():
    assert M.callback_coz("menu:panel") == "panel"
    assert M.callback_coz("menu:DURUM") == "durum"
    assert M.callback_coz("menu:") is None
    assert M.callback_coz("panel") is None
    assert M.callback_coz("") is None
    assert M.callback_coz(None) is None
    assert M.callback_coz("menu:panel;rm") is None
    assert M.callback_coz("menu:kırılım") is None
    assert M.callback_coz("menu:" + "a" * 100) is None


def test_izlenen_guncellemeler_callback_icerir():
    assert "callback_query" in IZLENEN_GUNCELLEMELER


# --- DM callback ---------------------------------------------------------
def test_dm_butonu_komutu_calistirir_ve_geri_butonu_ekler():
    session = SahteSession()
    dinleyici = _dinleyici(session)
    sonuc = dinleyici.handle_update(_callback_guncelleme(1, "menu:durum"))
    assert sonuc == "durum cevabi"
    assert session.answer_sayisi() == 1
    govdeler = session.send_message_govdeleri()
    assert len(govdeler) == 1
    assert govdeler[0]["text"] == "durum cevabi"
    klavye = govdeler[0]["reply_markup"]["inline_keyboard"]
    assert klavye[0][0]["callback_data"] == "menu:menu"


def test_dm_menu_butonu_tam_klavyeyi_yeniler():
    session = SahteSession()
    dinleyici = _dinleyici(session)
    dinleyici.handle_update(_callback_guncelleme(2, "menu:menu"))
    govdeler = session.send_message_govdeleri()
    assert len(govdeler) == 1
    butonlar = [b for s in govdeler[0]["reply_markup"]["inline_keyboard"] for b in s]
    assert any(b["callback_data"] == "nav:section:hisse" for b in butonlar)


def test_gecersiz_callback_verisi_yok_sayilir():
    session = SahteSession()
    dinleyici = _dinleyici(session)
    assert dinleyici.handle_update(_callback_guncelleme(3, "baska:panel")) is None
    assert session.send_message_govdeleri() == []


def test_yetkisiz_dm_callback_yok_sayilir():
    session = SahteSession()
    dinleyici = _dinleyici(session)
    guncelleme = _callback_guncelleme(4, "menu:durum", chat_id="9999999999",
                                      kullanici_id=9999999999)
    assert dinleyici.handle_update(guncelleme) is None
    assert session.send_message_govdeleri() == []


# --- public callback -----------------------------------------------------
def _public_dinleyici(session, yonetici=True, public_komutlar=("panel", "durum", "menu")):
    return _dinleyici(
        session,
        public_chat_ids=[GRUP_ID],
        public_commands=list(public_komutlar),
        admin_checker=lambda chat, user: yonetici,
    )


def test_public_yonetici_butonu_calisir():
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True)
    guncelleme = _callback_guncelleme(5, "menu:panel", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)
    assert dinleyici.handle_update(guncelleme) == "panel cevabi"
    govdeler = session.send_message_govdeleri()
    assert govdeler and govdeler[0]["chat_id"] == GRUP_ID


def test_public_yonetici_olmayan_butonu_calismaz():
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=False)
    guncelleme = _callback_guncelleme(6, "menu:panel", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)
    assert dinleyici.handle_update(guncelleme) is None
    assert session.send_message_govdeleri() == []


def test_public_kapali_komut_butonu_calismaz():
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True,
                                  public_komutlar=("durum", "menu"))
    guncelleme = _callback_guncelleme(7, "menu:panel", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)
    assert dinleyici.handle_update(guncelleme) is None
    assert session.send_message_govdeleri() == []


_DM_OZEL = ["ai", "yorum", "piyasa", "test", "sohbet",
            "not", "notlar", "not_sonuc", "not_sil", "genislik", "bolgeler"]


@pytest.mark.parametrize("komut", _DM_OZEL)
def test_public_dm_ozel_komut_butonu_reddedilir(komut):
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True,
                                  public_komutlar=tuple(_DM_OZEL) + ("menu",))
    guncelleme = _callback_guncelleme(8, f"menu:{komut}", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)
    assert dinleyici.handle_update(guncelleme) is None
    assert session.send_message_govdeleri() == []


@pytest.mark.parametrize("komut", _DM_OZEL)
def test_public_dm_ozel_slash_komutu_reddedilir(komut):
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True,
                                  public_komutlar=(komut, "menu"))
    guncelleme = {
        "update_id": 80,
        "message": {
            "message_id": 80,
            "date": int(time.time()),
            "chat": {"id": int(GRUP_ID), "type": "supergroup"},
            "from": {"id": 42, "is_bot": False},
            "text": f"/{komut}",
        },
    }
    assert dinleyici.handle_update(guncelleme) is None
    assert session.send_message_govdeleri() == []


def test_callback_kullanicisi_bot_ise_reddedilir():
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True)
    guncelleme = _callback_guncelleme(81, "menu:panel", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)
    guncelleme["callback_query"]["from"]["is_bot"] = True
    assert dinleyici.handle_update(guncelleme) is None
    assert session.send_message_govdeleri() == []


def test_callback_admin_api_hatasi_dedup_kaydini_acip_tekrar_dener():
    session = SahteSession()
    calls = []

    def admin_checker(_chat, _user):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("temporary Telegram failure")
        return True

    dinleyici = _dinleyici(
        session,
        public_chat_ids=[GRUP_ID],
        public_commands=["panel"],
        admin_checker=admin_checker,
    )
    guncelleme = _callback_guncelleme(82, "menu:panel", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)

    assert dinleyici.handle_update(guncelleme) is None
    assert dinleyici.update_waiting_for_delivery(82)
    assert dinleyici.handle_update(guncelleme) == "panel cevabi"
    assert not dinleyici.update_waiting_for_delivery(82)
    assert len(calls) == 2
    assert len(session.send_message_govdeleri()) == 1


# --- /menu komutu --------------------------------------------------------
def test_menu_komutu_dm_tam_klavye_ekler():
    session = SahteSession()
    dinleyici = _dinleyici(session)
    guncelleme = {
        "update_id": 9,
        "message": {
            "message_id": 9,
            "date": int(time.time()),
            "chat": {"id": int(CHAT_ID), "type": "private"},
            "text": "/menu",
        },
    }
    dinleyici.handle_update(guncelleme)
    govdeler = session.send_message_govdeleri()
    assert len(govdeler) == 1
    butonlar = [b for s in govdeler[0]["reply_markup"]["inline_keyboard"] for b in s]
    assert any(b["callback_data"] == "nav:section:piyasa" for b in butonlar)
    assert any(b["callback_data"] == "nav:section:hisse" for b in butonlar)
    assert "Hisse incele" in govdeler[0]["text"]


def test_menu_komutu_public_okuma_klavye_ekler():
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True)
    guncelleme = {
        "update_id": 10,
        "message": {
            "message_id": 10,
            "date": int(time.time()),
            "chat": {"id": int(GRUP_ID), "type": "supergroup"},
            "from": {"id": 42, "is_bot": False},
            "text": "/menu",
        },
    }
    dinleyici.handle_update(guncelleme)
    govdeler = session.send_message_govdeleri()
    assert len(govdeler) == 1
    butonlar = [b for s in govdeler[0]["reply_markup"]["inline_keyboard"] for b in s]
    assert any(b["callback_data"] == "nav:section:piyasa" for b in butonlar)
    assert not any(b["callback_data"] == "menu:ai" for b in butonlar)
    assert "AI yorum" not in govdeler[0]["text"]
    assert "Yeni analiz" not in govdeler[0]["text"]


def test_public_menu_callback_dm_ozel_metin_gostermez():
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True)
    guncelleme = _callback_guncelleme(11, "menu:menu", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)
    dinleyici.handle_update(guncelleme)
    govdeler = session.send_message_govdeleri()
    assert len(govdeler) == 1
    assert "AI yorum" not in govdeler[0]["text"]
    assert "Yeni analiz" not in govdeler[0]["text"]
    butonlar = [b for s in govdeler[0]["reply_markup"]["inline_keyboard"] for b in s]
    assert not any(b["callback_data"] == "menu:ai" for b in butonlar)


def test_gercek_komutlar_menu_komutunu_tanir():
    """bot/commands TELEGRAM_KOMUTLARI içinde `menu` kayıtlı olmalı."""
    import bot.commands as komutlar

    assert "menu" in komutlar.TELEGRAM_KOMUTLARI
    assert komutlar.TELEGRAM_KOMUTLARI["menu"] is komutlar._komut_menu
    assert komutlar._komut_menu in komutlar.PUBLIC_KOMUT_ISLEYICILERI
    assert "/menu" in komutlar.KOMUT_YARDIM


def test_slash_menuleri_menu_icerir():
    import acilis_metinleri as metinler

    for menu in (metinler.VARSAYILAN_KOMUT_MENUSU,
                 metinler.PUBLIC_ADMIN_KOMUT_MENUSU,
                 metinler.DM_KOMUT_MENUSU):
        adlar = [k for k, _ in menu]
        assert "menu" in adlar and "yardim" in adlar
    assert "panel" not in [k for k, _ in metinler.VARSAYILAN_KOMUT_MENUSU]
    pub_adlar = [k for k, _ in metinler.PUBLIC_ADMIN_KOMUT_MENUSU]
    assert "panel" in pub_adlar
    assert not {"ai", "piyasa", "sohbet", "test"} & set(pub_adlar)
    dm_adlar = {k for k, _ in metinler.DM_KOMUT_MENUSU}
    assert {"ai", "piyasa", "sohbet", "test"} <= dm_adlar
    varsayilan = {k for k, _ in metinler.VARSAYILAN_KOMUT_MENUSU}
    # Varsayılan menü bilerek kısa: /start (yeni gelen) + /menu + /durum + /yardim.
    assert varsayilan == {"start", "menu", "durum", "yardim"}
    assert not varsayilan & {"ai", "yorum", "piyasa", "sohbet", "test", "tara", "grafik"}


def test_menu_background_reply_starts_only_after_successful_delivery():
    from telegram_commands import ArkaPlanYaniti

    started = []
    session = SahteSession()
    listener = _dinleyici(session, handlers={
        "piyasa": lambda _: ArkaPlanYaniti("Hazırlanıyor", lambda: started.append(True)),
    })
    assert listener.handle_update(_callback_guncelleme(101, "menu:piyasa")) == "Hazırlanıyor"
    assert started == [True]
    assert session.send_message_govdeleri()[0]["reply_markup"]
    listener.handle_update(_callback_guncelleme(101, "menu:piyasa"))
    assert started == [True]


def test_menu_background_reply_is_not_started_on_failed_delivery():
    from telegram_commands import ArkaPlanYaniti

    class FailingSession(SahteSession):
        def post(self, url, json=None, timeout=None):
            if url.endswith("/sendMessage"):
                return SahteYanit(500)
            return super().post(url, json=json, timeout=timeout)

    started = []
    listener = _dinleyici(FailingSession(), handlers={
        "piyasa": lambda _: ArkaPlanYaniti("Hazırlanıyor", lambda: started.append(True)),
    })
    assert listener.handle_update(_callback_guncelleme(102, "menu:piyasa")) is None
    assert started == []


def test_start_shows_menu_for_authorized_owner():
    session = SahteSession()
    listener = _dinleyici(session, handlers={"start": lambda _: "eski uzun yardım"})
    update = {"update_id": 103, "message": {"message_id": 7, "date": int(time.time()),
              "chat": {"id": int(CHAT_ID), "type": "private"}, "text": "/start"}}
    listener.handle_update(update)
    assert session.send_message_govdeleri()[0]["reply_markup"] == M.menu_klavyesi()


def _message(update_id, text, chat_id=CHAT_ID):
    return {"update_id": update_id, "message": {"message_id": update_id, "date": int(time.time()),
            "chat": {"id": int(chat_id), "type": "private"}, "text": text}}


def test_hisse_wizard_routes_symbol_and_timeframe_to_real_handler_once():
    from telegram_commands import ArkaPlanYaniti
    started, args = [], []
    def handler(arg):
        args.append(arg)
        return ArkaPlanYaniti("Hazırlanıyor", lambda: started.append(arg))
    session = SahteSession()
    listener = _dinleyici(session, handlers={"menu": lambda _: "menu", "ai": handler})
    listener.handle_update(_callback_guncelleme(201, "nav:begin:ai"))
    listener.handle_update(_message(202, "thyao"))
    keyboard = session.send_message_govdeleri()[-1]["reply_markup"]["inline_keyboard"]
    data = keyboard[1][0]["callback_data"]  # 4 saat
    listener.handle_update(_callback_guncelleme(203, data))
    listener.handle_update(_callback_guncelleme(204, data))
    assert args == ["THYAO 4s"] and started == ["THYAO 4s"]
    assert "eskidi" in session.send_message_govdeleri()[-1]["text"]


def test_wizard_cancel_and_wrong_owner():
    session = SahteSession()
    calls = []
    listener = _dinleyici(session, handlers={"menu": lambda _: "menu", "grafik": lambda a: calls.append(a)})
    listener.handle_update(_callback_guncelleme(210, "nav:begin:grafik", chat_id="9999999999", kullanici_id=9999999999))
    assert listener._flow is None
    listener.handle_update(_callback_guncelleme(211, "nav:begin:grafik"))
    listener.handle_update(_message(212, "/iptal"))
    assert listener._flow is None and calls == []
    assert "iptal" in session.send_message_govdeleri()[-1]["text"].lower()


def test_public_category_admin_gate_and_allowed_commands():
    session = SahteSession()
    listener = _public_dinleyici(session, yonetici=True, public_komutlar=("menu", "panel"))
    listener.handle_update(_callback_guncelleme(220, "nav:section:piyasa", chat_id=GRUP_ID,
                                                chat_tipi="supergroup", kullanici_id=42))
    buttons = [b["callback_data"] for row in session.send_message_govdeleri()[-1]["reply_markup"]["inline_keyboard"] for b in row]
    assert "menu:panel" in buttons and "menu:formasyonlar" not in buttons
    listener.handle_update(_callback_guncelleme(221, "nav:begin:ai", chat_id=GRUP_ID,
                                                chat_tipi="supergroup", kullanici_id=42))
    assert listener._flow is None
    denied = _public_dinleyici(SahteSession(), yonetici=False, public_komutlar=("menu", "panel"))
    denied.handle_update(_callback_guncelleme(222, "nav:section:piyasa", chat_id=GRUP_ID,
                                              chat_tipi="supergroup", kullanici_id=43))
    assert denied._session.send_message_govdeleri() == []


def test_scan_wizard_uses_confirmation_without_timeframe():
    session = SahteSession()
    args = []
    listener = _dinleyici(session, handlers={"tara": lambda arg: args.append(arg) or "Sırada"})
    listener.handle_update(_callback_guncelleme(230, "nav:begin:tara"))
    listener.handle_update(_message(231, "THYAO"))
    data = session.send_message_govdeleri()[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    listener.handle_update(_callback_guncelleme(232, data))
    assert args == ["THYAO"]


def test_invalid_or_expired_symbol_does_not_reach_handler():
    session = SahteSession()
    listener = _dinleyici(session, handlers={"grafik": lambda _: pytest.fail("unexpected handler")})
    listener.handle_update(_callback_guncelleme(240, "nav:begin:grafik"))
    listener.handle_update(_message(241, "???"))
    assert "Geçerli" in session.send_message_govdeleri()[-1]["text"]
    listener._flow["created"] -= 601
    listener.handle_update(_message(242, "THYAO"))
    assert listener._flow is None
    assert "doldu" in session.send_message_govdeleri()[-1]["text"]


def test_retry_preserves_wizard_keyboard():
    class RetrySession(SahteSession):
        def __init__(self):
            super().__init__()
            self.fail = False
        def post(self, url, json=None, timeout=None):
            if self.fail and url.endswith("/sendMessage"):
                self.fail = False
                return SahteYanit(500)
            return super().post(url, json=json, timeout=timeout)
    session = RetrySession()
    listener = _dinleyici(session, handlers={"ai": lambda _: "ok"})
    listener.handle_update(_callback_guncelleme(250, "nav:begin:ai"))
    session.fail = True
    update = _message(251, "THYAO")
    assert listener.handle_update(update) is None
    listener.handle_update(update)
    assert session.send_message_govdeleri()[-1]["reply_markup"]["inline_keyboard"][0][0]["text"] == "1 saat"


# --- Kişisel araçlar (notlar / genişlik / bölgeler) yalnız DM menüsünde ------
def test_kisisel_araclar_dm_menusunde_public_menusunde_yok():
    dm = {b["callback_data"] for s in M.bolum_klavyesi("bilgi")["inline_keyboard"] for b in s}
    pub = {b["callback_data"] for s in M.bolum_klavyesi("bilgi", public=True,
                                                        allowed=("karne", "olcum", "durum"))["inline_keyboard"]
           for b in s}
    for komut in ("notlar", "genislik", "bolgeler"):
        assert f"menu:{komut}" in dm
        assert f"menu:{komut}" not in pub
    assert "menu:karne" in pub and "menu:karne" in dm


@pytest.mark.parametrize("komut", ["notlar", "genislik", "bolgeler"])
def test_dm_kisisel_arac_butonu_calisir(komut):
    session = SahteSession()
    dinleyici = _dinleyici(session, handlers={komut: lambda _a, k=komut: f"{k} cevabi"})
    assert dinleyici.handle_update(_callback_guncelleme(90, f"menu:{komut}")) == f"{komut} cevabi"
    govdeler = session.send_message_govdeleri()
    assert len(govdeler) == 1 and govdeler[0]["text"] == f"{komut} cevabi"
