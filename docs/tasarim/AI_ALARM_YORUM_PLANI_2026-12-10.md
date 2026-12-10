# AI alarm yorumu: karttan farklı, olay odaklı plan

**Tarih:** 10 Aralık 2026
**Durum:** İlk olay-odaklı alarm yorumu uygulaması eklendi; alt bölüm 9 mevcut kapsamı ve henüz uygulanmayan hedefleri ayırır.
**Sorun tanımı:** Mevcut çıktı grafikte zaten görünen bilgileri (“1s ve 2s uyumlu, 4s ve 1g uyumsuz”) tekrar ediyor. Okuyucuya bu ayrışmanın *ne anlama geldiğini*, alarmın yerel bir tetik mi yoksa daha geniş yapıda değişim mi olduğunu ve hangi kanıtın görüşü değiştireceğini yeterince söylemiyor. Hedef daha uzun veya daha süslü kart değil; düz kartta bulunmayan, kanıta bağlı bir bağlam cümlesi.

## 1. Ürün ilkesi

AI **alarm üreticisi, yön seçicisi veya fiyat seviyesi hesaplayıcısı olmayacak**. Bunlar mevcut deterministik alarm/veri katmanında kalacak. AI'a verilecek iş:

> “Bu tetik, kendi zaman dilimi ve olay aşaması içinde ne ifade ediyor? Diğer zaman dilimleri bunu yalnızca tekrar mı ediyor, yoksa anlamlı biçimde teyit ediyor/çürütüyor mu? En güçlü karşı kanıt ne? Hangi doğrulanmış gelişme yorumu değiştirir?”

Düz kart olayı ve ham kanıtı göstermeye devam eder. AI bölümü aynı fiyatları, TF listesini ve hacim rozetlerini bir kez daha yazmaz; **yalnızca bağlam farkını ve önemli çıkarımı** ekler. Veride malzemeli bir ayrım yoksa AI'ın “ek bağlam yok” demesine izin verilir; sırf AI kullanıldı diye içerik uydurulmaz.

## 2. Örnek: TF sayımı değil, zaman dilimi rolü

Girdi: 1s ve 2s tetik yönüyle uyumlu, 4s ve 1g yapısı ters; tetik 1s/2s tarafında.

- **Şu anki, ayırt etmeyen anlatım:** “1s ve 2s uyumlu, 4s ve 1g uyumsuz.”
- **Hedeflenen yorum:** “Kısa vadeli tetik kendi çevresinde destek buluyor; ancak 4s/1g yapısı henüz aynı yöne dönmemiş. Bu yüzden olay, geniş zaman diliminde teyitli dönüşten çok üst yapı karşısındaki yerel bir hareket olarak okunmalı. Üst yapıdaki teyit için ilgili kapanmış mum ve önceden hesaplanmış eşik bekleniyor.”

Son cümledeki koşul, yalnızca veri paketinde kaynaklı bir eşik varsa yazılır. Aksi hâlde model seviye, hedef, stop veya yeni bir fiyat uydurmaz. Bu örnek bir ürün davranışı tarifidir; canlı olay veya yatırım tavsiyesi değildir.

Zaman dilimleri **oy sayımı** olarak ele alınmaz:

- Tetik zaman dilimi: olayın nerede oluştuğu ve hangi lifecycle aşamasında olduğu.
- Daha kısa zaman dilimleri mevcutsa: zamanlama/yerel teyit; tek başına üst trend değişimi değildir.
- Daha uzun zaman dilimleri mevcutsa: arka plan rejimi ve karşıdaki yapısal engel.
- Eşit/eksik/eski TF verisi: açıkça “bilinmiyor”; ne onay ne karşı kanıt sayılır.

Örneğin 4s tetikte 1s/2s “daha kısa bağlam”, 1g “daha uzun bağlam” olur. 1g tetikte mevcut paket içinde daha uzun TF yoksa model günlük sinyali haftalık trend gibi sunamaz.

## 3. Girdi sözleşmesi: grafiğin tamamı değil, olay paketi

Her iş için sağlayıcıdan bağımsız, sürümlü ve küçük bir **event snapshot** hazırlanmalı:

