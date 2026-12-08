# Temiz alarm: uçtan uca iyileştirme planı

**Tarih:** 7 Aralık 2026  
**Durum:** Uygulama başladı; Faz 0 canlı deploy eşleştirmesi eski mirror nedeniyle kısmi. Faz 1/2 için non-routing event adapter/örtüşme aracı, Faz 3 için non-routing yön/sayı doğrulayıcı, Faz 4/6 için salt-okunur trace/state raporu eklendi. Hiçbiri canlı dispatch veya outbox'a bağlanmadı. Bu kanıt kapısı geçilmeden sinyal eşikleri, cross-path tekrar davranışı veya kalıcı teslim state'i değiştirilmez.  
**Amaç:** Daha az gürültülü, yönü doğru, gerekçesi izlenebilir ve aynı olayı gereksiz yere tekrarlamayan alarm üretmek.  
**Kapsam:** Ana formasyon, Stabil 4s geri alım, yeni domain alarmı, AI yorumlama, tekrar engeli, DM/public teslim ve operasyon görünürlüğü.

> **Temel karar:** İlk aşamada alarm eşiklerini değiştirmiyoruz ve motorları baştan yazmıyoruz. Önce hangi olayın hangi yoldan geçtiğini, hangi veriye dayanarak bildirildiğini ve hedefe gerçekten teslim edilip edilmediğini kanıtlanabilir hâle getiriyoruz. Sonra yalnız ölçümle doğrulanan davranışı değiştiriyoruz.

## 1. Bittiğinde nasıl bir sistem istiyoruz?

Bir alarmı okuyan kullanıcı ilk bakışta şu sorulara cevap bulmalı:

1. **Ne tetiklendi?** Sembol, zaman dilimi, olay/formasyon ve teyit durumu.
2. **Yön ne?** Başlıktaki yön, gerçek kapanmış-bar tetik verisiyle aynı olmalı.
3. **Neden şimdi?** Olayı üreten bir veya iki kanıt; geri kalan yapı yalnız önemliyse.
4. **Neyi birbirine karıştırmamalıyız?** Gerçek kırılım yönü, formasyonun klasik beklentisi, TF yapısı ve OB/FVG tepkisi ayrı kavramlar.
5. **Hangi seviyeler karar verdiriyor?** En yakın anlamlı bölge ve o bölgede temas sonrası oluşmuş kapanış; ham seviye yığını değil.
6. **Neyi bilmiyoruz?** Eksik veri veya doğrulanmamış yön açıkça belirsiz kalmalı; tahmin edilmemeli.
7. **Bu aynı olayın kopyası mı?** Adayın tekrar hesaplanması, AI kuyruğuna alınması ve Telegram'a teslim edilmesi birbirinden ayrılmalı.

### Ölçülebilir kabul ölçütleri

- Tetik yönü bulunan olaylarda başlık oku tetik yönüyle **%100 aynı**; yön yoksa ok eklenmez ve açıklama "bilinmiyor" der.
- Aşağı kırılımı, yükselen formasyon adı veya yukarı TF yapısı nedeniyle yukarı diye yeniden yorumlayan alarm yok.
- Kritik fiyat/seviye/bölge/hacim cümlelerindeki her sayı, event snapshot içindeki alan veya veriye bağlı kanıta geri izlenebilir.
- Aynı hedefte aynı kanonik olay en fazla bir kez görünür; retest gibi anlamlı lifecycle ilerlemesi yeni olay olarak korunur.
- Aynı olayın ana formasyon ve domain yollarından iki ayrı karta dönüşmesi ancak açıkça seçilmiş ürün kuralıyla mümkün olur; varsayılan davranış belgeli ve testli olur.
- Kuyruğa kabul / AI metninin üretilmesi / Telegram teslimi ayrı metrik ve durum olarak görünür.
- AI başarısızsa teknik düz kart güvenli biçimde gider; AI hiçbir zaman sinyal üreticisi veya alarm kararının kaynağı olmaz.
- Her bastırılan veya gönderilmeyen olay için tekil bir neden kodu ve izlenebilir olay kimliği bulunur.

Bu kriterler alarmın kârlılık/isabet garantisi değildir. Planın hedefi sinyal kaynağını, mesajı ve teslimatı doğru, tutarlı ve denetlenebilir yapmaktır.

## 2. Mevcut kaynak ağacında doğrulanmış başlangıç noktası

7 Aralık 2026 kaynak incelemesi ve mevcut otomatik testler şu tabloyu veriyor:

