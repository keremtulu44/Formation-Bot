# Sakin özet mesajları — sözleşme (2026-12-03)

> **Durum:** Yürürlükte. Uygulama: `reporting/sakin.py`; bağlantı: `bot/app.py`
> (18:45 DM özeti, 20:00 gün sonu), `bot/commands.py::_gun_sonu_sakin_mesaji`.
> **Kapsam:** Yalnız sahip DM'ine giden iki zamanlanmış mesaj. Alarm kartları,
> public bülten/özet ve komut yanıtları (`/panel`, `/formasyonlar`, `/durum`,
> `/akis`) **değişmedi**.

## 1. Neden

18:45 "Günlük Özet" ve 20:00 "Gün Sonu Analizi" mesajları 60–120 satıra çıkıyordu:
slot ızgarası (57 sembol), cache/fetch teşhisi, huni, 12 kişilik aday listesi ve
12 kişilik izleme listesi aynı mesajda. Bildirimin amacı "bugün ne oldu, şimdi
neye bakmalıyım" sorusunu yanıtlamak; teşhis satırları bu amacı gölgeliyordu.

## 2. Kurallar

1. Mesaj başına en fazla ~20 satır (`SATIR_TAVANI = 26` testlerde denetlenir).
2. Bölüm başına en fazla `OZET_SAKIN_MADDE` (varsayılan 3) madde; kesilenler
   "… N tane daha" ile görünür kalır.
3. Gün sonunda en fazla `OZET_SAKIN_ADAY` (varsayılan 5) aday; sıralama ölçütü
   `/panel` ile aynıdır (`panel_kritik_anahtar`).
4. Uyarı yalnız aksiyon gerektiriyorsa yazılır: tarama başarısız, güncel tam
   tarama yok. "Eşik altı", "huni", "fetch", "cache etiketi" satırları bildirime girmez.
5. Sayı, yön oku, desen adı ve kritik seviye korunur. Zaman dilimi kısaltması
   her yerde aynıdır (1s · 2s · 4s · 1g).
6. Ayrıntı komutta kalır ve mesaj bunu işaret eder:
   `/panel` (ızgara + TOP 12), `/formasyonlar` (tüm adaylar), `/durum` (huni, AI,
   kuyruk, tazelik), `/akis` (mum çekme ve eleme sicili).
7. Eski formasyon yeni sonuç gibi gösterilmez: güncel tam tarama yoksa olay
   bölümleri yazılmaz (eski davranışla aynı kural).

## 3. Biçim

**18:45 Günlük Özet (DM)**

```
📋 Günlük Özet · 03 Ara 20:12

Bugün: 23 teyitli · 20 retest · 10 geçersizleşme
Piyasa: XU100 10888,20 ↓%1,98 · XAUUSD 3788,10 ↑%2,95 · XAGUSD 46,56 ↑%5,24
Hareket: ↑ PGSUS %0,73 · ↓ TUPRS %7,31

✅ Teyitli kırılım (2)
• ↓ SMRTG 1g Simetrik Üçgen
• ↓ EKGYO 2s Alçalan Üçgen

🎯 Retest başarılı (3)
• ↓ SAHOL 1g Alçalan Üçgen
…

⚡ Sıkışanlar (3)
• OTKAR 2s Alçalan Üçgen · daralma %89
…

İzleme listesi: 23 aday → /formasyonlar
Not: 15 teyit iptali anlık bildirilmedi
Son tam tarama: 20:11 ✓
📌 yatırım tavsiyesi değildir
```

**20:00 Gün Sonu (DM)**

```
🌙 Gün Sonu · 03 Ara 20:12

Tarama: 57/57 sembol · 89 formasyon
13 kırılım · 11 retest · 10 tamamlanan · 28 sıkışma

En iyi 5 aday
1. CIMSA 4s Alçalan Üçgen · 84,5 · 🎯 · 38,08
…

🔑 🚀 kırılım · 🎯 retest · 🏁 tamamlandı · ⚡ sıkışma

Tam panel: /panel · Tüm adaylar: /formasyonlar
📌 yatırım tavsiyesi değildir
```

## 4. Ayarlar

| Env | Varsayılan | Anlamı |
|---|---|---|
| `OZET_SAKIN` | `1` | `0` = eski uzun biçim (davranış birebir korunur) |
| `OZET_SAKIN_MADDE` | `3` | Bölüm başına madde sınırı |
| `OZET_SAKIN_ADAY` | `5` | Gün sonunda listelenen aday sayısı |

## 5. Doğrulama

`test_sakin_ozet.py`: satır tavanı, madde sınırı ve sıralama, güncel tarama yokken
eski kayıtların gizlenmesi, boş/bozuk girdide çökmezlik, acil kuyruk, başarısız
tarama uyarısı, kritik fiyat yokluğu ve `bot/app.py` bağlantısı.
