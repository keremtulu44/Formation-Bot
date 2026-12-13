# -*- coding: utf-8 -*-
"""Telegram komut menüsü + mesaj kutusu yanındaki menü düğmesi.

Tek kaynak `acilis_metinleri.py` (varsayılan / grup yöneticisi / sahip DM
listeleri). Bu modül üç işi yapar:

  1. Kapsamları kurar: `default` · `all_chat_administrators` · sahip DM (`chat`).
  2. `getMyCommands` ile mevcut menüyü okur; tanımla FARKLIYSA `setMyCommands`
     yazar (idempotent: her açılışta yeniden yazmaz).
  3. `setChatMenuButton` ile mesaj kutusunun solundaki düğmeyi `commands`
     yapar; böylece düğme her zaman komut listesini açar.

Neden ayrı modül: aynı mantık hem açılışta (otomatik, arka planda) hem de
`kanal_acilis.py --komutlar-uygula` ile (elle) kullanılır; iki yerde yaşarsa
menü tanımı ile Telegram'daki gerçek ayrışır.

Telegram Bot API kuralları:
  * Komut adı 1-32 karakter, yalnız küçük İngiliz harf/rakam/alt çizgi;
    açıklama 1-256 karakter; kapsam başına en fazla 100 komut.
  * Kapsam çözümü en özel olanı seçer (DM'de `chat`, grupta `chat_administrators`
    genel olandan üstündür); dar kapsam geniş olanı ezer.
  * `setChatMenuButton` yalnız ÖZEL sohbetlerde çalışır; `chat_id` verilmezse
    varsayılan düğme değişir. `default` tipi daha önce ayarlanmış bir web_app
    düğmesini geri almaz; bu yüzden açıkça `commands` yazılır.
  * İstemciler komut listesini önbelleğe alır; değişiklik birkaç saniye içinde
    görünür, bazen sohbeti kapatıp açmak gerekir.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Iterable, Mapping

from telegram_ui import acilis_metinleri as metinler

logger = logging.getLogger("telegram_komut_menusu")

KOMUT_ADI_DESENI = re.compile(r"^[a-z0-9_]{1,32}$")
ACIKLAMA_SINIRI = 256
KOMUT_SINIRI = 100
OTO_ENV = "TELEGRAM_KOMUT_MENUSU_OTO"
_ACIK_DEGERLER = frozenset({"1", "true", "yes", "on", "acik", "açık", "evet"})


class MenuHatasi(ValueError):
    """Komut listesi Telegram kurallarına uymuyor (ağa hiç çıkılmaz)."""


def komut_yukle(komutlar: Iterable[tuple[str, str]]) -> list[dict[str, str]]:
    """`(ad, açıklama)` çiftlerini doğrula ve Telegram yüküne çevir."""
    yuk: list[dict[str, str]] = []
    gorulen: set[str] = set()
    for ad, aciklama in komutlar:
        # Küçük harfe ÇEVRİLMEZ: tanımdaki hatalı büyük hark sessizce düzeltilmez,
        # hata olarak görünür (Telegram da büyük harfli adı reddeder).
        ad = str(ad or "").strip()
        aciklama = str(aciklama or "").strip()
        if not KOMUT_ADI_DESENI.match(ad):
            raise MenuHatasi(f"geçersiz komut adı: /{ad!r} (1-32 karakter, [a-z0-9_])")
        if not 1 <= len(aciklama) <= ACIKLAMA_SINIRI:
            raise MenuHatasi(f"/{ad} açıklaması 1-{ACIKLAMA_SINIRI} karakter olmalı")
        if ad in gorulen:
            raise MenuHatasi(f"tekrar eden komut: /{ad}")
        gorulen.add(ad)
        yuk.append({"command": ad, "description": aciklama})
    if not yuk:
        raise MenuHatasi("komut listesi boş olamaz")
    if len(yuk) > KOMUT_SINIRI:
        raise MenuHatasi(f"en fazla {KOMUT_SINIRI} komut yazılabilir ({len(yuk)} verildi)")
    return yuk


def kapsam_listesi(dm_chat_id: Any = "") -> list[tuple[str, dict[str, Any], tuple]]:
    """`(etiket, scope, komut çiftleri)` — yazılacak kapsamlar.

    Sahip DM kapsamı yalnız sayısal (özel sohbet) kimlikte kurulur; grup/kanal
    kimliği ya da kullanıcı adı verilirse atlanır (Telegram `chat` kapsamı
    kanalda çalışmaz, DM listesi gruba sızmamalıdır).
    """
    kapsamlar: list[tuple[str, dict[str, Any], tuple]] = [
        ("varsayilan", {"type": "default"}, metinler.VARSAYILAN_KOMUT_MENUSU),
        ("grup_yoneticileri", {"type": "all_chat_administrators"},
         metinler.PUBLIC_ADMIN_KOMUT_MENUSU),
    ]
    dm = str(dm_chat_id or "").strip()
    if dm.isdigit():
        kapsamlar.append(("sahip_dm", {"type": "chat", "chat_id": int(dm)},
                          metinler.DM_KOMUT_MENUSU))
    return kapsamlar


def _normalize(yanit: Any) -> list[dict[str, str]] | None:
    """`getMyCommands` yanıtını karşılaştırılabilir listeye çevir; geçersizse None."""
    if not isinstance(yanit, list):
        return None
    sonuc: list[dict[str, str]] = []
    for oge in yanit:
        if not isinstance(oge, Mapping):
            return None
        sonuc.append({"command": str(oge.get("command") or ""),
                      "description": str(oge.get("description") or "")})
    return sonuc


def menuleri_oku(api: Any, dm_chat_id: Any = "") -> dict[str, Any]:
    """Mevcut komut menülerini okur (yazma YOK). Hata olan kapsam `hata` taşır."""
    sonuc: dict[str, Any] = {}
    for etiket, scope, _ in kapsam_listesi(dm_chat_id):
        try:
            sonuc[etiket] = _normalize(api.cagri("getMyCommands", scope=scope))
        except Exception as exc:  # noqa: BLE001 - okuma hatası görünür kalsın
            sonuc[etiket] = {"hata": type(exc).__name__}
    return sonuc


def menuleri_senkronize_et(api: Any, dm_chat_id: Any = "", *, yazdir: bool = False) -> dict[str, str]:
    """Tanımla farklı olan kapsamları yaz.

    Dönen durum: `ayni` (yazılmadı) · `yazildi` · `okunamadi_yazildi` (okuma
    başarısız, tanım yine de yazıldı) · `yazilamadi` · `gecersiz` (tanım hatalı).
    Hiçbir kapsamda hata diğerini durdurmaz.
    """
    durumlar: dict[str, str] = {}
    for etiket, scope, ciftler in kapsam_listesi(dm_chat_id):
        try:
            istenen = komut_yukle(ciftler)
        except MenuHatasi as exc:
            durumlar[etiket] = "gecersiz"
            logger.error("Komut menüsü tanımı geçersiz (%s): %s", etiket, exc)
            continue
        try:
            mevcut = _normalize(api.cagri("getMyCommands", scope=scope))
        except Exception as exc:  # noqa: BLE001 - okunamadıysa tanımı yaz
            mevcut = None
            logger.warning("Komut menüsü okunamadı (%s): %s", etiket, type(exc).__name__)
        if mevcut == istenen:
            durumlar[etiket] = "ayni"
        else:
            try:
                api.cagri("setMyCommands", commands=istenen, scope=scope)
            except Exception as exc:  # noqa: BLE001
                durumlar[etiket] = "yazilamadi"
                logger.warning("Komut menüsü yazılamadı (%s): %s", etiket, type(exc).__name__)
                continue
            durumlar[etiket] = "yazildi" if mevcut is not None else "okunamadi_yazildi"
        if yazdir:
            print(f"   {etiket:18s}: {durumlar[etiket]} ({len(istenen)} komut)")
    return durumlar


def menu_butonu_oku(api: Any, chat_id: Any = None) -> dict[str, Any] | None:
    """Mesaj kutusu yanındaki düğmenin tipini okur; okunamazsa None."""
    try:
        if chat_id is None:
            yanit = api.cagri("getChatMenuButton")
        else:
            yanit = api.cagri("getChatMenuButton", chat_id=int(chat_id))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Menü düğmesi okunamadı: %s", type(exc).__name__)
        return None
    return dict(yanit) if isinstance(yanit, Mapping) else None


def menu_butonu_ayarla(api: Any, *, chat_id: Any = None, tur: str = "commands") -> bool:
    """Düğmeyi `commands` (komut listesi) ya da `default` yap."""
    if tur not in {"commands", "default"}:
        raise MenuHatasi(f"desteklenmeyen menü düğmesi tipi: {tur}")
    try:
        if chat_id is None:
            api.cagri("setChatMenuButton", menu_button={"type": tur})
        else:
            api.cagri("setChatMenuButton", chat_id=int(chat_id), menu_button={"type": tur})
    except Exception as exc:  # noqa: BLE001
        logger.warning("Menü düğmesi yazılamadı: %s", type(exc).__name__)
        return False
    return True


def menu_butonu_senkronize_et(api: Any, dm_chat_id: Any = "", *, yazdir: bool = False) -> dict[str, str]:
    """Varsayılan ve sahip DM düğmesini `commands` yap (farklıysa yazar).

    DM'de `default` dönmesi "özel düğme yok, varsayılan geçerli" demektir; o
    durumda yazılmaz. `web_app` ise komut listesini gizler: `commands` yazılır.
    """
    durumlar: dict[str, str] = {}
    varsayilan = menu_butonu_oku(api)
    if varsayilan is None:
        durumlar["varsayilan"] = "okunamadi"
    elif varsayilan.get("type") == "commands":
        durumlar["varsayilan"] = "ayni"
    else:
        durumlar["varsayilan"] = "yazildi" if menu_butonu_ayarla(api) else "yazilamadi"
    dm = str(dm_chat_id or "").strip()
    if dm.isdigit():
        ozel = menu_butonu_oku(api, chat_id=int(dm))
        if ozel is None:
            durumlar["sahip_dm"] = "okunamadi"
        elif ozel.get("type") in {"commands", "default"}:
            durumlar["sahip_dm"] = "ayni"
        else:
            durumlar["sahip_dm"] = "yazildi" if menu_butonu_ayarla(api, chat_id=int(dm)) else "yazilamadi"
    if yazdir:
        for etiket, durum in durumlar.items():
            print(f"   menü düğmesi {etiket:10s}: {durum}")
    return durumlar


def senkronize_et(api: Any, dm_chat_id: Any = "", *, yazdir: bool = False) -> dict[str, Any]:
    """Komut listeleri + menü düğmesi birlikte (açılış ve CLI aynı yolu kullanır)."""
    if yazdir:
        print("\n⌨️  Telegram komut menüleri")
    komutlar = menuleri_senkronize_et(api, dm_chat_id, yazdir=yazdir)
    if yazdir:
        print("\n🔘 Mesaj kutusu yanındaki menü düğmesi")
    dugme = menu_butonu_senkronize_et(api, dm_chat_id, yazdir=yazdir)
    return {"komutlar": komutlar, "menu_butonu": dugme}


def oto_aktif(env: Mapping[str, str] | None = None) -> bool:
    """`TELEGRAM_KOMUT_MENUSU_OTO` (varsayılan açık)."""
    kaynak = os.environ if env is None else env
    return str(kaynak.get(OTO_ENV, "1") or "1").strip().lower() in _ACIK_DEGERLER


def acilista_senkronize_et(token: str, dm_chat_id: Any = "", *,
                           env: Mapping[str, str] | None = None,
                           api: Any = None) -> dict[str, Any]:
    """Açılış eşitlemesi: asla hata fırlatmaz, botu durdurmaz.

    `api` yalnız testler için verilir (ağa çıkmayan sahte oturum).
    """
    if not oto_aktif(env):
        return {"durum": "kapali"}
    token = str(token or "").strip()
    if not token and api is None:
        return {"durum": "token_yok"}
    try:
        if api is None:
            from kanal_acilis import TelegramAPI

            api = TelegramAPI(token)
        sonuc = senkronize_et(api, dm_chat_id)
    except Exception as exc:  # noqa: BLE001 - menü hatası botu düşürmesin
        logger.warning("Telegram komut menüsü eşitlenemedi (%s)", type(exc).__name__)
        return {"durum": "hata", "hata": type(exc).__name__}
    yazilan = sum(1 for d in sonuc["komutlar"].values()
                  if d in {"yazildi", "okunamadi_yazildi"})
    basarisiz = {"yazilamadi", "okunamadi", "gecersiz"}
    if sonuc["komutlar"] and all(d in basarisiz for d in sonuc["komutlar"].values()):
        # Hiçbir kapsam okunamadı/yazılamadı: bot çalışmaya devam eder, menü eski
        # hâliyle kalır; durum görünür olsun.
        logger.warning("Telegram komut menüsü eşitlenemedi: %s / düğme %s",
                       sonuc["komutlar"], sonuc["menu_butonu"])
        return {"durum": "hata", "komutlar": sonuc["komutlar"], "menu_butonu": sonuc["menu_butonu"]}
    sonuc["durum"] = "ok"
    logger.info("Telegram komut menüsü eşitlendi (%d kapsam yazıldı): %s / düğme %s",
                yazilan, sonuc["komutlar"], sonuc["menu_butonu"])
    return sonuc
