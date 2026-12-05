# Hafta sonu replay — ilk nedensel domain ve beş seans koşusu

**Durum: araştırma koşusu; 47 sorunun tamamı değil.** 48 hissenin mevcut native domain motorlarından geçen adaylarını ve ayrıca güncel OB tepki tanımını, hafta sonuna kadar görülmüş günlük kayıtlardan topladık. Bu rapor bir yatırım, Telegram teslimi veya nedensellik kanıtı değildir.

## Ne çalıştı?

- Native domain aday replay: **48 hisse × 4 TF = 192 seri**, mevcut `causal-alarm-channels-v2`, her seride en fazla 480 kapanmış bar; 192/192 test edilen geçmiş önek eşitliği, 0 domain hatası. Önek testi seçili bir kesit içindir; tüm olası kesitleri ve canlı pariteyi ispatlamaz.
- Güncel OB çalışması aynı ham aday tabanıyla yeniden koşuldu: **192/192 önek kontrolü** ve bağımsız olay tanımı/üretim yardımcısı karşılaştırması. Önceki v2 tabanının **eski OB fiyat-içi** koşulunu güncel OB diye kullanmadık. Mevcut üretim yardımcı kontrolü bu gözlenen barlar içindir, gerçek bildirim teslimi değildir.
- Yeni `research.hafta_sonu_domain_kopru`: yalnız **native günlük (1d)** adaylar ve güncel OB olayları; son beş tamamlanmış seans, cuma/tatil haftasının son işlem günü karar; sonraki beş işlem seansı. Eski 12 barlık `outcome_12` kullanılmaz. Günlük veri motor etiketi UTC açılış tarihinden, kodun kapanış kuralıyla İstanbul karar seansına çevrilir.
- 14 Mart 2025–13 Kasım 2026, **88 karar haftası / 4.135 sembol-hafta**, 4.085 ölçülebilir, 50 sansür; son haftada 47 sonuç eksik. 89 sembol-hafta geçmiş kalite filtresinde dışlandı. En az 61 kesintisiz beklenen günlük seans, geçerli OHLCV ve sıfır olmayan günlük hacim şartı; geçmişindeki %30 üstü kapanış sıçraması şüpheli olduğundan reddedilir. Bu filtre tüm kurumsal işlemleri yakalamaz.
- Günlük BOS/CHoCH satırı son iki barda teyitli/aktif adayın **görünürlüğüdür**; bu, son beş günde ilk kez oluşan yeni olay veya günlük Telegram teslimi anlamına gelmez. FVG için yalnız `reaksiyon` gerekçesi; OB için temas + dışarı geri kapanış gerekçesi incelendi. Bu kayıtlar tam zone yaşam döngüsü/ilk temas sorularını yanıtlamaz.
- Girdi arşivi bugünkü aktif hisse listesidir: tarihsel evren ve şirket işlemleri kesin doğrulanmamış, sonuçlar daha önce incelenen dönemden gelir; bağımsız holdout değildir. Motorun sabit başlangıçlı 480 barlık geçmişi canlı kayan pencere veya tüm geçmiş paritesi değildir.

## 09.30 ilk saatlik mum — arşivde ne görülüyor?

Senin sağlayıcı kaynaklı olabileceği notunu dikkate alarak **mum üretmeden veya sıfır hacmi düzeltmeden** saydık. Native 1h ile kapanmış 1d ortak, BIST işlem seanslarında ve saatlik serinin ilk/son kısmi sınır günleri hariç: **17.424 sembol-seans** içinde 09.30 etiketli saatlik mum **16.558 kez sıfır hacimli**, **817 kez pozitif hacimli**, **49 kez etiketi yok**. Bu sayım sebebi veya gerçek işlem hacmini kanıtlamaz; bazı eksiklikler başka veri/oturum koşullarından da kaynaklanabilir.

