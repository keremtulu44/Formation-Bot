> **Galeri sadeleştirildi:** Yalnız [10 örneklik ana galeri](../README.md) güncel dosya listesidir. Aşağıdaki sayılar özgün koşuya aittir; bütün PNG dosyaları artık depoda değildir.

# Sağ fiyat şeridi — gerçek veriyle önce / sonra

Bu örnekler `backfill_data` arşivinin **16 Ekim 2026** kesitidir; canlı fiyat
değildir. Dört sembol × dört TF, üretim grafik sistemiyle yeniden çizildi.
Önceki grafiğe ve yeni grafiğe aynı satırdan bakabilirsiniz:


## Yapılanlar

- Son fiyat dolu renkli çip olarak kalır; destek ve direnç etiketleri de diğer
  seviye etiketleri gibi ince renkli çerçeveyle ayrışır. Mevcut renk anlamları,
  fiyatlar, kutu dolum bilgileri ve yapı adları değiştirilmedi.
- Kaydırılan etiketlerin lider çizgisine sabit piksel boşluğu bırakıldı; çizgi
  hâlâ ilgili gerçek fiyat seviyesine bağlanır. Son fiyat yerinden kaydırılmaz.
- Uzun etiketler `…` ile kesilmek yerine satıra sarılır; birleşen etiketlerdeki
  tekrarlı ve farklı parçalar da korunur. PH/PL gibi yapı rolü, son fiyatla aynı
  seviyedeyken sırf fiyat tekrar ediyor diye artık gizlenmez.
- 16 örneğin tümü üretildi; sağ şerit metaverisinde bu örneklerde sıfır yer
  darlığı atlaması ve sıfır kaynak kotası elemesi kayıtlı (`sonuclar.json`).

**Sınır:** Var olan odak görünümü ve şerit kaynak kotaları değiştirilmedi;
aşırı yoğun bir karede fiziksel yer yetersizliği veya önceki kota politikası
hâlâ etiket eleyebilir. Dolayısıyla her olası karede tüm adayların ekranda
olduğu garanti edilmez; sayılar metaveride bildirilir. Bu değişiklik yeni bir
veri veya sinyal filtresi eklemez. Görsellerde formasyon adayı yoktur.

Üretim: `python scripts/stabil_grafik_denetim.py --output <dizin> --symbols
AKBNK ASTOR ASELS GARAN --tfs 1h 2h 4h 1d`. Kaynak hashleri ve diğer 17
sembollük örnekler [önceki incelemede](../gercek_veri_denetimi_2026_10_16/README.md).
