# Gölge deneylerinden domain dersleri

**12 Aralık 2026 · Yeni replay değil, kaynak raporların ayıklanmış özeti.**
Al-sat/stop/hedef deneyleri çalışma ağacından kaldırıldı. Domainle ilgili
özgün gözlemler ve ölçüm hatalarından çıkan dersler burada; olay anındaki
seçilmiş alanlar [tek gözlem tablosunda](sonuclar/GOLGE_DOMAIN_GOZLEMLERI.csv.gz).
Bu bulgular işlem örneklemine koşulludur; bağımsız, tüm domain olaylarını
kapsayan saf replay veya nedensellik/strateji üstünlüğü kanıtı değildir.

## 1. Ne öğrendik?

| Konu | Korunan bilgi | Nasıl kullanılmamalı? |
|---|---|---|
| Hacim | Düşük RVOL ile ters hacim baskısı aynı gözlem değildir. İlk ters kapanış kesitinde düşük RVOL, sonunda kârlı grupta daha sıktı. | Hacim kurumasını otomatik ret/çıkış sinyali sayma. |
| OB/FVG | Karşı banda temas yalnız geometrik temas olabilir; önceki kapanışta bilinen bant ve kullanılabilirlik şartı açık olmalı. Seçilmiş grupta blok teması kazananlarda da görüldü. | Teması reddedilme veya güvenilir dönüş diye sunma. |
| Stabil | Karşı seviyeye temas araştırma adayıydı; küçük örneklem ve mum içi sıra belirsiz. | Temasın fiyat hareketinin sebebi olduğunu söyleme. |
| Market Structure | Bir barda ters BOS/CHoCH bulunmaması bütün yol boyunca yapı olayı yok demek değildir. İç/dış yapı ve olay zamanı ayrı tutulmalı. | Tek kesitteki sıfırı genel yokluk sayma. |
| Formasyon | Retest/bant içine dönüş etiketleri bazı koşullu kesitlerde bilgi taşıdı; etiketin aynı formasyon kimliğine aitliği her tabloda garanti değildi. | Retest etiketi görülünce otomatik başarısızlık/çıkış kuralı üretme. |
| Çoklu TF | Kapanmış alt TF snapshot'larıyla ölçüm, native günlük/4s yoluyla birebir aynı olmayabilir; eksik saatlik veri örneklemi değiştirir. | Yakın ortalamaları her olayda parite sayma. |
| Ok zamanı | Bir okun varlığı, plan anında taze/erişilebilir olduğu anlamına gelmez. | Sonradan görünen oku geçmiş kararın girdisi sayma. |

## 2. İlk ters kapanıştaki domain karşılaştırması

Eski D7: **648 işlem**, veri karantinası öncesi; daha sonra 11 işlem ana kümeden
çıkarıldı. En az +0,5 başlangıç riski gördükten sonra, çıkıştan önce ilk ters
kapanışı bulunan **79 stop/gap zararlısı** ile **128 kârlı işlem** karşılaştırıldı.
Bu iki grup dönem/piyasa bakımından eşlenmiş değildir; yüzdeler örtüşebilir.

| Gözlem | Stop/gap grubu | Kârlı grup |
|---|---:|---:|
| RVOL < 0,75 | 19/64 (%29,7) | 53/106 (%50,0) |
| RVOL giriştekinin yarısından az | 21/63 (%33,3) | 62/102 (%60,8) |
| Yönlü pressure_5 < −0,13 | 7/64 (%10,9) | 5/106 (%4,7) |
| Karşı OB/FVG teması | 9/79 (%11,4) | 25/128 (%19,5) |
| Karşı OB/FVG uzaklığı ≤0,75 ATR | 6/79 (%7,6) | 17/128 (%13,3) |
| Karşı Stabil seviyesine temas | 13/79 (%16,5) | 10/128 (%7,8) |
| RETEST_EDILIYOR | 15/79 (%19,0) | 1/128 (%0,8) |
| O barda ters external BOS/CHoCH | 0/79 | 0/128 |
| Formasyon sınırının ≥0,5 giriş ATR tersinde kapanış | 0/79 | 0/128 |

RVOL paydası yalnız ölçümü mevcut/kullanılabilir olanlardır; 15/79 stop örneğinde
RVOL bilinmiyor. OB/FVG, önceki kapanışta bilinen ≥0,5 ATR yüksekliğindeki karşı
bandın mumla kesişimidir. Stabil teması mum aralığında; çizgi mevcut kapanışta
bilinir, mum içi öncelik bilinmez. Formasyon kimliği eşleşmesi ayrıca garanti
edilmemiştir. Bu eşikler sonradan optimize edilmiş canlı kural olarak kullanılamaz.

## 3. Süreç gözlemi ile çıkış kuralını ayırın

Karantina sonrası D7 **637**, D6 **1.124**, D1 **4.233** işlem; D7 ⊂ D6 ⊂ D1.
4s/günlük, 2 ATR hedef, 10 bar ufku ve toplam 30 bps masraf bağlamıdır.

