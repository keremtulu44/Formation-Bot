# AI API ve KAP Ortam Değişkenleri Rehberi

> ⚠️ **2 Ocak 2027 doğrulama notu — bu belgedeki "AI alarm SQLite kuyruğu" satırları kodda karşılığı olmayan tanımlardır.** `AI_ALARM_KUYRUK_AKTIF`, `AI_ALARM_KUYRUK_DIZINI`, `AI_ALARM_KUYRUK_BEKLEME_SN`, `AI_ALARM_KUYRUK_DERINLIK` değişkenleri ve `ai_alarm_kuyrugu.sqlite` artefaktı bu checkout'ta **hiçbir Python dosyasında geçmiyor** (kök dizin + `config.py` + `.env.example` taraması; `bot/ai_alarm_bridge.py`, `ai_prompt/alarm_queue.py`, `ai_prompt/alarm_validation.py` modülleri de git geçmişinde hiç yok). Kodda var olan tek şey: `notification_delivery.py::DeliveryOutbox.reserve/reserve_public` (`ai_kuyrukta=True` ayırma satırı), `notifier/api.py::_ai_kuyruguna_devredildi` (DM ertelenmesi) ve `bot/scan.py` sayacı (`ai_kuyruk_alinan`) — işi kuyruğa koyan worker yok. Bu yüzden buradaki kuyruk satırları **işletim kararı için kullanılmamalı**; davranışı değiştirmek isterseniz önce kodu doğrulayın. Ayrıntı: `docs/mimari/NITELENDIRME.md` → "Belgelenmiş ama kodda karşılığı olmayan özellikler".

Bu dosya, gizli anahtarları **Render Dashboard → Service → Environment** (veya yerel `.env`) bölümüne eklerken başvuru listesidir. Gerçek anahtarlar/URL'ler repoya yazılmaz.

---

## 1. AI API URL'si ve anahtarları (Render → Environment)

ApiWrapper'ın sabit HTTPS base URL'si `https://apiwrapper.onrender.com` olarak istemci ve Render yapılandırmasında tanımlıdır; production'da `AI_WRAPPER_BASE_URL` eklemek gerekmez. Gerekirse bu değişkeni yalnız local/staging override için kullanın. İstemci varsayılan olarak `POST /v1/ask` çağırır; base URL kökü, `/v1` veya `/v1/ask` biçimini normalize eder. İstek `Authorization: Bearer <API_KEY>`, `Content-Type: application/json` ve yalnız `{ "prompt": ..., "system"?: ..., "model": ... }` alanlarını taşır. SSE sözleşmesindeki `wait` olayları bekleme durumudur; `done` metni tamamlar, `problem` isteği başarısız kılar. **Yalnız API anahtarı gizlidir**; environment'ta tutulur ve URL'ye/Telegram'a/loglara yazılmaz.

```env
AI_WRAPPER_API_KEY=...
AI_WRAPPER_PROTOCOL=ask
AI_WRAPPER_MODEL=fleet
# İsteğe bağlı local/staging override; production fixed URL'si zaten kodda.
# AI_WRAPPER_BASE_URL=https://apiwrapper.onrender.com

# İsteğe bağlı yedekler: Gemini #1 ve #2 (varsayılan: gemini-2.5-flash)
GEMINI_API_KEY_1=...
GEMINI_API_KEY_2=...
```

Desteklenen **sanal model** seçimleri `fleet` (varsayılan), `web`, `fast`, `deep`, `code` ve `vision`'dır. Telegram `/sohbet` bu altılıyı ağ isteği yapmadan düğmelerle gösterir; seçim yalnız sohbet isteğindeki `model` alanına geçer. Teknik analiz/alarm istekleri `AI_WRAPPER_MODEL` varsayılanını (varsayılan `fleet`) kullanır. Alttaki sağlayıcı/hesap adları veya hesap seçimi istemciye eklenmez. İhtiyaç halinde geçiş dönemi için `AI_WRAPPER_PROTOCOL=chat` OpenAI-uyumlu `/models` + `/chat/completions` yolunu açıkça seçebilir; varsayılan değildir.

Wrapper'ın dış kotası varsayılan olarak **günde 15 mesaj (UTC'de sıfırlanır)**, **7.500 giriş karakteri** ve **2.048 çıkış tokenı**dır; operatör uyarısı %80 kullanımda verilir. `/v1/ask` istemcisi birleşik system+prompt girişini 7.500 karakterle sınırlar; çıkış sınırı wrapper'ın kendi varsayılanıdır ve istemci desteklenmeyen token alanı göndermez. Kota sayımı/uyarısı wrapper tarafında kalır.

