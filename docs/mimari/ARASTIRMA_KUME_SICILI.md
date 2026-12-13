# Araştırma ve bilgi kümeleri sicili

12 Aralık 2026 · [Nitelendirme merkezi](NITELENDIRME.md)

## Kapsam

Tüm izlenen araştırma dosyaları otomatik [küme envanterinde](envanter/KUMELER.csv) kapsanır. `docs/arastirma/<konu>/sonuclar/<koşu>/` ve konu içindeki deney paketleri ayrı küme kimliği alır. Eski yollar `docs/arastirma/YERLESIM.csv` ile izlenir. Bu, her CSV satırının veya deney sonucunun doğrulandığı anlamına gelmez. Aşağıdaki sicil kümelerin nasıl değerlendirileceğini ve kaynakta doğrulanan başlıca bağlantıları kaydeder.

## Kanıtlı ilişkiler ve koruma kararları

| Bilgi ailesi | Kaynak / üretim / tüketim kanıtı | Nitelendirme ve koruma |
|---|---|---|
| Native OHLCV | `backfill_data/`; `research/arsiv.py::arsiv_dizini` çevresindeki varsayılan kök ve CSV okuma; `docs/denetim/NATIVE_VERI_GELISI_2026-11-19.md` | Kaynak veri arşivi. 2h/4h native ve türetilmiş geçmiş birbirine karıştırılmamalı. Sağlayıcının gelecekte aynı veriyi vermesi garanti değil; ham veri/manifest birlikte korunmalı. Bu turda tüm barlar tekrar doğrulanmadı. |
| Çapraz piyasa arşivi | `capraz_piyasa_data/`; `docs/arastirma/capraz_piyasa/CAPRAZ_PIYASA_UYGULAMA.md`; `config.py` makro sembol/kapanış sınırlamaları | Referans seriler; BIST ve makro seansları farklı. Veri olması alarm uygunluğu kanıtı değil. |
| Ampirik referans | `ampirik_referans.py::OLCUM_SURUMU`, `OLCUM_KAYNAGI`, `KAYNAK_TABLOLARI` → `ARASTIRMA_BULGULARI.md` / `FORMASYON_SONUCLARI.md` | Manuel aktarılmış sayılarla canlı metne bağlanan araştırma. Belge runtime'da okunmasa da bilgi bağımlılığıdır. Güncel arşiv eklemek sabitleri kendiliğinden güncellemez. Parite doğrulaması açık. |
| Stabil destek/direnç/ok araştırmaları | `STABIL_REHBERI.md`, `domain_engines/STABIL_KAYNAK_NOTU.md`, `docs/arastirma/stabil_*` kümeleri; `domain_engines/05_stabil.txt` kaynak hash kontrolü `deploy_check.py` | Kaynak spesifikasyonu, araştırma, proxy ve açık sorular ayrı statüler. Aynı ailede bulunmaları bütün araştırmanın canlıya entegre olduğu anlamına gelmez. Native eksikliği/ölçülmemiş sorular arşivde korunmalı. |
| Hafta sonu fiyat/domain/yapı/bölge | `research/hafta_sonu_domain_kopru.py` manifest/summary/JSONL okur; `research/hafta_sonu_soru_ozet.py` farklı klasörlerdeki karar ve sonuç CSV'lerini birleştirir | Klasörler bağımsız çöpler değil, birbirinin baseline/çıktı tüketicisi. CLI parametreleriyle taşınan yollar tam-yol atıf taramasında eksik görünebilir. Yeniden üretim için komut + girdi manifesti birlikte gerekli. |
| Araştırma → uygulama köprüsü | `weekend_analysis/decisions.py` doğrudan `research.causal_alarm_replay`, `research.hafta_sonu_domain_kopru`, `research.hafta_sonu_fiyat_sorulari`, `research.hafta_sonu_karsilastirma`, `research.hafta_sonu_yapi_kopru` import eder | `research/` bütünüyle canlıdan kopuk kabul edilmemeli. Bu modülleri yalnız klasör adına bakarak taşıma/silme uygulama yolunu bozabilir. Gerçek opt-in aktivitesi bu turda ölçülmedi. |
| Hareket kapsam çıktıları | `research/hareket_kapsam.py::OUT`; `research/hareket_kapsam_ozet.py` KARARLAR/HAREKETLER CSV.gz okur | Üretim → özet bağlantısı mevcut. Yalnız özet raporu korumak ayrıntılı tekrar incelemeyi kaybettirebilir. Ham girdiler/komut doğrulanmadan yeniden üretilebilir işareti verilmeyecek. |
| Gölge zincir giriş zamanlaması | `research/harita_giris_zamanlama.py` varsayılan plan/defter/çıktı ve backfill 1d/1h okumaları | Kök `sonuclar/` ignore politikası ile docs altındaki korunan özetler farklı. Git dışı büyük ara defterlerin bulunmaması yanlışlıkla veri bütünlüğü onayı sayılmamalı. |
| Prompt ve hafta sonu kanıt örnekleri | `docs/arastirma/ai/ai_prompt_ornekleri/`, `hafta_sonu_domain_ornekleri/`; mevcut `docs/arastirma/README.md` fixture açıklaması ve envanter test atıfları | Araştırma klasöründeki fixture ayrı değer taşır. Gerçek olay/sentetik olay ayrımı korunmalı; tüm JSON'lar aynı saklama sınıfına alınmamalı. |
| Tarihli denetim raporları | `docs/denetim/`, `docs/README.md` | Geçmişte hangi kanıtın bulunduğunu gösterir. Bugünkü servis sağlığı değildir; eski raporlar güncelmiş gibi yeniden etiketlenmez. |
| Görsel kanıt | `docs/gorseller/`, SHA256 eşitlik grupları | Aynı bayt “önce/sonra” dosyaları farklı adla sunulmuş olabilir. Eşitlik başarı farkı olmadığını gösterebilir ama tek başına hatalı kanıt veya gereksiz kopya hükmü vermez. Bağlam incelenecek. |