- Çalışma zamanında **üç ayrı alarm hattı** var: `bot/scan.py` ana formasyon hattı, `bot/stabil_service.py` ayrı Stabil 4s hattı, `bot/domain_alarm_service.py` yeni domain hattı.
- `YENI_DOMAIN_ALARM` kod varsayılanı kapalı. Üretim ortamında açık mı bu checkout'tan bilinmiyor.
- Açılırsa `YENI_DOMAIN_ALARM_IMMEDIATE_TEKRAR` kod varsayılanı açık. Böylece ana formasyonun anlık olayı, P6/Stabil kapılarından da geçmesi hâlinde ayrı `🆕 YENİ` domain kartına gerekçe olabilir. Bu, gerçek üretim çift teslimi kanıtı değil; yollar arasında ortak olay defteri bulunmadığı için denetlenmesi gereken bir **örtüşme ihtimali**.
- Yeni domain ve Stabil için varsayılan cooldown altı kapanmış bar; ana formasyonun ayrıca state mührü ve saat cooldown'ı var. Bunlar tek ortak zaman aralığı değildir.
- AI alarm kuyruğu SQLite tabanlı iş devridir; farklı alarm yolları için ayrı enqueue adaptörleri bulunuyor. Kuyruk kabulü ve AI sonucu Telegram teslimi demek değil.
- Ana formasyon teslimi `notification_delivery` yolundan; domain/Stabil DM ve public teslimleri özel auxiliary outbox'lardan yürüyebiliyor. Hedefler ayrı ayrı değerlendirilir.
- Belirsiz Telegram ağ sonucunda mutlak "tam bir kez teslim" garantisi yok. Mevcut köprü dokümantasyonu da bunu açıkça belirtiyor.
- Yerel tam test koşusu **6.287 geçti, 43 atlandı**. Test başarısı çağrı/kontrat regresyonlarını korur; canlı env, Supabase state kalıcılığı veya gerçek Telegram teslim makbuzu değildir.
- `docs/mimari/DOSYA_HARITASI.html` 619 Python dosyası / 2.324 yerel import bağıyla yenilendi. Bu bir import ağacıdır; dinamik çağrı ve canlı teslim kanıtı değildir.
- 7 Aralık salt-okunur Supabase kontrolü: erişilebilen tek proje DB/REST olarak `ACTIVE_HEALTHY`; ancak `bot_store` mirror'ının en yeni heartbeat/cache/state kayıtları 30 Ekim 2026 UTC. Eski heartbeat'te 8 deneme / 0 gönderim / 8 hata görünüyor; **bugünkü durum değil**. 23–30 Ekim notification_delivery snapshot'ında 39/39 kayıt tekil `symbol|TF|state|bar_time` anahtarına sahip ve `done/prepared/text_sent=true`; aynı ledger'da tekrar anahtarı yok. Bu yalnız eski ana-formasyon DM ledger'ı; diğer iki kanal veya gerçek Telegram makbuzu değildir.
- `ai_yorum_test` içinde 3 kayıt bulunuyor, son güncelleme 27 Kasım ve üçü de `api-v1`, `telegrama_gitti=true`; bir TAVHL kaydı 1h `RETEST_BASARILI`. ALARK veya 7 Aralık TAVHL 2h örneğine ait güncel test kaydı yok. `f2_*`/`ileri_test` mirror'ları da en son 30 Ekim. Bu nedenle Supabase'ten bugünkü live ayar, event packet veya alarm tekrarı kanıtlanamıyor.
- Supabase DB/REST sağlık kontrolü başarılı olsa da botun çalışan deployment'ının bu project ref'e bağlı olduğu doğrulanmadı. Salt-okunur metadata ve özet sorguları kullanıldı; DB'ye yazım yapılmadı, ham AI metni veya secret okunmadı.
- **7 Aralık yeniden kontrolü:** aynı tek proje `ACTIVE_HEALTHY`; `bot_store` heartbeat satırı hâlâ **30 Ekim 2026 13:49 UTC** tarihli (last_scan 16:49 İstanbul; 8 attempted / 0 sent / 8 failed). `ai_yorum_test` 3 satır ve en yeni `updated_at` **27 Kasım 2026 09:23 UTC**; son alarm testleri HALKB 1h, TAVHL 1h; BIMAS 4h kaydı manuel. Public `notification_delivery` adlı tablo yok; önceki eski ledger yalnız payload mirror kapsamındaydı. Bu taze salt-okunur sorgular deployment bağını veya canlı teslimatı yine doğrulamıyor. Sırf DB sağlığı canlı bot sağlığı sayılmayacak.

### Uygulama durumu / bir sonraki kapı

**Faz 0: kısmen tamamlandı.** Kod rotaları ve mevcut yerel test sözleşmeleri haritalandı; Supabase health, state mirror tarihi ve eski notification ledger'ı salt-okunur incelendi. Güncel alarm paketini ve bu Supabase projesiyle çalışan deployment arasındaki bağı gösteren kanıt bulunamadı. Bu nedenle bu turda runtime, env, cooldown, dedup veya AI sinyal kararı değiştirilmedi. Başlangıç regresyon kapısı olarak tekrar/domain/Stabil/AI kuyruğu/teslim testleri yeniden çalıştırıldı: **176 geçti**.

