# Kaynak içinden çıkarılmış doğrudan parçalama planı

**12 Aralık 2026 · Refactor öncesi tarihsel kaynak kesiti. KAP, Doctor, AI, komut handler, grafik Stabil/zone ve scan yardımcı hedefleri uygulandı. Güncel kapsam/uyum/doğrulama kaydı NITELENDIRME.md içindedir; app/notifier için sahiplik incelemesi hâlâ ön koşuldur.**

[Genel geçiş planı](DUZENLEME_PLANI.md) · [Fonksiyon/sınıf kesiti](PARCALAMA_KESITI.csv)

## Okuma kapsamı ve bu belgenin farkı

Sekiz parçalama adayı dosyada **312 üst-seviye fonksiyon/sınıfın** adları, decorator dahil satır aralıkları, kaynak SHA256'sı, aynı dosyadaki aday sembol bağları ve `_pkg` üzerinden geç bağlanan adlar çıkarıldı. Ayrıca aşağıda belirtilen gövdeler, kurulum/registry bölümleri ve tüketici yüzeyleri doğrudan okundu. CSV sınıf yöntemlerini ayrı ayrı taşımayı emretmez; bir sınıf tek kayıt olabilir.

**Bu, 2.100 dosyanın tamamının satır satır insan benzeri semantik okumasının yapıldığı iddiası değildir.** Mevcut envanter bütün dosyaları kapsar; buradaki doğrudan refactor kararı sekiz hedef dosyayla sınırlıdır. CSV'deki AST ad eşleşmeleri tam serbest değişken/çağrı çözümlemesi değildir; taşıma kodunu otomatik üretmek için kullanılmaz. Satırlar kaynak hash'i aynı olduğu sürece geçerlidir.

Bu belge genel plandaki bazı önerileri daraltır: **ilk turda `bot/commands.py` paketle değiştirilmez; `grafik` güven fonksiyonları dışarı alınmaz; KAP arşiv ve bağlamı ilk adımda ayrılmaz.** Aşağıdaki kaynak gerekçeleri bu dosyalarda genel ağaç önerisine göre önceliklidir.

## 1. bot/commands.py: dosyayı koru, handler gövdelerini çıkar

### Kaynakta görülen bağlar

- 98 civarı `import main as _pkg`: bağımlılıklar çağrı anında `main` üzerinden okunuyor.
- 731–1058: `_komut_ai`, `_ai_isi_calistir`, `_ai_sohbet_chat_id`, `_SohbetKomutu`; 1058'de `_komut_sohbet = _SohbetKomutu()` **tekil örnek** oluşturuluyor.
- 2318–2995: grafik tazelik sabitleri/yardımcıları, `_komut_grafik`, grafik işçisi ve altyazı hazırlama.
- 3080: `TELEGRAM_KOMUTLARI` fonksiyon/nesne referanslarını tutuyor. 3162 ve 3170'de public/DM listeleri de handler **nesne kimliklerine** bağlı.
- 3398–3444: `_telegram_komut_katmanini_kur` zaten `transport.telegram.komut_katmanini_kur` çağrısına delege ediyor; listener factory ve yardımcılar `_pkg` üzerinden veriliyor. Burada yeniden Telegram taşıma katmanı yazmaya gerek yok.
- `bot/__init__.py` bu adları dışa aktarıyor; `main.py` facade yüzeyini alıyor ve paket tamamlanırken eksik main adları sonradan bağlanabiliyor.

### Doğrudan taşıma kararı