## Her kümenin tamamlanma sözleşmesi

Bir küme yalnızca envantere girdi diye tamamlandı sayılmaz. Dosya/deney düzeyindeki incelemede aşağıdaki soruların cevabı veya açık “bilinmiyor” kaydı bulunmalı:

1. Hangi soruyu cevaplıyor? Sonuç olumlu, olumsuz, proxy veya açık mı?
2. Ham veri ve provider sürümü, native/resample, evren, TF ve zaman aralığı nedir?
3. Komut, parametreler, kod sürümü ve girdi hash'leri var mı?
4. Ham çıktı → aggregate → okunabilir rapor bağlantısı kurulmuş mu?
5. Sonucu canlıda kim tüketiyor? Sabite elle aktarım mı, dosya okuma mı, yalnız referans mı?
6. Hiç tüketilmiyorsa araştırma gereği mi, entegrasyon eksikliği mi, yerine yenisi mi geçti?
7. Test fixture'ı veya domain kaynak/hash bağı var mı?
8. Tek kopya mı? Yeniden üretim gerçekten denenmiş mi, yalnız teorik mi?
9. Arşivlenirse mantıksal kümenin bütünü ve geri getirme yolu korunacak mı?

## Düzenleme güvenlik kapıları

- **Birleştirme:** İki belgenin aynı konu olması aynı sonuç ve yöntem olduğu anlamına gelmez. Eski raporun kaynak kimliği korunur.
- **Dış arşiv:** İçerik hash manifesti + konum + restore komutu + test fixture stratejisi olmadan yapılmaz.
- **Silme:** SHA eşitliği veya atıf bulunmaması yeterli değildir. Kullanıcı onayı ve dosya bazında gerekçe gerekir.
- **Aktif sayma:** İçe aktarılmak çalıştırılmak, çalıştırılmak etkili olmak, etkili olmak başarılı olmak değildir.
- **Yeni ölçüm:** Öncekini sessizce ezmez; ölçüm sürümü ve yerine geçme nedeni kaydedilir.

## Kalan işler

Makine kapsamı tüm dosyalarda, semantik inceleme ise yukarıdaki ailelerde ilk dilimdedir. `sonuclar/` altındaki her deneyin girdi/manifest/komut ve sonuç geçerliliği tek tek doğrulanmadı. Otomatik küme sicilindeki dış import/atıf sütunları başlangıç ipucudur; eksik atıf “kullanılmıyor” demek değildir.
