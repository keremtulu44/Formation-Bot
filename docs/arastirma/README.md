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

## Gölge ve prompt sadeleştirmesi — 12 Aralık 2026

- Gölge paketleri **78 → 60 dosya**: eski işlem kapısı/kalibrasyon fazları,
  iki alternatif stop/limit işlem tablosu, duyarlılık ızgarası ve B4 işlem/kör-baz
  satırları kaldırıldı. Bu, kalan domain sonuçlarının tamamının bağımsız saf
  replay olduğu anlamına gelmez; bir kısmı işlem örneklemine koşullu ölçümdür.
- **Korunanlar:** gölge v2 ana raporu/özet ve `mod0_baz.csv.gz`; dönüş anatomisi,
  iptal, MTF, kâr sonrası domain gözlemleri, süreç, tepki, sonuç anatomisi,
  karantina ve endeks ölçümleri. Zincirde giriş/domain incelemeleri, harita/ok
  zamanlama ve tehlike eşlemeleri, araçların kullandığı baz girdiler ve son
  negatif kapı/özetler kaldı. Gölge dışındaki doğrudan OB/FVG/MS/Stabil replay
  klasörlerine bu işlemde dokunulmadı.
- Alternatif stop/limit dosyalarının her birinde **46.773 satır** var: `mod`
  alanından önceki 48 ortak sütunun 47'si (`frende` hariç) bazda aynı değerlerle
  bulundu. Bu domain/gözlem alanları tek bazda korunuyor; `frende` ve sonraki
  işlem uygulaması/sonuç farkları silinen varyantların parçasıdır. Bu kontrol
  deneylerin bütün semantiğinin eşdeğer olduğu iddiası değildir.
- AI prompt örnekleri **35 → 2 dosya**: ALARK/BIMAS `denge_v3` metinleri
  `test_compact_test_drafts_preserve_visible_graph_and_replay` tarafından okunur;
  eski v1…v8/kompakt varyantlar kaldırıldı. Güncel AI cevapları veya canlı alarm
  örnekleri değildir. Yeni deneme çıktıları docs yerine Git dışı `var/`'a yazılmalı.
- Kaldırılan tam sürümler Git `dc08d55`; ek kaynak/hash yedeği Git dışı
  `var/refactor-backups/shadow-prompts-01/` içinde. Bu uzak backup değildir.
