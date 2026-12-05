# Hafta Sonu Araştırma Soru Seti

**Durum: araştırma taslağı.** Bu belge, hafta sonu için geliştirilecek farklı kısa mesaj serilerini belirlemek üzere bir soru havuzudur. Aşağıdaki soruların tümü yeni bir domain replay'inde çalıştırılmış veya cevaplanmış değildir. Önceden yapılan günlük veri pilotunun sonuçları ile öneriler ayrı tutulur.

## Ana soru

> Son beş **tamamlanmış BIST işlem seansı** içinde ne yaşandı? Bot son seans kapanışından sonra bunu nasıl doğru ve kısa anlatabilirdi? Sonraki **beş işlem seansında** neler gözlendi ve aynı dönemdeki uygun karşılaştırma grubundan nasıl farklıydı?

Tatil nedeniyle gözlem veya sonuç penceresi birden fazla takvim haftasına uzanabilir. Araştırma, bir olayın geleceği etkilediğini değil, geçmişte sonrasında gözlenen davranışı inceler. Her soru yayınlanacak mesajın değil, **deneyin adayıdır**.

## Ortak araştırma sözleşmesi

- **Karar zamanı:** BIST takvimince haftanın son seansı kapandıktan sonra. Yalnız o anda kapanmış ve erişilebilir veri ve motor çıktıları kullanılır. Son beş işlem seansının başlangıcından önceki referans seviyeleri o anda bilinen geçmişten oluşturulur.
- **Karar ve sonuç ayrı:** Olay tespit ve kanıt paketi gelecek fiyatlara, gelecek domain durumlarına, sonradan yayınlanmış haber veya teslim kayıtlarına bakmaz. Sonuçlar daha sonra ayrı katmanda ölçülür. Bir olay oluşmamışsa zorunlu aday üretilmez.
- **Zaman sırası:** Günlük OHLC aynı mum içinde tepe/dip veya iki seviyenin hangi sırada görüldüğünü göstermez. Aynı seans içindeki sıralama isteniyorsa doğrulanmış daha düşük zaman dilimi gerekir; onun da aynı barında sıralama bilinmiyorsa belirsiz kalır. Sıralanmış kapanışlar yalnız kapanış sırasını kanıtlar.
- **Veri ve sürüm:** Seans takvimi, son mumun tamamlanmış olması, split/temettü düzeltmeleri, eksik mum, hacim ve kaynağın kimliği kontrol edilmeli. Domain için aynı anda bilinen bölge/çizgi, motor sürümü ve olay kimliği dondurulmalı; 2h/4h native veriler türetilmiş seriyle karıştırılmamalı.
- **Ortak ölçüm:** Sonraki 5 seans kapanış değişimi; olay anında dondurulan ATR'ye göre yukarı/aşağı en büyük uzanım; ilk ±1 ATR bariyeri (aynı mumda iki taraf belirsiz); iki tarafın da görülmesi; ilgili dondurulmuş seviyenin kapanışla geri alınması/kaybı. Soruya özgü alanlar aşağıda eklenir. İşlem maliyeti, gerçekleşebilir emir ve vergi yoksa bu sonuçlar işlem getirisi değildir.
- **Karşılaştırma:** Her soruda olaylı grubu aynı tarihlerde uygun bir taban ve mümkünse ilgili olayın olmadığı, ön koşulları benzer karşı grupla ayrı karşılaştır. Karşı grubun tanımı ve dışlama kuralları ölçümden önce sabitlenir. Piyasa rejimi, zaman dilimi, yön, sembol ve hafta dağılımı raporlanır; tabanın olayı içerip içermediği açık yazılır.
- **Payda:** Olay, bağımsız epizot ve sembol/hafta ayrılır; aynı sembolün birçok domain veya gün üzerindeki kayıtları bağımsız fırsat sayılmaz. Sıfır olaylı haftalar, eksik/geçersiz/sansürlü kayıtlar, tam ve ölçülebilir ufuklar ayrı gösterilir.
- **İstatistik:** Önceden araştırılmış arşiv veya aynı veriyle seçilen eşikler gerçek kör doğrulama değildir. Birçok soru, benzer hisseler ve ardışık haftalar bağımlı ve çoklu test problemine açıktır. Bulgular kesin üstünlük veya nedensellik diye sunulmaz; ileride zaman bazlı ayrım ve yeni gözlenmemiş dönemde gölge doğrulama gerekir.
- **Mesaj:** Her tarih için yalnız o tarihte bilinen kanıtla kısa taslak yazılır; sonraki beş seansın sonucu ayrı araştırma değerlendirmesidir. AI yalnız kanıt paketini yorumlar; fiyat yönünü, KAP veya haber kaynağını uydurmaz. Gerçek teslim belgesi yoksa geçmişte gönderilmiş mesaj iddia edilmez.