**2 faz boyunca yapılan güvenli ilerleme (7 Aralık 2026):**

- **Faz 1 — ilk sözleşme artımı:** `alarm_event_contract.py` üç kaynak biçimini ortak, sürümlü ve kayıp alanı açık bir kayda adapte ediyor. Formation direction yalnız açık `break_dir`/`direction` alanından; Stabil yönü yalnız yukarı geri-alım aday semantiğinden; domain yönü ise açıkça verilmedikçe `unknown` kalıyor. `source_event_id` kaynak kimliği olarak korunuyor. Bu adapter henüz canlı dispatch/AI/outbox'a bağlanmadı; mevcut event ID'lerin veya karar davranışının yerine geçmiyor.
- **Faz 2 — gölge korelasyon altyapısı:** `cross_path_overlap_matrix()` ve `scripts/diagnostics/alarm_overlap_matrix.py`, redakte edilmiş JSON kayıtları için aynı sembol/TF/kapanış barı açılışına sahip yolları inceleme çifti olarak listeliyor. Zaman dilimli ISO zamanları UTC'ye normalize ediliyor. Çıktı `same_bar_review_required` der; **duplicate hükmü vermez ve hiçbir şeyi bastırmaz**. Bağımsız kanıt, lifecycle ve hedef/teslim verisi ayrıca incelenmelidir.
- Yeni sözleşme/regresyon testleri: **8 geçti**. Bunlar saf dönüştürme ve rapor testidir; canlı deploy, gönderim, cross-path duplicate veya ALARK/TAVHL gerçek olayını kanıtlamaz. Hiçbir runtime flag'i, alarm eşiği, cooldown, dedup veya AI prompt davranışı değiştirilmedi.

**Faz 3 — ilk deterministik kalite kapısı (7 Aralık 2026):** `ai_prompt/alarm_validation.py` AI metnini değiştirmeyen, yön başlığını ve başlık yönü bilinmiyorsa ok kullanımını kontrol eden; ayrıca çıktıda geçen sayıları çağıranın verdiği `numeric_sources` ile eşleştiren salt-okunur doğrulayıcı ekliyor. ALARK/TAVHL aşağı kırılım + klasik yukarı beklenti örnekleri, yön çelişkisi, bilinmeyen yön ve kaynaksız sayı için **5 test geçti**. Validator AI render/delivery yoluna bağlanmadı; eşleşme sözcüksel bir provenance kontrolüdür, sayının bağlamda doğru yorumlandığını ispatlamaz. Kaynak haritası tam değilse canlıda fallback sebebi yapmak güvenli değildir. Gerçek 7 Aralık sayısal event packet'i bulunmadığından bu test örnekleri sentetik sözleşme fixture'larıdır, gerçek ALARK/TAVHL alarm sonucu değildir.

**Faz 4 ve Faz 6 — durum sözlüğü/iz raporunun ilk artımı:** `alarm_lifecycle.py` explicit ordered trace records için event-global durum ile DM/public hedef durumunu ayrı katlar; yalnız `delivery_succeeded` ilgili hedefi `delivered` yapar. `scripts/diagnostics/alarm_trace_report.py` redakte edilmiş trace JSON'unu kontrol eder; invalid transition, target eksikliği ve aynı event+target için çift teslim izini raporlar. Bu artım AI kuyruğu ≠ teslim, DM/public partial, belirsiz teslim→inceleme ve duplicate trace vakalarını test eder. Kalıcı/atomik outbox değildir; dosya/SQLite yazmaz, canlı event emit etmez ve concurrency/restart güvenliği sağlamaz. Çalışan outbox'a bağlanmadan önce gerçek trace formatı ve migration/kalıcılık davranışı ölçülmelidir.

**Supabase yeniden kontrolü:** 7 Aralık salt-okunur sorgusu eski ayna bulgusunu değiştirmedi: bot heartbeat 30 Ekim; AI test tablosunun en güncel satırı 27 Kasım; public `notification_delivery` tablosu yok. DB/REST sağlıklı; çalışan deploy ile bu projeyi bağlayan ve bugün hedefe teslimi kanıtlayan kayıt hâlâ yok. Supabase'e yazım yapılmadı; ham AI metni, özel mesaj ve secret okunmadı.

**Bu checkpoint:** prompt/direction, lifecycle, event contract, tekrar/teslim ve hedef-state regresyonları birlikte **284 geçti**. Dosya haritası yeni denetim araçları dahil **627 Python dosyası / 2.332 yerel import bağı**; `--check` başarılı. Testler yerel veya sentetik trace'tir; canlı teslim veya 5 günlük shadow/canary kanıtı değildir.

### Kalan fazların gerçek çıkış durumu

