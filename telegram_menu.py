# -*- coding: utf-8 -*-
"""Telegram yan menü (inline klavye) — ana komutlar tek ekranda.

Neden ayrı modül: menü TANIMI (hangi buton, hangi komut) hem
`telegram_commands.py` (callback yönlendirme) hem `bot/commands.py`
(`/menu` işleyicisi) tarafından kullanılır; tek kaynak burada durur.
Butonlar komutlara bağlanır — yeni komut eklenirken menüye de eklenmeli.

Güvenlik: butonlar yetki vermez. Callback, yazıldığı komutla AYNI
yetki kapısından geçer (DM / public yönetici / public komut listesi).
DM'e özel komutlar (`ai`, `piyasa`, `sohbet`, `test`) public menüde YOKTUR ve public
callback'te reddedilir; menüde görünmemek tek başına koruma değildir,
kapı `TelegramCommandListener._callback_isle` içindedir.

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
    ("💬 AI Sohbet", "sohbet"),
    ("🎯 Test", "test"),
    ("🩺 Durum", "durum"),
    ("🌊 Akış", "akis"),
    ("📈 Karne", "karne"),
    ("📐 Ölçüm", "olcum"),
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

MENU_METNI_DM = (
    "🧭 Ana menü — bir butona dokun, komut çalışsın.\n"
    "📋 Analiz: panel · formasyonlar · canlı · özet · sıkışanlar · kırılım · retest · stabil\n"
    "🔎 Yeni analiz: tara · grafik · AI yorum · piyasa yorumu · AI sohbet · test\n"
    "📊 Bilgi: durum · akış · karne · ölçüm · teşhis · yardım\n"
    "Komutla da yazabilirsin: /panel · /formasyonlar · /durum · /yardim"
)

MENU_METNI_PUBLIC = (
    "🧭 Ana menü — bir butona dokun, komut çalışsın.\n"
    "📋 Analiz: panel · formasyonlar · canlı · özet · sıkışanlar · kırılım · retest · stabil\n"
    "📊 Bilgi: durum · karne · ölçüm · teşhis · yardım\n"
    "Komutla da yazabilirsin: /panel · /formasyonlar · /durum · /yardim"
)


def menu_butonlari(public: bool = False) -> tuple:
    """Sohbet tipine göre buton listesi (public yalnız okuma komutları)."""
    return MENU_BUTONLARI_PUBLIC if public else MENU_BUTONLARI_DM


def menu_metni(public: bool = False) -> str:
    """`/menu` mesaj gövdesi (klavye dinleyici tarafından eklenir)."""
    return MENU_METNI_PUBLIC if public else MENU_METNI_DM


def menu_klavyesi(public: bool = False) -> dict:
    """Inline klavye sözlüğü (Telegram `reply_markup` biçimi).

    İki sütunlu düzen; tek kalan son buton tek sütunda durur.
    """
    butonlar = menu_butonlari(public=public)
    satirlar = []
    for i in range(0, len(butonlar), 2):
        satir = [
            {"text": etiket, "callback_data": f"{MENU_CALLBACK_PREFIX}{komut}"}
            for etiket, komut in butonlar[i:i + 2]
        ]
        satirlar.append(satir)
    return {"inline_keyboard": satirlar}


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
