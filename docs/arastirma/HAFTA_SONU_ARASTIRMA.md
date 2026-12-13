# Hafta sonu araştırması: ne öğrendik, neyi bilmiyoruz?

**Okuma sırası:** önce aşağıdaki kısa sonuç; yöntem/sayı kontrolü gerekiyorsa Ek A ve Ek B.
Bu belge 4 Aralık 2026 tarihli iki keşif raporunun tek okuma noktasıdır.
Birleştirme: 12 Aralık 2026. Yeni replay çalıştırılmadı; canlı ürün onayı verilmedi.

## Kısa sonuç ve karar

**Soru:** Son beş tamamlanmış seansta görülen fiyat/hacim ve domain olayları
nasıl anlatılabilir; sonraki beş seansta ne gözlenmiş?

**Cevap:** Olayları tarif eden bir araştırma zemini var; bundan güvenilir bir
al-sat üstünlüğü veya otomatik yayın onayı çıkmıyor. 47 sorunun 42'sinde en az
bir yardımcı ölçüm var; bu, 42 sorunun tam cevaplandığı anlamına gelmez.
D03, D07, F04, F07 ve F08 için uygun cevap yok. F06 kalite sayımı içerir,
fakat istenen sonraki-yol karşılaştırması ölçülmemiştir.

| Öğrenilen ders | Kanıt | Uygulamada anlamı |
|---|---|---|
| Aynı olay farklı dönemlerde ters davranabilir. | Ek A: yukarı kırılım ilk-yukarı oranı 2025 %53,2; 2026 %39,1. Hacimli eşik üstü %59,3 → %39,5. | Hacim veya kırılım tek başına yön garantisi diye anlatılmamalı. |
| Medyan getiri ile kontrol grubuna fark aynı şey değil. | Ek A: aşağı kırılım medyan +%1,45; Δ −0,24 puan. | Pozitif medyanı yöntem avantajı diye sunma. |
| Farklı kontroller farklı Δ üretir. | Ek A tabanı olaylı hisseleri içerir; Ek B olay-yok hisselerini kullanır. | İki raporun sayılarını birleştirme veya çelişki diye düzeltme. |
| Motor görünümü gerçek olayın tüm geçmişi değildir. | Ek B D02, D04/D05 ve C05 kısıtları. | Geometrik temas, native motor/teyit veya yaşam boyu ilk temas gibi sunulmamalı. |
| Sıfır hacim veri kaynağı sorunu olabilir. | Ek B: 17.424 sembol-seansın 16.558'inde 09.30 hacmi sıfır. | Sıfır hacimden doğrudan hacim kuruması/işlem yokluğu çıkarma. |
| Replay, teslim veya AI doğrulaması değildir. | Gerçek teslim defteri, güvenilir tarihsel haber/KAP ve kör AI karşılaştırması yok. | Araştırma sonucunu canlı yayın başarısı diye kullanma. |

## Kapsamları birbirine eklemeyin

- **Ek A / 16 olay:** 48 güncel hisse, 91 hafta; 14 Şubat 2025–6 Kasım 2026.
- **Ek B / 47 soru:** fiyat/hacim 92 karar haftası; domain/yapı 88 hafta.
  Farklı başlangıçlar, uygunluk filtreleri ve kontrol grupları var.
- Güncel evren geçmiş üyelik değildir. Günlük bar mum içi sıralamayı vermez;
  aynı mumdaki iki bariyer belirsizdir. Kurumsal işlem doğrulaması eksiktir.
- Bunlar bağımsız kör doğrulama veya maliyetli işlem getirisi değildir.

## Bundan sonra ne gerekir?

1. Soruya özgü eşlenmiş kontrol, bağımsız dönem ve çoklu deneme etkisinin ele alınması.
2. Gerçek tarihsel evren/sektör, kurumsal işlem ve tarihli KAP/haber kaynakları.
3. Nedensel olay kimliği/seviye zaman çizelgesi ve gerçek teslim kayıtları.
4. AI anlatımı için aynı kanıt paketiyle kör insan değerlendirmesi.