Ana API başarısızsa 600 saniyelik cooldown uygulanır, sonra Gemini #1 ve #2 sırayla denenir. Gemini #1 hata verir/yanıt doğrulanamazsa zincir Gemini #2'ye devam eder; tüm alarm sağlayıcıları başarısız olursa normal teknik kart korunur.

---

## 2. Varsayılan AÇIK Çalışma Şalterleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `AI_YORUM_AKTIF` | `1` | Ana şalter: canlı alarmlarda düz kart yerine iki başlıklı AI kartı gönderir. Tüm sağlayıcılar düşerse otomatik düz kart gider (hiçbir alarm engellenmez). |
| `AI_YORUM_DM` | `1` | DM alarmlarında AI yorumu. |
| `AI_YORUM_PUBLIC` | `1` | Public grup/kanal alarmlarında AI yorumu. |
| `AI_WRAPPER_COOLDOWN_SN` | `600` | AI API hata verdiğinde soğumada kalacağı süre (saniye); bu sürede doğrudan Gemini yedeklerine geçilir. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Yedek Gemini sağlayıcılarının kullanacağı model adı. |
| `AI_YORUM_MAX_BEKLEME_SN` | `0` | Manuel `/ai` sağlayıcı başına üst bekleme (sn); `0` alarm sağlayıcı bütçesini kullanır (varsayılan 420). Canlı alarmlarda uygulanmaz. |
| `AI_ALARM_KUYRUK_AKTIF` | `1` | Canlı alarmlar yerel SQLite AI kuyruğundan işlenir; tarama AI'ı beklemez. Kuyruğun kalıcılığı kullanılan diske bağlıdır; `0` ise kuyruk kurulmaz. |
| `AI_ALARM_TOPLAM_BUTCE_SN` | `420` | Kuyruk işçisinin alarm API zincirine tanıdığı ortak süre bütçesi (sn). |
| `AI_ALARM_SAGLAYICI_BUTCE_SN` | `420` | Tek sağlayıcıya ayrılan üst bütçe (sn). |
| `AI_ALARM_OKUMA_SN` | `0` | Okuma sessizliği sınırı; `0` = toplam bütçeye eşit. Wrapper için en fazla 45 sn; SSE wait olayları beklemeyi sürdürür. |
| `AI_ALARM_IS_PAY_SN` | `30` | İşçinin tek işe tanıdığı üst süre = toplam bütçe + pay. |
| `AI_ALARM_SENKRON_TOPLAM_SN` | `420` | Kuyruk yoksa/kapalıysa taramanın bekleyeceği zincir bütçesi (sn). |
| `AI_ALARM_SENKRON_SAGLAYICI_SN` | `420` | Aynı yolda sağlayıcı başına üst bütçe (sn). |
| `AI_ALARM_ESZAMANLI` | `3` | Aynı anda çalışan AI alarm işi. |
| `AI_ALARM_KUYRUK_BEKLEME_SN` | `600` | Sırasını bu kadar bekleyen iş AI çalıştırılmadan düz kart olarak teslime hazırlanır; Telegram teslimi ayrıca doğrulanır. |
| `AI_ALARM_KUYRUK_DERINLIK` | `50` | Kuyruk doluysa olay senkron AI/düz kart yedeğine döner; tarama bekleyebilir. |
| `AI_ALARM_TESLIM_TEKRAR_SN` | `15` | Teslim outbox'a aktarılamazsa yeniden deneme aralığı; 20 deneme sonra inceleme. |
| `AI_ALARM_KUYRUK_DIZINI` | *(boş)* | Boş = `DATA_DIR` (Render varsayılanı geçici). Disk silinirse bekleyen iş ve henüz gönderilmemiş kart kaybolabilir. Kalıcı disk yolu ve mount ayrıca doğrulanmalıdır. |
| `KAP_BAGLAM_AKTIF` | `1` | Arka plan KAP SQLite WAL toplayıcısını çalıştırır; yalnızca alarmdan önce yayımlanmış taze bildirimleri AI promptuna ekler. |
| `KAP_WARMUP_ACILISTA` | `1` | Açılışta boş KAP arşivini son 7 günle doldurur. |
| `KAP_TARAMA_ARALIK_SN` | `180` | KAP arka plan tarama aralığı (saniye). |
| `KAP_MAX_YAS_GUN` | `7` | Alarm bağlamına alınacak azami KAP bildirim yaşı (gün). |
| `KAP_ARSIV_YOLU` | *(boş)* | Boş = `DATA_DIR/kap_arsiv.sqlite`. |

---

## 3. Çalışma Akışı ve Bildirim Standardı

