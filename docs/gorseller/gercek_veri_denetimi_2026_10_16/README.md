> **Galeri sadeleştirildi:** Yalnız [10 örneklik ana galeri](../README.md) güncel dosya listesidir. Aşağıdaki sayılar özgün koşuya aittir; bütün PNG dosyaları artık depoda değildir.

# Gerçek veriyle grafik denetimi — 16 Ekim 2026 kesiti

**Tarihsel koşu:** 17 sembol için dört zaman diliminde **68 grafik**, ayrıca 1s ve 2s için eski
çizim politikasıyla **34 karşılaştırma karesi** üretildi. `_once.png` önceki
Stabil görünümünü açar; diğer dosya aynı veri ve domain çıktısının yeni
varsayılan çizimidir. Kayıtlı arşiv verileridir, güncel canlı fiyat değildir.


## Arşiv sadeleştirmesi — 12 Aralık 2026

Bu dizin artık tam koşunun bütün PNG arşivi değil, **25 temsilî kare** içerir.
AKBNK, ASTOR, ASELS ve GARAN için bütün TF ve önce/sonra kareleri korundu;
bulgu ve sağ-şerit karşılaştırmalarının bağlantıları bunları kullanır. ISCTR 1s
kopya-olmama/farksızlık kaydı için ortak kare de korundu. Diğer 76 PNG kaldırıldı.
Yukarıdaki tablo saklanan dört sembolü gösterir; ISCTR ortak kare (tarihsel PNG kaldırıldı; Git `a6c0ebe`) ayrıca durur.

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

1. Örneğin AKBNK 1s önce (tarihsel PNG kaldırıldı; Git `a6c0ebe`) / sonra (tarihsel PNG kaldırıldı; Git `a6c0ebe`)
   ve ASTOR 2s önce (tarihsel PNG kaldırıldı; Git `a6c0ebe`) / sonra (tarihsel PNG kaldırıldı; Git `a6c0ebe`): günlük
   Stabil seviyeleri kısa vadeli mumlarla aynı karede ek çizgiler ve sağ
   etiketler oluşturuyor; büyük seviye değişimleri ayrıca kadrajı genişletebiliyor.
   Varsayılan 1s/2s karelerinde Stabil destek ve direnç çizgileri, bunların okları
   ve fiyat etiketleri gizlendi. Bu görsel sadeleştirmedir; motor hesapları,
   bağlam süzgeçleri, kartlar ve alarmlar değiştirilmedi. 4s/1g korunur.
2. ASTOR 2s (tarihsel PNG kaldırıldı; Git `a6c0ebe`): önceki yerleşimde çaba/sonuç `!` işaretleri
   altta tarih eksenine taşıyordu; artık yer darsa mumun üstüne taşınır. Yapı
   olayı bulunmadığında aynı işaretlerin yanlışlıkla çizilmemesi de giderildi.
3. ASELS 1g (tarihsel PNG kaldırıldı; Git `a6c0ebe`) ve GARAN 4s (tarihsel PNG kaldırıldı; Git `a6c0ebe`): destek/direnç,
   yapı ve bloklar birlikte gösterilir; uzun TF'lerde katmanlar kaldırılmadı.
   Bu tek karelerin okunabilir olması her piyasa durumunu doğrulamaz.

Görseller `python scripts/stabil_grafik_denetim.py --output <ayrı-dizin>
--kisa-karsilastirma` ile yeniden oluşturulabilir. Tanı amacıyla kullanılan
`stabil_goster=True` çizim seçeneği yalnız karşılaştırma karelerinde varsayılanı
geçersiz kılar; canlı veriye veya `bot_data`'ya yazılmaz.

**12 Aralık tekilleştirmesi:** ISCTR 1s önce/sonra PNG içerikleri birebir aynıydı; iki sütun aynı dosyaya bağlanır. Diğer önce/sonra örneklerinin eşit olduğu anlamına gelmez.