**Eşikler hakkında:** Aşağıda “belirgin”, “yüksek”, “düşük”, “yakın” ve “güçlü” gibi sözcükler birer hipotezdir; sayısal sınırları ve aykırı değer politikası ilk karşılaştırmalı koşudan önce ayrı deney sözleşmesinde yazılmalıdır. Sonuçlar görüldükten sonra bu eşikler seçilirse koşu keşif olarak işaretlenir.

---

## A · Beş seanslık fiyat hikâyeleri

| No | Son beş seansta olay / hafta sonu sorusu | Sonraki beş seansta özellikle neyi ölçeceğiz? | Uygun karşılaştırma |
|---|---|---|---|
| A01 | Fiyat hafta içinde belirgin düşüp son kapanışta beş seans önceki kapanışın üzerine çıktı mı? | Toparlanmanın devamı; olay içi dip yeniden görüldü mü? | Benzer düşüş yaşayıp başlangıç kapanışını geri alamayanlar |
| A02 | Fiyat belirgin yükselip son kapanışta beş seans önceki kapanışın altına indi mi? | Geri verme devamı; olay içi tepe yeniden görüldü mü? | Benzer yükseliş yaşayıp başlangıç kapanışının üzerinde kalanlar |
| A03 | Üç ardışık günlük kapanış düşüşünden sonra takip eden kapanışlarda toparlanma görüldü mü? | Önceki düşüşün ne kadarı geri alındı; sonraki 5 seans yolu | Benzer üç kapanış düşüşü olup son kapanışta toparlanmayanlar |
| A04 | Üç ardışık kapanış artışından sonra son kapanışlarda geri çekilme görüldü mü? | Sonraki tepe/dip ve önceki kazanımın korunması | Benzer ardışık yükseliş yaşayıp geri çekilmeyenler |
| A05 | Son beş seansın kapanış getirisi kendi geçmişine göre olağan dışı güçlü müydü? | Sonraki kapanış dağılımı ve ters yöndeki uzanım | Aynı haftanın uygun hisseleri ve geçmişine göre normal hareketliler |
| A06 | Son beş seansın kapanış getirisi kendi geçmişine göre olağan dışı zayıf mıydı? | Toparlanma ve düşüşün devamı; aşağı risk | A05 ile aynı taban ve uygun benzer geçmiş oynaklık grubu |
| A07 | Beş seansın en yüksek ve en düşük değerleri arasındaki aralık geçmişine göre daraldı mı? | Sonraki beş seans aralığı ve iki yönlü bariyerler | Aynı tarihte normal aralıktaki, benzer önceki oynaklığa sahip hisseler |
| A08 | Beş seans aralığı geçmişine göre olağan dışı genişledi mi? | Hareket alanı daraldı mı, geniş kaldı mı; olumsuz uzanım | A07'deki normal aralık grubu |
| A09 | Son beş seansta en büyük gün açılışta belirgin fiyat boşluğu oluşturdu mu? | Boşluk bölgesine dönüş, bölgenin test edilmesi, kapanış | Aynı yönlü hareket olup belirgin açılış boşluğu bulunmayanlar; split kontrolü |

## B · Beş seanslık seviye ve hacim hikâyeleri