Ürün/uygulama geçmişi ayrı amaç taşır: [hafta sonu uygulama kaydı](HAFTA_SONU_UYGULAMA_PLANI.md).
Bu eski plan **bitmiş ve gereksiz** sayılmadı: açık üretim kapıları ve özgün ürün
sözleşmesi içeriyor. İçindeki uygulama durumu bu belge birleştirilirken koddan
tekrar doğrulanmadı; güncel durum için o dosyanın son ekleriyle birlikte okunmalı.

## Kanıtı nasıl bulurum?

Ekler eski raporların gövdelerini **aynen** korur: yöntemler, tüm sonuç satırları,
başarısız/ölçülmeyen sorular, örnekler, sansür ve yeniden üretim bağlantıları.
Ham CSV/JSON, manifest/hash, araştırma kodu ve test fixture'ları değiştirilmedi.
Eklerdeki test sayıları özgün koşulara aittir; bugünkü test sonucu değildir.

## Ek A — Hafta sonu: 16 olay fikri — beş seans geçmiş / beş seans sonrası


**Keşif replay’i; canlı yayın, AI değerlendirmesi veya al-sat stratejisi değildir.** Soru: Hafta sonunda son 5 tamamlanmış işlem seansında ne oldu, bot o an ne diyebilirdi ve sonraki 5 işlem seansında ne gözlendi? Bu ölçüm olayın fiyatı **etkilediğini kanıtlamaz**; yalnız geçmişte birlikte görülmelerini inceler.

## Veri, zaman ve karar kuralları

- Yerel `backfill_data` Yahoo günlük arşivindeki bugünkü aktif listeden **48 hisse**, 14 Şubat 2025–6 Kasım 2026 arasında **91 hafta sonu**. Bu, geçmişte bilinen evren değildir; sağkalım yanlılığı ve daha önce incelenmiş veri sorunu var. [Girdi dosya hashleri](hafta_sonu_seti_2026_12_04/veri_sha256.txt).
- Tetik zamanı: haftanın takvimce son BIST seansı kapanışı. Son 5 **işlem seansı**, tatil haftalarında önceki takvim haftasına uzanabilir; sonuç, sonraki 5 işlem seansıdır ve tatillerde birden fazla takvim haftasına taşabilir.
- 61 seanslık geçmiş ve geçerli OHLCV şart. Son 5 seans öncesi 20 seans tepe/dip ve hacim referansıdır. Son 5 seans aralık oranının referansı önceki 52 adet beş seanslık (birbiriyle örtüşen) aralık medyanı. Olay son kapanışta değerlendirilir; gerçekleşmeyene mesaj üretilmez, zorla ilk üç seçilmez.
- 16 yöntem her uygun sembole uygulanır; eşikler keşif amaçlı olarak bu koşudan önce sabitlendi, **optimize edilmiş veya üretim onaylı değildir**. Bir olay birden fazla kategoriye girebilir; tekrarlar bağımsız sinyal değildir. Eşikler ve kaynakların geçerliliği ileride sınanmalı.
- Sonraki veriye bakılmadan olay kaydedilir. Sonraki beş seans eksik, geçersiz veya %30 üzeri ardışık kapanış ölçek kırılması varsa sonuç sansürlenir, olay yok sayılmaz. Tarihsel geçersiz geçmiş **88 sembol/hafta**; tabanda **3 sansürlü** sembol/hafta, sonuçları ölçülemeyen **11 olay satırı**. Son dosya günü ve kümenin kalan son günü ihtiyaten dışlanır.
- Referans: karar kapanışı. 1 ATR = son 14 seansın gerçek aralıklarının basit ortalaması; başlangıçta dondurulur. +1 / −1 ATR ilk temas günlük barla ölçülür: aynı mumda iki bariyer varsa **belirsiz**, ikisi de yoksa **hiçbiri**. İlk temasın sırası ve fiyattan işlem gerçekleşmesi günlük OHLC ile her zaman bilinmez; açılış boşluğu, maliyet ve vergi hesaba katılmaz.
- Fiyat bölünmesi ve sağlayıcı düzeltmeleri %30 filtresiyle tamamen yakalanamaz. Özellikle büyük hareketli örnekler ayrıca kurumsal işlem doğrulaması ister. Mevcut yerel arşiv canlı verinin doğruluğunu garanti etmez.

## 16 olay — o hafta sonu ne derdi?

