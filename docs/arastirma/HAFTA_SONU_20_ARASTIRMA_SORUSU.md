# Hafta sonu için 20 araştırma yöntemi — aday soru seti

**Amaç:** Son beş tamamlanmış BIST işlem seansında belirli bir olay yaşandıysa, hafta sonunda nasıl bir kısa ve doğru mesaj üretilebilirdi; sonrasındaki beş işlem seansında ne gözlendi? Olayın geleceği etkilediği veya tahmin ettiği peşinen varsayılmaz.

Bu bir **öneri setidir**: aşağıdaki 20 sorunun yeni hafta sonu replay'i bu belgede henüz çalıştırılmadı. Bazı fikirler mevcut domain araştırmalarından, bazıları günlük veri pilotundan yararlanır. Önceki kayıtlar farklı çapa ve ufuklar kullandığından onların sonuçları doğrudan bu soruların cevabı değildir.

## A. Stabil destek ve direnç

1. **Destek geri alımı:** Son beş seansta fiyat, olaydan önce bilinen Stabil desteğinin altında kapanıp daha sonra tekrar üzerine çıktıysa sonraki beş seansta ne oldu? Üzerinde kalma, yeniden altına kapanma, yukarı/aşağı ATR bariyerleri. **Kontrol:** Desteğe yaklaşıp geri alım yapmayan ve aynı dönemde uygun diğer semboller. Çizginin fiyat yükselmeden aşağı kayması geri alım sayılmaz.
2. **Destek kaçıncı kez test edildi?** Son beş seansta önceden bilinen Stabil desteğine ilk, ikinci veya sonraki bağımsız temas gerçekleştiyse sonraki yol değişiyor mu? **Kontrol:** Aynı yaş/mesafe aralığında temas sayılarına göre karşılaştırma. Önce temas epizodu ve birbirinden ayrılması tanımlanmalı; aynı temasın her mumu ayrı fırsat sayılmaz.
3. **Eski destek yeniden direnç oldu mu?** Son beş seansta bilinen destek kaybedildi ve fiyat seviyeyi alttan test edip altında kapandıysa sonraki beş seansta eski seviye geri alındı mı? **Kontrol:** Destek kaybından sonra alttan test etmeyenler; seviye olaydan önce dondurulur.
4. **Çizgi mi hareket etti, fiyat mı?** Son beş seansta fiyat çizgi üstüne geçtiğinde çizgi aşağı kaymış mıydı, yoksa fiyat sabit/artan çizgiyi gerçekten yukarı mı aştı? **Kontrol:** Mesafe ve öncesindeki trend benzerken iki olay türü. Çizgi değişimi fiyat kırılımı diye sunulmaz.

## B. Order Block (OB)

5. **OB’ye temas ve geri kapanış:** Son beş seansta önceden aktif boğa/ayı OB bandına temas edip ilgili yönde bandın dışına kapanan mum var mıydı? Sonraki hafta bölge tekrar test edildi mi, geçersizleşti mi? **Kontrol:** Temas edip bölge dışında kapanmayanlar; yönleri ayrı incelenir. Bölge olay öncesi snapshot'tan alınmalı.
6. **İlk temas mı tekrar temas mı?** Son beş seansta aynı OB'ye ilk bağımsız temasla ikinci/sonraki temas sonrası hareket ve geçersizleşme farklı mıydı? **Kontrol:** Benzer bölge yaşı ve genişliğinde temas grupları; bölge kimliği ve eski temaslar nedensel tutulmalı.
7. **OB + yapı uyumu/çelişkisi:** OB geri kapanışı ile aynı anda o zamana kadar teyit edilmiş Market Structure yönü uyumlu veya çelişkiliyse sonraki hafta ne oldu? **Kontrol:** Benzer OB tepkisi olup yapı yönü bilinmeyenler ve uyumsuzlar. Daha sonra oluşan yapı geriye taşınmaz.

## C. FVG ve piyasa yapısı

