#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KANAL/GRUP AÇILIŞ PAKETİ — durum kontrolü + açıklama + sabitlenmiş karşılama.

Neden var: kanalı elle kurarken en sık yapılan iki hata (bot yönetici değil /
sabit mesaj unutuldu) yalnızca ilk bültende fark edilir. Bu araç önce NE VAR
NE YOK diye Bakar, sonra istersen açıklamayı yazar ve karşılamayı gönderip
sabitler. Varsayılan davranış HİÇBİR ŞEY YAZMAZ (kuru çalışma).

Kullanım:
    .venv/bin/python kanal_acilis.py --durum
    .venv/bin/python kanal_acilis.py --uygula
    .venv/bin/python kanal_acilis.py --hedef @bisthisseveri --durum
    .venv/bin/python kanal_acilis.py --uygula --atla-sabit      # yalnız açıklama

Hedef seçimi: --hedef > TELEGRAM_GROUP_ID > TELEGRAM_CHANNEL_ID
Token        : --token  > TELEGRAM_BOT_TOKEN
"""

from __future__ import annotations

import argparse
import os
import sys

from telegram_ui import acilis_metinleri as metinler

ACIKLAMA_SINIRI = 255
#: BotFather alanları: "About" 120, "Description" 512 (UTF-16 birimi).
BOT_HAKKINDA_SINIRI = 120
BOT_ACIKLAMA_SINIRI = 512


def _kr(metin: str) -> int:
    """Telegram'ın saydığı uzunluk (UTF-16 birimi; emoji 2 sayılır)."""
    return len((metin or "").encode("utf-16-le")) // 2


class KanalHatasi(Exception):
    """Telegram API hatası (Türkçe ipucu ile)."""

    def __init__(self, method: str, aciklama: str):
        self.method = method
        self.aciklama = aciklama or "bilinmeyen hata"
        ipucu = _ipucu(method, self.aciklama)
        super().__init__(f"{method}: {self.aciklama}" + (f" — {ipucu}" if ipucu else ""))


def _ipucu(method: str, aciklama: str) -> str:
    a = (aciklama or "").lower()
    if "not enough rights" in a or "chat_admin_required" in a or "not enough rights" in a \
            or "administrator" in a or "method is available for" in a:
        if method == "pinChatMessage":
            return ("Botun 'Mesajları sabitle' izni yok. Kanal → Yöneticiler → bot "
                    "ayarında 'Mesajları sabitle' seçeneğini aç.")
        if method == "setChatDescription":
            return ("Botun 'Bilgiyi değiştir' izni yok. Yönetici ayarında açabilir ya da "
                    "metni acilis_metinleri.py'den kopyalayıp elle yapıştırabilirsin.")
        return ("Bot kanalda yönetici değil ya da gerekli izin kapalı. Kanal → Yöneticiler "
                "→ bot ekle (Mesaj gönderme en az).")
    if "chat not found" in a:
        return ("Hedef bulunamadı. Kullanıcı adını (@kanal) ya da -100… kimliğini kontrol et; "
                "bot kanala eklenmiş olmalı.")
    if "message is not modified" in a:
        return "Açıklama zaten aynı; değişiklik yapılmadı."
    if "chat_write_forbidden" in a or "not enough rights to send" in a:
        return "Bot kanala mesaj gönderemiyor: 'Mesaj gönderme' iznini aç."
    if "ağ hatası" in a:
        return ("Telegram'a ulaşılamadı (internet/DNS/proxy). Ağ bağlantısını kontrol edip "
                "tekrar dene.")
    return ""