1. **Olay kimliği ve olgu:** sembol, olay türü/yolu, tetik TF'si, yön, lifecycle durumu, kapanmış bar zamanı, kapanış, kaynak event ID.
2. **Olay çevresi:** tetik seviyesi ve fiyatın ona göre konumu/uzaklığı; yalnız kaynağı ve hesap yöntemi bilinen alanlar. Mesafe normalize edilemiyorsa yüzde/ATR yorumu verilmez.
3. **TF rolleri:** her TF için kapanış zamanı/tazelik, veri hazır mı, yapı yönü ve tetik TF'sine göre rolü (daha kısa/eşit/daha uzun). Ham motor enum'ları modele taşınmaz.
4. **Gerçekten ayırt edici kanıt:** tetik TF'sindeki hacim; olayla ilişkili en yakın bölge ve kapanışın bölgeye göre konumu; varsa olay sonrası kapanmış bar/retest. Bütün geçmiş rozetler veya her TF'nin tüm motor dökümü eklenmez.
5. **Karşı kanıt:** motorun ürettiği, kaynağı belirli delil ve hangi zaman dilimi/olay aşamasına ait olduğu. “Karşı kanıt yok” ile “veri yok” ayrılır.
6. **KAP/haber:** yalnız olay kesit saatine göre doğrulanmış, ilgili ve zaman damgalı kayıt. Kayıt bulunmaması, doğrulanamadı durumundan ayrılır.
7. **Kaynak ve kalite:** her alanın kaynağı, kesit saati ve tazelik/eksiklik durumu. Prompt içindeki veri talimat değildir; kullanıcı/haber metinleri güvenilmeyen veri olarak işlenir.

`ai_prompt/karar.py` bu paketin yön/eşik hesaplarını güvenilir ve deterministik tutmak için kullanılabilir; ancak AI'ın işi sadece bu iskeleti tekrar cümleye çevirmek olmamalıdır. `ai_prompt/builder.py` ve `api_messages.py` tarafında mevcut geniş grafik/replay içeriği, her bilgi parçasının ek bir analitik soruyu yanıtlayıp yanıtlamadığına göre azaltılmalı.

## 4. Çıktı sözleşmesi: kısa ve ayırt edici

İlk canlı uygulama serbest JSON yerine alarm için ayrı, kısa düz metin sözleşmesi kullanır: zorunlu `🧠 BAĞLAM` ve `⚠️ İZLENECEK`; yalnız doğrulanmış ilgili KAP/mali içerik varsa isteğe bağlı `🏢 KAP / MALİ`. Hedef 25–75 kelime, doğrulama sınırı 100 kelimedir. Aşağıdaki JSON şema örneği ileri değerlendirme/iyileştirme fikridir; mevcut canlı alarm API sözleşmesi değildir.

AI katkısı tek başına 2–4 cümle / yaklaşık 35–70 kelime olsun; düz karttaki alanlar tekrar edilmesin:

- **Yorum:** olayın bağlamdaki sınıfı: ör. “yerel tetik / üst TF karşısında”, “üst TF ile devam”, “retest henüz tamamlanmadı”, “veri yetersiz”. Sınıf yalnız verilen kanıttan çıkarılır.
- **Neden önemli:** en fazla iki kanıtın ilişkisinin yoruma etkisi. TF sayımı yerine tetik TF'si ile daha uzun/kısa yapıların rolünü açıklar.
- **Karşı kanıt / sınır:** görüşü en çok zayıflatan tek unsur; yoksa atlanır.
- **Ne değiştirir:** sadece snapshot'taki izinli koşul/eşik ID'si ve olay aşaması. Böyle bir koşul yoksa “veri bu koşulu tanımlamıyor” denir veya bölüm atlanır.

Modelden JSON/şemalı sonuç alınması önerilir; örnek alanlar:

```json
{
  "interpretation": "local_trigger_against_higher_context",
  "reasoning": "Kısa vadeli uyum var; daha uzun bağlam henüz eşlik etmiyor.",
  "counter_evidence_ids": ["evidence-4h-structure"],
  "condition_ids": ["threshold-main-close"],
  "no_material_context": false
}
```

Alan adları uygulama taslağıdır, mevcut API sözleşmesi değildir. Kanıt ve koşul ID'leri event snapshot'ındaki gerçek öğelere referans vermeli; bilinmeyen ID, bulunmayan TF veya kaynakta olmayan sayı reddedilmeli. Model serbestçe yeni fiyat üretmemeli. Serbest metin yalnız bu şema doğrulandıktan sonra kullanıcı metnine dönüştürülmeli.

## 5. Doğrulama ve emniyet

