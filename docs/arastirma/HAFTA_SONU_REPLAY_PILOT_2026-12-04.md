# Hafta sonu fikir laboratuvarı — ilk replay

**Durum: keşif amaçlı pilot, canlı yayın yok.** Kullanıcının isteği tek bir seri
seçmek yerine farklı yöntemleri aynı hafta sonlarında test etmek. Bu rapor bir
alış/satış önerisi, strateji getirisi veya AI kalitesi testi değildir.

## Eldeki çalışmalar ne söylüyor?

[Replay ana derlemesi](REPLAY_ANA_DERLEMESI.md), eski 2h/4h türetimli sonuçlarla
native sonuçların karıştırılmaması gerektiğini vurguluyor. [Nedensel alarm
incelemesi](../denetim/NEDENSEL_ALARM_KAPSAMASI_2026-11-27.md), az alarmın tek
başına kalite olmadığını, yön ve sansürün önemli olduğunu gösterdi. O çalışma
12 barlık alarm olaylarını ölçüyor; burada ise **hafta sonu seçimi ve sonraki
beş seans** ölçülüyor. Eski alarm yüzdeleri bu tabloya eklenemez. Bu pilot o
alarm replay'ini yeniden koşmuyor, onun nedensellik ve sansür yaklaşımını takip
eden daha basit, günlük OHLCV tabanlı karşılaştırma yapıyor.

## Veri ve yöntem

- `backfill_data/` native arşivinin **Yahoo günlük** serileri, bugünkü aktif
  listede bulunan **48 hisse**. Endeksler ve makro seriler hisse havuzuna
  alınmadı. Bugünkü evren geçmişte bilinmiyordu: sağkalım/evren yanlılığı var.
- 14 Şubat 2025–6 Kasım 2026 arası **91 hafta sonu**. Bu veri bugünün güncel
  piyasa raporu değildir. Her dosyanın son günü, kısmi mum riskiyle dışlanır;
  ayrıca kalan kümenin son günü de kullanılmaz.
- Haftanın takvimce son seansı kapandıktan sonra karar; tatilde cuma yerine
  son işlem günü. Önceki 61 beklenen seansın tümü mevcut, fiyat/hacim geçerli
  olmalı. Ham seride ardışık kapanışta %30 üstü değişim, doğrulanmamış ölçek
  kırılması ihtimaliyle dışlanır. Bu kurumsal işlem doğrulaması **değildir**;
  daha küçük bölünmeler, düzeltilmiş veri ve sağlayıcı hataları kalabilir.
- Her yöntem her hafta aynı uygun evrenden **en yüksek üç** sembolü seçer;
  eşitlikte sembol adı sıralanır. Gelecek verinin varlığı seçimden **sonra**
  kontrol edilir. 1.092 seçimden 1.091'i ölçülebilir; biri sansürlü.
  88 sembol/hafta geçmişi kalite kapısında reddedildi. Sonraki beş beklenen
  seans tam ve geçerli değilse sonuç sansürlü; toplam tabanda 3 sansür var.
- Referans cuma/son seans kapanışı; ATR, önceki kapanışla hesaplanan son 14
  gerçek aralığın basit ortalamasıdır, seçim anında sabitlenir. Bir sonraki
  **beş işlem seansı** boyunca ±1 ATR'ye en az bir kez ulaşma ve her iki tarafa
  ulaşma sayılır. Bu, fiyatın o seviyede işlem yapılabildiğini, hangisinin önce
  geldiğini veya kâr edildiğini göstermez. Fiyatın maksimum yukarı/aşağı
  uzanımı ve beşinci seans kapanışı da tutulur.
- Taban: aynı haftalardaki tüm uygun ve ölçülebilir hisseler, seçilenler dahil;
  4.277 sembol/hafta. Fiyat hareketleri ve hisseler korelasyonludur. Çoklu
  denemeler, istatistiksel belirsizlik, maliyet ve örneklem kayması nedeniyle
  yüzde farkları kanıtlanmış üstünlük olarak yorumlanamaz.

### Önceden sabitlenen dört mercek

| Seri adayı | Karar anında kullanılan basit seçim | Ne anlatabilir? |
|---|---|---|
| Sıkışmadan harekete | Son 5 seans yüksek/düşük aralığı / önceki 52 adet 5 seanslık aralık medyanı en düşük 3 | Yakın geçmişine göre daralan fiyat aralığı; yön tahmini değil |
| Hacim merceği | Son seans hacmi / önceki 20 seans ortalaması en yüksek 3 | Anormal işlem aktivitesi; sebebi veya olumlu yönü bilinmez |
| Eşik yakınında | Kapanışı önceki 20 seansın en yüksek fiyatına yüzde olarak en yakın 3 | Önceki tepe çevresinde iki yönlü senaryo; otomatik direnç tespiti değil |
| Göreli güç | Son 20 seans kapanış getirisi en yüksek 3 | Evrendeki diğerlerine göre güçlü geçmiş performans; devam garantisi değil |

Bunlar önceki araştırma fikirlerinden türetilmiş **yeni pilot ölçütleridir**;
mevcut formasyon, Stabil veya alarm motorunun birebir çıktısı değildir. Tüm
haftalarda hep 3 aday seçildiğinden düşük kalite haftalarında zoraki aday
olabilir. Her yöntemde farklı filtre ve sonuç birimi olabilir: tek puana indirgenmedi.

## İlk ölçüm