8. **Taze FVG’ye ilk ziyaret:** Son beş seansta daha önce oluşmuş ve geçerli bir FVG'ye ilk temas olduysa sonraki hafta bölge dolduruldu mu, yeniden test edildi mi? **Kontrol:** Benzer yaştaki henüz ziyaret edilmemiş FVG'ler. Oluşum ve temas ayrı olaylardır.
9. **FVG yüzeysel mi, derin mi kullanıldı?** Son beş seansta FVG'ye temas derinliği düşük/yüksek olduğunda kalan bölge ve sonraki fiyat davranışı farklı mı? **Kontrol:** Yön, zaman dilimi ve bölge büyüklüğü benzer FVG'ler; dolum derinliği yalnız o ana kadar ölçülür.
10. **BOS/CHoCH sonrası kapanış:** Son beş seansta kapanmış ve teyit edilmiş yukarı/aşağı yapı değişimi varsa takip eden beş seansta yeni seviye korunuyor mu, geri geçiliyor mu? **Kontrol:** Benzer oynaklıkta yapı sinyali olmayan dönemler; BOS ve CHoCH, yukarı ve aşağı ayrı analiz edilir.
11. **Yapı değişimi ardından hızlı geri alma:** Son beş seansta teyitli yapı kırılımından sonra fiyat aynı beş seans içinde kırılan seviyeyi ters yönde geri aldıysa sonraki hafta ne oldu? **Kontrol:** Aynı yön ve seviyeyi geri almayan kırılımlar. Seviye ve teyit zamanı olay anında sabit olmalı.

## D. Formasyon yaşam döngüsü

12. **Yeni aday mı teyit mi?** Son beş seansta gerçek formasyon motoru kırılım adayı veya teyit ürettiğinde sonraki hafta seviyenin korunma, geri dönüş ve ATR uzanım dağılımı farklı mı? **Kontrol:** Aynı tür/yön ve uygunluk koşullarıyla aday ve teyit grupları; aday→teyit bağımlılığı ayrıca raporlanır.
13. **Başarısız kırılım hikâyesi:** Son beş seansta motor `BASARISIZ_KIRILIM` durumuna geçtiyse, sonraki hafta fiyat kırılım seviyesini yeniden test etti mi? **Kontrol:** Aynı dönemde teyitli kalmış kırılımlar; aynı formasyonun tekrarları tek epizot olarak tutulur.
14. **Retest başarılı mı beklemede mi?** Son beş seansta motor `RETEST_BASARILI` veya `RETEST_BEKLENIYOR` ürettiğinde sonraki beş seansta sınırlar nasıl test edildi? **Kontrol:** Aynı formasyon türü, yönü ve zaman diliminde karşılaştırma; gerçekleşmemiş retest başarı sayılmaz.
15. **Olgunlaşan formasyon:** Son beş seansta formasyon olgunlaşırken daralan aralık veya azalan hacim de varsa sonraki hafta teyit/bozulma/hiçbir olay oranları nasıl? **Kontrol:** Aynı formasyon olgunlaşma durumu olup ek bağlamı olmayanlar. Eşikler koşmadan önce dondurulur.

## E. Birleşik bağlam, veri ve gerçek sonuç

16. **Bölge + son beş gün hacmi:** Önceden bilinen OB veya Stabil bölgesine temas sırasında son beş seansın ortalama hacmi önceki yirmi seansa göre yüksek/düşükse sonraki hafta ne oldu? **Kontrol:** Aynı bölge ve yönde, hacim grupları. Hacim yön teyidi değildir; native hacmin güvenilirliği doğrulanmalı.
17. **Çelişen kanallar:** Son beş seansta yukarı ve aşağı işaretli farklı domain olayları aynı sembolde oluştuysa sonraki haftanın iki yönlü uzanımı ve kapanışı nasıl? **Kontrol:** Aynı sayıda ama uyumlu kanallı olaylar ve belirsiz yönlüler. Bilinmeyen yön zorla yukarı/aşağı yapılmaz.
18. **Piyasa genişliği ve aday:** Son beş seansta aktif hisse evreninin çoğunluğu yükselirken/düşerken aynı domain olayı varsa sonraki hafta farklı mıydı? **Kontrol:** Aynı olayın zıt veya nötr genişlik rejimindeki sonuçları. Bugünkü evrenle tarihsel genişlik ölçülürse geriye dönük evren yanlılığı açıkça yazılmalı; tüm BIST denmemeli.
19. **Gerçek alarmın hafta sonu otopsisi:** Son beş seansta gerçekten teslim edilmiş alarm sonrası ne yaşandı; kapanışta devam ediyor mu, geçersiz mi? **Kontrol:** Aynı politika açısından seçilen ve bastırılan nedensel adaylar ayrı; gerçek teslim belgesi yoksa simülasyon gerçek gönderim diye sunulmaz. Makul negatif örnekler de gösterilir.
20. **Eksik veri / kararsızlık:** Son beş seansta veri boşluğu, eski mum veya sağlayıcı uyumsuzluğu varsa adayların sonucu ve kullanıcıya hangi uyarının gösterileceği nasıl değişiyor? **Kontrol:** Aynı yöntem ve koşullarda veri kalitesi yeterli gruplar. Eksik veriyle uydurma sinyal verilmez; kalite grupları nedensel olarak seçilir.