- D7 süreç tablosunda `TEZ=SINANIYOR` (n=112) aynı yaştaki koşulsuz baza göre
  −0,226 R fark, en kötü aralık [−0,394; −0,046]; `SEVIYE_ICI` (n=102)
  −0,212 R, [−0,377; −0,041] ile KOTU işaretlenmişti. Ancak **ikisi de çıkış
  adayı değildi**; bilgi farkı ile çıkış sonrası getirinin negatifliği farklı testtir.
- +0,5 ATR eşiğine ulaşılan anda herhangi bir engele takılma için sonraki stop
  oranı %30,9, yokken %31,7: ayrım yok. OB/FVG için %25,2 / %33,6 yalnız ZAYIF;
  Stabil %38,5 / %31,2 ise n<30. Sonradan görülen olayları önceden bilinen
  tetiklerle karıştırma; süre uzadıkça olay görme fırsatı da artar.
- 601 ortak işlemde saatlik MTF/kâr koruma denemesi güvenilir üstünlük vermedi:
  bir kol tüm örneklemde +0,0076 R, ileri dönemde −0,0127 R; belirsizlik sıfırı
  içeriyordu. Bu bir domain sinyalinin evrensel başarısızlığı da değildir.
- Tepki deneyinde 48 varyantın D7'de hiçbiri GECTI/UMUT_VAR olmadı; D1'de iki
  UMUT_VAR vardı. Çoklu deneme düzeltmesi yok, tetikler ilk tablolar görüldükten
  sonra seçildi. Bu sonuçlar canlıya alınacak çıkış kuralı oluşturmaz.

## 4. Ölçüm güvenliği: unutulmaması gerekenler

- Eski “zararlıların %63'ü önce +0,5R gördü” yorumu güvenilir değildi: 10 barlık
  MFE çıkıştan sonraki yolu içerebiliyordu. Çıkış öncesi ve sabit ufuk ayrı ölçülmeli.
- Stop/hedefin aynı mumdaki sırası OHLC'den bilinmez; çıkış mumunu dışlamak da
  alt ölçüm/seçilim yaratır. Kapanış sinyalini aynı kapanıştan uygulamak iyimserdir.
- 648 ve 637 işlem karıştırılmaz. Kurumsal işlem kopukluklarına bağlı 60 bar
  karantina örneklemi değiştirdi; hassasiyet testindeki pencere piyasa doğruluğu
  sertifikası değildir. Aynı sembol/dönem tekrarları bağımsız gözlem değildir.
- Sonuç anatomisinde günlük/saatlik uyuşmaz 15 ve saatlik kaynağı olmayan 230
  günlük işlem vardı; saat çözünürlüğü tablosunda yalnız AYNI olanlar kullanıldı.
- Zincirde 633 planda K1/K2 ok eşleşmesi 1, U1 eşleşmesi 13; 60 dakika tazelik
  kesitinde taze 7, as-of ok bulunmayan 136 idi. Bunlar farklı tanımlardır;
  küçük alt gruptan kârlılık veya domainin geneli hakkında sonuç çıkarılmaz.
- Audit sonrası baz176 ve B4-176 strateji kapıları GEÇMEDİ (4/7); olumlu domain
  gözlemi bulunması stratejiye başarı onayı vermez.

## 5. Saklanan tablo ve kaynak izi

`GOLGE_DOMAIN_GOZLEMLERI.csv.gz`: mod0 kaynağından **46.773 satır / 45 sütun**.
Kimlik/zaman, kaynak örneklem etiketleri, ATR, domain kapıları, MS/VP/formasyon/
Stabil gözlemleri olduğu gibi projekte edildi. Giriş fiyatı, başlangıç risk
alanı, frende bayrağı ve mod sonrasındaki stop/hedef/dolum/PNL/çıkış alanları yok.
Bu **gelecek fiyat yolu veya yeni domain motoru çıktısı değil**, eski örneklemin
kaydedilmiş özellikleridir. Kaynak sınıflandırmalarının nedenselliği bu temizlikte
yeniden sertifikalandırılmadı; ham sayılardan başarı oranı hesaplanamaz.

Diğer doğrudan domain replay klasörleri (OB/FVG/MS/Stabil vb.) değiştirilmedi.
Gölgenin 60 dosyalık eski tam paketi Git `5ee05e9` sürümünde; tekil sayı/yöntem
kontrolü gerektiğinde o sürümde `golge_v2/*/RAPOR.md` ve `golge_zincir/` okunur.
Eski incelemelerin tam sayısal kapsamı bu kısa belgeye taşınmadı; tarihsel
metinler Git'te, güncel okuma yalnız bu derlemededir. Eski offline araçların
varsayılan gölge girdileri artık yoktur; yeniden çalışma eski sürüm veya açık
girdi gerektirir. Üretim kodu, canlı state veya domain motoru değiştirilmedi.
Yerel ek yedek/projeksiyon manifesti: `var/refactor-backups/shadow-domain-02/`.
