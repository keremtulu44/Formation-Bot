# Stabil okları: arşiv replay araştırması

**Amaç:** Stabil grafiğinde yukarı ok görünüp beklendiği gibi yükseliş tepkisi vermeyen örnekleri incelemek; sinyal anındaki hacim, önündeki bearish OB/FVG ve yapı bağlamlarını karşılaştırmak. Bu rapor **yatırım tavsiyesi, işlem stratejisi testi veya nedensellik kanıtı değildir**.

## Ok kuralı ve nasıl okunmalı?

İstenen davranış uygulandı: destek dikey kabul edildiğinde fiyatın destek üzerine çıkma denemesi `▲` yerine `▼` ile işaretlenir. `▼` bir **yapısal tersine dönüş/deneme uyarısıdır**; sonraki mumların mutlaka düşeceğini veya satış yapılması gerektiğini söylemez. Ana Stabil matematiği (`domain_engines/05_stabil.txt`) değiştirilmedi. Uygulama ve sınırları: dikey uyarı tasarımı.

Dikeylik, kullanıcının elle doğruladığı bir çizim etiketi değil, yerel bir **proxy**: yukarı basamaktan sonraki native pivot aralığı (varsayılan 8 günlük bar), aşağı basamak günleri/aşağıda kalış ve grafikte saptanan seviye değişimi gibi kurallara dayanır. Son yukarı basamağı izleyen aralıkta rejim `BREACHED_FIXED_SUPPORT` olsa dahi `▲` sızdırılmaz. Bu yaklaşım göze yatay görünen bazı parçaları da kapsayabilir; tüm görsellerde birebir eşdeğerlik doğrulanmış değildir. `NEWLY_FLATTENED_AFTER_RISE` üzerinde `upward_rebase_momentum` adı tek başına çizginin hâlâ dik olduğunu kanıtlamaz.

## Yöntem ve veri kalitesi

