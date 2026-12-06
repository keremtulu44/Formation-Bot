# Domain destekli hafta sonu analizi — uygulama planı

> **6 Aralık güncellemesi:** Aşağıdaki tarihli planın doğrudan Exa istemcisiyle
> ilgili maddeleri güncel değildir. Hafta sonu gölge yolu artık ApiWrapper `web`
> modelini kullanır; arama, içerik ve tarih bağımsız doğrulanmamış adaylardır.
> Eski kesitlerde tarihsel kanıt kabul edilmez; insan incelemesi hâlâ zorunludur.

## Ürün sözleşmesi
Son beş tamamlanmış BIST seansında iki karşılaştırılabilir hissede fiyat/hacim, Stabil, formasyon, Market Structure, OB ve FVG kanıtlarını birleştir; benzer fiyat davranışındaki ayrışmayı, en güçlü karşı kanıtı ve kapanış esaslı koşullu izleme planını kısa kart olarak anlat. Genel BIST gündemi Exa ile, KAP ise yalnız ilgili şirketler için ele alınır. Haber fiyatın kesin sebebi veya hacim para akışı diye sunulmaz. Kaynak eksikse teknik yorum açık uyarıyla sürer. Olay yoksa zorunlu kart yok. Önceki yoruma yanıt ayrı takip kartıdır; öğrenen hafıza yok. Özel/genel hedef içerik aynıdır; yayın sıklığı ve zamanlaması belirlenmedi.

## Aşamalar

1. **Sistem ve veri sözleşmesi** — Mevcut günlük arşiv/domain köprüleri, canlı tarama, AI router, Exa, KAP ve teslim altyapısını incele. Karar ile gelecek sonuç katmanını ayır. **Başladı:** araştırma köprüleri ve karşılaştırma kanıt paketi var; canlı tarama sicili yalnız özet sayaçlar içeriyor, tarihli domain kanıt defteri değil.
2. **Haber ve KAP bağlamı** — Mevcut Exa istemcisini kullanarak genel BIST araması yap; tarihli kaynakları kesit zamanına göre filtrele. İlgili sembollere özel KAP arşivinden ayrı oku; eksik/başarısız durumu koru, haber yok diye yorumlama. Kaynak metinlerini güvenilmeyen veri say. Gerçek tarihsel araştırmada arşiv yoksa geçmişi bugünkü web içeriğiyle taklit etme.
3. **AI yorum servisi** — Mevcut paylaşılan router ve failover'ı aynen kullan, wrapper yöntemine dokunma. 7.500 karakter sınırı, kısa teknik yorum → haber bağlamı → karşı kanıt → kapanış esaslı plan, sayısal ve kaynak doğrulama; başarısızlıkta açık durum. Kanıtsız fiyat/olay, onaylanmamış kırılım ve kesin haber nedenselliği yok. İlk deneme yayınsız.
4. **Canlı veri/aday seçimi** — Son beş tamamlanmış seansı takvim ve veri kalitesiyle doğrula; aktif evrenden domain kanıtı üret, eksik/bar kaynağını görünür kıl. Benzer grafik/aynı sektör ve anlamlı çelişki için deterministik aday havuzu; olay bulunmazsa boş sonuç. Haftalık ve canlı kayan pencere paritesini test et.
5. **Ayrı takip kartı** — Seçilmiş kartın karar anı, senaryo/koşul ve dondurulmuş seviyelerini değiştirilemez biçimde sakla; sonraki tamamlanmış seansları ayrı oku. Yalnız bu kartı değerlendirmede kullan, yeni yoruma hafıza veya öğrenilmiş kural taşıma. Eksik veri belirsizdir; kalıcılık ve tekrar çalıştırma güvenliği test edilmeli.
6. **Gölge test ve ürün kararı** — Farklı piyasa koşullarında gerçek AI + kaynaklı haberle örnekler, insan incelemesi, sayı/kaynak/doğruluk ve prompt enjeksiyon denetimleri, başarısızlık ve maliyet testleri. Canlı veya otomatik gönderim ancak kullanıcı format/sıklık seçtikten ve ayrı hedeflere aynı içeriğin idempotent teslimi doğrulandıktan sonra.