Bu nedenle 1h ilk mumdaki sıfırı “hacim kurudu” veya piyasa işlemi yok diye etiketlemedik. Hacim temelli saatlik hafta sonu soruları için ayrıca kapsama/sağlayıcı kuralı ve şüpheli verinin dışlanması gerekir. Bu ilk domain/5 seans köprüsü **1d** olduğundan 1h hacmi kararlara katılmaz. Ham 1d sıfır hacim de geçmiş kalite filtresinde otomatik dışlanır.

## İlk karşılaştırma — olaylı ve olaysız sembol/haftalar

Olay = son beş günlük barın en az birinde ilgili aday/tepki görülmesi; bir sembol/haftada bir kez sayılır. **Olay yok** için aynı haftada veri kalitesini geçen, ilgili işareti olmayan diğer hisseler kullanılır. Karar katmanında tüm uygun semboller, sıfır olaylı haftalar dahil tutulur. Δ = her iki grupta ölçülebilir örneği bulunan haftalarda olaylı grubun ortalama 5. seans kapanış getirisi − olaysız grubun ortalaması; sonra haftalara eşit ağırlık verilir. Fiyat getirisi, portföy getirisi veya strateji kârlılığı değildir. Yüzdelerde yönsüz +1/−1 ATR ilk temas, aynı mum/hiçbiri dahil tüm geçerli olay paydasınadır.

| İşaret (1d) | Ölçülebilir olay / sansür | Olaylı hafta | Medyan 5. seans kapanışı | İlk yukarı / aşağı | Aynı hafta olaylı − olaysız |
|---|---:|---:|---:|---:|---:|
| bos_yukari | 509 / 3 | 79 | %-0.20 | %47.9 / %42.0 | +0.18 puan (79 hafta) |
| bos_asagi | 555 / 1 | 74 | %+0.88 | %50.1 / %36.2 | +0.11 puan (74 hafta) |
| choch_yukari | 243 / 10 | 63 | %-0.75 | %38.3 / %50.2 | -0.70 puan (63 hafta) |
| choch_asagi | 256 / 0 | 62 | %+0.28 | %50.0 / %34.8 | -0.73 puan (62 hafta) |
| fvg_boga_reaksiyon | 431 / 17 | 84 | %-0.48 | %42.9 / %44.3 | -0.16 puan (84 hafta) |
| fvg_ayi_reaksiyon | 409 / 3 | 83 | %+0.23 | %46.5 / %35.9 | +0.20 puan (83 hafta) |
| ob_boga_tepki | 773 / 4 | 85 | %+0.08 | %45.4 / %38.9 | +0.10 puan (85 hafta) |
| ob_ayi_tepki | 781 / 13 | 86 | %+0.20 | %46.1 / %41.7 | +0.21 puan (86 hafta) |

Bu karşılaştırmalar yeni kör test, nedensel etki veya istatistiksel üstünlük değildir. Aynı sembol haftalarca ve birden fazla işarette tekrar edebilir; çoklu soru, bağımlılık, piyasa ve geçmiş evren yanlılığı vardır. Olaylı ve olaysız gruplar risk ve önceki trend bakımından eşleştirilmedi. İlk yukarı/aşağı, olayın yönüne göre “başarılı/başarısız” değildir. Yönsüz, çelişen ve diğer kanal adayları yanlış biçimde aynı yön sayılmaz.

## Örnek hafta sonu — karar ve sonrasını ayrı tutalım

**6 Kasım 2026 karar anı, AKBNK:** Son beş seanstaki günlük aday kayıtlarında **2 Kasım kapanışında aşağı BOS gerekçesi görünmüş**; 6 Kasım kapanışı yaklaşık **68,65**. Bu, aktif/teyitli aday görünürlüğünü anlatır; canlıya mesaj gönderildiği veya yeni bir kırılımın mutlaka o gün başladığı anlamına gelmez.