- Evren, yerel `backfill_data/` arşivinde seçilmiş hisseler; 4 saatlik mumlar 1 saatlik veriden BIST seansına hizalı üretilir. Bu, tüm BIST'in temsilî örneklemi değildir. Bağımsız borsa takvimi üzerinden **eksik seans taraması yapılmamıştır**: "8 bar" sonraki 8 *mevcut* bara karşılık gelir, sabit 32 saat demek değildir.
- Önemli düzeltme: manifest, son arşiv indirmelerinin bir kısmında o günün 4s/günlük mum kapanışından önce alınmış olduğunu gösteriyor. Her sembol ve kaynak zaman dilimi için manifestteki indirme bitişinden kayıtlı indirme süresi ve 1 saniye çıkarılır; planlanan kapanışı bu sınırdan sonra olan mumlar dışlanır. Manifest zamanı/süresi yok veya güvenilmezse sembol hata olarak raporlanır. Bu sınır, veri sağlayıcısının iç saatini veya aradaki eksik seansları bağımsız doğrulamaz.
- Günlük Stabil destek/geçişleri ve 4s davranış her olay kapanışında nedensel hesaplanır. `▲` adayları, yeni kuralın bastırdığı önceki `▲` adayları ve diğer `▼` uyarıları ayrı sınıflardır; farklı sınıfların sonuçları eşdeğer kontrol grupları değildir. Toplu `▲` sayısı davranış motorunun grafik-ok adaylarıdır: her olay için gerçek görünür kadraj/render ayrı ayrı taranmadı; çizim filtresi veya kadraj dışı konum nedeniyle ekranda görünmeyenler olabilir. Aşağıdaki seçili örnekler ayrıca çizilerek kontrol edildi.
- Ölçüm noktası sinyal mumunun **kapanışı**. ATR14, o andaki Wilder 4s ATR'sidir. Gelecekteki 4/8/16 mum yalnız sonuç sütunları için kullanılır. Önceden kodlanan zayıf tepki tanımı: sonraki **8 tam mevcut mumun** en yüksek fiyatı, sinyal kapanışından `0,5 × ATR` uzağa dahi çıkmamışsa `MFE < 0,5 ATR`. Eşik kârlılık olasılığı veya kullanıcının tüm "beklenen tepki" tanımlarının karşılığı değildir. Kapanış getirisi, MFE/MAE ve ±1 ATR ilk temas ayrı ölçülerdir.
- 8 bar dolmamışsa **sağdan sansür**; son 20 bar veya gelecek pencerede bozuk OHLCV/%30 üzeri kapanış sıçraması varsa ayrı geçersizlik durumu kullanılır. Böyle olaylar başarısız sayılmaz. Aynı gelecek mumda hem +1 hem −1 ATR görülürse sıra bilinmez, **aynı-bar belirsiz** sayılır. Zaman içi boşlukları bu kaba kalite kontrolünün kapsadığı varsayılmamalıdır.
- Arşiv yükleyicisi NaN veya pozitif olmayan bazı OHLC satırlarını replay kontrolünden önce ayıklar; başka veri kümelerinde kayıp satırlar pencereyi kısaltıp kalite bayrağında görünmeyebilir. Bu arşivin 174 hisseye ait 348 ham dosyasında 645.669 satır ayrıca tarandı: NaN/sonsuz veya pozitif olmayan OHLC, OHLC iç tutarsızlığı, negatif/sonsuz/eksik hacim ve geçersiz/tekrarlanan zaman **0**; **59.774 sıfır hacimli** ham satır var. Bu sayı yakalama sınırıyla dışlanan mumları da içerir. Sıfır hacim otomatik hata değildir; tarama eksik seans veya düzeltmeleri doğrulamaz.
- Bir olayın penceresi başka olaylarla ve aynı hissenin pencereleriyle örtüşebilir. Bu nedenle ham olay sayısı bağımsız işlem sayısı değildir; ek karşılaştırmada her hissede en az 8 bar ayrılmış ilk oklar ayrıca raporlanır. Tek başına bu filtre, farklı hisseler arasındaki piyasa ortaklığını gidermez.
- Düşük hacim ölçüsü olay mumunun pozitif hacmi / **önceki 20 bar içindeki** pozitif hacimlerin ortalamasıdır (en az 5 gözlem; olay hacmi sıfırsa bilinmeyen; düşük `<0,8`, orta `0,8–<1,2`, yüksek `≥1,2`). Grafik üzerindeki native RVOL formülü farklı olabilir; aynı değer olmak zorunda değildir. Seans sonu 4s kovası daha kısa olabilir: karma uzunluklardaki önceki barlara oran düşük görünerek hacim gruplarını çarpıtabilir. Kapanış saatine göre de karşılaştır; aynı-saat-normalize hacim henüz hesaplanmadı. Hacim motoru hazır değilse ayrıca `UNKNOWN` tutulur.
- OB bağlamı: olay kapanışı anında etkin/teyitli ve fiyatın üzerinde veya fiyatı kapsayan en yakın bearish OB'nin **kalan** bölgesi. FVG: native motorun seçtiği aktif bearish kalan bölge; `CANDIDATE` hariç. `NONE_AHEAD`, bütün olası FVG'ler kesinlikle yok demek değildir. `UNKNOWN`, yok diye sayılmaz. Mesafe olay anı 4s ATR ile normalize edilir; `≤1 ATR` yakın sayılır. MS dış yapı durumu, günlük ham Stabil ve 4s Stabil durumları da ayrı kaydedilir. OB puanı veya FVG kalite yüzdesi başarı olasılığı değildir.
- Tanımlar tam yeni koşudan önce koda kondu; ancak daha önce iki hisselik denemeler ve farklı, artık geçersiz dikey-kural sürümünün kısmi çıktıları görülmüştü. Bu çalışma kör biçimde ön-kayıtlı veya örneklem dışı doğrulama değildir.

## Toplu sonuçlar

174/174 hisse başarıyla işlendi, hata yok. 4s arşiv kapsamı 07.05.2025 13:30–19.10.2026 13:30 (+03); arşiv yakalama sınırıyla **174 kapanmamış 4s ve 174 kapanmamış günlük mum** dışlandı. Yerel koşu 6 Kasım 2026'da tamamlandı; dizindeki `2026_11_05` adı çalışmanın başladığı tarihtir.