| Yeni dosya | Çıkarılacak semboller | Eski dosyada kalacak |
|---|---|---|
| `bot/command_handlers/ai.py` | `_komut_ai`, `_ai_isi_calistir`, `_ai_sohbet_chat_id`, `_SohbetKomutu` | `_komut_sohbet` örneğinin **tek yerde** oluşturulması, registry ve eski adlarla yönlendirme |
| `bot/command_handlers/charts.py` | `_grafik_tazelik_esigi_dk`, `_grafik_cache_tazelik_durumu`, `_grafik_derin_gunluk_kaynak_mi`, `_grafik_tazele`, `_komut_grafik`, `_grafik_isi_calistir`, `_grafik_isi_yurut`, `_grafik_ozet_metni`, `_kare_altyazisi` | Registry, eski adlar; cooldown sabiti/değişken sahipliği gövdelerden çıkarılmadan önce belirlenir |
| `bot/command_handlers/notes.py` | `_komut_not`, `_komut_notlar`, `_komut_not_sonuc`, `_komut_not_sil` | Menü/registry ve diğer komutlar |
| `bot/command_handlers/manual_scan.py` | `_manuel_tarama_istegi`, `_komut_tara`, `_manuel_tarama_mesaji_gonder`, `_manuel_istegi_bitir`, `_manuel_tarama_tamamla`, `_istek_tam_evrende_tamamlandi`, `_calistir_istek_taramasi`, `_bekle_veya_tarama` | Tarama istek kuyruğunun tek sahibi; şimdilik main/state yüzeyi |

**İlk PR'da taşınmayacak:** status/health hesapları, `TELEGRAM_KOMUTLARI`, public yetki listeleri, webhook kurulumu ve mod geçişi. Bunlar yukarıdaki handler'lar sabitlenince ayrı ele alınır.

**Bağ çözme:** Eski wrapper, yeni gövdeye dar bağımlılıklar veya çağrı anında çözülen uyum nesnesi verir. `from yeni import _komut_ai` tek başına monkeypatch uyumu garantisi değildir. `_komut_sohbet` ikinci kez oluşturulmaz, registry iki farklı handler nesnesiyle kurulmaz.

**Kontrol:** `tests/test_patch_yuzeyi.py`, `tests/test_command_user_journeys.py`, `tests/test_ai_chat_telegram_commands.py`, `tests/test_grafik_istegi.py`, public komut/yetki testleri. Önce eski ad yamalandığında yeni gövdenin bunu gördüğünü kanıtlayan karşı örnek yazılır.

## 2. kap/baglam.py: özgün modül sınırları dosyanın içinde zaten var

Başlangıç docstring'i tek dosyanın otomatik birleştirilmiş olduğunu söylüyor. Dosyada **14 `# Kaynak: bistman/...` sınırı** mevcut. Bölme çizgisini dosya büyüklüğünden tahmin etmek yerine bu gerçek sınırlar kullanılır:

| Kaynak satır bölgesi | Gerçek içerik | Önerilen dosya |
|---|---|---|
| 83–281 | Türkçe normalize etme, cümle/metin araçları | `kap/parsing/text.py` |
| 282–353 | `UnparsableDate`, tarih parse, UTC/TR dönüşümü | `kap/parsing/dates.py` |
| 354–550 | `Money`, tutar/para birimi parse | `kap/parsing/money.py` |
| 551–834 | `HistoryRow`, HTML tablo/body/history ayrıştırma | `kap/parsing/history.py` |
| 835–1052 | Satış/duruş/polarite kanıtı ve `EventAmount` | `kap/parsing/evidence.py` |
| 1053–1180 | Disclosure/Fundamental veri tipleri ve kaynak protokolleri | `kap/models.py` |
| 1181–1361 | `Route`, `route`, push sınıflandırması | `kap/routing.py` |
| 1362–1572 | `TickerResolver` ve isim eşleştirme | `kap/resolver.py` |
| 1573–1860 | KAP hataları, light/detail parse, `KapClient`, retry | `kap/client.py` — ilk turda birlikte |
| 1861–2046 | Şirket listesi parse/fetch/çözümleme | `kap/companies.py` |
| 2047–2092 | `PublishedRow`, dönem/as-of finansal snapshot | `kap/fundamentals.py` |
| 2093–2340 | Topic/Origin, `ArchiveCandidate`, `make_candidate`, `build_packet` | `kap/packet.py` |
| 2341–3385 | Seans bağlamı, SQL şeması/migration, `AlarmArchive`, salt-okunur alarm bağlama | `kap/archive_context.py` — ilk turda birlikte |
| 3386–son | Kanıt çıkarımı, ingest/sync ve `KapCollectorService` | `kap/collector.py` |