| Yöntem | Ölçülebilir seçim | En az bir yönde ≥1 ATR | İki yönde de ≥1 ATR | Medyan 5. seans kapanışı |
|---|---:|---:|---:|---:|
| Sıkışma | 273 | %86,8 | %12,8 | −%0,10 |
| Hacim | 273 | %86,4 | %15,8 | −%0,19 |
| Önceki tepe yakınlığı | 273 | %91,2 | %12,5 | −%0,84 |
| Göreli güç | 272 | %86,4 | %9,6 | −%0,29 |
| Tüm uygun hisseler tabanı | 4.277 | %86,4 | %9,9 | %0,00 |

Aynı haftalarda eşit hafta ağırlığıyla tepe-yakınlığı eksi taban farkı
**+4,78 yüzde puan**; 91 haftanın 59'unda o haftanın tabanından yüksek.
Bu ölçü yönsüzdür. Her iki yöne ulaşma ve negatif medyan kapanış, “tepe
yakınlığı yükseliş öngörür” sonucuna karşı uyarıdır. Yüksek hacmin iki yönlü
hareket oranı daha yüksek; ancak bu başlı başına üstünlük veya nedensellik
kanıtı değil. Aynı hissenin birden fazla mercekte bulunması mümkündür.

| Yıl | Tepe yakınlığı ≥1 ATR | Sıkışma ≥1 ATR | Hacim ≥1 ATR | Güç ≥1 ATR | Taban ≥1 ATR |
|---|---:|---:|---:|---:|---:|
| 2025 | %89,9 | %88,4 | %85,5 | %86,1 | %85,5 |
| 2026 | %92,6 | %85,2 | %87,4 | %86,7 | %87,3 |

Yıllara ayırmak gerçek kör test değildir: arşiv ve farklı fikirler daha önce
araştırılmıştır. Yeni dönemlerde ileriye dönük gölge doğrulama gereklidir.

## Somut bir hafta sonu: 6 Kasım 2026 kapanışı

Aşağıdaki ilk bölüm yalnız o tarihte bilinen ölçülerden yazılmış **kural
şablonu örneğidir**; gerçek AI çağrısı yapılmadı. Sonuçlar ayrı gösterildi ve
şablona girdi olarak verilmedi.

> 🧭 **Eşik yakınında — ISCTR**<br>
> Kapanış 13,29; önceki 20 seansın en yüksek değeri 13,30. Fiyat önceki
> tepenin hemen altında. Bu seviye çevresindeki tepkiyi izleyebiliriz; yakınlık
> tek başına yön söylemez. Veriler: 6 Kasım kapanışı.

**Sonraki beş seans:** ISCTR en fazla +1,13 ATR yukarı uzandı; beşinci seans
kapanışı referansa göre +%1,96. Bu, emir/işlem getirisi değildir.

> 🔍 **Hacim merceği — KONTR**<br>
> Son seans hacmi, önceki 20 seans ortalamasının yaklaşık 3,08 katı. Kapanış
> 2,68; önceki 20 seans tepesi 2,67. Aktivite ve tepeye yakınlık nedenleriyle
> izlenebilir; hacim artışı tek başına yükseliş garantisi değildir.

**Sonraki beş seans:** yaklaşık −4,84 ATR aşağı uzanım, beşinci seans
kapanışı −%11,94. Veri/kurumsal işlem doğrulaması olmadan bu sonuç doğrudan
alınabilir getiri sayılmaz. Aynı KONTR, güç ve tepe merceklerinde de seçilmiş:
üç ayrı bağımsız keşif gibi sunulmamalı.

Aynı haftada sıkışma merceğinde **BRSAN, TUPRS, HALKB**; hacimde **TOASO,
KONTR, DOAS**; tepe yakınlığında **ISCTR, KONTR, YKBNK**; güçte **KONTR,
GARAN, TAVHL** seçildi. Tam seçim ve sansür kayıtları
[`secimler.csv`](hafta_sonu_pilot_2026_12_04/secimler.csv) dosyasında.

## Yön ve sonraki adım

1. İlk ürün adayı **“Eşik yakınında: iki ihtimal”**: tepe çevresini tarafsız
   anlatır; yukarı/aşağı senaryo tanımları ve gerçekten yararlı eşikler ayrı
   test edilmeden canlıya bağlanmaz.
2. **“Hacmin izinde”** araştırılabilir; öncelik sebep uydurmadan kaynaklı
   bağlam ve her iki yönün riskini göstermek. KAP/haber arşivi bu testte yok.
3. Sıkışma ve güç merceklerinde bu pilot, hareket sıklığında tabana karşı
   belirgin bir fark göstermiyor. Bunları silmek yerine başka amaçlar (piyasa
   hikâyesi veya seçimin çeşitliliği) için ayrıca değerlendirmek gerekir.
4. Gerçek sinyal otopsisi için tarihsel teslim kayıtlarının ve olay zamanının
   uygunluğu ayrı doğrulanmalı; OHLCV'den Telegram'da ne gönderildiği çıkarılamaz.
5. Tekrar seçilen sembol kümelenmesi, hareketin ilk temas sırası, kurumsal
   işlemler, geçmişteki evren, işlem maliyetleri, haber/KAP zamanları, yeni kör
   dönemler ve gerçek AI metin kalitesi sonraki çalışmada ele alınmalı.

**Yeniden çalıştır:** `python -m research.hafta_sonu_replay`. Çıktı
`var/hafta_sonu_replay/` altına yazılır; gerçek mesaj göndermez. Testler:
`python -m pytest -q test_hafta_sonu_replay.py`.
