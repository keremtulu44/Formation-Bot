# Hafta sonu araştırma seti ve ilk karşılaştırmalı replay

**Amaç:** Bir “kazanan seri” seçmek değil; hafta sonunda birbirinden farklı,
kısa ve yararlı mesaj fikirlerini aynı veri ve aynı zaman koşulları altında
incelemek. Bu dosya hem araştırma matrisi hem de ilk çalıştırılan kısmın
raporudur. Hiçbir yayın veya canlı politika açılmadı.

## 1. Önceki çalışmadan öğrenilenler

[Replay ana derlemesi](REPLAY_ANA_DERLEMESI.md) ve
[nedensel alarm kapsamı](../denetim/NEDENSEL_ALARM_KAPSAMASI_2026-11-27.md)
farklı replay oranlarının, zaman dilimlerinin ve ölçüm birimlerinin doğrudan
birleştirilemeyeceğini, az olayın tek başına iyi seçim anlamına gelmediğini
gösteriyor. Yönü bilinmeyen bir hareket yukarı sinyali sayılmaz. Geçmişte
araştırılan veri üzerinde yeniden bulunan sonuç **yeni bir kör doğrulama**
değildir. İlk hafta sonu pilotumuz
[burada](HAFTA_SONU_REPLAY_PILOT_2026-12-04.md); aşağıdaki set onu genişletir.

## 2. Araştırma matrisi

| Set | Soru / olası mesaj | Çalıştırılan yöntem | Durum |
|---|---|---|---|
| A — Eşik | Önceki tepe veya dip yakınında sonraki hafta ne olur? “İki ihtimal” | 20 seanslık tepeye ve dibe yakınlık, ayrı | **Koşuldu** |
| B — Hareket rejimi | Yakın geçmişine göre dar veya geniş aralıktaki hisseler nasıl davranır? “Sıkışma / hareket sonrası” | Son 5 günlük aralık / geçmiş medyanı, iki uç | **Koşuldu** |
| C — Hacim | Yüksek ve düşük hacim sonrasında hareket ve iki yönlü risk nasıl değişir? “Hacmin izi / sessizlik” | Son seans hacmi / önceki 20 seans ortalaması, iki uç | **Koşuldu** |
| D — Göreli davranış | Son 20 seans güçlü ve zayıf hisselerde sonraki hafta nasıl geçer? “Ayrışanlar” | 20 seans getirisinin üst ve alt ucu | **Koşuldu** |
| E — Gerçek alarm geçmişi | Botun gerçekten gönderdiği olumlu ve olumsuz alarmlardan ne öğrenilir? | Tarihsel teslim defteri + olay anı + sonraki yol gerekir | **Henüz koşulmadı:** kayıt kapsamı doğrulanmalı |
| F — Formasyon / Stabil / OB / FVG | Motorun hafta sonunda gerçekten gördüğü yapı neydi? Olay ne kadar yeni? | Nedensel native motor snapshot'ları, önceki replay parite kontrolüyle | **Henüz koşulmadı:** OHLC proxy motor çıktısı değildir |
| G — Piyasa hikâyesi | Evren genelinde kaç hisse yükseliyor, dağılım ne kadar yaygın? | Noktasal evren ve hafta bazlı genişlik, rejim karşılaştırması | **Henüz koşulmadı:** geçmiş evren gerekli |
| H — KAP ve haberin izi | Haber zamanı sonrası fiyat/hacim nasıl davrandı? | Tarihli, arşivlenmiş ve doğrulanmış KAP/haber + OHLC | **Henüz koşulmadı:** tarihsel arşiv uygunluğu bilinmiyor |
| I — AI anlatımı | Kanıt paketini kısa, dengeli ve kaynaklı özetleyebiliyor mu? | Tarih sabit kanıt paketi; kör insan değerlendirmesi | **Henüz koşulmadı:** gerçek AI çağrısı yapılmadı |

Bu aşamada A–D **sekiz farklı yöntemi** aynı koşulda ölçer. E–I ayrı bilgi
kaynakları ve ürün sorularıdır; mevcut fiyattan uydurulmaz. Hiçbiri otomatik
olarak yayına girmez.

## 3. Uygulanan araştırma sözleşmesi

- **Veri:** `backfill_data` native 1d Yahoo; bugünkü aktif evrendeki 48 hisse.
  91 hafta sonu: **14 Şubat 2025–6 Kasım 2026**. Günlük kaynaklar ve sabit
  bugünkü hisse listesi geçmişte bilinmiş veya değişmemiş değildir; sağkalım ve
  evren yanlılığı var. Girdi dosyalarının
  [SHA-256 listesi](hafta_sonu_seti_2026_12_04/veri_sha256.txt).