Aşağıdaki tanımların tamamı geçmişe bakar; bir metodun adı “kırılım” olsa da gerçek formasyon/Stabil motoru veya canlı alarm sonucu değildir. 5 günlük getiri, beş seans önceki kapanışa göre hesaplanır.

| # | Yöntem / örnek mesaj fikri | Son 5 seans için olay şartı |
|---:|---|---|
| 1 | `yukari_kapanis_kirilimi` | Son 5 seansta önceki 20 seansın tepesinin üstünde kapanış; son kapanış hâlâ üstünde |
| 2 | `asagi_kapanis_kirilimi` | Son 5 seansta önceki 20 seansın dibinin altında kapanış; son kapanış hâlâ altında |
| 3 | `tepe_testi_tutunamama` | Son 5 seansta önceki 20 seans tepesi görüldü, son kapanış tepenin altında |
| 4 | `dip_testi_toparlanma` | Son 5 seansta önceki 20 seans dibi görüldü, son kapanış dibin üzerinde |
| 5 | `yuksek_hacim_yukselen` | 5 seans ortalama hacmi önceki 20 seansın ≥1,5 katı; 5 seans getirisi ≥%3 |
| 6 | `yuksek_hacim_dusen` | 5 seans ortalama hacmi önceki 20 seansın ≥1,5 katı; 5 seans getirisi ≤−%3 |
| 7 | `hacim_kuruma` | 5 seans ortalama hacmi önceki 20 seansın ≤0,65 katı |
| 8 | `dar_aralik` | 5 seans aralığı, önceki 52 adet 5-seans aralık medyanının ≤0,75 katı |
| 9 | `genis_aralik` | 5 seans aralığı, önceki 52 adet 5-seans aralık medyanının ≥1,5 katı |
| 10 | `bes_gun_guclu` | Son 5 seans kapanış getirisi ≥%7 |
| 11 | `bes_gun_zayif` | Son 5 seans kapanış getirisi ≤−%7 |
| 12 | `toparlanma` | 5 seans içi düşük önceki kapanıştan ≥%5 aşağıda ve son kapanış önceki kapanışın üstünde |
| 13 | `zirveden_geri` | 5 seans içi yüksek önceki kapanıştan ≥%5 yukarıda ve son kapanış önceki kapanışın altında |
| 14 | `uc_artis` | Son 5 seansta art arda en az üç günlük kapanış artışı ve haftalık getiri pozitif |
| 15 | `uc_dusus` | Son 5 seansta art arda en az üç günlük kapanış düşüşü ve haftalık getiri negatif |
| 16 | `hacimli_esik_ustu` | Son 5 seansta önceki 20 seans tepesinin üstünde kapanış, son kapanış üstünde ve ortalama hacim ≥1,5 kat |

## Toplu sonuç: sonraki beş işlem seansı

**n** ölçülebilen olay satırı; **hafta** en az bir ölçülebilir olay bulunan hafta sayısıdır. İlk yukarı/aşağı oranlarının paydasına aynı mum ve hiçbiri de dahildir. **Δ**: her olaylı haftada olayların ortalama beşinci seans kapanış getirisi eksi aynı haftanın tüm uygun hisselerinin ortalaması; bu haftaların eşit ağırlıklı ortalaması, yüzde puan. Taban olaylı hisseleri içerir. Δ medyan getiriden farklıdır; seçimin değerini veya işlem kârını kanıtlamaz.