| Faz | Şu an tamamlanan güvenli dilim | Gerçek çıkış için kalan kapı |
|---|---|---|
| 0 | Kaynak/env anahtar haritası, Supabase salt-okunur snapshot | Güncel redakte heartbeat + gerçek olayın hedef/sonuç izi ve deploy bağlantısı |
| 1 | Üç yola ortak v1 adapter + test | Gerçek payload round-trip/provenance ve dispatch'e kontrollü adapter entegrasyonu |
| 2 | Same-bar correlation matrisi | Gerçek overlap örnekleri ve bağımsız kanıt/lifecycle üzerinden ürün politikası; otomatik bastırma yok |
| 3 | Başlık yönü/sayı kaynak eşlemesi için pure validator | Tam sayısal source map, gerçek ALARK/TAVHL golden packet, shadow validator ve fallback kabul testi |
| 4 | Trace durum sözlüğü ve invalid/duplicate iz raporu | Kalıcı atomik `event_id+target` reserve, paralellik/restart testleri, uncertain recovery; mevcut outbox'a bağlanma |
| 5 | AI yön/prompt/fallback ve servis regresyonlarının yerel seti | İstenen senaryo gruplarını gerçek kapanmış-bar event snapshot'larıyla fixture'a almak; gerçek ALARK/TAVHL numeric packet hâlâ yok |
| 6 | Trace JSON raporlayıcı | Tarama/worker/outbox transition emitters, heartbeat sayaçları ve `/durum`/operatör raporu entegrasyonu |
| 7 | Shadow raporuna girdi olacak local araçlar | Üretimde en az 5 işlem günü ve 30+ gerçek aday; bu zaman/örneklem bu turda üretilemez |
| 8 | Tasarım ve sadeleştirme adayları belgelendi | Yalnız canlı kullanım/overlap/shadow sonuçları kanıtlandıktan sonra; şu an refactor/flag kaldırma yapılmadı |

**Sıradaki güvenli kanıt adımı:** canlı bottan token/chat ID ve özel mesaj metni ayıklanmış `/durum`/heartbeat çıktısı ile tek yakın tarihli alarmın `event_id, symbol, TF, kapanmış bar zamanı, direction, state, hedef, outcome` alanlarını toplamak; raporu bu matris formatına aktarıp gerçek 3 yol örtüşmesini incelemek. Eğer canlı deploy bu Supabase projesini kullanmıyorsa ilgili güncel kaynak (deploy logu veya yerel persistent state'in salt-okunur metadata'sı) ile eşleştirme gerekir. Yeni secret, API key veya credential istenmeyecek; state sıfırlanmayacak. Bu canlı kanıt olmadan Faz 2'nin ürün politikası/otomatik tekilleştirme kısmı, Faz 4 atomik kalıcılık/dispatch entegrasyonu, Faz 7 canlı shadow/canary ve Faz 8 cleanup kapalı kalır.

### Planın dışında tutulacak iddialar

Canlı `YENI_DOMAIN_ALARM`, AI hedefleri, cooldown override'ları, `DATA_DIR` mount kalıcılığı, çalışan deploy'un bu Supabase projesine bağlılığı ve aynı olayın **güncel** DM/public teslim kayıtları henüz doğrulanmadı. Eski Ekim/Kasım mirror verisi üretim bugünkü durumu sayılmayacak. Bu bilgiler elde edilene kadar "üretimde bu ayar açık" veya "canlıda kesin kopya oldu" denmeyecek. İlgili deploy ve Supabase kayıtlarında salt-okunur doğrulama yapılacak; state değiştirme veya kuyruk boşaltma bu planın parçası değil.

## 3. Uygulama sırası

### Faz 0 — Değişiklik öncesi kanıt paketi (karar değiştirmeden)

**İşler**

1. Üretim ayarlarını yalnız gerekli anahtarlar için, gizli değerleri ve tokenları almadan kaydet: üç kanalın açık/kapalı durumu, DM/public hedefleri, cooldown/politika override'ları, AI kuyruğu açık mı, `DATA_DIR`/mount kalıcılığı doğrulanıyor mu.
2. Kullanıcıya ulaşmış son 10–20 alarm için mümkünse tek bir redakte edilmiş olay paketi topla: tetik kaydı, tamamlanmış bar timestamp'i, motor kanıtları, render edilen DM/public metni, hedef, outbox/Telegram sonucu, bastırılma nedeni. Alınamayan alanı eksik olarak işaretle; sonradan uydurma.
3. ALARK ve TAVHL için gerçek 7 Aralık olay verisi mevcut değilse, ekran görüntülerini gerçek sayısal motor paketi yerine kullanma. Görselden okunabilen seviyeleri etiketle; ham alarm event'i bulunana kadar senaryoyu “görsel referansı / sayısal snapshot değil” olarak tut.
4. Başlangıç metriklerini ayrı kanallar için çıkar: aday → kapıda elenen → dispatch edilen → AI kuyruğuna alınan → AI'lı/düz karta düşen → DM kabul/teslim → public kabul/teslim. Her aşamada event ID veya açıklanabilir join key kullan.