- **4.775 olayın** 584'ü davranış motorunda kalan `▲`, 838'i bu politikayla `▼`'ye çevrilen eski `▲` adayı, 3.353'ü diğer dikey yukarı-deneme uyarısıdır. Bunlar farklı olay sınıflarıdır.
- 584 `▲` olayının **555'i** 8 bar için geçerli; 15'i önceki veri kalite koşulunda geçersiz, 14'ü sağdan sansürlüdür. Geçerli 555'in **138'i (%24,9)** belirlenen `MFE < 0,5 ATR` eşiğini karşılar. ±1 ATR yarışında 276 yukarı önce, 245 aşağı önce, 9 aynı-barda belirsiz ve 25 hiç temas etmedi. Sinyal başına ayrı bir işlem yapıldığı varsayılmamalıdır.
- **Düşük hacim tek başına açıklama vermedi:** düşükte 25/99 **%25,3**, yüksekte 83/337 **%24,6** zayıf tepki; betimsel fark **+0,6 yüzde puan**, 5.000 hisse-kümeli bootstrap %95 aralığı **−8,8…+10,3 puan**. Ayrık alt örnekte de düşük 21/89 **%23,6**, yüksek 72/295 **%24,4**. Bu aralık günler arası ortak şokları, seçim ve çoklu denemeleri düzeltmez; yokluk kanıtı değildir. Ayrıca 18:00 kapanışlı 52 geçerli okunun 44'ü düşük hacimli: kısa seans-sonu barlarının karma uzunluklu hacim tabanına etkisi önemli bir karıştırıcıdır.
- **Öndeki bölgeler:** yakın bearish OB'de 42/167 **%25,1**, 1 ATR'den uzak OB'de 83/321 **%25,9** zayıf tepki. Seçili yakın bearish FVG'de 25/83 **%30,1**, seçili FVG önde yokken 83/343 **%24,2**. Bu ham farklar hisse/zaman/hacim için ayarlanmadı; seçili FVG bütün boşlukları temsil etmez. Her iki domain bakımından 56 olay `UNKNOWN`; yok diye sınıflandırılmadı. Dış MS bearish 70/265 **%26,4**, bullish 18/74 **%24,3**; bunlar da tek başına neden veya doğrulanmış filtre değildir.
- **Uyarının yön garantisi yok:** bastırılmış eski `▲` adaylarının 803 geçerli olayında +1 ATR önce **%53,4**, −1 ATR önce **%39,4**; zayıf yukarı MFE **%20,5**. Bunlar kalan `▲` olaylarından farklı bir seçimdir; karşılaştırma politikanın etkisini ölçmez. Bu ölçüm, `▼` işaretini otomatik düşüş tahmini gibi okumayı desteklemiyor.

Tüm sınıflar, saat × hacim, OB/FVG, dış yapı, Stabil bağlamları, 4/8/16 bar ve ayrık örnek için paydalarıyla tablolar: **[toplu bulgular](toplu_bulgular.md)**. Eksik seanslar, örtüşme, seçim yanlılığı ve grafik/render farkları aşağıdaki yöntem uyarılarıyla birlikte değerlendirilmelidir.

## Olay anı ve sonrasını gösteren gerçek örnekler

Grafik çiftlerinde analiz ve alanlar **olay anında dondurulmuştur**. Sonuç karesindeki kesikli çizginin sağında sonradan açılan 8 mum vardır; sonuç için analiz motorları gelecekle tekrar çalıştırılmaz. Eğitim çiziminde tarihler gizli olduğundan kesin zamanlar aşağıda yazılıdır. Grafikler, normal grafik/yerel arşiv yolundan üretilmiştir.

1. **AKFGY — 05.03.2026 13:30 (+03), `▲ close_reclaim`.** Kapanış 2,90; destek 2,89; olay ATR'si 0,0729. Önceki pozitif 20 bara göre hacim **0,40×**; kalan bearish OB 2,91–3,00 ve uzaklığı **0,14 ATR**; seçili bearish FVG önde yok; dış MS bearish. Sonraki 8 barda MFE **0,00 ATR**, MAE **2,61 ATR**, son kapanış **−1,65 ATR**; −1 ATR önce görüldü. Düşük hacim ve OB beraber mevcut, fakat bu tek örnek hangisinin neden olduğunu kanıtlamaz. Olay (tarihsel PNG kaldırıldı; Git `a6c0ebe`) · 8 bar sonra (tarihsel PNG kaldırıldı; Git `a6c0ebe`).
2. **ALFAS — 08.01.2026 17:30 (+03), `▲ close_reclaim`.** Kapanış 40,72; destek 40,14; ATR 0,485. Hacim **2,27×** ile yüksek: zayıf tepki sadece düşük hacimle açıklanamaz. Kalan bearish OB 41,12–41,72 (**0,82 ATR**), seçili aktif bearish FVG 41,00–41,12 (**0,58 ATR**); dış MS aşağı geçiş durumunda. Sonraki 8 barda MFE **0,29 ATR**, MAE **1,36 ATR**, kapanış **−0,74 ATR**, −1 ATR önce. FVG `quality=100` bir motor skoru, %100 başarı olasılığı değildir. Olay (tarihsel PNG kaldırıldı; Git `a6c0ebe`) · 8 bar sonra (tarihsel PNG kaldırıldı; Git `a6c0ebe`).
3. **AEFES — 17.07.2025 17:30 (+03), `▼ intrabar_sweep_reclaim`.** Yakın geçmişteki yukarı basamağa rağmen rejim `BREACHED_FIXED_SUPPORT` olduğu için eski filtrede `▲` kaçabiliyordu; şimdi `▼`. Kapanış 15,20, ATR 0,3035; en yakın kalan bearish OB **0,16 ATR**; hacim oranı 1,66× ama native hacim motoru **hazır değil** (`UNKNOWN`). Sonraki 8 barda önce −1 ATR görülse de kapanış **+1,68 ATR**, MFE **2,17 ATR**. Bu karşı örnek `▼` uyarısının düşüş garantisi olmadığını gösterir. Olay (tarihsel PNG kaldırıldı; Git `a6c0ebe`) · 8 bar sonra (tarihsel PNG kaldırıldı; Git `a6c0ebe`).

