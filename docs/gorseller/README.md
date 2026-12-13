# Sistem çıktıları — 10 örnek

Bu galeri, projeyi okuyan kişiye/AI'a **hangi tür grafikler üretildiğini** gösterir.
Güncel canlı deploy veya Telegram teslim kanıtı değildir. Depoda yalnız bu on
PNG saklanır; tarihsel kalabalık kareler Git `a6c0ebe` sürümünde bulunabilir.

## Alarm durumları — üretim çizim zinciri, sentetik veri

Aynı `grafik.anlik_goruntu` → `grafik.ciz` yolu kullanılmıştır. Bunlar gerçek
hisse verisi veya performans sonucu değildir; altı farklı kart durumunu anlatır.

| Örnek | Ne anlatır? |
|---|---|
| [Üçgen · teyit](ornek_galeri/ornek_ucgen_teyit_1g.png) | Formasyon, teyit, domain katmanları ve seviye sunumu |
| [Bayrak · aday](ornek_galeri/ornek_bayrak_aday_4s.png) | Henüz teyit olmayan adayın sunumu |
| [Flama · teyit](ornek_galeri/ornek_flama_teyit_4s.png) | Direk ve flama geometrisi |
| [Kama · hazırlık](ornek_galeri/ornek_kama_hazirlik_1g.png) | Hazırlık aşaması ve kritik bant |
| [Üçgen · geçersiz](ornek_galeri/ornek_ucgen_gecersiz_1g.png) | Teyit sonrası karşı kanıt/geçersizleşme |
| [Üçgen · retest](ornek_galeri/ornek_ucgen_retest_4s.png) | Kırılım sonrası banda dönüş |

## Gerçek arşiv verisi — dört zaman dilimi

16 Ekim 2026 kesitinden, üretim grafik zinciriyle oluşturulan sağ-şerit
örnekleridir. Güncel fiyat değildir; bu incelemede formasyon adayı eklenmemiştir.

| Örnek | Ne anlatır? |
|---|---|
| [AKBNK · 1s](sag_serit_2026_11_09/AKBNK_1h.png) | Kısa TF görünümü ve fiyat şeridi |
| [ASTOR · 2s](sag_serit_2026_11_09/ASTOR_2h.png) | İki saatlik görünüm |
| [GARAN · 4s](sag_serit_2026_11_09/GARAN_4h.png) | Daha geniş bağlam ve katmanlar |
| [ASELS · 1g](sag_serit_2026_11_09/ASELS_1d.png) | Günlük grafik görünümü |

## Bakım kuralı

Yeni örnek gerekiyorsa on örnekten birinin yerine seçilir; tarihli çıktı dizileri
tekrar Git'e topluca eklenmez. Araçlar deneme PNG'lerini Git dışı `var/` altında
üretmelidir; eski üreticilerin docs varsayılanıyla çalıştırılması dosya sayısını
artırabilir. Mevcut araştırma araçları yeniden yazılmadı; eski pano girdileri
artık bulunmayabilir ve tarihsel karşılaştırma için eski Git sürümü gerekir.
JSON sonuç/manifestleri tarihsel koşu kaydıdır; içlerindeki her PNG adının bugün
mevcut olduğu varsayılmaz. Bulgular ve uyarılar [grafik tasarımında](../tasarim/GRAFIK_TASARIM.md),
sentetik örneklerin üretim yöntemi [örnek galeri açıklamasında](ornek_galeri/README.md).
