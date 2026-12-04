# Beklenti notu, kırılım sicili, haftanın dersi, piyasa genişliği ve bölge haritası

> Durum: Yürürlükte · Tarih: 2026-12-03 · Kod: `state/notes.py`, `state/notes_mirror.py`,
> `bot/notes_service.py`, `ai_prompt/not_yorumu.py`, `reporting/sicil.py`, `reporting/genislik.py`

## 1. Amaç

Telegram'da kalıp mevcut sistemi daha iyi kullanmak: gelen metinleri kısaltmak ve
elindeki AI ile domain motorlarını yeni bir yerde kullanmak. Dört parça eklendi:

| # | Parça | Nerede görünür |
|---|---|---|
| 1 | Beklenti notu | `/not`, `/notlar`, `/not_sonuc`, `/not_sil` (yalnız DM) + 18:45 hatırlatma |
| 2 | Kırılım sicili ("sonra ne oldu") | Haftalık karnenin altında iki satır |
| 3 | Haftanın dersi (AI) | Haftalık karnenin sonunda en fazla 2 cümle |
| 4 | Piyasa genişliği (20/100/200 gün) | 18:45 özetinde tek satır + `/genislik` (yalnız DM) |
| 5 | Bölge haritası (sektör) | `/bolgeler` (yalnız DM) |

## 2. Beklenti notu

### 2.1 Sözleşme

- Not bir **alarma bağlı değildir**. Kayıt: sembol, kullanıcının cümlesi, giriş
  tarihi/saati, giriş fiyatı, ufuk (işlem günü), bitiş tarihi, hatırlatma zamanı.
- `/not SEMBOL [süre] beklenti` — süre: `3 gün`, `2 hafta`, `1 ay`, `15 Aralık`;
  verilmezse `NOT_VARSAYILAN_UFUK_GUN` (3 işlem günü).
- Hatırlatma **ufuk günü 18:45**'te, günlük özetten ayrı kısa bir mesajdır.
- Ufuk işlem günüyle sayılır: seans açıkken girilen notta bugün 1. gündür; seans
  kapandıysa sayım bir sonraki işlem gününden başlar. Hafta sonu ve tatil atlanır.
- Aynı anda en fazla `NOT_MAKS_ACIK` (10) açık not.
- Sembol tarama evreninde (`config.ACTIVE_STOCKS`) ve hisse olmalıdır.

### 2.2 AI ne zaman konuşur

AI yalnız **iki kez** çağrılır:

1. **Girişte** — notu veriyle karşılaştırır (en fazla 2 cümle, 40 kelime).
2. **Hatırlatmada** — `Oldu:` / `Olmadı:` / `Karar veremedim:` ile başlayan karar.

Başka tetik yoktur. AI çalışmazsa not yine kaydedilir, hatırlatma düz metinle
gider ve not açık kalır (`suresi_doldu`); kullanıcı `/not_sonuc` ile kapatır.

### 2.3 Veri yoksa uydurma yok

Notun dayanağı veride yoksa (haber, akış, sezgi) AI açıkça *"Bu konuda verim
yok."* der ve eldeki tek gerçek olan fiyat hareketini söyler. Veride olmayan
seviye, haber veya neden üretilmez. Doğrulama katmanı (`ai_prompt/not_yorumu.py`)
şunları reddeder: 2 cümleden uzun, 40 kelimeden uzun, al/sat/hedef/stop, tablo,
ham enum, sorumluluk metni. Kısaltma yapılmaz; uymayan yanıt **yok** sayılır.

### 2.4 Seviye koşulu (sessiz erken kontrol)

Notta açık bir seviye varsa (`312,40 üstü`, `305 altı`, isteğe bağlı `4s`/`1g`)
18:45 kontrolü girişten sonraki kapanışlara bakar. Koşul gerçekleşirse tek bir
kısa "Notun gerçekleşti" mesajı gider ve not `oldu` olur. **Onay adımı yoktur**;
gerçekleşmeyen koşul için mesaj üretilmez.

### 2.5 Kalıcılık

Render'da kalıcı disk yoktur ve bot Supabase'i genel olarak **salt okunur** açar.
Notların deploy/uyku sonrasında silinmemesi için `state/notes_mirror.py` yalnız
`state:beklenti_notlari` anahtarını okuyup yazan dar bir cephe sunar
(`NOT_UZAK_YAZMA=1`, varsayılan açık). Başka hiçbir anahtara erişemez; altındaki
store salt okunursa yazım sessizce reddedilir. Ayna kurulamazsa notlar yerel
dosyada (`DATA_DIR/beklenti_notlari.json`) kalır ve açılışta uyarı loglanır.

### 2.6 Mesaj biçimi

```
✍️ Kaydedildi · THYAO · 03 Ara 10:00 · hatırlatma 07 Ara 18:45 (3 işlem günü)
Giriş fiyatı: 315,80
Not: "3 gün içinde 312,40 üstü kapanış bekliyorum"
🤖 Veri: hacim 1,0x, kapanış 20 mum ortalamasının üstünde. 312,40 henüz aşılmadı.
📌 yatırım tavsiyesi değildir
```

```
⏰ Not hatırlatması · THYAO
"3 gün içinde 312,40 üstü kapanış bekliyorum" (03 Ara 10:00)
Fiyat: 315,80 → 321,40 (%+1,8) · ara en yüksek 322,00 · en düşük 314,10
🤖 Oldu: 312,40 üstü kapanış 04 Ara'da geldi.
📌 yatırım tavsiyesi değildir
```

## 3. Kırılım sicili ("sonra ne oldu")

