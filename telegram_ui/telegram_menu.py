# -*- coding: utf-8 -*-
"""Telegram yan menü (inline klavye) — ana komutlar tek ekranda.

Neden ayrı modül: menü TANIMI (hangi buton, hangi komut) hem
`telegram_commands.py` (callback yönlendirme) hem `bot/commands.py`
(`/menu` işleyicisi) tarafından kullanılır; tek kaynak burada durur.
Butonlar komutlara bağlanır — yeni komut eklenirken menüye de eklenmeli.

Güvenlik: butonlar yetki vermez. Callback, yazıldığı komutla AYNI
yetki kapısından geçer (DM / public yönetici / public komut listesi).
DM'e özel komutlar (`ai`, `piyasa`, `sohbet`, `test`, `notlar`, `genislik`,
`bolgeler`) public menüde YOKTUR ve public callback'te reddedilir; menüde
görünmemek tek başına koruma değildir, kapı
`TelegramCommandListener._callback_isle` içindedir.

Telegram sınırları:
  * `callback_data`: en fazla 64 bayt (UTF-8).
  * Buton metni: kısa tutulur (2 sütunlu düzende telefonda okunur).
"""

from __future__ import annotations

MENU_CALLBACK_PREFIX = "menu:"

# (buton metni, komut adı) — komut adı TELEGRAM_KOMUTLARI anahtarıdır.
# Bölümler: analiz listeleri / yeni analiz / bilgi. Sıra, kullanıcının
# en sık kullandığı sıraya göredir (panel ilk sırada).
MENU_BUTONLARI_DM = (
    ("📊 Panel", "panel"),
    ("📋 Formasyonlar", "formasyonlar"),
    ("🔴 Canlı", "canli"),
    ("📅 Özet", "ozet"),
    ("🌀 Sıkışanlar", "sikisanlar"),
    ("🚀 Kırılım", "kirilim"),
    ("↩️ Retest", "retest"),
    ("🧱 Stabil", "stabil"),
    ("🔎 Tara", "tara"),
    ("🖼 Grafik", "grafik"),
    ("🤖 AI Yorum", "ai"),
    ("🌙 Piyasa Yorumu", "piyasa"),
    ("🗞 Haber AI", "haber"),
    ("💬 AI Sohbet", "sohbet"),
    ("🎯 Test", "test"),
    ("🩺 Durum", "durum"),
    ("🌊 Akış", "akis"),
    ("📈 Karne", "karne"),
    ("📐 Ölçüm", "olcum"),
    # Kişisel araçlar (DM_ONLY_KOMUTLARI): yalnız DM menüsünde görünür.
    ("📝 Notlarım", "notlar"),
    ("📏 Genişlik", "genislik"),
    ("🗺 Bölgeler", "bolgeler"),
    ("📰 KAP", "kap"),
    ("🔧 Teşhis", "teshis"),
    ("❓ Yardım", "yardim"),
)

# Public grup menüsü: yalnız okuma komutları. Ağır/durum değiştiren
# (`tara`, `grafik`) ve DM'e özel (`ai`, `sohbet`, `test`) butonlar YOKTUR;
# PUBLIC_COMMAND_EXTRA ile açılan komutlar menüye otomatik girmez —
# kapı yine komut listesinden denetlenir, menü yalnız görünümüdür.
MENU_BUTONLARI_PUBLIC = (
    ("📊 Panel", "panel"),
    ("📋 Formasyonlar", "formasyonlar"),
    ("🔴 Canlı", "canli"),
    ("📅 Özet", "ozet"),
    ("🌀 Sıkışanlar", "sikisanlar"),
    ("🚀 Kırılım", "kirilim"),
    ("↩️ Retest", "retest"),
    ("🧱 Stabil", "stabil"),
    ("🩺 Durum", "durum"),
    ("📈 Karne", "karne"),
    ("📐 Ölçüm", "olcum"),
    ("🔧 Teşhis", "teshis"),
    ("❓ Yardım", "yardim"),
)

MENU_KOMUTLARI_DM = frozenset(komut for _, komut in MENU_BUTONLARI_DM)
MENU_KOMUTLARI_PUBLIC = frozenset(komut for _, komut in MENU_BUTONLARI_PUBLIC)