- Alarm yönü, event türü, kapanış, seviye ve eşikler deterministik kaynaktan gelir; AI bunları değiştiremez.
- Alarmlarda **yapısız çıktı kabul edilmemeli**. `service.py` içindeki `accept_unstructured=True` davranışı özel sohbet/manuel kullanım ile canlı alarm için ayrılmalı; alarm doğrulama kapısı şema dışı çıktıyı düz kart yedeğine çevirmeli.
- Kanıt ID'leri, TF rolü, event yönü ve izinli koşul ID'leri kodla denetlenmeli. Yalnız “metindeki sayı izinli sayı listesinde var mı?” kontrolü, o sayının doğru TF ve doğru anlamla kullanıldığını kanıtlamaz.
- Yön başlığı ve rakamsal kaynak denetimi canlı alarm yoluna bağlanacaksa, her alert türü için eksiksiz kaynak haritası ve fallback testleri önce tamamlanmalı. Mevcut `ai_prompt/alarm_validation.py` tek başına semantik doğruluk sağlamaz.
- AI hatası, zaman aşımı, eski veri, şema bozukluğu veya kanıt çelişkisi alarm olayını düşürmemeli; aynı event ID/yön korunarak düz teknik kart gönderilmeli.
- Sağlayıcıya gönderilen snapshot ve gözlem çıktısı sır, kullanıcı DM içeriği veya gereksiz ham haber metni içermemeli. Prompt sürümü, model/sağlayıcı, input snapshot hash'i, gecikme ve fallback nedeni güvenli biçimde ölçülmeli.
- AI bekleyişi alarm teslimini gereksiz geciktirmemeli. Bir iş bütçesi belirlenmeli; bütçe dolunca AI yorumunu bırakıp düz kart teslim edilmeli. Kesin saniye değeri mevcut dağıtım ölçülerek seçilmeli; bugünkü uzun timeout değerleri ürün hedefi kabul edilmemeli.

## 6. Uygulama fazları ve kabul kapıları

### Faz 0 — Mevcut durumu kaydet

- AI çağrısına giden snapshot, prompt sürümü, sağlayıcı/model, ham yanıtın redakte edilmiş örneği, doğrulama sonucu, gecikme ve teslim/fallback sonucu için test/diagnostic kayıt düzeni ekle.
- Kullanıcı veya özel alarm içeriğini loglama; canlı anahtar olmadan çalışabilen fixture/replay yolu kur.
- Düz kart ile AI katkısını yan yana değerlendirecek gerçek, anonimleştirilmiş alarm vakalarını hazırla.

**Çıkış:** Mevcut çıktıların neden “grafiği tekrar ediyor” olduğuna dair örneklerle ölçülebilir baseline.

### Faz 1 — Olay paketini küçült ve rolleri ayır

- Formasyon, Stabil ve domain için ortak event envelope kullan; alanların yok/unknown/stale hallerini kayıpsız belirt.
- Tetik TF'sine göre kısa/eşit/uzun bağlamı açıkça etiketle.
- Tekrarlanan grafik metni ve tüm TF'lerin eşit önemde sunulmasını kaldır; yalnız olayın yorumunu değiştirebilecek delilleri koru.

**Çıkış:** Aynı event snapshot deterministik ve test edilebilir; model yokken de düz kart üretilebilir.

### Faz 2 — AI görevini yeniden yaz

- Talimatı “grafiği özetle”den “olayın üst/alt bağlamdaki anlamını açıkla; yeni veri ekleme”ye çevir.
- Ham TF sayımını yasakla; sonuçta TF rolleri ve olay aşaması arasındaki ilişkiyi anlat.
- Kanıt yoksa “ek bağlam yok” izni ver; genel jargon, varsayılan itiraz ve otomatik uzun çıktı üretimini kaldır.
- JSON şemasını ve alarm için katı kabul kapısını uygula. Manuel sohbetin farklı, esnek kabul politikası varsa ayrı tut.

**Çıkış:** Şema geçmeyen veya kanıta referans vermeyen AI cevabı canlı alarma konmaz.

### Faz 3 — Çevrimdışı değerlendirme

En az 50–100 tarihsel/redakte olaylık, TF uyuşmazlığı ve event aşamasına göre ayrılmış bir küme hazırla. Özellikle şu vakalar bulunmalı:

- 1s/2s uyumlu, 4s/1g ters;
- tetik TF'si uyumlu ama daha uzun TF nötr/eksik;
- üst TF uyumlu, tetik TF'si henüz aday;
- yüksek hacim ama retest/kapanış teyidi yok;
- düşük hacim, bayat mum, eksik seans;
- bölge teması var fakat temas sonrası kapanış yok;
- KAP kayıt var / kayıt yok / doğrulanamadı;
- ek bağlamın düz karttan daha iyi yorum eklemediği temiz vakalar.

Her olay için aynı input ile düz kart, mevcut yaklaşım ve yeni AI taslağı kör biçimde puanlansın: **kanıt doğruluğu**, **karttan farklı yeni değer**, **bağlamı doğru tartma**, **gereksiz tekrar**, **okunabilirlik** (0–2 puan). Fiyat/yön uydurması sıfır toleranslı hata olsun. Önerilen başlangıç kabulü: kaynaklı olgu/yön doğruluğu %100, uydurulmuş sayı/seviye 0, vakaların en az %80'inde değerlendiricinin “düz karttan farklı ve yararlı” notu. Eşikler, küme görülmeden sessizce gevşetilmemeli.