| Yöntem | n / sansür | Hafta / 91 | Medyan kapanış | İlk yukarı | İlk aşağı | Δ tabana karşı |
|---|---:|---:|---:|---:|---:|---:|
| `yukari_kapanis_kirilimi` | 628 / 1 | 81 / 91 | %-0.17 | %46.5 | %43.2 | -0.40 pp |
| `asagi_kapanis_kirilimi` | 641 / 1 | 72 / 91 | %+1.45 | %52.1 | %34.9 | -0.24 pp |
| `tepe_testi_tutunamama` | 579 / 1 | 86 / 91 | %-0.82 | %40.9 | %46.6 | -0.51 pp |
| `dip_testi_toparlanma` | 556 / 0 | 73 / 91 | %+0.31 | %49.1 | %36.3 | -0.52 pp |
| `yuksek_hacim_yukselen` | 263 / 1 | 69 / 91 | %-0.31 | %44.9 | %42.2 | -0.51 pp |
| `yuksek_hacim_dusen` | 113 / 0 | 63 / 91 | %-0.73 | %46.0 | %32.7 | -1.38 pp |
| `hacim_kuruma` | 534 / 1 | 85 / 91 | %-0.26 | %41.2 | %44.0 | -0.26 pp |
| `dar_aralik` | 1061 / 0 | 82 / 91 | %-0.11 | %44.8 | %41.2 | +0.02 pp |
| `genis_aralik` | 890 / 1 | 89 / 91 | %+0.03 | %47.2 | %38.9 | -0.10 pp |
| `bes_gun_guclu` | 508 / 2 | 74 / 91 | %+0.11 | %46.1 | %43.7 | +0.49 pp |
| `bes_gun_zayif` | 417 / 1 | 64 / 91 | %+0.75 | %48.0 | %35.5 | -0.67 pp |
| `toparlanma` | 114 / 0 | 46 / 91 | %-0.24 | %44.7 | %39.5 | -1.02 pp |
| `zirveden_geri` | 158 / 0 | 56 / 91 | %-0.36 | %41.8 | %39.2 | -0.71 pp |
| `uc_artis` | 812 / 1 | 79 / 91 | %+0.14 | %48.3 | %42.1 | -0.26 pp |
| `uc_dusus` | 970 / 1 | 84 / 91 | %+0.00 | %42.7 | %40.7 | -0.26 pp |
| `hacimli_esik_ustu` | 167 / 0 | 60 / 91 | %+0.00 | %49.1 | %40.1 | -0.01 pp |

Taban bütün uygun hisseleri içerir; olayların seçildiği haftalardaki piyasa koşulları değişebilir. Hiçbir yönteme sıfır olaylı haftalarda zorunlu sonuç yazılmadı. Günlük bar eşzamanlılığı, yinelenen hisse/hafta ve 16 farklı yöntem denemesi nedeniyle yüzdeler bağımsız gözlem veya istatistiksel üstünlük sayılmaz.

## İki gerçek tarihli mesaj taslağı ve devamı

**6 Kasım 2026 kapanışı — BRSAN / dar aralık:**
> Son 5 seansın fiyat aralığı, önceki dönemlerdeki tipik 5 seanslık aralığın yaklaşık %75’i. Bu, yakın geçmişe göre daha dar bir hareket alanı; tek başına yön belirtmez. Kapanış 682,00.

**Sonraki 5 işlem seansı:** İlk ±1 ATR temas aşağı; beşinci seans kapanışı referansa göre yaklaşık **−%6,52**. Bu bir işlem sonucu değildir.

**6 Kasım 2026 kapanışı — TUPRS / önceki dip altı kapanış:**
> Son kapanış 337,50; son beş seans öncesindeki 20 seansın en düşük fiyatı 343,25. Kapanış bu seviyenin altında. Bunun kalıcı olacağı veya dönüş yaşanacağı bilinmiyor.

**Sonraki 5 işlem seansı:** İlk ±1 ATR temas yukarı; beşinci seans kapanışı referansa göre yaklaşık **+%6,37**. Aşağı kırılım sonrası yukarı hareket de mümkün olduğuna dair tek örnektir, genelleme değildir.

Taslaklar yalnız dönemin sayısal verileriyle **elle oluşturulmuş örneklerdir**; AI çağrısı yapılmadı. Sonraki sonuçlar taslak oluşturulurken bilinemezdi ve ürün mesajına eklenmemelidir. Aynı tarihte birkaç yöntem bir hissede tetiklenebilir; bunlar tek hikâyede birleştirilmelidir.

## Birkaç yön karşılaştırması ve sınırları