## Sınırlamalar
Araştırma köprüleri sabit başlangıçlı günlük replay; gerçek alarm, canlı parite veya KAP arşivi değildir. Exa üzerinden yayın tarihi bilinse de sonuç sayfasının sonradan güncellenmediği otomatik kanıtlanamaz. Sistem arşiv ve saat sınırlarıyla dürüstçe işaretlenmeli. Borsa takvimi belirsiz, veri bayat veya eksikse kart üretilmemeli. İlgili şirket eşleşmesi güvenilir değilse KAP iddiası kurulmaz. Wrapper istek yöntemi değiştirilmez.

## Bu turdaki uygulama durumu

- `weekend_analysis/news.py`: mevcut Exa istemcisiyle genel BIST araması; 1–90 günlük sınırlı aralık, saat dilimli yayın tarihi, HTTPS, tekrar/gelecek filtreleri ve azami dört kaynak. Geçmiş kesit üzerinden yedi günden fazla geçtikten sonra yapılan arama geçmiş kanıtı olarak kabul edilmez. Canlı Exa çağrısı yapılmadı; sonuç sayfasının sonradan değişmesi ayrıca doğrulanamaz. İlgili hisse KAP entegrasyonu **henüz yok**.
- `weekend_analysis/draft.py`: mevcut paylaşılan AI router'a, wrapper protokolünü değiştirmeden, en fazla 420 saniyelik deneme bütçesiyle kanıt paketi gönderir. Haber tarihi günlük mum kapanışını geçemez; erişim hatası kaynak yokluğu olarak sunulmaz. Başlık, boyut ve referans kimlikleri kontrolü vardır. Sayı, anlam ve kaynak iddialarının tam otomatik doğrulaması **henüz yok**, bu nedenle çıktı `review_required` ve `delivered=False`; hiçbir Telegram entegrasyonu yok. Gerçek AI çağrısı yapılmadı; sahte router ile test edildi.
- Prototip yalnız `research/hafta_sonu_karsilastirma.py` tarafından oluşturulan iki hisse karar paketiyle çalışır. Canlı karar üretimi, otomatik aday seçimi, KAP, takip sicili, tekrara dayanıklı gönderim ve yayın zamanlaması henüz uygulanmadı. Bir sonraki aşama, gerçek zamanlı kaynaklardan kapanmış mum ve domain olay kimliği/seviyeleriyle paket üretmek; sonra KAP ve güvenli takip sicilini eklemektir.
- `test_weekend_analysis_news.py`, `test_weekend_analysis_draft.py` ve ilgili araştırma köprüleri birlikte 16 test geçti; Ruff ve `git diff --check` temiz.

## Sonraki uygulama adımları ve mevcut durum

- **Gölge canlı veri köprüsü:** `weekend_analysis/runtime.py` yöneticide hazır günlük mumların kopyasını alır; ağdan fiyat istemez ve zamanlayıcıya bağlı değildir. `decisions.py` 61 eksiksiz seansı, kaliteyi, kapanış ve son haftalık seansı kontrol edip domain/formasyon/Stabil/OB gözlemlerini yeniden hesaplar. Bu sabit pencereli yeniden hesaplama; canlı tarama ile parite veya sağlayıcı düzeltmelerinin doğruluğu garanti edilmez.
- **Aday:** `candidates.py` güncel sektör haritasında aynı sektörden, beş seans getirisi farkı ≤3 puan ve hacim oranı farkı ≥0,5 olan çiftleri arar; domain/yapı olayı yoksa aday yok. Yalnız keşif eşiği, tarihsel sektör değil; tek yöntem, AI'ın tüm ilginç hikâyeleri seçtiği bir sistem değildir. Tek gölge koşusunda en fazla bir AI isteği.
- **KAP:** `kap_context.py` yalnız seçilen iki hisse için mevcut arşivin `known`/yayım kesitli salt okunur sorgusunu kullanır; eksiklik/erişim hatasını açıkça sınıflandırır. En fazla hisse başına bir arşiv kaydı; arşiv yokluğu KAP'ta bildirim olmadığı anlamına gelmez.
- **Haber zamanları:** teknik mumlar son seans kapanışıyla sınırlı, haber/KAP ise analizin yapıldığı ana kadar olabilir; ikisi ayrı tarih damgasıdır. Gelecekteki haber reddedilir ve geçmişe yönelik geç tarama, tarihsel doğrulanmış kanıt diye kullanılmaz.
- **Takip:** `followup.py` karar ve koşulları SQLite'ta değişmez/idempotent saklar; sonraki beş tamamlanmış BIST seansında kapanış koşullarını ayrı değerlendirir. Bu modül planlı çalışma/gönderime bağlı değildir; yerel diskin kalıcılığı garanti değil. >%30 ölçek kırılması ihtiyatlı dışlamadır, kurumsal işlemleri doğrulamaz.
- **Gölge servis:** `service.py` seçim → Exa → ilgili KAP → mevcut AI router zincirini birleştirir; tek sonuç, `review_required`, `delivered=False`. AI yanıtının sayı ve anlam açısından tam doğrulaması mevcut değildir; göndermeye hazır sayılmaz. Gerçek AI/Exa/KAP/Telegram servisleri bu ortamda denenmedi.