| No | Olay / soru | Sonraki ölçüm | Karşılaştırma |
|---|---|---|---|
| B01 | Son kapanış, beş seans öncesindeki 20 seansın tepesinin üstünde mi? | Seviye üstünde kapanışların korunması; altına geri geçme | Tepeye yaklaşmış ama üzerinde kapanmamış hisseler |
| B02 | Fiyat önceki 20 seansın tepesini görmüş ama son kapanış altında mı kalmış? | Tepe yeniden test edildi mi, sonraki kapanış dağılımı | Tepeden uzak kalanlar ve üzerinde kapananlar ayrı |
| B03 | Son kapanış önceki 20 seansın dibinin altında mı? | Eski dibin geri alınması ve aşağı uzanım | Dibe yaklaşmış ama altında kapanmamış hisseler |
| B04 | Fiyat önceki 20 seansın dibini görüp son kapanışta üzerine çıktı mı? | Dibe dönüş, tekrar kayıp veya üstünde kalma | Dibi görüp altında kapananlar |
| B05 | Hem önceki tepe hem önceki dip beş seansta görüldü mü? | Sonraki aralık ve iki yönlü risk | Tek tarafı gören ve hiçbirini görmeyenler. Görülme sırası ayrı doğrulanmadan iddia edilmez |
| B06 | Önceki eşik kapanışla aşıldı, sonraki seansta test edildi ve son kapanış hâlâ uygun tarafta mı? | Dondurulan seviyenin korunması ve ters yön riski | Test edilmemiş veya test sonrası uygun tarafta kalmamış kırılımlar |
| B07 | Beş seanslık ortalama hacim yükselirken beş seanslık kapanış değişimi de pozitif miydi? | Sonraki kapanış, iki yönlü risk | Benzer getiriyle düşük/normal hacim; hacim yön teyidi değildir |
| B08 | Ortalama hacim yükselirken kapanış değişimi negatif miydi? | Toparlanma, önceki dibin kaybı ve ters yönde risk | Benzer düşüşle düşük/normal hacim |
| B09 | Beş seanslık hacim yüksekken kapanış değişimi küçük kaldı mı? | Sonraki aralık ve iki yönlü bariyerler | Aynı küçük değişimle normal hacim |
| B10 | Dar aralık ve düşük hacim birlikte görüldü mü? | Sonraki beş seans aralığında genişleme | Yalnız dar aralık, yalnız düşük hacim ve ikisi olmayan gruplar ayrı |

## C · Stabil çizgisi ve bölge davranışı

| No | Olay / soru | Sonraki ölçüm | Karşılaştırma |
|---|---|---|---|
| C01 | Önceden bilinen Stabil desteği altında kapanıştan sonra fiyat o çizgiyi geri aldı mı? | Sabitlenmiş çizgi üzerinde kalma ve tekrar kayıp | Desteği kaybedip geri alamayanlar; çizginin aşağı kayması geri alım sayılmaz |
| C02 | Desteğe ilk, ikinci veya sonraki bağımsız temas mı oluştu? | Yeniden temas, kırılma ve uzanım | Benzer çizgi yaşı/mesafesiyle farklı temas epizotları |
| C03 | Destek kaybından sonra eski çizgi alttan test edilip altında kapanıldı mı? | Eski çizginin geri alınıp alınmadığı | Destek kaybı olup alttan test görülmeyenler |
| C04 | Fiyat çizgi üzerine çıktıysa bu, fiyat yükselişinden mi yoksa çizginin aşağı kaymasından mı kaynaklandı? | Sonraki çizgi kaybı ve fiyat yolu | Fiyat geçişi ile çizgi hareketi; eşzamanlı değişim ayrı grup |
| C05 | Önceden bilinen Stabil direnci test edilip son kapanış altında mı kaldı? | Sonraki direnç aşımı, reddedilme ve kapanış | Test edilmeden yakın kalanlar; gerçek direnç motoru ile basit 20 gün tepesi karıştırılmaz |
| C06 | Son beş seansta destek/direnç çizgisi uzun düz dönemden sonra değişti mi? | Yeni çizginin korunması ve fiyatın eski çizgiye dönüşü | Benzer yaşta çizgisi değişmeyen örnekler; çizgi zaman damgaları önceden biliniyor olmalı |

## D · OB, FVG ve Market Structure