- **Karar:** haftanın BIST takvimine göre son seans kapanışı. Seçim yalnız o ana
  kadar mevcut 61 kesintisiz beklenen seansın verisiyle yapılır. Eksik veya
  geçersiz veri, sıfır hacim ve %30 üstü ardışık kapanış ölçek kırılmaları
  dışlanır; bu kontrol bölünmeleri tam olarak doğrulamaz. Her dosyanın son
  günü ve kalan kümenin de son günü kısmi mum riskine karşı atılır.
- **Seçimler:** her yöntem her hafta aynı uygun hisse evreninden en yüksek 3'ü
  seçer. Her hafta tam 3'ün zorunlu seçilmesi zayıf haftalarda zoraki mesaj
  üretebilir. Üçüncü taraf filtreleme veya AI yapılmaz; gelecekte veri eksikliği
  seçimi değiştirmez.
- **Sonuç:** sonraki **5 işlem seansı**; eksik/geçersiz ufuk veya %30 üzeri
  ölçek kırılması sansür. Başlangıçta sabitlenmiş son 14 günlük gerçek aralık
  ortalaması 1 ATR olarak alınır. İlk +1/−1 ATR dokunuşu; aynı günlük mumda
  ikisi de varsa **belirsiz**, hiçbiri yoksa **hiçbiri**. Günlük OHLC gerçek
  işlem sırasını veya bariyerde gerçekleşebilir fiyatı kanıtlamaz.
- **Taban:** aynı hafta, bütün uygun ve sonucu ölçülebilir hisseler; seçilenler
  de tabanda bulunur. Bu eşleşmiş/bağımsız kontrol grubu değildir. Tekrarlanan
  hafta ve hisseler koreledir; oranlar istatistiksel üstünlük veya kâr değildir.
- **Kapsam:** 2.184 seçim; **2.179 ölçülebilir, 5 sansürlü**; tabanda 4.277
  ölçülebilir, 3 sansürlü sembol/hafta. Bazı sembol/haftalar birden fazla
  yöntemde seçildiğinden 5 ve 3 farklı paydalardır. Tarihsel 88 sembol/hafta
  veri kalite kapısında uygun bulunmadı.

**Yöntemlerin kesin tarifi:** 20 seans tepesi/dibi son gün hariç yüksek/düşük
uçlarıdır; kapanışın bu uçlara mutlak yüzde mesafesi küçük olan seçilir. Dar ve
geniş aralık için son 5 seans yüksek/düşük aralığı, önceki 52 beş-seanslık
aralığın medyanına bölünür; iki uca bakılır. Hacim, son seans hacminin önceki
20 seans ortalamasına oranıdır; yüksek/düşük uçlar seçilir. Güç/zayıflık,
son kapanışın 20 seans önceki kapanışa getirisinin iki ucudur. Sıralama, eşit
puanlarda sembol adına göre belirlenir. Hiçbiri gelecekteki yönü veya gerçek
Stabil destek/direnç çizgisini bildirmez.

## 4. İlk karşılaştırmalı sonuç

Yüzdelerin her birinin paydası ölçülebilir seçimlerdir. İlk yön için aynı mum
ve hiçbiri de paydada kalır. “İki yönde” her iki bariyere pencerenin herhangi
bir anında ulaşılmasıdır; ilk yön sütunuyla aynı şey değildir.

| Yöntem | n | İlk yukarı | İlk aşağı | Aynı mum | Hiçbiri | İki yönde de ≥1 ATR | 5. seans medyan kapanış |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tepe yakınlığı | 273 | %45,1 | %45,8 | %0,4 | %8,8 | %12,5 | −%0,84 |
| Dip yakınlığı | 272 | %45,6 | %39,7 | %0,7 | %14,0 | %9,9 | −%0,15 |
| Sıkışma | 273 | %43,2 | %42,5 | %1,1 | %13,2 | %12,8 | −%0,10 |
| Genişleme | 272 | %50,7 | %32,7 | %1,1 | %15,4 | %12,1 | +%0,37 |
| Yüksek hacim | 273 | %49,5 | %35,9 | %1,1 | %13,6 | %15,8 | −%0,19 |
| Düşük hacim | 272 | %44,9 | %39,0 | %0,7 | %15,4 | %8,1 | −%0,03 |
| Göreli güç | 272 | %46,3 | %39,7 | %0,4 | %13,6 | %9,6 | −%0,29 |
| Göreli zayıflık | 272 | %43,0 | %38,2 | %0,4 | %18,4 | %6,6 | −%0,18 |
| Tüm uygun hisseler | 4.277 | %45,3 | %40,7 | %0,5 | %13,6 | %9,9 | %0,00 |

