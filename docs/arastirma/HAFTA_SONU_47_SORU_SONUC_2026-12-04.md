# Hafta sonu: 47 sorunun araştırma envanteri ve keşif sonuçları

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