Bu örnekler açıklama için seçilmiştir; rasgele örnek veya performans kanıtı değildir.

## Daha önce kayıtlı replay'lerle ilişki

[48-soru kayıtları](../stabil_100_sonuclar/STABIL_DAVRANIS_48_MANIFEST.json) 100 hisse, 107.441 4s checkpoint, 10.417 ilk görülen destek olayı, 48 soru ve 642 sonuç satırı içeriyor; `user_confirmed_regime=false`. Aynı arşivde önceki konuşmadan aktarılan farklı sayımlar var; dosyalar birleştirilmiş tek bir çalışma değildir (hatların açıklaması). Önceki manifest tam native ara durumu, kaynak hashlerini ve kesin veri kesitini taşımıyor; olay düzeyinde neden bulmak mümkün değil.

Önceki F01'de 8 bar ve **günlük ATR** ölçeğinde `HORIZONTAL_AFTER_DROP` n=10.693 için medyan −0,099 ATR, +1 ATR ilk %35,70 / −1 ATR ilk %29,97; `STEPPING_DOWN` n=3.404 için medyan +0,024 ATR, sırasıyla %38,40 / %25,59. G06'da zayıf/olmayan alıcı kanıtı n=3.399 için +1 ATR ilk %28,86, kanıtı olan n=542 için %42,07 idi. Bunlar farklı seçim ve hazır-olma koşullu **gözlemsel** eski kesitlerdir; bu raporun 4s ATR'li `▲` evreniyle ve yeni dikey uyarı politikasıyla doğrudan karşılaştırılıp başarı artışı diye sunulamaz. Diğer kayıtlı live-systematic çalışmada 53'ün 50'si arşivde, 284 reclaim sinyali vardır; o da farklı bir popülasyon/metriktir.

## Sonraki araştırma soruları