class TelegramAPI:
    """Yalnız ihtiyaç duyduğumuz Bot API çağrıları (test edilebilir, tek nokta)."""

    def __init__(self, token: str, oturum=None):
        self.token = (token or "").strip()
        self._oturum = oturum

    def _session(self):
        if self._oturum is None:
            import requests
            self._oturum = requests.Session()
        return self._oturum

    def cagri(self, method: str, **params):
        try:
            yanit = self._session().post(
                f"https://api.telegram.org/bot{self.token}/{method}",
                json=params, timeout=15,
            )
        except Exception as exc:  # noqa: BLE001 - ağ hatası anlaşılır mesaja dönsün
            raise KanalHatasi(method, f"ağ hatası: {type(exc).__name__}: {exc}") from exc
        try:
            veri = yanit.json()
        except Exception:  # noqa: BLE001 - gövde JSON değilse HTTP koduna düş
            veri = {}
        if yanit.status_code != 200 or not veri.get("ok"):
            raise KanalHatasi(method, veri.get("description") or f"HTTP {yanit.status_code}")
        return veri.get("result")

    # --- tek tek işlemler ---
    def bot_bilgisi(self) -> dict:
        return self.cagri("getMe") or {}

    def sohbet(self, hedef) -> dict:
        return self.cagri("getChat", chat_id=hedef) or {}

    def uyelik(self, hedef, kullanici_id) -> dict:
        return self.cagri("getChatMember", chat_id=hedef, user_id=kullanici_id) or {}

    def aciklama_yaz(self, hedef, metin: str):
        if _kr(metin) > ACIKLAMA_SINIRI:
            raise KanalHatasi(
                "setChatDescription",
                f"metin {_kr(metin)} karakter; Telegram sınırı {ACIKLAMA_SINIRI}",
            )
        return self.cagri("setChatDescription", chat_id=hedef, description=metin)

    # --- bot künyesi (BotFather: About = kısa, Description = uzun) ---
    # Sohbetten bağımsızdır: hedef/kimlik gerekmez, yalnız token.
    def bot_hakkinda_yaz(self, metin: str):
        if _kr(metin) > BOT_HAKKINDA_SINIRI:
            raise KanalHatasi(
                "setMyShortDescription",
                f"metin {_kr(metin)} karakter; Telegram sınırı {BOT_HAKKINDA_SINIRI}",
            )
        return self.cagri("setMyShortDescription", short_description=metin)

    def bot_aciklamasi_yaz(self, metin: str):
        if _kr(metin) > BOT_ACIKLAMA_SINIRI:
            raise KanalHatasi(
                "setMyDescription",
                f"metin {_kr(metin)} karakter; Telegram sınırı {BOT_ACIKLAMA_SINIRI}",
            )
        return self.cagri("setMyDescription", description=metin)

    def bot_kunyesi(self, yazdir: bool = True) -> dict:
        """Botun mevcut künyesi (yazma YOK): ne yazılı olduğunu gösterir."""
        kisa = self.cagri("getMyShortDescription") or {}
        uzun = self.cagri("getMyDescription") or {}
        mevcut = {"hakkinda": kisa.get("short_description") or "",
                  "aciklama": uzun.get("description") or ""}
        if yazdir:
            print("\n🤖 Bot künyesi (mevcut)")
            print(f"   hakkında   ({_kr(mevcut['hakkinda'])}/{BOT_HAKKINDA_SINIRI}): "
                  f"{mevcut['hakkinda'] or '—'}")
            print(f"   açıklama   ({_kr(mevcut['aciklama'])}/{BOT_ACIKLAMA_SINIRI}): "
                  f"{mevcut['aciklama'] or '—'}")
        return mevcut

    def mesaj_gonder(self, hedef, metin: str) -> dict:
        return self.cagri("sendMessage", chat_id=hedef, text=metin,
                          disable_web_page_preview=True) or {}

    def mesaj_sabitle(self, hedef, mesaj_id):
        return self.cagri("pinChatMessage", chat_id=hedef, message_id=mesaj_id,
                          disable_notification=True)

    def komut_listesi_oku(self, scope: dict | None = None) -> list:
        params = {"scope": scope} if scope else {}
        return self.cagri("getMyCommands", **params) or []

    def komut_listesi_yaz(self, komutlar, scope: dict | None = None):
        payload_cmds = []
        for cmd, desc in komutlar:
            c = str(cmd or "").strip().lower()
            d = str(desc or "").strip()
            if not c or len(c) > 32 or not (3 <= len(d) <= 256):
                raise KanalHatasi("setMyCommands", f"geçersiz komut/açıklama sınırı: /{c}")
            payload_cmds.append({"command": c, "description": d})
        params = {"commands": payload_cmds}
        if scope:
            params["scope"] = scope
        return self.cagri("setMyCommands", **params)