- `yukari_kapanis_kirilimi`: 2025’te 329 olayda ilk yukarı %53,2; 2026’da 299 olayda %39,1. Aynı kural farklı dönemlerde farklı davranmış.
- `hacimli_esik_ustu`: 2025’te 81 olayda ilk yukarı %59,3; 2026’da 86 olayda %39,5. Yüksek hacim “yön teyidi” değildir.
- `asagi_kapanis_kirilimi`: 641 olayda sonraki beşinci seans medyan kapanış +%1,45 olsa da olaylı haftalara göre tabanla eşit hafta ağırlıklı ortalama fark **−0,24 puan**. Bu iki ölçü farklıdır; tabansız medyan, yöntemin avantajı diye sunulmamalı.
- Daha önce incelenmiş veri ve çoklu testler yüzünden bu rakamlar seçim/optimizasyon sonucu kullanılıp aynı veri üzerinde başarı ilan edilemez. Kontrol grubunun olayları içermesi ve mevcut evrenin tarihsel olarak sabit varsayılması ayrıca önemli kısıttır.

## Yeniden çalıştırma ve kayıtlar

`python -m research.hafta_sonu_olay_replay` → `var/hafta_sonu_olay_replay/`; [olay ve sonuç satırları](hafta_sonu_olay_16_2026_12_04/olaylar.csv), [taban](hafta_sonu_olay_16_2026_12_04/taban.csv). Tekil olaylar ve sonuçlar ayrıştırılabilir; hiçbir Telegram, AI veya dış servis çağrısı yoktur.

Testler: `python -m pytest -q test_hafta_sonu_olay_replay.py test_hafta_sonu_replay.py test_causal_alarm_replay.py test_bist_calendar_regressions.py`: **34 geçti, 18 atlandı**. Geleceği değiştirme, olay yokken zorlamama, geçmiş 20 seans referansı, sansür ve aynı mum belirsizliği test edildi. Gerçek geçmiş alarm teslimleri, KAP/haber, kurumsal işlem doğrulaması ve AI üslup testi bu koşuda yok.

## Ek B — Hafta sonu: 47 sorunun araştırma envanteri ve keşif sonuçları


**Sonuç: 47 sorunun tamamı tek tek incelendi; tamamının istenen biçimde cevaplandığı söylenemez.** Aşağıdaki 42 soru için en az bir yakın/yardımcı ölçüm, 5 soru için hiçbir uygun cevap yoktur (D03, D07, F04, F07, F08). Yardımcı ölçüm, soruda istenen spesifik kontrolü veya sonucu karşıladığı anlamına gelmez. İhtiyaç duyulan eksikler satırlarda açık. Eşikler ve karşılaştırmalar keşiftir, önceden incelenmiş arşivde sınandı; kör doğrulama değildir.

**Okuma:** n=gelecek beş seansı ölçülebilen olaylı sembol-hafta; hafta=olaylı ölçülebilir hafta sayısı; Δ=aynı haftalardaki olaylı hisselerin ortalama beşinci kapanış getirisi eksi olay-yok hisselerinin ortalaması, ardından haftalara eşit ağırlıklı ortalama (yüzde puan). Kontrol, ilgili uygunluk filtresindeki olay-yok hisselerdir; olaylıları içermez. İstenen spesifik benzer olay/yaş/oynaklık/yön kontrolü çoğu satırda **yok**. Bu nedenle Δ hipotez aramasıdır, nedensellik, bağımsızlık, güven aralığı veya yatırım getirisi değildir. İki tarafın aynı mumda vurulması sırasızdır; bariyer ve sansür dahil ayrıntılar [ölçüm CSV’sinde](hafta_sonu_47_soru_2026_12_04/olcumler.csv). Çoklu gruplar tek bir hisse-haftada birlikte görülebilir.

**Kapsam:** Fiyat/hacim 48 güncel hisse, 14 Şubat 2025–13 Kasım 2026, 92 karar haftası, 4.327 karar, 4.277 sonuç, 50 sansür, 89 geçersiz geçmiş. Domain/yapı 14 Mart 2025–13 Kasım 2026, 88 hafta, 4.135 karar, 4.085 sonuç, 50 sansür, 89 geçersiz geçmiş; yalnız günlük veri ve sabit başlangıçlı 480 bar. Son kullanılabilir tamamlanmış seans 18 Kasım 2026; bu rapor 4 Aralık güncel piyasa iddiası değildir. Güncel evren geçmiş üyelik değildir; kurumsal işlem düzeltmesi doğrulanmadı. Kararlar/sonuçlar ayrı, seçilen eşiğe göre olay yoksa aday yok; zorunlu ilk üç yok.