1. Hisse, kapanış saati/seans kovası ve piyasa rejimine göre tabakalandırınca düşük/orta/yüksek hacim farkı ve belirsizlik aralığı korunuyor mu? Hisse-kümeli bootstrap veya hisse/gün bazında bloklama kullan.
2. Yalnız yakın OB, yalnız yakın seçili FVG, ikisi birden ve hiçbiri grupları, hacim ve dış MS düzeyi sabitken nasıl ayrışıyor? `UNKNOWN` ayrı kalsın.
3. OB/FVG kalan bölgesinin **mesafesi, kalınlığı, dolumu, yaşı** ile 0,5/1/2 ATR MFE ve ilk temas arasında tekdüze ilişki var mı? Native skorların kalibrasyonu ayrıca ölçülsün.
4. Yatay geri alım, `NEWLY_FLATTENED_AFTER_RISE` momentumu ve farklı `▼` alt türleri için sonraki **hem yukarı hem aşağı** uç hareket/önce-sonra sırası nedir? AEFES gibi uyarı sonrası güçlü yükselişler ne kadar sık?
5. Yalnız ilk bağımsız ok, en az 16 bar ayrılmış ok ve tüm örtüşen olaylarla sonuçlar ne kadar duyarlı? Aynı gün/piyasa korelasyonuna karşı sembol ve tarih kümeleme eklenebilir mi?
6. `H4_BUYERS_EMERGING`, satış zayıflaması, günlük yapı kırılması ve dış yapı geçişleri hacim/engellerin üzerine ek bilgi taşıyor mu; hazır olmayan domainler ne oranda?
7. İlk +1/−1 ATR yarışında aynı-bar belirsizleri 1 saatlik verilerle çözülebiliyor mu? 1 saat içinde iki eşiğe temas için yine belirsizlik kalacağı önceden kabul edilmeli.
8. Sonraki 4/8/16 mevcut bar, farklı ATR periyotları, 0,5 ATR eşiği ve düşük-hacim sınırları değiştirilince bulgular dayanıklı mı? Çoklu karşılaştırma ve seçime bağlı iyimserliği ölç.
9. Dikeylik için bağımsız, zaman damgalı kullanıcı görsel etiketleri ile bu muhafazakâr proxy'nin yanlış pozitif/negatifleri nedir? Etiketleme yapılmadan grafikte tam eşitlik veya doğrulanmış rejim deneme.
10. Son arşiv indirilmeden **önce** kapanmışlık, eksik yarım seans/tatil, temettü/split ve fiyat düzeltmeleri sağlayıcı ve borsa kaynaklarıyla doğrulanınca hangi olaylar değişiyor?
11. Arşivin eğitim/araştırma dönemi dışında, ileri tarihli tamamen ayrı hisseler/zaman aralığında aynı ölçümler tekrarlanıyor mu? İşlem maliyeti, kayma, işlem yapılabilirlik ve gerçek bildirim zamanı olmadan canlı getiri iddiası kurma.
12. Belirsiz Telegram teslimlerinde tüm-albüm tekrarının yinelenme sıklığı canlı test ortamında ne? Exactly-once yok; canlı outbox sonradan tüm albümü yeniden deneyebilir.

## Dosyalar ve yeniden üretim

- `veri_kalite.json`: seçili ham dosyalar için sayısal OHLC/hacim/zaman kalite taraması.
- `summary.json`: koşu sürümü, kod/veri SHA256'ları, seçilen/başarılı/hatalı semboller, arşiv yakalama sınırları ve grup özetleri.
- `events.csv.gz`: tüm ok/uyarı olayları, bilinen anlık bağlam ve 4/8/16 bar sonuç durumları. SHA256: `fa486de1e0d03868f7cd6539e836eaf86e3e742d7b425d1dc06a86e8d7310be7`. `zayif_oklar.csv`: geçerli 8-barlık zayıf `▲` adaylarının okunabilir alt kümesi (138 satır).
- Manifestteki kaynak ve girdi hashleri çalışma ağacına karşı doğrulandı. Aynı checkpoint'lerden 174 sembolü yeniden dışa aktarmak olay dosyasını bayt-bayt aynı üretti; bu **bağımsız yeniden hesaplama değildir**. Üç grafik çifti de yeniden üretilip saklanan PNG'lerle bayt-bayt eşleşti.
- `../../gorseller/stabil_ok_replay_2026_11_05/ornekler/`: yukarıdaki çizimler; `ornekler.json` olay zamanları.
- `python -m research.stabil_arrow_context_replay --workers 2` (isteğe bağlı `--archive`, `--cache`, `--output`, `--symbol`). Atomik sembol checkpoint'leri varsayılan olarak kullanıcının ev dizinindedir; kaynak, manifest veya ilgili ham veri hash'i değişirse tekrar hesaplanır.
- `python -m research.stabil_arrow_quality` ham 1s/1g dosyalarının sayı ve zaman tutarlılığı raporunu üretir.
- `python -m research.stabil_arrow_report` ham sonuçlardan okunabilir zayıf-ok CSV'sini ve toplu karşılaştırmaları yeniden üretir; sembol-kümeli bootstrap tanımlanan gözlemsel fark içindir.
- `python -m research.stabil_arrow_examples` örnek çizimleri üretir; örnek olayın işaretinin beklenen `▲`/`▼` olduğunu kontrol eder.

Yerel koşu Python 3.11.2, pandas 2.2.2, numpy 1.26.4, exchange-calendars 4.13.2, pytz 2024.1, matplotlib 3.11.2 ve tzdata 2026.6 üzerindedir; deponun hedefi Python 3.12'dir. Canlı Yahoo/Telegram/Supabase ile uçtan uca teslim ve üretim performansı bu tarihsel çevrimle doğrulanmış değildir.