1. Alarm tetiklendiğinde (Klasik Formasyon, Stabil 4s Geri Alım veya Domain) veya özel DM'den `/ai HISSE [TF]` (kısayol: `/yorum HISSE [TF]`) istendiğinde bot 1s/2s/4s/1g kapalı mumlarını, bölgeleri (`OB`/`FVG`/`Stabil`), hacmi ve KAP arşivini tek bir sıfır-PNG veri paketinde (`<= 4500` karakter) birleştirir. Paketin başında veriden hesaplanan `<karar_verisi>` bloğu bulunur: yön, anormal RVOL, MTF uyumu, bölge konumu, KAP durumu ve **yalnız veriden seçilen eşikler**.
2. Dört bölümlü karar formatı (`🧭 KARAR` / `📊 KANIT` / isteğe bağlı `⚖️ İTİRAZ` / `📌 Eşikler`), 60–110 kelime hedef (kesin üst sınır 140) ve sıfır-edebiyat/sıfır-tekrar kuralıyla sentez üretilir. Modelin veride olmayan bir fiyatı eşik diye yazması ölümcül hatadır (`uydurulmus_seviye`); alarm düz karta düşer.
3. Sağlayıcı sırası: **ApiWrapper `/v1/ask`** → **`Gemini #1`** → **`Gemini #2`** → **Düz teknik kart yedeği**. AI asla alarmı filtrelemez veya iptal etmez.

---

## 4. Akşam AI Piyasa Yorumu ve Haber Araştırması

`/piyasa`, zamanlanmış günlük yorum, `/haber` ve hafta sonu gölge haber yolu
**ApiWrapper `web` modeli** için `POST /v1/chat/completions` kullanır: Bearer
`AI_WRAPPER_API_KEY`, `model: "web"`, `stream: false`. Bu çağrı genel
`AI_WRAPPER_PROTOCOL` değerinden bağımsızdır. Anahtarın yalnız `/v1/ask` değil,
**chat/completions** erişimine de izin vermesi gerekir. Botta ayrı `EXA_API_KEY`
gerekmez; Exa/Tavily/Serper gibi arama sağlayıcılarının ayarları varsa bunlar
**ApiWrapper servisinin** kendi ortamına aittir. ApiWrapper anahtarı, arama ve
model sağlayıcılarının anahtarlarından farklıdır; sırları Git'e, URL'ye veya
mesajlara yazmayın.

```env
# Yukarıdaki AI_WRAPPER_API_KEY burada da kullanılır; tekrar yazmak gerekmez.
MARKET_COMMENTARY_ENABLED=1
MARKET_COMMENTARY_TIME=20:20
# İsteğe bağlı kalıcı uzak kopya; varsayılan kapalıdır.
SUPABASE_MARKET_COMMENTARY_WRITES=0
```

- Hafta içi varsayılan 20:20 TSİ'de AI, XAUUSD, XAGUSD ve XU100 için kapanmış mum/gösterge özetleri ile web modelinin **doğrulanmamış kaynak adaylarını** sentezler. Cuma haftalık sentez, pazartesi önceki hafta bağlamı veya arşivden telafi denenir.
- XU100 günlük mumları BIST kapanış takvimine göre filtrelenir. XAUUSD/XAGUSD 24 saatlik piyasalardır; 20:00 TSİ bu ürünlerin günlük kapanışı değildir. Son tamamlanmış saatlik ve günlük barlar ayrı gösterilir.
- Rapor `DATA_DIR/market_commentary/daily/` ve `weekly/` altında tarihli JSON olarak atomik kaydedilir. Render'ın geçici diski yeniden başlatmada silinebilir. Uzak kopya istenirse `SUPABASE_MARKET_COMMENTARY_WRITES=1` yalnız `state:market_commentary:*` anahtarları için dar yazıcıyı açar.
- `/piyasa` yeni günlük rapor, `/piyasa son` son kayıt, `/piyasa hafta` haftalık kayıt, `/piyasa yenile hafta` yeni sentez içindir. `/haber [SEMBOL]` yerel KAP ve web adaylarını ayrı ele alır. Bu komutlar DM-özelidir.
- Günlük yol dokuz odaklı `web` isteği yapar (en fazla dört eşzamanlı): metal/makro/jeopolitik/arz-talep ve XU100 için ayrı sorgular; KAP için `site:kap.org.tr` hedeflenir ve dönen URL alanı yerel kontrol edilir. Tarih aralığı ve alan adı **istek ipucudur**; ApiWrapper arama sağlayıcısının gerçek filtre uyguladığı kanıtlanmaz. Bu çağrılar sağlayıcı kotalarını ve süreyi etkileyebilir. İstemcinin 75 saniyelik okuma zaman aşımı sessizlik sınırıdır; dokuz sorgunun ve ardından gelen sentezin toplam duvar saati garantisi değildir. Yeniden başlatmada henüz tamamlanmamış iş kesilebilir.
- Web modelinden yalnız JSON biçiminde kaynak adayları istenir; hatalı biçim, HTTP hata, farklı model veya boş aday durumunda yeni günlük rapor üretilmez. Web hatasında yerel KAP varsa `/haber` onu kullanabilir. Ayrı bir `fleet`/Gemini yanıtı web araması olarak kullanılmaz.
- Hafta içi 24 saat, pazartesi 7 gün penceresi istenir; parse edilebilen gelecek/eski tarihler ve yanlış KAP alanları yerelde elenir. **Bu kontroller bağlantının varlığını, gerçek yayın tarihini, içeriği veya aramanın gerçekten yapıldığını doğrulamaz.** ApiWrapper iç arama arızasında normal modele dönebileceğinden HTTP 200 de kanıt değildir. Kaynaklar/iddialar model adayı olarak etiketlenir; manuel doğrulayın.
- XAU/XAG spot serisi yoksa Yahoo'nun `GC=F`/`SI=F` vadeli yedeği ve her zaman diliminin gerçek sağlayıcı sembolü raporda açıkça belirtilir.