**Teslimat:** `baseline` JSON/CSV + hangi verinin live olduğu ve hangi kısmın eksik olduğu yazılı kısa rapor. Gizli env değerleri, Telegram tokenı veya özel mesaj içeriği rapora konmaz.

**Geçiş kapısı:** En az bir gerçek örnek event'i hedefe kadar ilişkilendiremiyorsak filtre, cooldown veya alarm eşikleri değiştirilmez; önce ölçüm eksikliği çözülür.

### Faz 1 — Tek alarm olgusu sözleşmesi (karar ile sunumu ayır)

Yeni modül ekleyip her şeyi taşımadan önce mevcut `alert_data`, domain candidate ve Stabil candidate alanlarını karşılaştır; küçük ve uyumlu bir ortak event şeması tasarla.

**Önerilen zorunlu alanlar**

- `schema_version`
- `symbol`, `timeframe`, `bar_open`, `bar_close`, `close_price`
- `origin_path`: `formation`, `stabil`, `domain`
- `event_type`, `lifecycle_state`, `direction` (`up/down/unknown`), `direction_source`
- `formation_id` (varsa), `trigger_level` (kaynağıyla), `primary_reasons[]`
- `evidence[]`: `kind`, `source_domain`, `source_tf`, `bar_time`, `value/range`, `status`, `confidence/quality` yalnız motor veriyorsa
- `market_context`: dış/iç yapı, ayrı TF özeti, OB/FVG ve temas/kapanış kanıtı; yoksa `unknown`
- `data_quality`: kapanmış mı, gecikme, bileşen eksikliği, RVOL kaynağı
- `target_intent`: DM/public ve AI kullanımı; hedef kararı sinyal kararıyla karışmasın
- `event_id`, `correlation_id`, `payload_version`

**Kimlik ayrımı önemli**

- `event_id`: aynı kaynağın aynı olayı yeniden üretmesini idempotent yapar.
- `correlation_id`: farklı alarm yollarının aynı piyasa olayına ilişkin olup olmadığını ilişkilendirir; tek başına bastırma anahtarı değildir.
- `formation_id` veya aynı `symbol|TF|bar` tek başına her olayı temsil etmez. Bir barda formation break ve bağımsız OB reaksiyonu birlikte bulunabilir.
- Önce yalnız schema adapter'ı kur; motor kapılarını, P6'yı, quality eşiklerini ve cooldown değerlerini bu fazda değiştirme.

**Testler:** geçerli event, eksik yön, timezone/bar açılış eşleşmesi, ters yön, boş/bozuk evidence, şema sürümü ve JSON round-trip.

### Faz 2 — Kanallar arası tekrar politikası (önce tanım, sonra kod)

Üç hattın mevcut tekrar davranışını koruyarak ortak bir dedup karar tablosu çıkar. Her test case “aynı olay / yeni olay / belirsiz ilişki” olarak etiketlenir.

| Örnek | Beklenen karar |
|---|---|
| Aynı sembol + TF + kapanmış bar + aynı lifecycle olayı yeniden tarandı | Aynı hedefe ikinci kez teslim edilmez. |
| Aynı barın aynı domain kanalında birden çok gerekçesi var | Gerekçeler tek event'te birleştirilir; en anlamlı kanıtlar kaydedilir. |
| Teyitli kırılımdan başarılı retest'e geçiş | Farklı lifecycle event'i olarak bildirilebilir; ilk kırılım kartının kopyası sayılmaz. |
| Ana formasyon ve domain aynı formation reason'ı taşıyor | Ürün kararıyla tek kart veya açıkça ayrı kart; rastlantısal çift gönderim yok. |
| Domain formation reason taşıyor ama ayrıca BOS/OB/FVG gibi bağımsız kanıt da var | Sırf aynı barda diye otomatik yutma; correlation/evidence politikasına göre aynı kartta birleştir veya ayrı olay olduğunu kanıtla. |
| Stabil 4s geri alım + aynı sembolde formasyon | Birbirinden bağımsız kanıtsa ayrı kalabilir; correlation görünür olur. |
| DM gitti/public gitmedi veya tersi | Hedefler ayrı outbox ve ayrı teslim durumudur; birinin mührü diğerini yanlışlıkla başarılı saymaz. |
| Telegram isteğinin sonucu belirsiz | “Belirsiz/inceleme” state'i; körlemesine tekrar gönderim veya sessiz başarı yok. Operatör politikası belirler. |
| AI kuyruğunda/çalışıyor/ready ama henüz Telegram'a devredilmedi | Aynı event için yeni AI işi üretilmez; ama olay “teslim edildi” gösterilmez. |
| AI hata verdi | Aynı event'in düz kart fallback'i devam eder; AI hatası ikinci bir yeni alarm üretmez. |