def durum(api: TelegramAPI, hedef: str, yazdir: bool = True) -> dict:
    """Kanal/grup + bot yetkileri hakkında tek ekranlık özet (yazma YOK)."""
    sohbet = api.sohbet(hedef)
    bot = api.bot_bilgisi()
    bilgi = {
        "hedef": hedef,
        "baslik": sohbet.get("title") or sohbet.get("username") or hedef,
        "tip": sohbet.get("type"),
        "kullanici_adi": sohbet.get("username"),
        "uye_sayisi": sohbet.get("member_count"),
        "aciklama": (sohbet.get("description") or "").strip(),
        "bot_kullanici_adi": bot.get("username"),
        "bot_id": bot.get("id"),
        "yonetici": False,
        "can_post_messages": None,
        "can_pin_messages": None,
        "can_change_info": None,
        "hata": "",
    }
    try:
        uye = api.uyelik(hedef, bot.get("id"))
        bilgi["yonetici"] = uye.get("status") in ("administrator", "creator")
        bilgi["can_post_messages"] = uye.get("can_post_messages")
        bilgi["can_pin_messages"] = uye.get("can_pin_messages")
        bilgi["can_change_info"] = uye.get("can_change_info")
    except KanalHatasi as hata:
        bilgi["hata"] = str(hata)

    if yazdir:
        def isaret(deger):
            return "✅" if deger else ("—" if deger is None else "❌")

        tip_tr = {"channel": "kanal", "supergroup": "grup", "group": "grup"}.get(
            bilgi["tip"] or "", bilgi["tip"] or "?")
        uye_metni = f" · {bilgi['uye_sayisi']} üye" if bilgi["uye_sayisi"] is not None else ""
        unvan = f"@{bilgi['kullanici_adi']}" if bilgi["kullanici_adi"] else "(özel)"
        print(f"📣 Hedef: {bilgi['baslik']} {unvan} · {tip_tr}{uye_metni}")
        print(f"🤖 Bot  : @{bilgi['bot_kullanici_adi']} (id {bilgi['bot_id']})")
        print(f"🛡 Yönetici: {isaret(bilgi['yonetici'])} · "
              f"mesaj gönderme {isaret(bilgi['can_post_messages'])} · "
              f"sabitleme {isaret(bilgi['can_pin_messages'])} · "
              f"bilgi değiştirme {isaret(bilgi['can_change_info'])}")
        mevcut = bilgi["aciklama"]
        yeni = metinler.ACILIK_ACIKLAMASI
        print(f"📝 Açıklama: {('(boş)' if not mevcut else mevcut[:60] + ('…' if len(mevcut) > 60 else ''))}")
        print(f"   → yazılacak metin {_kr(yeni)}/{ACIKLAMA_SINIRI} karakter"
              + (" (aynı; değişiklik gerekmez)" if mevcut == yeni else ""))
        print(f"📌 Sabit mesaj: gönderilecek karşılama "
              f"{_kr(metinler.ACILIK_SABIT_MESAJ)}/4096 karakter")
        if bilgi["hata"]:
            print(f"⚠️  Yetki okunamadı: {bilgi['hata']}")
    return bilgi


def acilisi_uygula(api: TelegramAPI, hedef: str, aciklama: str = None,
                   sabit_mesaj: str = None, aciklama_yaz: bool = True,
                   sabit_yaz: bool = True, yazdir: bool = True) -> dict:
    """Açıklamayı yazar, karşılamayı gönderip sabitler. Yazma işlemleri sıralıdır."""
    aciklama = metinler.ACILIK_ACIKLAMASI if aciklama is None else aciklama
    sabit_mesaj = metinler.ACILIK_SABIT_MESAJ if sabit_mesaj is None else sabit_mesaj
    sonuc = {"aciklama_yazildi": False, "mesaj_id": None, "sabitlendi": False}

    if aciklama_yaz:
        api.aciklama_yaz(hedef, aciklama)
        sonuc["aciklama_yazildi"] = True
        if yazdir:
            print(f"✅ Açıklama yazıldı ({_kr(aciklama)}/{ACIKLAMA_SINIRI} karakter)")

    if sabit_yaz:
        gonderilen = api.mesaj_gonder(hedef, sabit_mesaj)
        sonuc["mesaj_id"] = gonderilen.get("message_id")
        if yazdir:
            print(f"✅ Karşılama gönderildi (message_id {sonuc['mesaj_id']})")
        if sonuc["mesaj_id"] is not None:
            api.mesaj_sabitle(hedef, sonuc["mesaj_id"])
            sonuc["sabitlendi"] = True
            if yazdir:
                print("📌 Mesaj sabitlendi (sessiz bildirim)")
        elif yazdir:
            print("⚠️  message_id gelmedi; mesajı elle sabitle.")
    return sonuc


