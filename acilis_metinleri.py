# -*- coding: utf-8 -*-
"""Kanal/grup AÇILIŞ METİNLERİ — tek kaynak.

Neden ayrı dosya: açıklama ve sabit mesaj hem `kanal_acilis.py` hem doküman
tarafından kullanılır; metin iki yerde yaşayıp ayrışırsa (biri güncellenip
diğeri unutulursa) kanaldaki gerçek ile depodaki anlatım çelişir.

Telegram sınırları:
  * Sohbet açıklaması (About / setChatDescription): en fazla 255 karakter
  * Tek mesaj: en fazla 4096 karakter (UTF-16 birimi; emoji 2 sayılır)

`test_kanal_acilis.py` bu sınırları ve zorunlu ibareleri doğrular; metin
değiştirilirken sınırın sessizce aşılması engellenir.
"""

# --- Kısa açıklama (kanal "Hakkında" alanı) ---------------------------------
# Üslup: ne olduğu + ne gönderdiği + sorumluluk reddi + X hesabı.
ACILIK_ACIKLAMASI = (
    "BIST formasyon takip panosu · 48 hisse + endeksler, 4 zaman dilimi. "
    "Kapanışla teyitli kırılım, retest ve iptal bildirimleri tek kartta: "
    "seviye, ölçü, teyit eşiği. Yatırım tavsiyesi değildir · X: @bisthisseveri"
)

# --- Bot künyesi (BotFather: "About" ve "Description") ----------------------
# 2026-10-23: kart sade dile geçti; botun künyesi de aynı dili konuşur. Amaç
# botu ilk açan kişinin 15 saniyede "bu ne, ne göndermiyor" sorusunu
# cevaplaması. "Sinyal", "kazanç", "hedef" gibi sözler bilinçli olarak yok.
BOT_HAKKINDA = (
    "BIST formasyon tarayıcısı. Kırılımı seviyesi, kalitesi ve teyit eşiğiyle "
    "tek mesajda yazar. Yatırım tavsiyesi değildir."
)

BOT_ACIKLAMASI = """Formation-Bot BIST'te üçgen, kama, bayrak ve flama formasyonlarını 48 hissede 4 zaman diliminde, yalnız kapanmış mumla tarar.

Kırılım, retest ve iptal olaylarını tek mesajda bildirir: seviye, kapanış, formasyon kalitesi, bant olgunluğu, piyasa yönü, hacim ve teyidin hangi fiyatta düşeceği. Yanında benzer kurulumların geçmiş sonucu var; bunlar orandır, kazanç değildir.

Komutlar: /formasyonlar /panel /stabil /ozet /tara /grafik /durum /karne /olcum /yardim

Al/sat sinyali vermez. Yatırım tavsiyesi değildir."""

# --- Telegram Slash (`/`) Komut Menüleri (setMyCommands kapsamları) ----------
# Kural: komut 1-32 karakter [a-z0-9_], açıklama 1-256 karakter.
# Özel sahip DM menüsü `/ai`, `/sohbet` ve `/test` dahil tüm araçları içerir;
# public grup yöneticisi menüsü yalnızca gruba açık okuma komutlarını taşır.
# Default kapsamı tüm sohbetlerde görünür; burada yalnız güvenli giriş
# noktaları bulunur. Public grup yöneticilerinin ayrıntılı okuma listesi
# `PUBLIC_ADMIN_KOMUT_MENUSU`, sahip araçları ise `DM_KOMUT_MENUSU` içindir.
VARSAYILAN_KOMUT_MENUSU = (
    ("start", "Botu başlat ve kısa tanıtım"),
    ("menu", "Ana komutlar butonlu yan menü"),
    ("durum", "Bot, piyasa ve servis durumu"),
    ("yardim", "Komut listesi ve kullanım"),
)

PUBLIC_ADMIN_KOMUT_MENUSU = (
    ("start", "Botu başlat ve kısa tanıtım"),
    ("menu", "Ana komutlar butonlu yan menü"),
    ("panel", "4 zaman dilimi evren özeti"),
    ("formasyonlar", "Aktif formasyon adayları listesi"),
    ("canli", "Kısa formasyon listesi"),
    ("stabil", "Yapısal destek durumu"),
    ("ozet", "Günlük tarama özeti"),
    ("sikisanlar", "Sıkışan formasyonlar"),
    ("kirilim", "Kırılım adayı veya teyitli olanlar"),
    ("retest", "Retest bekleyen veya başarılı olanlar"),
    ("durum", "Bot, veri, AI ve KAP durumu"),
    ("karne", "Geçmiş sinyal doğruluk karnesi"),
    ("olcum", "Karttaki arşiv ölçümlerinin kaynağı"),
    ("teshis", "Grup, webhook ve servis teşhisi"),
    ("yardim", "Komut listesi"),
)