**Neden tek adımda 14 dosya değil?** Örneğin `ArchiveCandidate` model bölümünde değil paket bölümünde ve `make_candidate` routing kullanıyor. `Origin` hem paket hem arşiv sözleşmesine ait. Bölge sınırı özgün kaynak izi sağlar; bağımsız/çevrimsiz modül olduğunun ispatı değildir.

**Sıra:** text/dates/money → modeller ve routing → history/evidence/resolver → client/companies → packet/fundamentals → archive_context → collector. Her dilimde ilgili sabitler, regex'ler, Decimal kuralları, dataclass decorator'ları ve hata sınıfları da sahipleriyle taşınır. HTTP istemcisi ile `_retry_after_seconds` ilk adımda ayrılmaz; `cap=MAX_RETRY_AFTER` default'u import anında çözülüyor.

**Korunacaklar:** `kap/baglam.py` ve kökte `kap_baglam.py` eski API'yi sunar. `__all__`, exception sınıf kimlikleri, SQLite tablo/migration ve known_at zamanı değişmez. `AlarmArchive` ile `kap_baglami_ekle` ilk turda ayrılmayarak yeni storage/context döngüsü önlenir.

**Kontrol:** `tests/test_kap_integration.py`, `tests/test_ai_prompt_kap_integration.py`, `tests/test_kap_dm_ve_sektor_yogunlugu.py` ve KAP kullanan hafta sonu testleri. Canlı KAP çağrısı refactor kabul ölçütü olarak zorunlu değildir; sahte transport ve arşiv fixture'ları kullanılır.

## 3. ai_prompt/client.py: dört somut sınıf sınırı var

| Kaynak sembol | Hedef | Beraber taşınması gereken bağ |
|---|---|---|
| 63/77/93 `AIAttemptRecord`, `AIAskResult`, `AIProviderClient`; 466 `ModelCatalogError` | `ai_prompt/providers/types.py` | `AIClientResult = AIAskResult` aynı sınıfa alias kalmalı; facade yeni sınıf üretmemeli |
| 185–459 `ApiWrapperClient` | `ai_prompt/providers/wrapper.py` | `_normalize_wrapper_ask_url`, `_validate_api_wrapper_model`, model alias sabitleri; budget ve timeout yardımcıları |
| 714–1043 `ChatCompletionsClient` | `ai_prompt/providers/chat.py` | `_normalize_chat_api_base_url`, `_chat_content_text`, `_openai_delta_text`, `ModelCatalogError` |
| 1046–1262 Gemini metin çıkarımı ve `GeminiFreeClient` | `ai_prompt/providers/gemini.py` | `_extract_gemini_text`; `fit_chat_messages`, `_chat_messages_as_prompt`, ortak tipler |
| 1265–son `AIClientRouter` | `ai_prompt/router.py` | `from_env` üç istemciyi kuruyor; provider fabrikaları/types bağımlılığı router → providers olmalı |

**Ortak modül kararı:** `_build_timeout`, `_validated_read_timeout`, `_clean_env_value` için küçük provider support; `fit_chat_messages`, kısaltma ve prompt birleştirme için message-budget modülü. CSV'deki `support.py` tek geçici adaydır; bütün yardımcıları kalıcı bir torbaya doldurmak hedef değildir.

`client.py` export cephesi kalır. 9.000 UTF-16 sınırı, cooldown, fallback sırası, injected httpx transport ve injected clock değişmez. Başlangıç sabitlerinin bir bölümü default argümanlarda kullanılıyor; yalnız sınıf gövdelerini kesip almak yetmez.

**Kontrol:** `tests/test_ai_client.py`, `tests/test_ai_chat_telegram_commands.py`, istemci protokol/bütçe ve APIWrapper testleri. Provider anahtarı veya gerçek çağrı gerekmez.

## 4. deploy_check.py: ilk önce ortak rapor durumunu çöz

Kaynakta 51'de `REPO_ROOT = Path(__file__).resolve().parent`, 58'de `_sayac`, 87'de `satir` sayacı artırıyor. 1561'deki `main()` kontrolleri sırayla çalıştırıp bu ortak sonucu raporluyor.