def bot_kunyesi_uygula(api: TelegramAPI, hakkinda: str = None,
                       aciklama: str = None, yazdir: bool = True) -> dict:
    """BotFather künyesini API'den yazar (hedef/sohbet gerekmez).

    Neden betikten: metin `acilis_metinleri.py` içinde tek kaynak; elle
    BotFather'a yapıştırıldığında sürüm kayması oluyordu (kart dili değişti,
    künye eski jargonu anlatmaya devam etti).
    """
    hakkinda = metinler.BOT_HAKKINDA if hakkinda is None else hakkinda
    aciklama = metinler.BOT_ACIKLAMASI if aciklama is None else aciklama
    api.bot_hakkinda_yaz(hakkinda)
    if yazdir:
        print(f"✅ Bot hakkında yazıldı ({_kr(hakkinda)}/{BOT_HAKKINDA_SINIRI} karakter)")
    api.bot_aciklamasi_yaz(aciklama)
    if yazdir:
        print(f"✅ Bot açıklaması yazıldı ({_kr(aciklama)}/{BOT_ACIKLAMA_SINIRI} karakter)")
    return {"hakkinda": _kr(hakkinda), "aciklama": _kr(aciklama)}


def komut_menuleri_goster(api: TelegramAPI, dm_chat_id: str = "", yazdir: bool = True) -> dict:
    """Mevcut Telegram `/` komut menülerini ve menü düğmesini okur (yazma YOK)."""
    import telegram_komut_menusu as menuler

    mevcut = menuler.menuleri_oku(api, dm_chat_id)
    dugme = menuler.menu_butonu_oku(api)
    dm_temiz = str(dm_chat_id or "").strip()
    dm_dugme = menuler.menu_butonu_oku(api, chat_id=int(dm_temiz)) if dm_temiz.isdigit() else None
    sonuc = {"default": mevcut.get("varsayilan"),
             "all_chat_administrators": mevcut.get("grup_yoneticileri"),
             "dm_chat": mevcut.get("sahip_dm"),
             "menu_butonu": dugme, "dm_menu_butonu": dm_dugme}
    if yazdir:
        def _adet(deger) -> str:
            if isinstance(deger, list):
                return f"{len(deger)} komut"
            if isinstance(deger, dict) and deger.get("hata"):
                return f"okunamadı ({deger['hata']})"
            return "okunamadı"

        print("\n⌨️  Telegram komut menüleri (mevcut)")
        print(f"   varsayılan          : {_adet(sonuc['default'])}")
        print(f"   grup yöneticileri   : {_adet(sonuc['all_chat_administrators'])}")
        if dm_temiz.isdigit():
            print(f"   sahip DM (chat_id)  : {_adet(sonuc['dm_chat'])}")
        else:
            print("   sahip DM (chat_id)  : TELEGRAM_CHAT_ID sayısal olmadığı için atlandı")
        print(f"🔘 Menü düğmesi (varsayılan): {(dugme or {}).get('type') or 'okunamadı'}")
        if dm_temiz.isdigit():
            print(f"🔘 Menü düğmesi (sahip DM)  : {(dm_dugme or {}).get('type') or 'okunamadı'}")
    return sonuc


def komut_menuleri_uygula(api: TelegramAPI, dm_chat_id: str = "", yazdir: bool = True) -> dict:
    """Komut menülerini ve mesaj kutusu yanındaki düğmeyi yazar (fark varsa).

    Tanım `acilis_metinleri.py` içindedir; DM-özel komutlar gruba sızmaz.
    Menü düğmesi `commands` yapılır: düğme her zaman komut listesini açar.
    """
    import telegram_komut_menusu as menuler

    sonuc = menuler.senkronize_et(api, dm_chat_id, yazdir=yazdir)
    dm_yazildi = "sahip_dm" in sonuc["komutlar"]
    if yazdir:
        if not dm_yazildi:
            print("ℹ️  TELEGRAM_CHAT_ID sayısal verilmediği için sahip DM menüsü atlandı.")
        print("✅ Komut menüleri ve menü düğmesi güncel (durumlar yukarıda).")
    return {
        "default": len(metinler.VARSAYILAN_KOMUT_MENUSU),
        "all_chat_administrators": len(metinler.PUBLIC_ADMIN_KOMUT_MENUSU),
        "dm_yazildi": dm_yazildi,
        "komutlar": sonuc["komutlar"],
        "menu_butonu": sonuc["menu_butonu"],
    }