**Tüm satırlarda ortak eksik:** Soruya özgü ileriye dönük seviye korunması, dolum, retest ve karşılaştırmalar tam hesaplanmadı; olay-sonrası beşinci kapanış ve CSV’deki ATR bariyerleri bu soruların tamamının yerini tutmaz. Özellikle A/B/C/E satırlarının genel olay-yok kontrolü, soru metninde önerilen koşullu kontrol değildir. O nedenle aşağıdaki rakamlar *kısmi cevap*tır.

| Soru | Ne ölçüldü / ne eksik? | Ölçüm: n / hafta / Δ yüzde puan |
|---|---|---|
| A01 | ≥%5 dipten başlangıç üstü kapanış | A01: 114 / 46 / -1.06 |
| A02 | ≥%5 tepeden başlangıç altı kapanış | A02: 158 / 56 / -0.73 |
| A03 | ilk üç seans art arda düşüş, son iki seans toparlanma | A03: 262 / 56 / -0.17 |
| A04 | ilk üç seans art arda yükseliş, son iki seans geri çekilme | A04: 156 / 59 / +0.22 |
| A05 | geçmiş 51 beş-seans getirisinin %80 üstü | A05: 1011 / 83 / +0.04 |
| A06 | geçmişin %20 altı | A06: 996 / 88 / -0.25 |
| A07 | aralık oranı ≤0,75 | A07: 1061 / 82 / +0.12 |
| A08 | aralık oranı ≥1,5 | A08: 890 / 89 / -0.08 |
| A09 | mutlak açılış boşluğu ≥%1; split kontrol edilmedi | A09: 2327 / 91 / -0.32 |
| B01 | önceki 20 seans tepesinin üzerinde kapanış | B01: 628 / 81 / -0.34 |
| B02 | önceki tepeye temas, altında kapanış | B02: 579 / 86 / -0.57 |
| B03 | önceki 20 seans dibinin altında kapanış | B03: 641 / 72 / -0.15 |
| B04 | önceki dibe temas, üzerinde kapanış | B04: 556 / 73 / -0.55 |
| B05 | iki eski uç da görüldü; sırası bilinmez | B05: 42 / 22 / +0.52 |
| B06 | üst kırılım, farklı sonraki seansta test, son kapanış üstte; aşağı yön dahil değil | B06: 228 / 61 / +0.45 |
| B07 | hacim oranı ≥1,5 ve getiri ≥%3 | B07: 263 / 69 / -0.55 |
| B08 | hacim oranı ≥1,5 ve getiri ≤−%3 | B08: 113 / 63 / -1.42 |
| B09 | hacim oranı ≥1,5 ve |getiri| ≤%2 | B09: 57 / 39 / +0.07 |
| B10 | dar aralık ve hacim oranı ≤0,65 | B10: 234 / 68 / +0.45 |
| C01 | önceden bilinen desteğin geri alınması; çizginin düşmesi ayrıldı | C01: 368 / 72 / -0.15 |
| C02 | gözlenebilir geçmişli destek epizodu: ilk / ikinci / üçüncü ve sonrası | C02_1: 539 / 80 / -0.35; C02_2: 150 / 55 / -0.36; C02_3plus: 41 / 27 / -1.10 |
| C03 | kaybedilmiş desteği alttan test ve altında kapanış | C03: 270 / 70 / -0.20 |
| C04 | fiyat geçişi / çizgi aşağı kayması; eşzamanlılar ayrı ele alınır | C04_fiyat: 436 / 78 / -0.45; C04_cizgi: 301 / 58 / -1.10 |
| C05 | ters OHLC ile Stabil benzeri direnç testi; native direnç motoru değildir | C05: 753 / 86 / -0.35 |
| C06 | uzun sabit destek çizgisinin değişimi; direnç değil | C06: 289 / 60 / -0.93 |
| D01 | Güncel OB boğa/ayı tepki görünümü; temas edip geri kapanmayanlarla karşılaştırma değil ve önceki bant şartı doğrulanmış değil | DOMAIN_ob_boga_tepki: 773 / 85 / +0.10; DOMAIN_ob_ayi_tepki: 781 / 86 / +0.21 |
| D02 | önceki kapanışta görünür OB geometrik temas: yalnız ilk veya yalnız sonraki; motorun gösterdiği bantla sınırlı | D02_first: 1694 / 87 / +0.12; D02_later: 396 / 85 / -0.12 |
| D03 | OB ile aynı anda teyitli yapı uyumu/çelişkisi eşlenmedi; bu soru cevaplanmadı | Ölçülmedi |
| D04 | önceden bilinen, motorca denenmemiş aktif FVG geometrik ilk teması; kontrol eşleşmesi yaş/genişlik içermiyor | D04_first: 1467 / 87 / +0.21 |
| D05 | ilk temasta derinlik ≤%50 / >%50; aynı hafta iki türü barındıranlar hariç | D05_shallow: 663 / 87 / -0.01; D05_deep: 712 / 87 / +0.01 |
| D06 | son iki barda BOS/CHoCH aday görünümü; yeni teyitli oluşum ölçümü değil | DOMAIN_bos_yukari: 509 / 79 / +0.18; DOMAIN_bos_asagi: 555 / 74 / +0.11; DOMAIN_choch_yukari: 243 / 63 / -0.70; DOMAIN_choch_asagi: 256 / 62 / -0.73 |
| D07 | teyitli kırılım seviyesi ve sonraki kapanışla geri alımı ayrı izlenmedi; cevaplanmadı | Ölçülmedi |
| E01 | formasyon motoru aday / teyit durum başlangıcı | E01_aday: 422 / 84 / +0.17; E01_teyit: 424 / 83 / -0.08 |
| E02 | başarısız kırılım durum başlangıcı | E02: 155 / 63 / -0.06 |
| E03 | retest başarılı / bekliyor durum başlangıcı; bekliyor gerçekleşmiş değil | E03_basarili: 171 / 71 / +0.45; E03_bekliyor: 308 / 79 / -0.10 |
| E04 | olgun formasyon görünümü ve sıkışma / düşük hacim; bilinmeyen durum dışarıda | E04_sikisma: 83 / 55 / -0.23; E04_kuruma: 85 / 52 / +0.00 |
| E05 | farklı gün kapanışlarında iki farklı domain gerekçesi; aday görünürlüğü sıralı, benzersiz olay veya uyum doğrulaması değil | E05: 793 / 87 / +0.33 |
| E06 | aynı pencerede iki yönlü domain aday görünümü; teyitli farklı olay koşulu değil | E06: 654 / 87 / +0.36 |
| E07 | OB tepki alt kümesinde beş günlük ortalama hacim; temas günü hacmi veya Stabil eşlemesi değil | E07_yuksek: 143 / 60 / +0.05; E07_dusuk: 188 / 65 / -0.20 |
| F01 | en az 30 diğer hissenin %60+ yönüne ters beş seans getirisi | F01: 711 / 75 / -0.34 |
| F02 | sabit 2026 sektör eşlemesi ile B01 olayı aynı sektörde ≥2 hisse / tekil; tarihsel sektör üyeliği doğrulanmadı | F02_proxy: 366 / 44 / +0.05 |
| F03 | diğer hisselerin getirisine göre piyasa rejimi içinde en az bir domain aday görünümü; tek olay ve yön bazında değil | F03_up: 1086 / 36 / +0.02; F03_down: 1247 / 38 / -0.12; F03_neutral: 398 / 15 / +0.60 |
| F04 | gerçek teslim defteri bulunmadı; replay teslim değildir, cevaplanmadı | Ölçülmedi |
| F05 | |beş seans getiri| ≥%7 olup sekiz seçili domain görünümü yok; formasyon/diğer adayları kapsamaz | F05_proxy: 223 / 77 / -0.94 |
| F06 | arşiv ön kalite kontrolü ve 1 saatlik 09.30 sayımı yapıldı; geçmişteki sağlayıcı uyuşmazlığı/bayatlık ve sonraki yol karşılaştırması yok | Ölçülmedi |
| F07 | tarih damgalı güvenilir KAP/haber arşivi bulunmadı; cevaplanmadı | Ölçülmedi |
| F08 | aynı paket için kör insan değerlendirmesi ve AI karşılaştırması yapılmadı; cevaplanmadı | Ölçülmedi |