DM_KOMUT_MENUSU = (
    ("start", "Botu başlat ve kısa tanıtım"),
    ("menu", "Ana menü ve yönlendirme"),
    ("iptal", "Devam eden hisse seçimini iptal et"),
    ("ai", "Canlı çoklu-TF AI ve KAP teknik özeti (DM)"),
    ("piyasa", "XAUUSD, XAGUSD ve XU100 günlük/haftalık AI yorumu (DM)"),
    ("sohbet", "Model seçerek AI ile sohbet et (DM)"),
    ("grafik", "Hisse grafiği üret (1s/2s/4s/1g)"),
    ("panel", "4 zaman dilimi evren özeti"),
    ("formasyonlar", "Detaylı formasyon listesi"),
    ("canli", "Kısa formasyon listesi"),
    ("stabil", "Yapısal destek durumu"),
    ("tara", "Hisseyi veya evreni yeniden analiz et"),
    ("ozet", "Günlük tarama özeti"),
    ("sikisanlar", "Sıkışan formasyonlar"),
    ("kirilim", "Kırılım adayı veya teyitli olanlar"),
    ("retest", "Retest bekleyen veya başarılı olanlar"),
    ("durum", "Bot, veri, AI ve KAP durumu"),
    ("akis", "Mum çekme ve alarm eleme sicili"),
    ("karne", "Geçmiş sinyal doğruluk karnesi"),
    ("olcum", "Karttaki arşiv ölçümlerinin kaynağı"),
    ("teshis", "Grup, webhook ve servis teşhisi"),
    ("test", "Arşivle kör grafik alıştırması (DM)"),
    ("not", "Beklenti notu ekle (DM)"),
    ("notlar", "Beklenti notlarım ve sonuçları (DM)"),
    ("not_sonuc", "Not sonucunu oldu/olmadı yap (DM)"),
    ("not_sil", "Beklenti notunu sil (DM)"),
    ("genislik", "Piyasa genişliği 20/100/200 gün (DM)"),
    ("bolgeler", "Sektör haritası: 20 günlük ortalamanın üstü (DM)"),
    ("kap", "Hisse veya son 48s KAP bildirimleri (DM)"),
    ("haber", "Tekniksiz KAP + web gündem AI yorumu (DM)"),
    ("yardim", "Tüm komutlar ve kısayollar"),
)

# --- Sabitlenmiş karşılama mesajı -------------------------------------------
# Yeni gelen biri 30 saniyede şunları öğrenmeli: ne, ne zaman, ne YOK,
# sorumluluk kimde, veri nereden geliyor. Ayrıca "sinyal servisi" algısını
# baştan kırar: başarısızların gizlenmediği açıkça yazılır.
ACILIK_SABIT_MESAJ = """📌 BIST FORMASYON TAKİP PANOSU — nasıl çalışır?

Bu kanal bir sinyal servisi değil; otomatik bir formasyon takip panosudur. Bot, BIST'ten 48 hisseyi ve endeksleri (XU100 · XU30 · XU50 · banka · sanayi) 4 zaman diliminde (1s · 2s · 4s · günlük) tarar ve YALNIZ kapanmış mumlarla çalışır. Endekslerde hacim toplanmadığı için o satır "hacim yok (endeks)" der; yön fiyattan okunur.

📤 NE GÖNDERİLİR
• Tarama bülteni — yeni tamamlanan formasyon, teyitli kırılım ve başarılı retestler; aynı turda çıkanlar TEK mesajda
• 18:45 kapanış özeti — günün sayıları, yarının izleme listesi (ilk 5) ve "❌ N kırılım başarısız" satırı
• 09:55 sabah notu — o günün izleme listesi
• Cuma 18:45 — haftalık doğruluk karnesi (kaç sinyal, kaçı yönünde kapandı)

🕘 Beklenen hacim: sakin günde 2-3, hareketli günde 8-10 mesaj.

🚫 NE YOK
Al/sat emri, hedef fiyat, "kesin gider" iddiası yok. Başarısız kırılımlar gizlenmez; gün sonu özetinde ve karnede sayısı yayınlanır.

⚠️ YATIRIM TAVSİYESİ DEĞİLDİR
Her şey otomatik formasyon tespitidir: haber, bilanço, KAP veya kişisel görüş içermez. Getiri garantisi yoktur; geçmiş performans geleceği göstermez. Karar ve sorumluluk size aittir. Veri Yahoo Finance üzerinden gelir; gecikme veya kesinti olabilir.

🧭 Teknik formasyonlar fiyat/hacim verisi ve formasyon geometrisine dayanır. Sahip DM'indeki isteğe bağlı AI yorumları ayrıca mevcut KAP ve haber bağlamını kullanabilir; public bildirimlerle karıştırmayın.

Tüm komutlar sahibin özel DM'inde çalışır. Yapılandırılmış gruplarda yöneticiler izin verilen okuma komutlarını kullanabilir; kanal gönderileri komut kabul etmez.
X: @bisthisseveri · Bu mesaj zaman zaman güncellenir."""


def karakter_sayilari() -> dict:
    """Telegram sınırlarına karşı ölçüm (UTF-16 birimi: emoji 2 sayılır)."""
    def br(k: str) -> int:
        return len(k.encode("utf-16-le")) // 2
    return {
        "aciklama": br(ACILIK_ACIKLAMASI),
        "sabit_mesaj": br(ACILIK_SABIT_MESAJ),
        "bot_hakkinda": br(BOT_HAKKINDA),
        "bot_aciklamasi": br(BOT_ACIKLAMASI),
        "aciklama_siniri": 255,
        "mesaj_siniri": 4096,
        "bot_hakkinda_siniri": 120,
        "bot_aciklama_siniri": 512,
    }


if __name__ == "__main__":
    sayilar = karakter_sayilari()
    print(f"Açıklama : {sayilar['aciklama']}/{sayilar['aciklama_siniri']} karakter")
    print(f"Sabit    : {sayilar['sabit_mesaj']}/{sayilar['mesaj_siniri']} karakter")
    print()
    print(ACILIK_ACIKLAMASI)
    print()
    print(ACILIK_SABIT_MESAJ)