| No | Olay / soru | Sonraki ölçüm | Karşılaştırma |
|---|---|---|---|
| D01 | Önceden aktif OB bandına temas ve bandın ilgili tarafına geri kapanış oluştu mu? | Bölge yeniden testi, geçersizleşme ve yönlere göre uzanım | Temas olup dışarı geri kapanış olmayanlar; olay öncesi band kullanılır |
| D02 | Aynı OB'ye ilk veya sonraki bağımsız temas mı oluştu? | Tekrar test ve geçersizleşme | Benzer bölge yaşı/genişliğinde temas grupları |
| D03 | OB geri kapanışıyla o anda teyitli piyasa yapısı uyumlu veya çelişkili miydi? | Bölge korunması ve iki yönlü yol | Uyumlu, çelişkili ve yönü bilinmeyen gruplar ayrı |
| D04 | Daha önce oluşmuş aktif FVG'ye ilk temas gerçekleşti mi? | Dolum, tekrar temas ve bölgenin geçersizleşmesi | Yaş ve genişliği benzer, henüz temas edilmemiş FVG'ler |
| D05 | FVG'ye temas yüzeysel mi, derin mi gerçekleşti? | Kalan bölgenin sonraki kullanımı | Benzer yön/TF/genişlikte temas derinliği grupları |
| D06 | Teyitli yukarı/aşağı BOS veya CHoCH oluştu mu? | Teyit seviyesinin korunması veya geri geçilmesi | Benzer oynaklıktaki yapı olayı olmayanlar; BOS/CHoCH ve yönler ayrı |
| D07 | Teyitli yapı kırılımı oluştu ve kırılan seviye aynı pencere içinde kapanışla geri alındı mı? | Yeniden kırılım, devam ve ters yön riskleri | Benzer teyitli kırılım olup geri alınmayanlar; kapanış sırası doğrulanır |

## E · Formasyonlar ve çoklu domain bağlamı

| No | Olay / soru | Sonraki ölçüm | Karşılaştırma |
|---|---|---|---|
| E01 | Gerçek formasyon motoru kırılım adayı veya teyidi üretti mi? | Dondurulmuş seviyenin korunması, geri dönüş ve olay sonrası yol | Aynı formasyon tipi/yönünde aday ve teyit; aynı formasyon bağımlılığı görünür |
| E02 | Motor `BASARISIZ_KIRILIM` durumuna geçti mi? | Kırılım seviyesinin yeniden testi veya ters bölgeye ilerleme | Teyitli kalan benzer kırılımlar; durum geçişi nedensel kayıttan |
| E03 | `RETEST_BASARILI` ya da `RETEST_BEKLENIYOR` oluştu mu? | Sonraki retest, sınır kaybı ve beş seans yolu | Aynı tür/yön/TF altında gruplar; beklenen retest gerçekleşmiş sayılmaz |
| E04 | Formasyon olgunlaşırken sıkışma veya hacim kuruması görüldü mü? | Teyit, bozulma ve sonuçsuz kalma | Aynı formasyon durumu olup ek bağlamı olmayanlar |
| E05 | Bir domain olayı ardından farklı bir domain olayı oluştu mu? | Kombinasyon sonrası kapanış ve ters hareket | Tek domain, uyumlu ve uyumsuz farklı domain grupları; gerçek olay sırası gerekli |
| E06 | Aynı sembolde yukarı ve aşağı yönlü teyitli farklı domain olayları var mı? | İki yönlü ATR temasları ve kapanış | Benzer sayıdaki uyumlu olaylar ve yönü bilinmeyenler ayrı |
| E07 | Son beş seansta önceden bilinen OB/Stabil teması yüksek ya da düşük hacimle birleşti mi? | Bölge korunması ve iki yönlü risk | Aynı bölge/yön ve benzer piyasa koşulunda hacim grupları |

## F · Piyasa bağlamı, teslim ve veri kalitesi

