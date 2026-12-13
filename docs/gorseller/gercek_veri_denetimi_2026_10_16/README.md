# Gerçek veriyle grafik denetimi — 16 Ekim 2026 kesiti

**Tarihsel koşu:** 17 sembol için dört zaman diliminde **68 grafik**, ayrıca 1s ve 2s için eski
çizim politikasıyla **34 karşılaştırma karesi** üretildi. `_once.png` önceki
Stabil görünümünü açar; diğer dosya aynı veri ve domain çıktısının yeni
varsayılan çizimidir. Kayıtlı arşiv verileridir, güncel canlı fiyat değildir.

| Sembol | 1s | 1s önce | 2s | 2s önce | 4s | 1g |
|---|---|---|---|---|---|---|
| AKBNK | [son](AKBNK_1h.png) | [önce](AKBNK_1h_once.png) | [son](AKBNK_2h.png) | [önce](AKBNK_2h_once.png) | [son](AKBNK_4h.png) | [son](AKBNK_1d.png) |
| ASELS | [son](ASELS_1h.png) | [önce](ASELS_1h_once.png) | [son](ASELS_2h.png) | [önce](ASELS_2h_once.png) | [son](ASELS_4h.png) | [son](ASELS_1d.png) |
| ASTOR | [son](ASTOR_1h.png) | [önce](ASTOR_1h_once.png) | [son](ASTOR_2h.png) | [önce](ASTOR_2h_once.png) | [son](ASTOR_4h.png) | [son](ASTOR_1d.png) |
| GARAN | [son](GARAN_1h.png) | [önce](GARAN_1h_once.png) | [son](GARAN_2h.png) | [önce](GARAN_2h_once.png) | [son](GARAN_4h.png) | [son](GARAN_1d.png) |

## Arşiv sadeleştirmesi — 12 Aralık 2026

Bu dizin artık tam koşunun bütün PNG arşivi değil, **25 temsilî kare** içerir.
AKBNK, ASTOR, ASELS ve GARAN için bütün TF ve önce/sonra kareleri korundu;
bulgu ve sağ-şerit karşılaştırmalarının bağlantıları bunları kullanır. ISCTR 1s
kopya-olmama/farksızlık kaydı için ortak kare de korundu. Diğer 76 PNG kaldırıldı.
Yukarıdaki tablo saklanan dört sembolü gösterir; [ISCTR ortak kare](ISCTR_1h.png) ayrıca durur.

68/68 üretim, 68/68 READY ve 34 karşılaştırma sayıları **özgün koşuya** aittir,
bugünkü dosya sayısı değildir. `sonuclar.json` ve `kaynak_hashleri.json` tam koşunun
sayısal/kaynak kaydı olarak değiştirilmedi; içlerindeki her tarihsel dosya adı
artık diskte bulunmayabilir. Tam PNG setinin son sürümü Git `5fe9bbb`; yerel
ek kopya/hash listesi `var/refactor-backups/visual-bulk-01/` (uzak yedek değil).
Kalıcı dersler [grafik tasarımında](../../tasarim/GRAFIK_TASARIM.md#görsel-arşivinden-çıkarılan-dersler).
Yeni bir görsel inceleme veya performans replay sonucu üretilmedi.

## Yöntem ve sınırlar

- Kaynak: depodaki `backfill_data/<sembol>_1h.csv.gz` ve `..._1d.csv.gz`;
  kaynak SHA-256 değerleri `kaynak_hashleri.json` dosyasındadır. 2s/4s, depo
  resampler'ı ile saatlik mumlardan, günlük mumlar yerel günlük seriden gelir.
- Kesit 16.10.2026 18:30 TSİ; yalnız o anda kapanmış mumlar, en çok son 500
  hedef TF mumu ve o anda bilinen üst TF verileri. Market Structure, OB, FVG,
  hacim, Stabil destek ve bağımsız direnç motorları izole çalıştırıldı; son
  fotoğraf projenin grafik zincirinde çizildi. 2s FVG üretim varsayılanıdır.
- Seçim, arşivde iki kaynağı bulunan çeşitli hisselerdir; rastgele ya da
  istatistiksel olarak temsili bir örneklem olduğu iddia edilmez. Formasyon
  adayı bu incelemede hesaplanıp grafiğe verilmedi; bu görseller formasyon
  çizgili alarm karelerinin kapsamlı denetimi değildir. Her TF için tek kesit
  kullanıldı. Araştırma/performance replay'i yapılmadı.
- `sonuclar.json` her karenin kapanışını, çizilen katmanlarının metaverisini,
  uyarı ve hata alanlarını içerir. 68/68 kare üretildi; direnç kaynak durumu
  68/68 `READY` idi. Kısa TF'lerde Stabil katmanları **çizimde** gizlidir;
  4s ve 1g'de her iki katman çizildi. Bu sayılar sinyal kalitesini ölçmez.
- Arşivdeki bazı saatlik açılış mumlarının hacmi sıfırdır; grafikteki hacim
  uyarısı kaldırılmadı. 4s direnç adaptörü bu kesitlerde 20 Nisan'daki eksik
  saatlik kovadan öncesini kırptı; eksik veri tamamlanmış gibi gösterilmedi.

## Bulgu ve uygulamalar

1. Örneğin [AKBNK 1s önce](AKBNK_1h_once.png) / [sonra](AKBNK_1h.png)
   ve [ASTOR 2s önce](ASTOR_2h_once.png) / [sonra](ASTOR_2h.png): günlük
   Stabil seviyeleri kısa vadeli mumlarla aynı karede ek çizgiler ve sağ
   etiketler oluşturuyor; büyük seviye değişimleri ayrıca kadrajı genişletebiliyor.
   Varsayılan 1s/2s karelerinde Stabil destek ve direnç çizgileri, bunların okları
   ve fiyat etiketleri gizlendi. Bu görsel sadeleştirmedir; motor hesapları,
   bağlam süzgeçleri, kartlar ve alarmlar değiştirilmedi. 4s/1g korunur.
2. [ASTOR 2s](ASTOR_2h.png): önceki yerleşimde çaba/sonuç `!` işaretleri
   altta tarih eksenine taşıyordu; artık yer darsa mumun üstüne taşınır. Yapı
   olayı bulunmadığında aynı işaretlerin yanlışlıkla çizilmemesi de giderildi.
3. [ASELS 1g](ASELS_1d.png) ve [GARAN 4s](GARAN_4h.png): destek/direnç,
   yapı ve bloklar birlikte gösterilir; uzun TF'lerde katmanlar kaldırılmadı.
   Bu tek karelerin okunabilir olması her piyasa durumunu doğrulamaz.

Görseller `python scripts/stabil_grafik_denetim.py --output <ayrı-dizin>
--kisa-karsilastirma` ile yeniden oluşturulabilir. Tanı amacıyla kullanılan
`stabil_goster=True` çizim seçeneği yalnız karşılaştırma karelerinde varsayılanı
geçersiz kılar; canlı veriye veya `bot_data`'ya yazılmaz.

**12 Aralık tekilleştirmesi:** ISCTR 1s önce/sonra PNG içerikleri birebir aynıydı; iki sütun aynı dosyaya bağlanır. Diğer önce/sonra örneklerinin eşit olduğu anlamına gelmez.
