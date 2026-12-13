# Araştırma Dizini (`docs/arastirma/`)

> **Okuma ilkesi (12 Aralık 2026):** Eski planlar sırf eski oldukları için tutulmaz. Özgün karar, sonuç, ders veya açık iş taşıyan içerik korunur; yerine geçen belgeye eksiksiz aktarılmış tekrarlar kaldırılır. Ham replay kanıtı ve test girdisi, özet belgeden ayrı tutulur. Bu ilke bütün dizinin tek tek denetlendiği anlamına gelmez.

## Nasıl okunmalı?

1. **Bir konuyu anlamak için:** konu rehberi veya kısa bulgu/karar özeti. Hafta sonu konusu için [tek okuma noktası](HAFTA_SONU_ARASTIRMA.md).
2. **Sayıyı sorgulamak için:** aynı belgenin yöntem/kanıt ekleri; kapsam ve kontrol grubunu atlama.
3. **Yeniden üretmek için:** bağlantılı manifest, ham çıktı ve üretici kod. Bunları günlük okuma listesine yükleme.
4. **Plan okumak için:** yalnız açık iş veya özgün tasarım kararı varsa. Tamamlanmış talimatları yeni iş gibi takip etme.

Diğer konuların aynı düzene geçirilmesi henüz tamamlanmadı.

<a id="konu-merkezleri"></a>

## Konu merkezleri

Her satır bir okuma rotasıdır; yeni ölçüm veya canlı uygulama onayı değildir.
Önce ana cevabı okuyun; yöntem/ayrıntı ve ham dosyaya yalnız gerektiğinde geçin.

| Konu / sorunuz | İlk okunacak yer | Gerektiğinde ayrıntı ve sınır |
|---|---|---|
| Stabil/oklar ne anlatıyor? | [Stabil rehberi](STABIL_REHBERI.md) | [Davranış modeli](STABIL_DAVRANIS_MODELI.md), [sorular](STABIL_DAVRANIS_SORULARI.md), [ok kuralları ve tarihsel ölçümler](OK_SISTEMI_2026-11-08.md). Ayrı evren/koşuları toplama. |
| Formasyon, kırılım ve teyitte ne öğrendik? | [Formasyon cevapları](FORMASYON_SONUCLARI.md) | [Replay karar/ölçüm derlemesi](REPLAY_ANA_DERLEMESI.md); aynı dosyanın kanıt dizini üretim dosyalarını gösterir. Replay gerçek teslim değildir. |
| OB/FVG/yapı için ölçüm ne söylüyor? | [Soru cevapları](ARASTIRMA_SONUCLARI.md) | [Sayısal bulgular](ARASTIRMA_BULGULARI.md). Çapa/yön/ATR, örneklem ve sansür tanımı olmadan yüzdeyi kullanma. Raporun kaynak rolü var; yalnız fazla uzun diye silinmedi. |
| Çapraz piyasa bilgisi nasıl kullanılıyor? | [Uygulama ve STRICT_UNKNOWN](CAPRAZ_PIYASA_UYGULAMA.md) | Ham serilerin gerçek kapanış saati ve spot/vadeli ayrımı doğrulanmadan keşif ilişkisi canlı kural sayılmaz. |
| Alarm seçimi ve ampirik beklenti nedir? | [Karar defteri](ALARM_KARAR_DEFTERI.md) | [Tarihli politika](ALARM_POLITIKA_CANLI_2026-11-21.md), [ampirik katman](AMPIRIK_REFERANS.md), [puanlama](PUANLAMA_MIMARISI_2026-10-25.md). “Canlı” adlı tarihsel belge bugünkü env kanıtı değildir. |
| Hafta sonu analizi ne öğrendi/ne eksik? | [Tek sonuç ve ders belgesi](HAFTA_SONU_ARASTIRMA.md) | [Ürün sözleşmesi/açık işler](HAFTA_SONU_UYGULAMA_PLANI.md). Açık kapılar nedeniyle plan silinmedi; scheduler/teslim onayı değildir. |
| AI'a hangi kanıt gidiyor? | [Prompt derleyicisi](AI_PROMPT_DERLEYICI.md) | [Bütçe ve deploy dersleri](../denetim/DEPLOY_KARARLARI_VE_KANIT.md); örnek JSON'lar test/araştırma kanıtıdır. |

## Ortak yöntem ve kanıt

- [Araştırma hattı](ARASTIRMA_HATTI.md): komut, girdi/çıktı, nedensellik ve sansür.
- [Kolon sözlüğü](KOLON_SOZLUGU.md): sayısal dosyayı yorumlamak için alan tanımları.
- [Kova fazı ölçümü](KOVA_FAZI_OLCUMU_2026-10-23.md): ayrı yöntem/kaynak bağı.
- [Grafik okuma örnekleri](GRAFIK_ORNEKLERI.md): kullanıcı sunumu; performans ispatı değil.
- [Replay kanıt dizini](REPLAY_ANA_DERLEMESI.md#kanit-dizini): ayrı sonuç-indeks dosyası kaldırılıp ana derlemeye alındı.

**Saklama kararı:** Alt klasörlerdeki soru bazlı yanıtlar, koşu raporları,
manifestler ve test örnekleri ayrıntılı kanıt katmanında korunur; hepsini ana
okuma sırasına eklemiyoruz. Dosya türüne göre kota uygulanmadı. CSV/JSON'un
özgün ölçüm veya fixture rolü varken yalnız sayıyı azaltmak için silinmedi.
Bu düzenleme bütün araştırma sonuçlarının bilimsel doğruluğunu yeniden ölçmez;
şüpheli/eksik kaynaklı sonuçlar onaylanmış veya aktif kural sayılmaz.

## Veri ve Koşu Çıktı Klasörleri

- `ai_prompt_ornekleri/` — Prompt builder regresyon örnekleri (testlerde kullanılır)
- `hafta_sonu_domain_ornekleri/` — `thy_pgs/kanit.json` (hafta sonu test fixture'ı)
- `hafta_sonu_*_2026_12_04/` — 4 Aralık 2026 hafta sonu koşu verileri
- `sonuclar/` — Geçmiş replay CSV.gz / JSON / RAPOR.md çıktıları
- `stabil_*_2026_11_05/`, `stabil_*_2026_11_06/`, `stabil_100_sonuclar/`, `stabil_soru_seti_v2/` — Stabil replay manifest, hash ve çıktı paketleri

## Gölge deneyleri: yalnız çıkarılan domain bilgisi kaldı

Eski 60 dosyalık işlem/strateji paketi kaldırıldı. Yerine:

1. [Domain dersleri](GOLGE_DOMAIN_DERSLERI.md): raporlardan çıkarılan gözlemler,
   seçilmiş sayılar, kontrol grubu/seçilim sınırları ve ölçüm hataları.
2. [Olay özellikleri](sonuclar/GOLGE_DOMAIN_GOZLEMLERI.csv.gz): 46.773 satır,
   45 kaynak özellik sütunu; işlem giriş/stop/hedef/PNL alanları olmadan.

Bu ikisi bağımsız saf domain replay diye sunulmaz; eski işlem örnekleminden
öğrenilen bilginin ayıklanmış halidir. Diğer doğrudan domain replay klasörleri
korundu. Tam eski paket Git `5ee05e9`; eski offline araçlar artık varsayılan
CSV'lerini bulamayabilir, o sürüm veya açık girdi gerekir.

AI örnekleri iki tarihsel ALARK/BIMAS `denge_v3` test girdisidir; eski 33 varyant
Git `dc08d55` sürümünde. Yeni deneme çıktıları docs yerine `var/` altında üretilir.