| No | Olay / soru | Sonraki ölçüm | Karşılaştırma |
|---|---|---|---|
| F01 | Evrenin çoğu düşerken belirli bir hisse yükseldi mi veya tersi oldu mu? | Göreli ayrışmanın devamı ve mutlak kapanış | Aynı haftada evrenle aynı yöndeki uygun hisseler; tarihsel evren önyargısı açık |
| F02 | Aynı sektör grubunda birden çok hisse aynı tür olay yaşadı mı? | Tekil olaya göre sonraki yol | Tekil olayı yaşayan ve olay olmayan gruplar; tarihsel sektör eşlemesi şart |
| F03 | Takip edilen evrende yaygın yükseliş/düşüş varken aynı domain olayı oluştu mu? | Olayın farklı genişlik rejimlerinde sonraki davranışı | Aynı olayın zıt/nötr rejimdeki örnekleri; evren tüm BIST diye sunulmaz |
| F04 | Son beş seansta **gerçekte teslim edilmiş** alarm var mıydı? | Sonraki yol, geçerlilik ve olumsuz örnekler | Gerçek teslim defteri ve uygun nedensel adaylar; simülasyon gönderim sayılmaz |
| F05 | Belirgin fiyat hareketi yaşanırken sistemde nedensel olarak gözlenen domain/formasyon adayı yok muydu? | Kaçırılan hareketin türü ve sonraki yol | Aynı büyüklükte hareket edip aday bulunanlar; gerçek teslim ve aday yokluğu ayrı |
| F06 | Olay anında eksik/bayat veri veya sağlayıcı uyumsuzluğu var mıydı? | Uygunluk, sansür ve güven uyarısı | Kalitesi yeterli benzer örnekler; bilinmeyen veriyle ileriye dönük etiket üretme |
| F07 | Tarihsel KAP/haber, yayımlanma zamanı o beş seans içinde olacak şekilde doğrulanabiliyor mu? | İlgili olay sonrası fiyat/hacim ve kaynaklı özet | Benzer hisseler/olaylar; arşiv yoksa soru koşulmaz ve nedensellik iddia edilmez |
| F08 | Aynı kanıt paketinden AI ne kadar kısa, tutarlı ve dengeli bir mesaj üretiyor? | Kör insan değerlendirmesi, sayısal tutarlılık, kaynak ve belirsizlik | Aynı paket için kod şablonu ve farklı AI anlatımları; gelecek sonuçlar girdiye verilmez |

---

## Önceliklendirilmiş uygulama sırası

1. **Ham fiyat ve hacim:** A01–A09, B01–B10. Günlük pilot [16 olay replay’i](HAFTA_SONU_16_OLAY_REPLAY_2026-12-04.md) bazı benzer olayları ölçtü; tanımlar burada birebir aynı değilse sonuç devralınmaz. Yeni sıra/gap soruları ve kontroller ayrıca uygulanmalı.
2. **Nedensel domain:** C01–E07. Güncel motor sürümüyle geçmiş snapshot, olay kimliği, kapanış zamanı, mümkünse kayıtlı ham sonuçlarla eşleme; örneklem ve önek eşitliği doğrulanmalı. [Nedensel alarm incelemesi](../denetim/NEDENSEL_ALARM_KAPSAMASI_2026-11-27.md) ve [OB olay seçimi](../denetim/ALARM_OLAY_SECIMI_OB_2026-11-27.md) başlangıçtır; eski OB tanımı yeni tanımla birleştirilmez.
3. **Piyasa, teslim, KAP ve AI:** F01–F08. Tarihsel evren ve sektör üyeliği, teslim kayıtları ve tarihli KAP/haber arşivinin uygunluğu öncelikle incelenmeli. Veri yoksa sonuç **koşulmadı** kalır. AI değerlendirmesi fiyat replay'inden ayrıdır.

[Replay ana derlemesi](REPLAY_ANA_DERLEMESI.md) eski türetilmiş 2h/4h sonuçların ve Stabil çalışmalarının zaman dilimi sınırlarını açıklar. [Eski domain alarm raporu](DOMAIN_ALARM_REPLAY.md) negatif BOS yön etiketleri, gelecekteki bölge kullanımı ve prefix kararlılığı hakkında yöntem uyarısı taşır; eski yönlü başarı oranları yeniden ölçülmeden bu setin kanıtı sayılmaz. **1h'de FVG üretilmez.**

## Her sonuç için rapor kartı

- **Soru ve sürüm:** sabit hipotez, eşikler, motor/veri sürümü, olay zamanı.
- **Örneklem:** sembol, hafta, bağımsız epizot, yön, TF; olaylı ve olaysız haftalar, sansür ve veri dışlamaları.
- **Karar anındaki mesaj:** yalnız geçmiş kanıt; olayın oluşmadığı durumlarda mesaj yok.
- **Sonraki beş seans:** ortak metrikler ve soruya özel metrikler; risk ve belirsizlik dahil.
- **Kontrol:** aynı hafta/uygun evren ve sorunun karşı grubu; seçilenler tabana dahil mi açık.
- **Yorum ve sınır:** önceden incelenmiş veri, çoklu test, korelasyon, piyasa koşulları, veri kaynağı ve kurumsal işlemler.
- **Durum:** `TASLAK`, `VERİ YETERSİZ`, `KOŞULDU — KEŞİF`, `YENİ DÖNEM GÖLGEDE` gibi açık etiket. Yeterli kanıt olmadan “başarılı strateji” veya canlı yayın iddiası yok.