> “AKBNK’de son beş seansta aşağı yönlü piyasa yapısı adayı görüldü. Bu geçmiş bir gözlem; sonraki yön kesin değil.”

**Sonraki beş seans, yalnız araştırma değerlendirmesi:** ilk ±1 ATR teması yukarı; beşinci seans kapanışı karar kapanışından **+%1,89**. Tek örnek, kurumsal işlem doğrulaması ve işlem maliyeti olmadan alınıp satılabilir getiri sayılmaz.

## Bilinçli olarak henüz cevaplanmayan sorular

- Tüm **47 soru tamamlanmadı**: Stabil çizgi geçmişi, OB/FVG ilk/tekrar temas ve zone kimliği, gerçek kırılım/retest yaşam döngüsü, saat içi sıralı olaylar ve formasyon geçişleri için uygun adapter/epizot kontrolleri hâlâ gerekli.
- Son beş günde gerçekleşen yeni BOS/CHoCH olay zamanını, aday görünürlüğünden kesin biçimde ayıracak olay kimliği bu köprüde yok. D06 burada ancak aday görünürlüğü olarak yaklaşık incelenir; D07 ve diğer sıralama sorularının cevabı değildir.
- Tarihsel gerçek teslim, güvenilir KAP/haber, sektör ve evren üyeliği ile AI değerlendirmesi bu koşunun girdisi değil. Cevap/mesaj uydurulmaz. Sıfır hacimli 1h açılışlar ve eksik seanslar için ayrı kapsam incelemesi olmadan hacim temelli yorum yayımlanmaz.
- Açık veya kapalı mum sayısı gözlenen tüm intraday boşlukların kalite kontrolü değildir. Bugünkü OHLCV dosyalarının geçmişte aynı haliyle mevcut olduğu veya şirket işlemlerinin tam düzeltildiği doğrulanmadı.

## Dosyalar, doğrulama ve tekrar

- [Karar ve yalnız o anda bilinen kanıtlar](hafta_sonu_domain_ilk_kosu/kararlar.csv); [ayrı gelecek sonuçları](hafta_sonu_domain_ilk_kosu/sonuclar.csv); [koşu manifesti](hafta_sonu_domain_ilk_kosu/manifest.json); [09.30 sayımı](hafta_sonu_domain_ilk_kosu/hacim_0930.json).
- [Domain özet/hash kanıtı](hafta_sonu_domain_ilk_kosu/domain_ozet.json) ve [OB özet/hash kanıtı](hafta_sonu_domain_ilk_kosu/ob_ozet.json). Büyük ham JSONL dosyaları `var/hafta_sonu_domain_48/` ve `var/hafta_sonu_ob_48/` altındadır, Git dışındadır ve kalıcı olacağı garanti edilmez. Önceki özetlerdeki olay sayıları bu günlük sembol/hafta sonuçlarıyla toplanmaz.
- Motor ve OB tabanı hazırken: `python -m research.hafta_sonu_domain_kopru --baseline var/hafta_sonu_domain_48 --ob var/hafta_sonu_ob_48 --output var/YENI_BOS_DIZIN`. Girdi hash/önek kontrolleri başarısızsa durur; eski veya yarım çıktıyla karıştırılmaz. Kod ve arşiv değişmişse yeniden çalıştırılması gerekir.
- `test_hafta_sonu_hacim_kontrol.py`, `test_hafta_sonu_domain_kopru.py`, `test_hafta_sonu_hazirlik.py`, `test_hafta_sonu_olay_replay.py`, `test_hafta_sonu_replay.py`, `test_causal_alarm_replay.py`, `test_ob_alarm_events.py`: **70 geçti**; ilgili Ruff ve `git diff --check` temiz. Gelecek veri değişince önceki kararın değişmemesi, sonuç sansürü ve kanıttan eski OB/gelecek alanlarının çıkarılması test edildi. Canlıya dağıtım ve Telegram/AI isteği yapılmadı.