**Önce yapılacak:** `operations/doctor/report.py` içinde tek rapor nesnesi; eski `satir/bolum` bunu kullanır. Her kontrol kendi sayaç kopyasını oluşturamaz. İsteğe bağlı parametreyle report/root vermek mevcut monkeypatch testlerini bozmadan tasarlanmalı.

**Sonra:** `kontrol_repo` (234) ve `kontrol_bagimlilik_guvenligi` (312) → `operations/doctor/local.py`; grafik kontrolleri (917–1021 yardımcılarıyla) → `graphics.py`. Başlangıçta `main`, env helper'ları, Telegram/Supabase/Render kontrolleri yerinde kalır.

**Kritik yol:** Yeni modülde `Path(__file__).parent` kullanmak depo kökünü `operations/doctor` yapar. REPO_ROOT girişten verilmeli veya tek kök çözümleyici kullanılmalı. `--skip-network` ve gerçek mesaj opt-in bayrakları aynı kalmalı.

**Kontrol:** `tests/test_deploy_check.py`, offline CI seed + grafik smoke; rapor sayıları/exit kodu ve sır maskeleme aynı sözleşmede.

## 5. grafik/render.py: her çizim fonksiyonu bağımsız değil

- Dosya ilk iki satırında **`_guven_satirlari/_guven_ciz` render↔kare döngüsünü kırmak için burada** deniyor. Önceki genel planın bu ikisini dışarı çıkarma fikri ilk tur için geri çekildi.
- 22'de `import grafik as _pkg`; 356–368 `_kare_ciz_modlu`, thread-local `_mod_kapsami` içinde `_pkg._kare_ciz` çağırıyor. Bu bağ ve Matplotlib seri çizim davranışı korunmalı.
- 370'ten başlayan `_kare_ciz`, sade görünümde çizilmeyen katmanları metadata'ya işliyor. Buradaki bilinçli görünüm seçimi veri kaybı diye değiştirilmez.

**İlk gerçek çıkarım:** `_stabil_katman_gorunmuyor` (1054), `_stabil_ciz` (1070), `_stabil_direnc_ciz` (1406) → `grafik/stabil_layers.py`. PALET/SABITLER core'daki aynı thread-local yüzeyden okunur; yeni global kopya oluşturulmaz. İkinci dilim `_zone_kunye` (808), `_zone_ciz` (824) → `grafik/zone_layer.py`.

**Yerinde:** `ciz`, `_kare_ciz_modlu`, `_kare_ciz`, güven çizimleri; mevcut geometry/markers/panels/overlays tekrar oluşturulmaz. Sadece iki yeni katman modülü yeterli; ilk adımda `layers/` altında çok sayıda dosya açmak gereksiz.

**Kontrol:** grafik gorsel5/sag_serit/veri_guvenilirligi/teslim testleri; sade moddaki metadata, destek/direnç, paralel render ve mevcut patch yüzeyi.

## 6. bot/scan.py: önce hazır yardımcılar; dev fonksiyonu kesme

**Çıkarılabilir birinci grup:** `create_yahoo_pacer` (190), `_repair_intraday_1h` (218), `fetch_1h_stocks_paced` (251) → `bot/scan_data.py`. Ancak fetch gövdesi `_pkg._shutdown_requested`, `_pkg.fetch_yfinance_1h`, `_pkg.datetime` ve logger okuyor. Saf veri modülü değil; shutdown/clock/fetch bağımlılıkları açık bir tarama adaptörüyle verilmeden genel `data/` paketine konmamalı.

**İkinci grup:** `_load_domain_runner` (451), `_completed_domain_frames` (469), `_domain_results_for_notification` (595), `_endekse_gore_guc` (638), `_goreli_guc_satiri` (664) → `bot/scan_context.py`; aynı tur domain cache'inin tek sahibi korunur.

**Şimdilik yerinde:** 697'deki `scan_all_stocks`. Gövdesinde live_state.begin_scan, fetch pencere seçimi, boşluk tamiri, sayaçlar, taze domain cache'i ve aday koleksiyonları beraber. Bunu aralıklardan kesip dağıtmak bağlamı ve hata kurtarmayı bozabilir. Önce yardımcılar çıkarılır; ardından tur-sonucu nesnesi ve her aşamanın giriş/çıkışları ayrı tasarlanır. `_grafikleri_tur_sonunda` ve full-universe kararı da ilk dilimde yerinde.