## Yorum ve karar

- Bu koşunun ön sıraları sıralama veya başarı ilanı değil. Örneğin B08 için Δ −1,42 puan ve 113 ölçülebilir olay; B05 +0,52 puan ve yalnız 42 olay. Uygun benzer-hacim/getiri kontrolleri, çoklu test düzeltmesi ve bağımsız dönem olmadığı için tercih kararı verilmez. İlk/sonraki OB farkı aynı hafta içinde sırasıyla +0,12 / −0,12 puan: bunlar karşılıklı aynı karşılaştırmanın iki işareti, iki bağımsız kanıt değil.
- D02 motorun önceki kapanışta **gösterdiği** OB'leri izler, başka bant öne çıktığında geçmişteki ziyaretler tamamen gözlenmemiş olabilir; ilk = bu izde ilk. D04/D05 yalnız motorun aktif ve denenmemiş kaydı, geometrik kesişim; mum içi sıra ve gerçek yaşam boyu tüm bantlar değildir. C02'de ilk kimliği bilinmeyen destekler uygunluktan çıkarıldı. C05 gerçek direnç motoru olmadığı için mesajda gerçek motor diye anlatılamaz.
- F02'de proje içi 3 Aralık 2026 sabit sektör haritası kullanıldı. Tarihsel üyelik değil; aynı sektör gözlemleri tüm piyasanın sektörel temsili değildir. F03'teki genişlik tüm BIST değil; seçili hisselerin diğerleri. F05 sistemin bütün motorlarında aday yok anlamına gelmez.
- Native 1 saatlik kalite incelemesinde sınırdaki kısmi günler hariç 17.424 sembol-seanstan 16.558’inde 09.30 hacmi sıfır, 817’sinde pozitif, 49’unda mum eksik. Sağlayıcı kaynaklı olabileceği dikkate alınmalı; gerçek işlem yokluğu veya neden kanıtlanmadı. Bu mumlar hacim kuruması kanıtı yapılmamalı.
- Canlı yayın, gerçek alarm teslimi, KAP/haber veya AI kör değerlendirme yapılmadı. Gerçek teslim kaydı, yayımlanma zamanlı KAP/haber, tarihsel evren/sektör ve doğrulanmış kurumsal işlem kaynakları gerekli. D03/D07 ile diğer eksik soruya özel kontroller için nedensel olay kimliği ve seviye zaman çizelgeleri gerekir.