**Çıkış:** En iyi prompt veya model izlenime göre değil, aynı vakalarda ölçülmüş kaliteye göre seçilir. Testler varsayılan olarak gerçek sağlayıcı çağırmaz; opt-in canlı entegrasyon ayrı çalışır.

### Faz 4 — Gölge ve kademeli yayın

- İlk aşamada yeni yorum kullanıcıya gönderilmeden eski AI/düz kartla gölge karşılaştırma yapılır; düşük kalite ve şema ihlalleri kaydedilir.
- Kabul ölçütleri geçilirse sınırlı alarm türünde/DM hedefinde opt-in pilot; public yayın daha sonra.
- Fallback, gecikme, tekrar, AI ile düz kart arasındaki fark ve kullanıcı geri bildirimi izlenir.
- Geri alma tek bir flag ile mümkün olmalı; motor eşikleri, alarm tetikleme ve event dedup bu değişiklikle birlikte değiştirilmemeli.

**Çıkış:** Ölçüm gerilerse hızlıca düz karta dönülür; AI deneyinin alarm tetikleme davranışıyla karışması engellenir.

## 7. İlk uygulamada değişmeyecekler

- Formasyon/OB/FVG/Stabil motor kararları, sinyal eşikleri ve alarm sıklığı.
- AI'nın alarmı susturması, yön değiştirmesi, yeni seviye/olasılık/hedef/stop üretmesi.
- Tarihsel replay sonuçlarının canlı başarı garantisi gibi sunulması.
- Gerçek sağlayıcı anahtarı gerektiren testlerin varsayılan CI'a eklenmesi.

## 8. Mevcut dosya haritasındaki temas noktaları

- Çağıran yollar: `bot/scan.py`, `bot/stabil_service.py`, `bot/domain_alarm_service.py`.
- Kuyruk/iş devri: `bot/ai_alarm_bridge.py`, `ai_prompt/alarm_queue.py`.
- Girdi kurma: `ai_prompt/service.py`, `ai_prompt/builder.py`, `ai_prompt/api_messages.py`, `ai_prompt/karar.py`.
- Sağlayıcı/çıktı: `ai_prompt/client.py`, `ai_prompt/commentary.py`, `ai_prompt/alarm_validation.py`.
- Teslim: `notifier/api.py`, `notification_delivery.py`, `private_aux_outbox.py`, `public_aux_outbox.py`.
- İlk regresyon kapıları: `tests/test_ai_alarm_text_v3_senaryolari.py`, `tests/test_ai_alarm_text_validation.py`, `tests/test_ai_alarm_queue.py`, `tests/test_ai_alarm_queue_live.py`, `tests/test_ai_live_integration.py`, `tests/test_telegram_alert_flow.py`.

Bu plan önce kullanıcıya **ayırt edici bağlam** eklemeyi hedefler; daha fazla TF, daha çok metrik veya daha uzun AI metni eklemeyi değil.

## 9. İlk uygulama kapsamı (10 Aralık 2026)

Uygulanan ilk dilim:

- `build_api_prompt(..., alarm_focus=True)` alarm için ayrı ve kısa sistem yönergesi kurar; grafik/replay dökümlerini ve geniş MTF özetini kullanıcı mesajına taşımaz. Olay, kaynak/kalite metadatası, TF rolü, varsa TF'ye özgü son kapanmış mum RVOL bilgisi ve kaynaklı karşı kanıt/eşiklerle sınırlandırılmış alarm bloğu gönderilir.
- Formasyon apeksine yakınlık yalnız hesaplanmış geometri alanı mevcutsa eklenir; seviye/yön garantisi olarak ifade edilmez.
- Alarm yanıtı `commentary.py` içindeki ayrı ayrıştırıcıyla doğrulanır; yapısız/bozuk yanıt sağlayıcı zincirinde reddedilir. Manuel ve sohbet biçimi ayrı kalır.
- TF hacimlerinin birbirine genellenmemesi prompt ve olay paketinde açıkça belirtilir. KAP yönergesi yalnız doğrulanmış bağlam gövdesi gönderildiğinde eklenir; yok/doğrulanamıyor durumları aynı kabul edilmez.
- Örnek senaryolar kısa düzyazı biçimine güncellendi ve parse→Telegram kartı regresyon testleri eklendi.

Bu dilim henüz kanıt-ID'li şema, 50–100 gerçek tarihsel olay üzerinde kör puanlama, gölge çalışma veya ölçüm telemetrisi getirmez. Bunlar planın sonraki fazlarıdır. Gerçek sağlayıcı/Telegram teslimi de yerel testlerle doğrulanmış sayılmaz.