`reporting/sicil.py` son 4 haftanın teyitli kırılım ve retest kayıtlarını
**3 bar** sonra ölçer. Matematik `karne.sinyal_sonucu` ile aynıdır (aynı
argümanlar); yalnız ufuk 3 bara sabitlenir ve 2s/4s kayıtları kendi kovalarında
ölçülür (böylece "3 bar" gerçekten 3 sinyal barıdır).

- **iptal**: 3 bar içinde stop seviyesi (1,0 × ATR) dokunuldu.
- **korunan**: stop yok ve 3. bar kapanışı hâlâ sinyal yönünde.
- **nötr**: stop yok ama kapanış yönün tersine döndü.
- **bekleyen**: kayıttan sonra henüz bar yok — paydaya girmez, ayrı sayılır.

Retest olayları performans taşımaz; yön ve ATR bağlı kırılım kaydından
(`stable_id`) alınır, giriş retest barının kapanışıdır. Bağlanamayan retest
`retest_baglantisiz` sayılır ve ölçülmez.

```
📊 Sonra ne oldu (son 4 hafta · 3 bar)
Teyitli kırılım: 41 kayıt · korunan %61 · iptal %22 · nötr %17 · 2 bekliyor
Retest başarılı: 18 kayıt · korunan %72 · iptal %17 · nötr %11
```

## 4. Haftanın dersi

Haftalık karnenin sonuna eklenir; yalnız sicil sayıları ve kullanıcının not
dökümü verilir, en fazla 2 cümle ve 40 kelime. AI üretemezse satır yazılmaz —
karne yine gider. `HAFTALIK_DERS_AI=0` ile kapanır.

## 5. Piyasa genişliği

`reporting/genislik.py` günlük kapanışlardan 20 / 100 / 200 günlük basit
ortalamaları hesaplar ve üstündeki hisse oranını verir. Bir sembolde periyot
kadar bar yoksa o periyoda **girmez** (toplama da sayılmaz). Endeks ve makro
semboller (`XU100`, `USDTRY` …) sayılmaz: parantezdeki sayı gerçek hisse sayısıdır.
Ağ ve dosya yoktur; yalnız eldeki günlük önbellek okunur.

```
Genişlik: 20g %40 · 100g %54 · 200g %64 (48 hisse)
```

## 5.1 Bölge haritası (`/bolgeler`)

`reporting/bolgeler.py` aynı günlük kapanışlardan **sektör** bazında 20 günlük
ortalamanın üstündeki hisse payını ve ortalama günlük değişimi hesaplar. Sıralama
önce paya, sonra günlük değişime göredir; hisse sayısı az olan sektörlerde pay
yanıltıcı olduğu için `n` her satırda görünür. Sektör haritası sabittir
(`SEKTOR_HARITASI`, BIST 50 hisseleri); evrene yeni giren sembol `Diğer` kovasına
düşer, sayımlar yine doğru kalır. 18:45 özetine eklenmez (sakin biçim korunur);
yalnız komutla görünür. `GENISLIK_AKTIF=0` ikisini de kapatır.

```
🗺️ Bölge haritası · 20 günlük ortalamanın üstündeki hisse
Bankacılık 5/8 · gün +0,8%
Teknoloji 1/5 · gün -1,2%
```

## 6. Ortam değişkenleri

| Değişken | Varsayılan | Anlamı |
|---|---|---|
| `NOT_AKTIF` | 1 | Not komutları ve hatırlatma |
| `NOT_AI` | 1 | Giriş özeti + sonuç kararı (AI) |
| `NOT_AI_TOPLAM_SN` | 45 | Not AI çağrısı toplam bekleme |
| `NOT_AI_SAGLAYICI_SN` | 30 | Sağlayıcı başına bekleme |
| `NOT_MAKS_ACIK` | 10 | Açık not üst sınırı |
| `NOT_VARSAYILAN_UFUK_GUN` | 3 | Süre verilmezse ufuk |
| `NOT_UZAK_YAZMA` | 1 | Dar Supabase aynası (yalnız not anahtarı) |
| `SICIL_AKTIF` | 1 | Kırılım sicili |
| `HAFTALIK_DERS_AI` | 1 | Haftanın dersi |
| `GENISLIK_AKTIF` | 1 | Genişlik satırı, `/genislik` ve `/bolgeler` |

## 7. Testler

- `test_beklenti_notu.py` — takvim/ufuk, seviye koşulu, komutlar, hatırlatma,
  erken gerçekleşme, haftalık özet, Supabase aynası ve dar cephe.
- `test_not_yorumu.py` — AI yanıt doğrulaması ve karar ayrıştırma.
- `test_sicil.py` — korunan/iptal/nötr/bekleyen, retest bağlantısı, 4s kovası.
- `test_genislik.py` — 20/100/200 oranları, eksik veri, metin biçimi.
- `test_bolgeler.py` — sektör payı, günlük değişim, sıralama, metin biçimi.
- `test_not_entegrasyon.py` — komut/menü yetkisi, karne ekleri, özet satırı.
- `test_zaman_dilimi_tuzagi.py` — pytz `tzinfo=` tuzağı (LMT +01:56) regresyonu.

## 8. Bilinen sınırlar

- Notlar, `/genislik` ve `/bolgeler` yalnız DM'dedir; gruba açılamaz.
- Sektör haritası sabit bir sınıflandırmadır; BIST dışı evrende `Diğer` kovası büyür.
- AI kararı `Karar veremedim:` derse not açık kalır; kullanıcı kapatır.
- Seviye koşulu yalnız kapanış fiyatına bakar; hacim ya da haber koşulu yoktur.
- Sicil son 4 hafta ile sınırlıdır; karne defterinin saklama süresi (120 gün)
  dolduğunda eski kayıtlar budanır.