## Dosyalar ve tekrarlanabilirlik

[Ölçümler ve karar/sonuç dosyaları](hafta_sonu_47_soru_2026_12_04/) içinde 58 kategori, fiyat karar ve sonuçları, yapı ve bölge kararları, manifest/hashler ve 09.30 incelemesi var. Domain karar/sonuçları ve ham kaynak hashleri [önceki günlük domain koşusunda](hafta_sonu_domain_ilk_kosu/) bulunur. Yapı ve bölge köprülerinde 48/48 sembol seçili önek testinden geçti; bu canlı kayan pencere paritesi değildir. Yeni ve boş çıktı dizinlerine sırasıyla `research.hafta_sonu_fiyat_sorulari`, `research.hafta_sonu_yapi_kopru`, `research.hafta_sonu_bolge_kopru` ve `research.hafta_sonu_soru_ozet` çalıştırılır; modüllerin `--help` çıktıları parametreleri gösterir. Kaynak sürümler/üretilen dosya SHA-256 değerleri manifestte.

Test: hafta sonu araştırmaları ve nedensel/domain/OB testleri 78 geçti; ilgili Ruff temiz. Canlı veri, sağlayıcı doğruluğu, 3.12 ve canlı dağıtım bu testin kapsamı değil.

## Birleştirme izi

Kaynak sürüm: `1b4403e`. Eski dosyalar Git geçmişinde bulunabilir.

| Kaldırılan bağımsız rapor | Özgün SHA256 |
|---|---|
| `HAFTA_SONU_16_OLAY_REPLAY_2026-12-04.md` | `d6834fdeade1467071acd87fac18029481d3f3a5c77ebc61dd84ee867852b544` |
| `HAFTA_SONU_47_SORU_SONUC_2026-12-04.md` | `5a16e77e76b9578c663e589581a0a1129509e0a6ac32da901677106d2e13bdac` |