**Cross-path politika kararı:** Ürün sahibi, aynı olayın üç ayrı kart mı yoksa ortak/tek kart mı olacağını açıkça seçmeli. Önerim: aynı formasyon state'ini taşıyan ana formation + domain kartını varsayılan olarak **tek kullanıcı mesajında birleştirmek**; ancak bağımsız OB/BOS/FVG evidence'i varsa onu ana karta eklemek. Bu bir kod kararı değildir; önce ürün onayı ve gerçek olay karşılaştırması gerekir. Yeni domainin tüm tetiklerini kapatmak çözüm sayılmaz.

**Geçiş kapısı:** Cross-path duplicate matrisi testte net değilse yeni domain etkinleştirilmez ve canlı flag değiştirilmez.

### Faz 3 — Temiz AI alarmı: AI yalnızca kanıtlı olayın anlatıcısı

Mevcut prompt çalışmasını event sözleşmesiyle bağla. AI'a bütün motor dökümünü değil, alarmın kararını ve az sayıdaki kanıtı içeren güvenilir kesiti ver.

**Prompt girdi önceliği**

1. Tetiklenen olay: TF + oluşan state + açık yön + kırılım seviyesi + kapanış.
2. Tetik TF'nin iç/dış yapısı.
3. İki ya da üç ilgili üst/alt TF; TF oylaması yok.
4. Yakın OB/FVG/stabil bölgesi ve temas sonrası kapanış kanıtı.
5. Yalnız anormal, kaynağı açık hacim; tekrarlanan RVOL/badge yok.
6. KAP bağlamı varsa tek satır, yoksa kısa yokluk/erişim durumu.

**Yön semantiği**

- `actual_break_direction`, `classic_pattern_expectation`, `market_structure_direction` ayrı alan ve etiket olmalı.
- AI yön alanı yoksa "bilinmiyor" yazar; formasyon adından yön üretmez.
- OB teması, ret/tutunma veya sonraki kapanışla desteklenmeden “tepki” diye yazılmaz.
- Birbirine zıt yönler varsa her birinin hangi kaynaktan geldiği belirtilir; oy sayısı çıkarılmaz.
- “Kritik fiyat üzerinde/altında kapanırsa geçersiz olur” koşulu ancak alarm motoru/olay sözleşmesi bunu açıkça sağlıyorsa yazılır.

**Çıktı standardı**

- Başlık: sembol · TF · formasyon/olay · açık yön oku.
- İlk cümle: olayın yönü ve teyit durumu; en fazla bir kaynak seviye.
- Sonraki bölüm: yön semantiği, ilgili TF kanıtı, en yakın 1–2 bölge ve koşullu invalidation (yalnız veri veriyorsa).
- Hedef 60–100 kelime, mutlak 120; iki başlık; tekrar eden sayı listesi yok. AI validator ayrıca yön ve sayı alanlarıyla consistency kontrolü yapar.
- Fallback düz kart aynı event ID ve aynı yönü korur; AI fallback ayrı alarm olmaz.

**Çıktı:** fixture tabanlı prompt regresyonu, her sayı için kaynak provenance testi, yön uyuşmazlığı validator'ı, temiz metin/fallback çift testi.

### Faz 4 — Tekrar/teslim state makinesi ve kalıcılık

Çalışan outbox'ları hemen birleştirme; önce ortak bir **durum sözlüğü** ve korelasyon alanı ekle. Her kanalın mevcut depoları adaptör olarak kalabilir.

Önerilen geçişler:

```text
candidate
  ├─ rejected(reason)                # kapanış, tazelik, politika, dedup, kanal kapalı
  └─ accepted
       ├─ ai_queued → ai_running → ready
       │                           └─ ai_failed → plain_ready
       ├─ plain_ready
       └─ delivering(target)
            ├─ delivered(target)
            ├─ retryable_failure(target)
            └─ uncertain(target) → review/confirmed
```

**Gereklilikler**

- Aynı `event_id + target` için atomik reserve/unique constraint; paralel scanner ve worker testinde yarışa dayanıklı.
- DM/public state'leri ayrı; farklı hedefteki başarıyı diğer hedefin teslimi sayma.
- Dedup mührü ile teslim makbuzunu ayır: iş kuyruğa alındığında event `queued`, Telegram onayı/kanıtı olmadan `delivered` değil.
- Restart sonrası `pending/running/ready/review` davranışını açık yaz; orphan reserve için onarım işi idempotent olmalı.
- `uncertain` durumunu mevcut davranıştaki blind retry ile eşleştirmeden önce Telegram send semantics, outbox kayıt zamanı ve duplicate riskini test et.
- Kalıcılık doğrulaması: `DATA_DIR` gerçekten kalıcı mı, SQLite ve JSON state aynı volume'da mı, Supabase mirror authoritative mi yoksa sadece mirror mı? Yetkisiz uzaktaki state'i değiştirme.