---

## 5. Deploy Öncesi ve Sonrası Doğrulama Komutları

```bash
# 1) Çevrimdışı repo + bağımlılık + ortam doktoru (+ örnek 4s PNG çizimi)
python deploy_check.py --skip-network --grafik-test

# 2) Canlı Render servisini dışarıdan doğrula (/health, commit, webhook, AI zinciri ve KAP durumu)
python deploy_check.py --url https://<servis-adin>.onrender.com
# Varsayılan kontrolde /test çağrılmaz. --test-endpoint gerçek mesaj gönderir;
# TELEGRAM_TEST_KEY ortamdan/.env'den okunur, sırrı komut satırına yazmayın.

# 3) (İsteğe bağlı, tek seferlik) Telegram /komut menüsünü DM (/ai dahil) ve grup yöneticilerine göre güncelle
python kanal_acilis.py --komutlar-uygula

# 4) Telegram özel DM'den canlı uçtan uca kontrol
#    /durum       -> AI yorum zinciri, soğuma durumu ve KAP toplayıcısını gösterir
#    /teshis      -> Webhook, grup yetkileri ve AI/KAP hazırlığını gösterir
#    /ai THYAO 4s -> Bayat önbellek varsa tazeler, canlı AI + KAP yorumu üretir
```

### Eksik mumla canlı alarm

Gönderim kurallarını geçmiş bir alarmın ana zaman dilimi gecikse de AI isteği
çalışır. Modele yalnız eldeki kapanmış veriyi koşullu yorumlaması, eksik mumdan
teyit çıkarmaması söylenir. Bu, alarm üretme veya gönderim eşiklerini değiştirmez.

Kartın `Veri durumu (otomatik)` satırını model değil bot yazar. Satır, alarmın
veri kesiminden önce kapanmış mum bulunan son BIST seansını kapsar. 1 saatlikte
beklenen etiketin yokluğu; 2 ve 4 saatlikte ise kapanmış bir kovanın bir veya
daha çok 1 saatlik bileşeninin yokluğu sayılır. Saat fazı veya seans takvimi
doğrulanamıyorsa sayı uydurulmaz. Ana zaman dilimi eskiyse gecikmesi ayrıca
belirtilir. Sağlayıcı hatasında, hesaplanmış not formasyonun düz kartında da kalır.
Kuyruk işi hiç başlatılamazsa veya veri paketi kurulamazsa bu not bulunmayabilir.

Logda `AI alarm kısmi veriyle işleniyor` veri eksik olsa da AI yoluna geçildiğini,
`AI alarm yorumu hazır` ise yanıtın alınıp kartın biçimlendirildiğini gösterir.
`AI alarm düz kart` ile sağlayıcı/yanıt hatasının nedeni ayırt edilir.

Canlı alarm zinciri, kalan süreyi o anda kullanılabilir sağlayıcılar arasında
paylaştırır. Örneğin 420 saniye ve üç sağlayıcıyla ilk deneme en çok 140 saniye
alır; hızlı hata olursa kullanılmayan süre sonraki denemelere kalır. Soğumadaki
sağlayıcıya pay ayrılmaz. Tek sağlayıcı varsa kendi üst sınırına kadar tüm kalan
bütçeyi kullanabilir. Manuel `/ai` bu paylaşım kuralını kullanmaz.