Yüzdeler yuvarlandığı için toplamlar %100'den çok az sapabilir.

**Neyi tartışmaya değer bulduk?**

- Tepe yakınlığı önceki pilotta hareket sıklığıyla dikkat çekti, fakat ilk
  yukarı/aşağı oranları neredeyse eşit. **Yön tahmininden çok iki ihtimal
  kartı** için aday olabilir.
- Genişleme örneklerinde ilk yukarı oranı bu örneklemde %50,7, aşağı %32,7;
  aynı dönemde taban %45,3/%40,7. Fakat bu **keşif**, karşılaştırma eşleşmiş
  değildir; korelasyon ve çoklu yöntem araması nedeniyle avantaj kanıtlanmadı.
- Yüksek hacimde her iki yöne dokunma %15,8, tabanda %9,9. Mesaj “hacim yönü
  doğruladı” değil, **iki yönlü risk de olabilir** demeli.
- Güç/zayıflık ve dip/tepe aynı şeyi ölçmüyor; düşük hareket sıklığı da
  “gereksiz” anlamına gelmez. Ürün değeri, ilginç bağlam ve çeşitlilik ayrıca
  insan tarafından değerlendirilmeli.

### Dönem duyarlılığı — örnek

Yüksek hacimde ilk yukarı / aşağı oranları 2025'te **%57,2 / %28,3** (138
seçim), 2026'da **%41,5 / %43,7** (135 seçim). Bu fark iyi bir uyarıdır:
bir dönemin yönlü oranı geleceğe taşınamaz. Genişleme için aynı oranlar
2025'te **%51,8 / %30,7** (137), 2026'da **%49,6 / %34,8** (135). Bunlar
farklı piyasa koşulları ve küçük, bağımlı örneklemlerdir; herhangi bir istikrar
kanıtı veya kör doğrulama değildir.

## 5. Yayına dönüşmeden önce sorular

1. **Anlamlılık ve çeşitlilik:** Her hafta 3 zorunlu seçim yerine “gerçekten
   dikkat çekici” koşulları nasıl belirleyeceğiz? Aynı hissenin dört mercekte
   seçilmesini tek hikâye mi, ayrı hikâyeler mi sayacağız? Bu kararı test
   sonuçlarına aşırı uyarlamadan ayrı dönemde denemek gerekir.
2. **Senaryo testi:** Tepe/dip için seviye kapanışı ve geçersizlik, bariyerlerin
   sırası, gap ve aynı mum belirsizliği, daha ayrıntılı seans içi veride
   kontrol edilmeli. Şu an gerçek destek/direnç motoru test edilmiş değil.
3. **Tekrarlanabilirlik ve karşılaştırma:** Haftalık kümelenme, eşit hafta
   ağırlıkları, piyasa rejimleri, geçmiş evren ve veri düzeltmeleri; tekrar
   seçim ve negatif sonuçlar birlikte değerlendirilmelidir.
4. **İçerik kalitesi:** Veri anı, kaynak, alternatif senaryo ve belirsizlik
   sabit kanıt paketinde tutulmalı; AI yalnız bu paketi yorumlamalı. Haber
   kaynağı yoksa haber uydurulmaz. AI başarısı bu replayden ölçülmedi.
5. **Doğrulama:** Veri daha önce araştırıldığı için yıllara bölme bağımsız kör
   sınama sayılmaz. Sonraki gözlenmemiş dönemde gölge çalıştırma, ardından
   özel ve genel hedefe aynı mesaj gönderimi ancak ayrıca kararlaştırılır.

## 6. Dosyalar ve yeniden çalıştırma

- Araç: `research/hafta_sonu_replay.py`; `python -m research.hafta_sonu_replay
  --output var/hafta_sonu_set_v2`. Çıktılar canlı sisteme yazılmaz.
- Tüm seçimler, ölçülemeyenler dahil:
  [`secimler.csv`](hafta_sonu_seti_2026_12_04/secimler.csv). Taban satırları
  tekrar koşuda `taban.csv` dosyasına yazılır.
- Testler: `python -m pytest -q test_hafta_sonu_replay.py
  test_causal_alarm_replay.py test_bist_calendar_regressions.py
  test_grafik_veri_guvenilirligi.py` → **45 geçti, 18 atlandı**. Yeni testler
  gelecekteki fiyat değişiminin geçmiş seçime etki etmemesini, sansürü ve aynı
  mumdaki bariyer belirsizliğini kontrol eder; tüm üretim hattı paritesi değildir.