## Mevcut sonuçlarla bağlantı ve uyarılar

- [Nedensel alarm replay denetimi](../denetim/NEDENSEL_ALARM_KAPSAMASI_2026-11-27.md): 50 sembol × dört native TF; 200/200 prefix kontrolü. Ancak aday akışı tam canlı tarama/teslim paritesi değildir. Önceden incelenmiş veri bağımsız holdout değildir.
- [OB olay seçimi](../denetim/ALARM_OLAY_SECIMI_OB_2026-11-27.md): temas ve geri kapanış için olay öncesi bandın korunması kritik. Eski kapanış-bant içi sonucu ile yeni tepki tanımı birleştirilmemeli.
- [Replay ana derlemesi](REPLAY_ANA_DERLEMESI.md): bazı eski çalışmalar türetilmiş 2h/4h kullandı; Stabil çalışmalarında da 4h türetim sınırı var. FVG **1h üretilmiyor**. Her çalışmanın kendi sürümü, kapsadığı dönem ve kanıt durumu kontrol edilmeli.
- [Eski domain alarm raporu](DOMAIN_ALARM_REPLAY.md), yön etiketleri ve prefix kararlılığıyla ilgili açık yöntem uyarısı taşır: eski yönlü yüzdeler yeni iddialara doğrudan dayanak yapılmaz.
- [Önceki 16 günlük OHLCV olayı](HAFTA_SONU_16_OLAY_REPLAY_2026-12-04.md) çalıştırıldı; burada domain yöntemleri için **sonuç üretilmedi**. Aynı arşivi yeniden incelemek bağımsız ileri test değildir.

## Birlikte koşulacak replay sözleşmesi

1. **Çapa:** Hafta sonu öncesi son BIST seansı kapandıktan sonra, son beş tamamlanmış işlem seansında ortaya çıkan olaylar. Tatillerde son beş seans bir önceki takvim haftasına uzanabilir; ufuk sonraki **beş işlem seansıdır**.
2. **Snapshot:** Her domain olayının motor sürümü, zaman dilimi, oluşum/kapanış zamanı, yönü, önceki bölge/çizgi, geçerlilik ve veri kalitesi o anda kaydedilir. Gelecek sonuçlar ayrı katmandadır; geçmiş önek eşitliği ve geleceği değiştirme testleri şart.
3. **Sonuç ve kontrol:** Her soru olay sayısı, olaylı/olaysız hafta, aynı haftada uygun kontrol, sansür, ilk ±1 ATR (aynı mum belirsiz), beş seans kapanışı, iki yönlü risk ve epizot tekrarlarıyla değerlendirilir. Kontrol seçimi ve olay eşiği önceden sabitlenir; farklı soru ve TF oranları toplanmaz.
4. **Kalite:** OHLCV boşluğu, yarım mum, kurumsal işlemler, farklı kaynakların native 2h/4h ayrımı, saat dilimi, split ve tarihsel evren kontrol edilir. Eksik veriler başarısızlık değil sansürdür.
5. **Mesaj denemesi:** Aynı hafta/sembolün çakışan olayları tek kanıt paketine birleştirilir; AI yalnız zamanında bilinen bilgilerle kısa anlatır, haber yoksa haber uydurmaz. Haber/KAP zaman damgalı arşiv ve gerçek teslim defteri olmadan üretilmez.
6. **Sonuç kararı:** Çalıştırılmamış sorular sonuç gibi yazılmaz; çoklu deneme ve korelasyon açıklanır, tarihe göre ayrımlar ve gerçekten yeni dönemde gölge doğrulama yapılır. Hiçbir seri yalnız geçmiş yüzdeye göre canlı yayına alınmaz.
