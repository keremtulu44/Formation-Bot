# Render log incelemesi — 4 Aralık 2026

Kaynak: kullanıcı tarafından verilen `render_loglar_17_21.txt`; 4.406 satır,
14:00:19–17:59:07 UTC (17:00:19–20:59:07 Türkiye saati). Bu bir tek günlük
örneklem; canlı sistemin tamamının doğrulandığını göstermez. Ham log veya sırlar
bu rapora eklenmemiştir. İncelenen dağıtım `84281f8` commit'idir; aşağıdaki kod
onarımları dağıtılana kadar canlı sistem değişmez.

## Bulgular ve yapılan düzeltmeler

1. **KAP taraması:** 48 tekrarlanan hata: finansal raporun hisse eşlemesinde
   `_resolve_single_ticker` gerekli iki sözlük olmadan çağrılıyor. Ardından bir
   tuple tek sembol gibi ele alınıyordu. Eksik argümanlar ve finansal veri
   tazeleme sembollerinin filtrelenmesi düzeltildi. Çok kodlu aynı şirket ve
   evren filtresi için test eklendi. Bu dönem için KAP verisinin tam olduğuna
   dair bir sonuç çıkarılamaz; düzeltmeden sonra arşiv/kapsam kontrol edilmeli.
2. **İleri test:** 20 gece işi hatası, zaman dilimli alarm zamanı ile saat
   dilimsiz `now` karşılaştırması. Saat dilimsiz değerler İstanbul saati olarak
   ele alınıyor, gece varsayılan saati de İstanbul. Ayrıca karşıt zaman dilimi
   durumlarında bar karşılaştırması `Timestamp` ile yapılıyor. Gece işinin
   gerçekten sonucu hesapladığı test edildi; eski raporlar otomatik onarılmadı.
3. **Health bağlantıları:** logda 55 `BrokenPipeError` görüldü; yanıt gövdesi
   yazılırken istemcinin bağlantıyı kapatması yığın izlerini çoğaltıyor. Gövde
   yazımındaki kopmalar yönetiliyor. Yeniden başlatmaların nedeni bu logdan
   kesin belirlenemez.
4. **AI veri kapsamı:** tarih indeksi olmayan saatlik veri, kapsam hesabında
   istisna üretebiliyordu. Böyle bir veri için kapsam bilinmiyor kabul ediliyor;
   sahte kapsam veya mum üretilmiyor.
5. **Günlük veri uyarıları:** aynı sembol ve aynı tatil tarihleri için grafik
   hesabının her adımında tekrarlanan uyarı, süreç içinde bir saatlik aralıkla
   sınırlandı; farklı sembol/tarih ya da sonraki aralık tekrar görünür. Günlük
   satırlar yine aynı kuralla filtrelenir; veri kalitesi kontrolü gevşetilmez.
6. **Telegram:** tekrar, soğuma ve kota gibi bildirim kuralları gerçek ağ
   hatası gibi loglanıp `alerts_failed` sayacına ekleniyordu. Bunlar bilgi
   düzeyinde ve kendi engel sayaçlarında kalır; gerçek/öngörülemeyen hata yine
   uyarı ve hata sayacına girer. Gönderim ve tekrar engelleme kuralları değişmedi.
7. **AI:** altı alarmda ve bir diğer analizde wrapper `validation_failed`, iki
   doğrudan Gemini yedeği `http_error` görünüyor. Logda Gemini yanıtları HTTP
   404; nedeninin model erişimi, model adı veya API yapılandırması olduğu bu
   logdan belirlenemez. Önceki düzeltmeler teknik yorumdaki biçim hatası
   nedeniyle yanıtın atılmasını önlüyor; yasak doğrudan al/sat ve Telegram
   uzunluk kontrolü korunuyor. Sağlayıcı hata loguna HTTP kodu eklendi. Wrapper
   istek protokolü bu incelemede değiştirilmedi. Gerçek yanıtları ve canlı
   Gemini erişimini bu dosyadan doğrulamak mümkün değil.

## Veri ve sembol denetimi

- Altın ve gümüş için `XAUUSD=X` ve `XAGUSD=X` yedişer kez boş dönmüş,
  `GC=F` ve `SI=F` vadeli yedekleri kullanılmış. Spot ve vadeli **aynı seri
  değildir**; bunları sessizce eşdeğer saymak doğru değil. Logda `XAGUSD.IS`
  veya `XAUUSD.IS` denemesi görülmüyor. Bu log dışındaki yollar veya farklı
  sağlayıcılardaki gerçek sembol uygunluğu bu kayıtla kanıtlanamaz. Eşleme
  doğrulanmadan değiştirilmedi.
- Yahoo tarafında tekrarlanan `Invalid Crumb` / HTTP 401 ve crumb HTTP 429
  kayıtları var; açık geçici hata ve “no data” birlikte raporlanırsa geçici
  hata öncelikli sınıflandırıldı. Yahoo hata metni koda iletilmezse teşhis
  hâlâ mümkün olmayabilir. Bu kayıtlar dış sağlayıcı/kota koşullarıyla ilişkili olabilir.
  Koddaki 1 saatlik veri alımı ve yedekler denense de tüm sembollerin fiyat ve
  kimlik doğruluğu bu logdan garanti edilemez.
- 18:35 Türkiye saati planlı turda 57 sembolden 19'u işlendi, 38'i atlandı;
  eksik sonuç yayımlanmayıp önceki snapshot korunmuş. Kayıt, 38 atlanmanın tek
  bir nedenini ispatlamıyor. 20:00 manuel analizinde 57/57 işlenmiş; bu tur
  `analysis_only`, alarm taraması değil. Eski veri ve seans boşluğu uyarıları
  ayrıca incelenmeli; bir kısmı piyasa seansı veya sağlayıcı geçmişinden
  kaynaklanabilir. Son beklenen BIST kapanışı mevcut olduğu doğrulanan seans
  dışı verilerde yanlış yaş uyarısı bastırıldı. Boşlukların tamamı içeride
  korunurken çok sayıda boşluk logda örnek ve toplamla özetleniyor.

## Operasyonel konular

- Supabase salt okunur; kalıcı yazma ve örnek koordinasyonu kapalı. Geçici
  diskteki yeni durum ve bekleyen işler kaybolabilir. Yetki ve kalıcılık
  tercihi işletim ortamında çözülmeli; log tek başına veri kaybını kanıtlamaz.
- Sırlı eski webhook yolu kullanım uyarısı var. `/webhook` + Telegram secret
  header için işletim ayarları ve geçiş doğrulanmalı; loglardan gizli değer
  kopyalanmamalı.
- Render 17:03, 18:15, 18:16, 18:30 ve 19:12 Türkiye saatlerinde instance
  yeniden başlaması bildiriyor; 17:44 civarında ayrıca deploy kaydı var.
  Restart nedenleri bu kesitte belirtilmiyor. Render olayları, health check
  kayıtları ve kaynak grafikleri ile kontrol edilmeli.
- Bu incelemede web, Supabase veya canlı Yahoo/Gemini hesabına sorgu
  gönderilmedi. Canlı kota, API erişimi, veri kimliği ve uçtan uca Telegram
  teslimi ancak gerçek dağıtım sonrası doğrulanabilir.