**Kontrol:** `tests/test_candle_flow_reliability.py`, `tests/test_concurrent_command_data.py`, kapanmış mum, cache/fallback, domain/Stabil sıra ve `send_alerts=False` senaryoları.

## 7. bot/app.py ve notifier/api.py: hemen bölmeyeceğim iki yer

**app:** 267'deki main_loop, startup_ready işareti, store/notifier kurulumu ve runtime referanslarını yönetiyor; 304 civarında store salt okunur kuruluyor. Bağımlılık sahipliğini ayırmadan kurulum bölümünü başka dosyaya kesmek, aynı referansın main ve bot arasında ayrışmasına yol açabilir. İlk partide yerinde; açık bootstrap sonucu ve kapanış sahibi tasarlandıktan sonra ayırma.

**notifier:** TelegramNotifier tek sınıfta state ve yöntemleri bağlı tutuyor. `_kart_imza_kaydet` ile `_dm_imza_kaydet` (1418/1430) farklı anahtar ve TTL/gün mantığı kullanıyor; bunları tek generic dedup'a çevirmek yalnız taşıma değildir, davranış değişimidir. İlk partide sınıf yerinde. Sonraki hazırlık, yöntemlerin okuduğu/yazdığı `self` alanlarını ve lock sahipliğini tek tek çıkarmak; sonra policy/state bileşenlerine delegasyon. Mevcut main/auxiliary outbox'lar birleştirilmeyecek.

Bu iki dosya için CSV'deki **yerinde** kararı bilinçlidir; büyük oldukları için hazır bir güvenli kesim varmış gibi gösterilmez.

## 8. Bu okumaya göre ilk uygulanacak sıra

1. KAP text/dates/money: dar yaprak modüller, eski export yüzeyi aynı.
2. Doktor rapor sayacı/root sahipliği ve iki yerel kontrol.
3. AI ortak tipler → provider'lar → router, ayrı küçük partiler.
4. bot komutları: notes → AI → grafik; registry ve setup şimdilik aynı dosyada.
5. Grafik Stabil katmanları; güven/döngü yüzeyi yerinde.
6. Scan fetch/context yardımcıları; main loop ve dev scan gövdesi şimdilik aynı.
7. Ancak state/lock/bağımlılık sahipliği çıkarıldıktan sonra notifier ve app.

Veri güvenliği yamaları ayrı iş hattıdır; R-01/R-02 düzeltmesi bu taşımalara karıştırılmaz. Yeni dosyalara veri yolu/SQL şeması taşınması gerekmez. Kökte büyük namespace değişikliği veya toplu `src` dönüşümü bu ilk dizide yok.

### İlk dilim için gerçekçi dosya yapısı

```text
bot/commands.py                  # registry + uyum + henüz çıkarılmamış komutlar
bot/command_handlers/{notes,ai,charts,manual_scan}.py
bot/scan.py                      # tur sahibi
bot/scan_data.py
bot/scan_context.py
kap/baglam.py                    # uyum ve henüz çıkarılmamış I/O/collector
kap/parsing/{text,dates,money}.py # ilk KAP partisi; öteki modüller kademeli
ai_prompt/client.py              # eski dış API
ai_prompt/providers/{types,support,wrapper,chat,gemini}.py
ai_prompt/router.py
grafik/render.py                 # çizim orkestrasyonu ve güven
grafik/stabil_layers.py           # ilk grafik partisi
grafik/zone_layer.py              # ikinci grafik partisi
operations/doctor/{report,local,graphics}.py
deploy_check.py                  # CLI + kalan kontroller
```

Her taşıma sonrası eski ad/nesne kimliği, import sırası, kök yol ve patch davranışı kontrol edilmeden sonraki partiye geçilmez. **Bu bir uygulama önerisidir; otomatik kes-yapıştır listesi veya semantik onay değildir.**
