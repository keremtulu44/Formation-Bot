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
    assert "menu:ai" in dm_komutlar and "menu:test" in dm_komutlar
    assert "menu:sohbet" in dm_komutlar and "menu:sohbet" not in pub_komutlar
    assert "menu:piyasa" in dm_komutlar and "menu:piyasa" not in pub_komutlar
    assert "menu:ai" not in pub_komutlar and "menu:test" not in pub_komutlar
    assert "menu:tara" in dm_komutlar and "menu:tara" not in pub_komutlar
    assert "menu:panel" in pub_komutlar and "menu:durum" in pub_komutlar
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
    assert any(b["callback_data"] == "menu:ai" for b in butonlar)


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


@pytest.mark.parametrize("komut", ["ai", "yorum", "piyasa", "test", "sohbet"])
def test_public_dm_ozel_komut_butonu_reddedilir(komut):
    session = SahteSession()
    dinleyici = _public_dinleyici(session, yonetici=True,
                                  public_komutlar=("ai", "yorum", "piyasa", "test", "sohbet", "menu"))
    guncelleme = _callback_guncelleme(8, f"menu:{komut}", chat_id=GRUP_ID,
                                      chat_tipi="supergroup", kullanici_id=42)
    assert dinleyici.handle_update(guncelleme) is None
    assert session.send_message_govdeleri() == []


@pytest.mark.parametrize("komut", ["ai", "yorum", "piyasa", "test", "sohbet"])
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
    assert any(b["callback_data"] == "menu:panel" for b in butonlar)
    assert any(b["callback_data"] == "menu:ai" for b in butonlar)
    assert "AI yorum" in govdeler[0]["text"] and "test" in govdeler[0]["text"]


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
    assert any(b["callback_data"] == "menu:panel" for b in butonlar)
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
    assert varsayilan == {"menu", "durum", "yardim"}
    assert not varsayilan & {"ai", "yorum", "piyasa", "sohbet", "test", "tara", "grafik"}