def hedef_coz(arg_hedef: str = None) -> str:
    from telegram_commands import telegram_sohbet_kimligi
    for aday in (arg_hedef, os.getenv("TELEGRAM_GROUP_ID"),
                 os.getenv("TELEGRAM_CHANNEL_ID")):
        if aday and str(aday).strip():
            return telegram_sohbet_kimligi(aday)
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="Kanal/grup açılış paketi (varsayılan: kuru çalışma)")
    ap.add_argument("--hedef", help="kanal/grup @kullanıcı adı ya da -100… kimliği")
    ap.add_argument("--token", help="bot token (varsayılan: TELEGRAM_BOT_TOKEN)")
    ap.add_argument("--durum", action="store_true", help="yalnız durum (varsayılan davranış)")
    ap.add_argument("--uygula", action="store_true", help="açıklamayı yaz + karşılamayı gönder/sabitle")
    ap.add_argument("--atla-aciklama", action="store_true", help="açıklamayı yazma")
    ap.add_argument("--atla-sabit", action="store_true", help="sabit mesajı gönderme")
    ap.add_argument("--aciklama", help="açıklama metnini geçici olarak değiştir")
    ap.add_argument("--bot", action="store_true",
                    help="bot künyesini (About + Description) göster, yazma")
    ap.add_argument("--bot-uygula", action="store_true",
                    help="bot künyesini Telegram'a yaz (sohbet hedefi gerekmez)")
    ap.add_argument("--komutlar", action="store_true",
                    help="Telegram /komut menülerini (default/admin/DM) ve menü düğmesini göster, yazma")
    ap.add_argument("--komutlar-uygula", action="store_true",
                    help="Telegram /komut menülerini kapsamlarına göre yaz (DM'de /ai dahil) ve "
                         "mesaj kutusu yanındaki menü düğmesini komut listesine ayarla")
    ap.add_argument("--dm-chat-id", default="",
                    help="Sahip DM chat_id (varsayılan: TELEGRAM_CHAT_ID)")
    args = ap.parse_args()

    token = (args.token or os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    dm_chat_id = (args.dm_chat_id or os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    hedef = hedef_coz(args.hedef)
    if not token:
        print("❌ TELEGRAM_BOT_TOKEN yok (--token ile verebilirsin).", file=sys.stderr)
        return 2

    if args.komutlar or args.komutlar_uygula:
        api = TelegramAPI(token)
        try:
            if args.komutlar and not args.komutlar_uygula:
                komut_menuleri_goster(api, dm_chat_id=dm_chat_id, yazdir=True)
                print("\nℹ️  Kuru çalışma: komut menüsü değiştirilmedi. "
                      "Yazmak için: --komutlar-uygula")
            else:
                print("\n⌨️  Telegram komut menüleri yazılıyor")
                komut_menuleri_uygula(api, dm_chat_id=dm_chat_id, yazdir=True)
        except KanalHatasi as hata:
            print(f"❌ {hata}", file=sys.stderr)
            return 1
        if not (args.bot or args.bot_uygula or hedef):
            return 0

    # Bot künyesi sohbetten bağımsızdır: hedef yoksa da çalışır.
    if args.bot or args.bot_uygula:
        api = TelegramAPI(token)
        try:
            if args.bot and not args.bot_uygula:
                api.bot_kunyesi()
                print("\nℹ️  Kuru çalışma: künye değiştirilmedi. "
                      "Yazmak için: --bot-uygula")
                return 0
            print("\n🤖 Bot künyesi yazılıyor")
            bot_kunyesi_uygula(api, yazdir=True)
        except KanalHatasi as hata:
            print(f"❌ {hata}", file=sys.stderr)
            return 1
        if not hedef:
            return 0

    if not hedef:
        print("❌ Hedef yok: --hedef ver ya da TELEGRAM_GROUP_ID/"
              "TELEGRAM_CHANNEL_ID tanımla.", file=sys.stderr)
        return 2

    api = TelegramAPI(token)
    try:
        durum(api, hedef)
    except KanalHatasi as hata:
        print(f"❌ {hata}", file=sys.stderr)
        return 1

    if not args.uygula:
        print("\nℹ️  Kuru çalışma: hiçbir şey değiştirilmedi. "
              "Uygulamak için: --uygula")
        return 0

    print()
    try:
        acilisi_uygula(api, hedef, aciklama=args.aciklama,
                       aciklama_yaz=not args.atla_aciklama,
                       sabit_yaz=not args.atla_sabit)
    except KanalHatasi as hata:
        print(f"❌ {hata}", file=sys.stderr)
        return 1
    print("\n🎉 Açılış paketi uygulandı. İlk bülten bir sonraki tarama turunda düşer.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