**Geçiş kapısı:** Aynı hedefte aynı event için concurrency/restart testlerinde çift `delivered` kaydı yok; belirsiz teslim `review/uncertain` olarak sayılıyor; DM/public ayrımı korunuyor.

### Faz 5 — Golden fixture'lar ve gerçek uçtan uca regresyon

Her fixture, sinyal değerlerini ve beklenen anlatımı aynı dosyada saklar; tüm tarih/saatler timezone'lu, yalnız tamamlanmış mumlar.

**Zorunlu fixture grubu**

1. **ALARK — yükselen üçgen / aşağı teyit:** klasik beklenti yukarı, gerçek kırılım aşağı; yukarı yapı veya pozitif OB tepkisi yönü ters çevirmesin. Bölge seviyeleri gerçek packet'ten gelir; ekran görüntüsü tek başına numeric source değildir.
2. **TAVHL — yükselen üçgen / aşağı teyit:** aşağı CHoCH ve resistance rejection varsa kaynağıyla göster; pozitif OB teması “yukarı yön teyidi” sayılmasın. Günlük anlatı yalnız günlük event packet'te bulunan kanıta dayanır.
3. Yukarı teyitli kırılım; başlıkta `↑` ve metin boyunca yön tutarlılığı.
4. Yön/veri yok; başlıkta ok yok, body tahmin etmiyor.
5. Kırılım adayı/teyitsiz olay; teyitli gibi sunulmuyor.
6. Bölgeye tek temas, sonraki kapanış yok; ret/tutunma iddiası yok.
7. Temas → bandı dışlayan kapanış; ret/tepki dili ancak yön ve kapanış aynı kanıtı destekliyorsa.
8. RVOL 0.49× / 1.50× sınırları, normal RVOL, hacim verisi eksik, farklı RVOL kaynakları.
9. AI timeout/invalid prose/budget cap; güvenli düz karta tek defa düşüş.
10. Aynı event üç route, farklı lifecycle, DM/public partial delivery, queue restart ve uncertain response.

**Dört seviye test**

- Unit: yön normalize, event key, region merge/render, validator, dedup predicates.
- Contract: event schema, JSON/SQLite round trip, target status.
- Replay: event facts kapanmış bar zamanında değişmez; prefix invariance; aynı input yeniden çalışınca aynı candidate kararları.
- E2E: tarama stub'ı → gerçek karar fonksiyonları → AI/no-AI → outbox fake → Telegram fake; assert `event_id`, başlık, metin, suppress reason ve hedef makbuzu.

Tam `pytest -q` regresyonu faz değişikliklerinde çalışır; günlük geliştirmede ilgili hızlı hedefler. Araştırma replay'i canlı teslim testi gibi raporlanmaz.

### Faz 6 — Gözlemlenebilirlik: “neden gönderilmedi?”

`scan_evidence`/mevcut heartbeat sayaçlarını kırmadan event ID ile ilişkilendir. Hassas veriyi, tokenları, tam özel kullanıcı metnini ve gereksiz OHLCV'yi loglama.

**Event transition kayıtları**: `candidate_created`, `rejected`, `dedup_suppressed`, `cooldown_suppressed`, `policy_suppressed`, `ai_queued`, `ai_fallback`, `outbox_accepted`, `delivery_succeeded`, `delivery_failed`, `delivery_uncertain`.

**Sayaçlar** (origin_path × TF × target kırılımında):

- candidate_count, eligible_count, rejection_reason_count;
- unique_event_count, cross_path_correlated_count, duplicate_suppressed_count;
- ai_queued, ai_timeout, ai_invalid, plain_fallback;
- dm/public accepted, delivered, failed, uncertain, review;
- bar stale/unclosed, missing evidence, missing direction;
- clean-output validator pass/fail, word count, numeric provenance fail.

**Tanılama komutu/raporu:** `event_id` ile tek bir olayın zincirini, gizli değerleri göstermeden özetle. Sembol/TF ve tarih filtresi; "aday üretildi ama niçin gönderilmedi", "DM gitti mi/public bekliyor mu", "AI kuyruğu teslim mi değil mi" ayrımını yapar. `bot_data` dosyalarını operatör isteği olmadan değiştirme.

### Faz 7 — Gölge ölçüm ve sınırlı canlı deneme