# Kategoriler mevcut komut listesini kullanır; gösterim yetki vermez.
MENU_BOLUMLERI = {
    "piyasa": ("📊 Piyasa ve formasyonlar", ("panel", "formasyonlar", "canli", "ozet", "sikisanlar", "kirilim", "retest", "stabil")),
    "hisse": ("🔎 Hisse incele", ("grafik", "ai", "tara")),
    "asistan": ("🤖 AI ve alıştırma", ("piyasa", "haber", "sohbet", "test")),
    "bilgi": ("📈 Performans ve durum", ("karne", "olcum", "notlar", "genislik", "bolgeler", "kap",
                                         "durum", "akis", "teshis", "yardim")),
}

MENU_METNI_DM = (
    "🧭 Formation-Bot ana menü\n"
    "Ne yapmak istersin? Bir bölüm seç.\n"
    "Hisse incele bölümünde grafik, AI yorum veya tarama için yönlendirilirsin.\n"
    "Doğrudan komutlar da çalışır: /ai THYAO · /grafik THYAO 4s · /yardim\n"
    "Beklenti notu: /not THYAO 3 gün yükselir · sonuç: /not_sonuc 1 oldu"
)
MENU_METNI_PUBLIC = (
    "🧭 Grup menüsü\nBir bölüm seç. Komutlar bu grupta yetkili yöneticilere açıktır; "
    "özel AI ve yeni analiz araçları sahibin DM'indedir."
)


def menu_butonlari(public: bool = False) -> tuple:
    return MENU_BUTONLARI_PUBLIC if public else MENU_BUTONLARI_DM


def menu_metni(public: bool = False) -> str:
    return MENU_METNI_PUBLIC if public else MENU_METNI_DM


def menu_klavyesi(public: bool = False) -> dict:
    bolumler = ("piyasa", "bilgi") if public else ("piyasa", "hisse", "asistan", "bilgi")
    buttons = [{"text": MENU_BOLUMLERI[key][0], "callback_data": f"nav:section:{key}"} for key in bolumler]
    return {"inline_keyboard": [buttons[i:i + 2] for i in range(0, len(buttons), 2)]}


def bolum_klavyesi(bolum: str, public: bool = False, allowed=None) -> dict:
    if bolum not in MENU_BOLUMLERI or (public and bolum not in {"piyasa", "bilgi"}):
        raise ValueError("Geçersiz menü bölümü")
    labels = dict((command, label) for label, command in menu_butonlari(public))
    buttons = []
    for command in MENU_BOLUMLERI[bolum][1]:
        if command not in labels or (public and allowed is not None and command not in allowed):
            continue
        callback = f"nav:begin:{command}" if not public and command in {"grafik", "ai", "tara"} else f"menu:{command}"
        buttons.append({"text": labels[command], "callback_data": callback})
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([{"text": "↩️ Ana menü", "callback_data": "menu:menu"}])
    return {"inline_keyboard": rows}


def zaman_klavyesi(nonce: str) -> dict:
    buttons = [{"text": label, "callback_data": f"nav:tf:{nonce}:{tf}"}
               for label, tf in (("1 saat", "1s"), ("2 saat", "2s"), ("4 saat", "4s"), ("Günlük", "1g"))]
    return {"inline_keyboard": [buttons[:2], buttons[2:],
            [{"text": "✖️ İptal", "callback_data": "nav:cancel"}]]}


def iptal_klavyesi() -> dict:
    return {"inline_keyboard": [[{"text": "✖️ İptal", "callback_data": "nav:cancel"}]]}


def geri_donus_klavyesi() -> dict:
    """Sonuç mesajının altındaki tek buton: ana menüye dönüş."""
    return {
        "inline_keyboard": [
            [{"text": "↩️ Ana menü", "callback_data": f"{MENU_CALLBACK_PREFIX}menu"}]
        ]
    }


def callback_coz(data) -> str | None:
    """`menu:<komut>` verisini komut adına çevirir; geçersizse None.

    Komut adı küçük harf + [a-z0-9_] ile sınırlanır (Telegram slash
    komut kuralıyla aynı); 64 baytlık callback_data sınırı aşan veya
    boş veri reddedilir.
    """
    if not isinstance(data, str):
        return None
    if len(data.encode("utf-8")) > 64:
        return None
    if not data.startswith(MENU_CALLBACK_PREFIX):
        return None
    komut = data[len(MENU_CALLBACK_PREFIX):].strip().lower()
    if not komut or len(komut) > 32:
        return None
    if not all(("a" <= ch <= "z") or ("0" <= ch <= "9") or ch == "_" for ch in komut):
        return None
    return komut