**Tamamlanmayan üretim kapıları:** canlı tarama paritesi ve kaynak kimliği, canlı sağlayıcı/KAP ve Exa entegrasyon testi, güvenilir kalıcı takip/veri kaybı davranışı, AI rakam/kaynak ve karşı-kanıt doğruluğu, çift hedefe idempotent teslim, koşu sıklığı/zaman seçimi ve zamanlayıcı bağlantısı. Dolayısıyla planın tümü tamamlandı veya otomatik yayın hazır denemez. Şimdilik mevcut botun herhangi bir yayınına bu yeni kod bağlanmaz.

## Güncel ek durum (önceki tarihli maddelerdeki çelişkilerin yerine geçer)

- Aday kıyasında benzer getirinin yanında hacim ayrışması **veya** zıt yönlü domain gözlemi **veya** farklı formasyon başlangıcı aranır. Bu hâlâ tek araştırma yöntemi ve olayın canlı alarm karşılığı olduğunu kanıtlamaz.
- `plan.py` geçmiş OB ya da önceki 20 seans sınırından kapanış koşulları oluşturur; karar anında zaten doğru olan yönde karar kapanışını referans alır. Bu otomatik bir yatırım tavsiyesi veya doğrulanmış en iyi plan değildir.
- `draft.py` AI yanıtındaki kaynak kimlikleri dışındaki sayıları reddeder; fiyat/hacim ve plan seviyelerini kodla ekler. Bu, yazıyla ifade edilen yanlış sayıları, yanıltıcı iddiaları veya haber nedenselliğini doğrulamaz; insan incelemesi zorunludur.
- `remote_store.py` ve `supabase_schema.sql` ayrı insert-only takip sicilini tanımlar. Bağlı Supabase projesinde tablo oluşturuldu ve SQL yetkileri kontrol edildi; gerçek bot projesi eşleşmesi ve REST yazma davranışı doğrulanmadı. `review.py` açık onayla karar kaydı ve geçmiş kartı yeni analize taşımadan ayrı takip raporu üretir; otomatik teslim yok.
- `python -m weekend_analysis.cli --output <yeni-dosya>` mevcut yerel günlük önbellekle isteğe bağlı gölge denemedir; AI/ApiWrapper yapılandırılmışsa dış istek yapabilir, Telegram'a göndermez. Aynı süreçte eşzamanlı gölge analiz engellenir; farklı süreçler ve günlük wrapper kotası için merkezi sınır yoktur.
- Üretim kapıları hâlâ kapalıdır: scheduler ve güvenilir çift hedefli teslim, gerçek servis ve Render testi, kalıcılık uçtan uca sınaması, canlı/replay paritesi, sektör ve kurumsal işlem doğruluğu, bütün geçmiş motor girdilerinin kalitesi ve insan onayı çözülmedi. Yayın sıklığına karar verilmediği için otomatik yayın açılmadı.