1. En az **5 işlem günü** ve mümkünse **30+ gerçek aday** boyunca yeni event/correlation kurallarını shadow modda çalıştır; gerçek gönderimi değiştirme. Hacim azsa örneklem hedefi tamamlanana dek bekle.
2. Shadow raporunda mevcut karar ile önerilen karar yan yana: birleşen/bastırılan olay, kaynakları, hedefi ve beklenen metni. Özellikle formasyon/domain overlap'i elle incele.
3. ALARK/TAVHL golden fixture'larında hiç yön/sayı hatası olmadan, shadow'da çapraz-path bastırmaları ürün kararıyla uyumlu olmadan canlı flag/kural değiştirme.
4. İlk canlı denemeyi seçilen tek hedefte ve sınırlı sembol/TF grubunda yap; DM/public aynı anda değişmesin. Mevcut ana formasyon yolunu ve Stabil yolunu kapatmadan yeni domain'i varsayılan etkinleştirme.
5. 5 seans boyunca sayaçları izle; yanlış yön, duplicate, kayıp veya belirsiz teslim artarsa rollback.

**Örnek geri alma koşulları**

- tek bir başlık oku bile event direction'la uyuşmuyor;
- tek bir aynı-event/aynı-target çift teslim gözlemleniyor;
- yeni kuralın bastırdığı bağımsız olaylar ürün örneklerinde istenmeyen kayıp;
- `uncertain` büyüyüp operatör tarafından ayırt edilemiyor;
- AI fallback düz kartı da engelliyor veya sayıları kaynaksız ekliyor.

Geri alma, prompt/format değişikliğini ve cross-path flag ayarını ayrı tutmalı; `state`/outbox/AI SQLite dosyaları temizlenerek rollback yapılmamalı.

### Faz 8 — Kanıt geldikten sonra sadeleştirme

Yalnız canlıdaki üç hattın kullanım durumu ve ölçülen overlap anlaşıldıktan sonra:

- ortak event sözleşmesi dışındaki geçici payload kopyalarını azalt;
- yinelenen dedup kararlarını ortak politikaya taşı ama her route'un signal-specific kurallarını koru;
- kullanılmayan/legacy yolları test ve migration kanıtı olmadan silme;
- `ALARM_CAGRILARI.csv`/mimari ağacını gerçek çağrı kaynağına göre yenile;
- artık desteklenmeyen flag'leri config/env/deploy docs/testlerden birlikte kaldır.

Bu fazın hedefi tek bir dev modül değil: bir olayın nerede üretildiği ve hangi kapılardan geçip teslim edildiğinin tek yerde takip edilebilir olması.

## 4. PR ve karar sırası

| Sıra | PR kapsamı | Değişmeyecek olan | Çıkış koşulu |
|---|---|---|---|
| 1 | Baseline/fixture redaksiyon formatı + üç hattın karar matrisi | Motor ve eşikler | Gerçek olay → hedef bağı kanıtı; bilinmeyen env notu |
| 2 | Event schema adapter + source provenance | Tetik/filtre semantiği | Üç rota için contract ve round-trip testleri |
| 3 | Cross-path correlation/dedup kararı | Bağımsız yeni kanallar ve lifecycle ilerlemesi | Duplicate matrix + concurrency/restart testleri |
| 4 | AI payload sadeleştirme + factual validator + golden outputs | Alarm seçimi | ALARK/TAVHL ve boundary fixtures geçer |
| 5 | Outbox state observability + `/durum` veya tanılama | Gönderim politikasının eşikleri | Queue ≠ delivered raporlanır; partial target doğru görünür |
| 6 | Shadow/canary; sonra opsiyonel cleanup | Stabil ana yol | 5 işlem günü/örneklem ve rollback kapıları geçer |

Her PR açıklamasında şu dört madde zorunlu: **üreten fonksiyon → tüketen fonksiyon → event alanı/kararı → test/kanıt**. Birinci PR canlı filtre ya da cooldown ayarlarını değiştirmemeli.

## 5. Şimdilik yapılmayacaklar

- P6/P4 veya hacim/kalite threshold'larını replay kanıtı olmadan değiştirmek.
- Üç alarm yolunu tek if/else altında birleştirip özel koşulları silmek.
- Aynı sembol/TF/bar eşleşti diye farklı bağımsız olayları otomatik yutmak.
- AI'ya OHLCV/veri paketinden yön tahmini yaptırmak veya AI sonucunu motor kararı olarak kaydetmek.
- AI alarm kuyruğu ile Telegram outbox'ını aynı “gönderildi” bayrağı saymak.
- Canlı Supabase state'ini sıfırlamak, outbox boşaltmak veya deployment env'ini varsaymak.
- Aynı anda prompt, eşik, tekrar politikası ve deployment flag'lerini değiştirmek.

## 6. İlk yapılacak somut iş

**Faz 0'ın kısa kanıt formu ve Faz 2'nin overlap karar tablosu.** İlk çıktı kod refactor değil; gerçek bir formation + domain olayı varsa ikisinin event/target/teslim kayıtlarını yan yana koyan, gizli verileri ayıklanmış bir örnek. Bu örnek oluşmadan çapraz-yol tekrarını kapatmak da, mevcut davranışı doğru saymak da varsayım olur.
