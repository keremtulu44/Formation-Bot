# Dosya ve veri nitelendirmesi

İlk inceleme: **12 Aralık 2026** · Durum: **Envanter + kritik akışların ilk kaynak incelemesi; dosya bazında insan denetimi tamamlanmadı.**

Mevcut [depo ağacı](../YAPI.md) ve [import gezgini](DOSYA_HARITASI.html) temel alınır. Bu belge onların yerine ikinci mimari kurmaz. Dosya silme/taşıma ve runtime değişikliği yapılmadı. Canlı servis, uzak depolar, restore ve gerçek mesaj teslimi bu incelemede doğrulanmadı.

## Yerel doğrulama — 2 Ocak 2027

CI/araç turu sonrası izole yerel koşu (Python **3.11.2**, DATA_DIR ve loglar Git
dışı `/tmp/fb-*` dizinlerinde; Telegram/Supabase env alanları boş):

- Tam pytest `pytest -q -n auto --maxfail=1 -rs --durations=15`:
  **6.785 geçti / 44 atlandı / 0 başarısız**, süre **471,82 sn (7 dk 51 sn)**.
  (İlk koşuda 3 test + 2 setup hatası `mcp`/`uvicorn` kurulu olmadığı içindi;
  `scripts/install_deploy_dependencies.sh` koşulup mcp 1.30.0 + uvicorn 0.41.0
  kurulduktan sonra `tests/test_mcp_server.py` 22/22,
  `tests/test_python_environment_policy.py` 5/5 geçti. Yani o kırmızılar depodan
  değil sandbox ortamından geliyordu.)
- xdist `-n 2` ile süre **453 sn (7 dk 33 sn)**; CI'daki seri koşu ~21 dk idi.
- `ruff check .` temiz (TID251 dahil: yeni kodda `main` import'u yasak).
- `scripts/dosya_haritasi.py --check`, `scripts/nitelendirme_envanteri.py --check`
  ve `scripts/kod_konu_dizini.py --check` temiz; üretilmiş kayıtlar bu turda yenilendi.
- `tests/regresyon/` beş scripti (triangle, breakout, flag, pennant, tarama_zamani)
  bağımsız koşuldu: hepsi exit 0, tarama_zamani **102/102**. accuracy/forward
  `FORMATION_BOT_EXPLORATORY_DATA_DIR` ile geçici önbellekte exit 0.
- `scripts/dosya_dogrulama.py`: 1.877 dosyada **0 hata**, 228 uyarı dosyası
  (tür sayıları: 227 `bar_sifir_hacim`, 1 `bar_ohlc_geometri`,
  1 PowerShell kontrolü yok; bir dosyada birden çok tür olabilir).
  Bu turdan önce iki kırık belge hedefi vardı
  (`docs/mimari/BAKIM.md` ve `docs/mimari/README.md` içindeki
  `tests/test_ai_alarm_queue.py` / `ai_prompt/alarm_queue.py` yolları); ikisi de
  düzeltildi ve `yerel_belge_hedefi_yok` uyarısı **0**'a indi. Bu dosyaların
  hiçbiri depoda yok — aşağıdaki "Belgelenmiş ama kodda karşılığı olmayan
  özellikler" bölümüne bakın.
- `pip-audit -r requirements-deploy.txt` yerelde **soupsieve 2.10** için üç CVE
  bildirir; bunun nedeni 3.11.2'de `soupsieve==4.1.4` marker'ının (3.11.5+)
  kurulmamasıdır. 3.12'de 4.1.4 çözümlenir; `scripts/install_dev_env.sh`
  (uv + 3.12) bu farkı kapatmak için eklendi.
- **Sınır:** yerel Python 3.11.2 hedef 3.12 değildir; 3.12 CI/canlı kanıtı bu
  satırlardan çıkmaz. Render Dashboard ayarları ve gerçek Telegram teslimi
  doğrulanmadı.

## Belgelenmiş ama kodda karşılığı olmayan özellikler — 2 Ocak 2027

CI/araç turu sırasında çıkan bir **belge doğruluğu** bulgusu: birkaç doküman,
bu checkout'ta var olmayan bir "AI alarm SQLite kuyruğu" tarif ediyor.

- **Kodda aranan ama bulunmayanlar:** `AI_ALARM_KUYRUK_AKTIF`,
  `AI_ALARM_KUYRUK_DIZINI`, `AI_ALARM_KUYRUK_BEKLEME_SN`, `AI_ALARM_KUYRUK_DERINLIK`,
  `ai_alarm_kuyrugu.sqlite`, `AlarmJobStore`, `expire_stale_pending`,
  `bot/ai_alarm_bridge.py`, `ai_prompt/alarm_queue.py`,
  `ai_prompt/alarm_validation.py`, `tests/test_ai_alarm_queue.py`. Hiçbiri
  hiçbir `.py` dosyasında geçmiyor; üç modül `git log --diff-filter=D` ile de
  arandı, **geçmişte hiç var olmamış**.
- **Kodda gerçekten olanlar:** `notification_delivery.py::DeliveryOutbox.reserve`
  ve `reserve_public` (`ai_kuyrukta=True` ayırma satırı), `notifier/api.py`
  içindeki `_ai_kuyruguna_devredildi` (DM teslimini erteleme) ve `bot/scan.py`
  sayacı (`ai_kuyruk_alinan`). Yani ayırma/erteleme altyapısı var; kuyruğa iş
  koyan AI worker'ı yok. Bu yüzden AI alarm yorumu bu checkout'ta senkron yolla
  üretiliyor (`ai_prompt/service.py`).
- **Etkilenen belgeler ve yapılan düzeltme:** `docs/mimari/README.md` (tablo
  satırları gerçek modüllere çevrildi, 10 Aralık iddiaları "kanıtlanamadı"
  notuyla işaretlendi), `docs/mimari/BAKIM.md` (kırık link gerçek fonksiyonlara
  çevrildi). Uyarı bloğu eklenenler: `docs/kurulum/AI_API_ENV_REHBERI.md`,
  `docs/kurulum/DEPLOYMENT_PATH.md`, `docs/kurulum/RENDER_DEPLOY.md`,
  `docs/mimari/RUNTIME_VERI_SICILI.md`.
- **Sınır:** Bu bir "kod eksik" iddiası değil. İki okuma da mümkün: (a) kuyruk
  hiç uygulanmadı ve belgeler tasarım niyetini yazıyor, (b) başka bir dalda
  uygulanıp bu dala hiç girmedi. Hangisi olduğu `git log`/dal karşılaştırmasıyla
  netleştirilebilir; bu turda yalnız **bu checkout'ta yok** olduğu doğrulandı.
  Bu satırlar canlı ortamda `AI_ALARM_KUYRUK_*` ayarı yapılıyorsa, o ayarların
  hiçbir etkisi olmadığı anlamına gelir.

## CI tazelik tasarımı — 2 Ocak 2027 (kilidi bayatlatan PyPI yayını)

İlk PR koşusu (53308515256) `Bağımlılık kilidi güncel mi?` adımında kırıldı:
PyPI'da **pyjwt 2.15.1 → 2.16.0** çıktı, `uv pip compile` taze çözümleme
üretti ve repo kilidiyle birebir karşılaştırma tutmadı. Depoda hiçbir
bağımlılık değişmemişti. İki sonuç:

1. **Kilit tazelendi** (`pyjwt 2.16.0`; başka paket değişmedi, 68 paket).
2. **Kapı davranışı düzeltildi:** bayatlık artık PR'da `::warning` (exit 0),
   `push`/`schedule`/`workflow_dispatch` olaylarında `::error` (exit 1).
   Gerekçe: kilit hash'li pin olduğu için kurulum yine tekrarlanabilir; bayatlık
   tazelik sorunudur, doğruluk değil. İlgisiz bir PR'ı PyPI'daki bir yayına
   bağımlı bırakmamak için.
3. **Haftalık `schedule` (Pazartesi 04:00 UTC) eklendi:** PR'da atlanan kapsam
   adımı ve PR'da uyarıya düşen kilit kontrolü push olmadan da bir kez koşar.
4. **Yerel tuzak:** `uv pip compile -o requirements-deploy.lock` **var olan
   çıktı dosyasını tercih olarak kullanır**; kilidi yerinde yenilerken yeni
   transitif sürüm kilide girmez (bu turda tam olarak bu oldu, iki kez).
   Tazelemek için dosyayı silin ya da geçici yola yazıp taşıyın. Bu not
   `requirements-deploy.lock` başlığına da yazıldı.
5. **Kapsam adımı artık PR dışındaki tüm olaylarda koşar**
   (`if: ${{ github.event_name != 'pull_request' }}`).

Sonuç (CI, `5518965`): **PR koşusu 53310486849 → success, 7 dk 51 sn** (önce
20 dk 05 sn; kapsam PR'da atlandı, kilit kapısı/pip-audit/ruff/envanter/pytest/
regresyon/duman yeşil); **push koşusu 53310481676 → success, 22 dk 47 sn**
(kapsam adımı dahil, `--cov-fail-under=88` geçti).

## Son dört-adım kapanışının kapsamı — 12 Aralık 2026

1. Son uygulama kodu üzerinde izole **tam pytest: 6.911 geçti / 43 atlandı /
   0 başarısız; 1.290,98 sn (21 dk 30 sn), exit 0**. Eski setlerin sayıları toplanmaz.
2. App/notifier/summary sahiplik tablosu [bakım merkezine](BAKIM.md#son-mimari-kapanış-sahiplik-ve-ilk-ayrım--12-aralık-2026) işlendi.
3. İlk düşük-riskli ayrım uygulandı: summary'nin üç saat çözümleyicisi ve fark
   metni `bot/summary_policy.py` içine alındı; eski wrapper ve geç yama yolu korundu.
4. Research/tests için fiziksel toplu taşıma yerine üretilmiş
   [dosya bazında konu dizini](KOD_KONU_DIZINI.csv) eklendi. Yollar/fixture/CI
   korunur; gezinme sınıflandırması semantik onay veya tamamlanmış fiziksel göç değil.

**Doğrulama sınırı:** yerel Python 3.11.2; DATA_DIR ve loglar izole Git dışı
`var/dogrulama/final-suite-*` dizinlerinde. Credential env alanları temizlenmiş,
dotenv yükleme devre dışı bırakılmıştır. Log: `var/dogrulama/final-suite.log`.
Koşu sırasında uygulama/test gövdeleri değiştirilmedi; sonradan yalnız gezinme
aracı, belgeler ve üretilmiş kayıtlar düzenlendi. Yeni konu dizini aracı ayrıca
372 benzersiz yol, sınıflandırma örnekleri ve tekrar üretim eşliğiyle kontrol edildi.
Ön hedefli summary/patch seti 1.679 geçti; tam koşuyla örtüşür.

Ruff, harita (706 Python / 2.519 statik import), 21 runtime kaynak grubu ve konu
dizini freshness başarılı. Format taraması 1.834 dosyada 0 hata / 228 mevcut uyarı;
README+docs inline bağlantı kontrolü 576 hedefte 0 kırık. Veri geometri/boş hacim
uyarıları giderilmiş sayılmaz. PowerShell yürütmesi bu Linux kontrolünde yok.

**Yerel düzenleme/refactor kapanışı tamamlandı.** Yeni genel taşıma/silme turu
zorunlu değil. Büyük app/notifier bölmeleri ve fiziksel research/test göçü
uygulanmış gibi raporlanmaz; ihtiyaç/ölçüm olursa ayrı değişikliktir.
Canlı servis/uzak restore/gerçek teslim bu dört yerel adımdan ayrı kalır.

## Bütün-modül yerleşimi — 12 Aralık 2026

`6559f3b` nitelendirmesindeki **11 yerleşim adayı uygulandı**. Fonksiyon/sınıf
bölünmedi; algoritma, state/lock/queue sahipliği veya kalıcı veri şeması değişmedi.

| Eski kök modülü | Uygulamanın yeni yeri |
|---|---|
| `chart_experience`, `chart_report`, `telegram_measure`, `grafik_ayar` | `reporting/` |
| `acilis_metinleri`, `telegram_menu`, `telegram_komut_menusu` | `telegram_ui/` |
| `alarm_event_contract`, `alarm_lifecycle` | `alarms/` |
| `directional_zone_replay`, `zone_scoring` | `research/` |

`grafik_ayar` sunum şalteri olduğundan hafif `reporting` paketinde tutuldu;
`grafik` paketinin render/notifier import zincirini sırf bool çözmek için yüklemez.
`telegram_ui` ve `alarms` paket girişleri yalnız docstring içerir; yeni worker,
registry veya store yaratmaz. `alarms` teslim/routing paketi değildir.

**Kök dosyalar silinmedi:** eski adları `sys.modules` üzerinden aynı uygulama
modülüne bağlayan küçük uyumluluk katmanlarıdır. Böylece iki ayrı global state
veya patch hedefi oluşmaz. Kökteki 41 Python sayısı düşmedi; 11 uygulama gövdesi
sahip paketine geçti. Dahili üst-seviye importlar yeni sahiplerine yönlendirildi;
önceki AST/patch sözleşmelerini korumak için mevcut fonksiyon-içi geç importlar
eski uyum yolunu kullanabilir. Eski yol bu nedenle silinemez.

Açılış metinlerinin kök CLI çıktısı yeni `-m telegram_ui.acilis_metinleri` ile
aynı kalır. Menü logger kategorisi korunur. Ancak fonksiyon/sınıf `__module__`,
`__file__` ve inspect yolu yeni sahip dosyayı gösterir; keyfi dış pickle/inspect
kullanıcıları için evrensel uyum iddiası yok. Eski pickle adları uyum modülüyle
çözülebilir; bu bütün dış veri örneklerinin test edildiği anlamına gelmez.

**Koruma:** `tests/placement_baseline.json` özgün SHA256 ve tanım AST hashlerini;
`tests/test_module_placement.py` gövde/imza eşliğini (yalnız import yolu normalize),
modül kimliğini, iki import sırasını, patch paylaşımını, CLI çıktısını ve sahip
modüllerin eski adlara geri import etmemesini sınar. Kaynak yedeği Git dışı
`var/refactor-backups/placement-01/` içinde; uzak backup değildir.

ECC incelemesinden küçük parti, sorumluluk sınırı ve yerel/hedef ortam kabulünü
ayırma yaklaşımı alındı; hook/agent paketi kurulmadı, satır sayısına göre bölme
veya statik okuyucu yok diye silme uygulanmadı. Dış inceleme Git dışındadır.

**Ayrıntı incelemesinde bulunan önemli bağ:** `ai_prompt/builder.py`,
`research.directional_zone_replay` yardımcılarını tüketir. Kaynaktaki offline
başlığı runtime bağı yok anlamına gelmez; bu dosya safça silinecek/opsiyonel
pakete çıkarılacak araştırma artığı değildir. Mevcut bağı korundu ve AI builder
regresyonu koşuldu. `research` dizin adı kullanım sıklığı/üretim-dışı kanıtı değil.

**Kapanış doğrulaması:** geniş set 2.762 geçti / 1 atlandı (300,47 sn).
Fonksiyon-içi eski geç importları koruyan son düzen ve ek tam-modül AST kontrolü
sonrası 184 test geçti (89,34 sn): yerleşim, önceki extraction sözleşmeleri,
envanter, AI builder/compact. Önceki 214 ve 1.673 setleriyle örtüşür; toplanmaz.
Tam proje suite bu tur yeniden koşulmadı. Format taraması 1.829 dosyada 0 hata,
228 mevcut veri uyarısı; Ruff temiz. 703 Python / 2.516 statik import ve 21 runtime
kaynak grubu yeniden üretildi. Yerel sonuç canlı ortam/restore kanıtı değildir.
Loglar Git dışı `var/dogrulama/placement-{targeted,contract,wide,final}.log`.

**Kalan:** 5 CLI gövdesi adayı, 4 sözleşme/bölme adayı, 12 sahiplik ve 2 runtime
bağı incelemesi bu tur uygulanmadı. CLI gövdesi ayırmak da bölünme olduğundan
kullanıcının bu turdaki sınırı dışında. 7 yerinde-kalsın kararı korundu.
Aşağıdaki 11-aday tablosu tarihsel karar kesitidir; güncel uygulama durumu CSV'de
`yerlesim_durumu` ve `uygulama_yolu` sütunlarındadır.

## Güncel genel durum ve kök dosya kararı — 12 Aralık 2026

**Kaynak kesiti: `72d4fdc`.** Bu bölüm güncel özettir; aşağıdaki kapanışlar
kendi sürümlerinin tarihsel kaydıdır. Önceki 596-dosya sayımı güncel değildir.
Bu tur uygulama kodu taşınmadı, silinmedi veya yeniden tasarlanmadı.

### Ne yaptık?

| Alan | Tamamlanan sınır | Kanıt / sınır |
|---|---|---|
| KAP, Doctor, AI | İlk sorumluluk ayrımları ve uyumluluk korumaları | Aşağıdaki kapanışlar ve BAKIM; her büyük modül bitmiş sayılmaz |
| Komut → grafik → tarama | Yardımcı gövdeler sahip modüllere ayrıldı | Registry, pacer ve render state tek sahibi korundu |
| Yaşam döngüsü ve teslim | Main-loop gate, başlangıç/kapanış korumaları, notifier sıralama | Exactly-once veya üretim restart kanıtı değil |
| Veri güvenliği | Sonuçlu kayıtları silmeme, 21 grup kaynak izi, altı sentetik restore | Kalan gruplar ve gerçek uzak restore açık |
| Belgeler / görseller | Tekrarlayan tarihsel plan/raporlar sadeleşti; 10 PNG kaldı | Özgün geçmiş Git'te; yerel yedek uzak backup değil |
| Gölge deneyleri | Domain dersleri ve 46.773 × 45 gözlem tablosu ayrıldı | Bağımsız domain replay veya al-sat başarısı iddiası yok |
| Araştırma yerleşimi | Mevcut 245 dosya korundu, 244'ü 9 konuya taşındı | YERLESIM.csv ile dosya eşlemesi; veri/manifest byte'ları korundu |

**Son yerleşim doğrulaması:** 630 testlik geniş set geçti (476,22 sn);
207 hedefli test ve 568 Markdown bağlantısında 0 kırık kaydı var. Bu setler
örtüşebilir; sayıları toplanmaz. 6.609 geçti / 43 atlandı sonucu daha önceki
tam koşudur; son yerleşimin tam-suite sonucu gibi okunmamalıdır.

### Şimdi neyi nitelendirdik?

[41 kök Python dosyasının tek tek karar kaydı](KOK_DOSYA_NITELENDIRME.csv):
sorumluluk ailesi, karar, öncelik, satır, kaynak SHA256, statik uygulama/test
okuyucuları ve taşıma ön koşulu. Kaynak başlıkları/üst-seviye semboller ve
statik import grafiği karşılaştırıldı; her fonksiyonun semantik denetimi yapılmadı.

| Karar | Dosya | Anlamı |
|---|---:|---|
| Yerinde kalsın | 7 | Giriş/uyumluluk, Doctor, takvim, health, store ve güvenlik; sırf kök kalabalık diye taşınmaz |
| Yerleşim adayı | 11 | Sunum, grafik şalteri, menü, salt-okunur alarm sözleşmeleri ve offline ölçüm; önce mevcut paket sınırı doğrulanır |
| CLI kalsın, gövde aday | 5 | Kök komutu korunarak araç/replay gövdesi ayrılabilir |
| Önce sözleşme, sonra böl | 4 | Config, iki bağlam modülü ve Telegram protokolü; doğrudan toplu taşıma yok |
| Önce sahiplik | 12 | Teslim/outbox, canlı durum, pacer ve ölçüm kayıtları; lock/queue/disk sahipliği belirleyici |
| Önce runtime bağı | 2 | Ampirik referans ve devamlılık canlı kartta kullanılır; yalnız araştırma klasörüne itilmez |
| **Toplam** | **41** | Karar adayları uygulandı demek değildir |

P0: mevcut sınırı koru; P1: ilk düşük-riskli inceleme/uygulama adayı;
P2: sözleşme/sahiplik çalışması gerektirir. Bunlar hata şiddeti değildir.
Statik okuyucu listesi dinamik import, dış CLI, string patch veya gerçek kullanım
kanıtının tamamı değildir. Boş liste silme gerekçesi olamaz. Önerilen aile adı
henüz oluşturulacak paket veya kesin hedef yol taahhüdü değildir.

### Ne kaldı? Sıralı ve ayrı iş paketleri

1. **P1 yerleşim:** mevcut `reporting`, `grafik`, `operations`, `research`
   sınırlarıyla karşılaştır; eski import/CLI ve patch sözleşmesini önce teste bağla.
   Ardından küçük tek-aile partisi; veri/algoritma değişikliğiyle karıştırma.
2. **P2 sorumluluk:** `bot/app.py`, `notifier/api.py`, `bot/summary.py` dahil
   state/lock/queue/worker sahiplik haritası; kökteki dört bölme adayının sözleşmesi.
   İlk ayrımların bitmesi ikinci turun tamamlandığı anlamına gelmez.
3. **Research ve test aileleri:** yalnız docs düzenlendi; `research/` ve `tests/`
   henüz bütünüyle yeniden düzenlenmedi. Hafta sonu runtime tüketicisi, fixture,
   toplama sayısı, CI/Termux/PowerShell çağrıları korunarak ayrı inceleme gerekir.
4. **Yapıyı koruma:** mevcut harita/envanter/lineage/layout kontrollerini koru;
   yeni her sorumluluk ayrımına uygun import-yönü ve state tekilliği regresyonu ekle.
   Bütün mimari sınırlar bugün otomatik zorlanıyor iddiası yok.
5. **Ayrı operasyon kapıları:** gerçek disk/uzak restore, mount/üretim eşleşmesi,
   hedef Python CI/deploy/teslim; veri anomalisi ve arşiv büyümesi. Bunlar bu yerel
   nitelendirmede doğrulanmadı; [bakım listesi](BAKIM.md#açık-işler-ve-bu-turun-sınırı)
   ve [deploy kapıları](../denetim/DEPLOY_KARARLARI_VE_KANIT.md) esas.

**Depo kapsamı sınırı:** önceki envanter 1.813 izlenen dosya / 87 kümedir;
“semantik onay bekleyen” alanı otomatik ön sınıflandırmayı belirtir, 1.813 kusur
veya kullanılmayan dosya demek değildir. Bu tur yalnız 41 kök Python için
karar düzeyini ilerletir; diğer tüm dosyalar tek tek onaylandı sayılmaz.
Genel yeniden yazım veya yeni silme turu değil, gerekçeli küçük partiler hedeflenir.

## Son kapanış — belge düzeni ve regresyon

12 Aralık 2026: düzeltilmiş saklama sözleşmesiyle tam proje regresyonu **6.609 geçti, 43 atlandı, 0 başarısız; 1.227,92 sn (20 dk 27 sn), exit 0**. Log: `var/dogrulama/retention-full.log` (Git dışı). Önceki durdurulan/başarısız koşular tarihsel kayıttır; bu yeni sonuç onların başarıya çevrilmiş yorumu değil, ayrı tamamlanmış koşudur. Kod/test gövdeleri bu koşu sürerken değiştirilmedi; belge bağlantıları/kural hedefi değişiminden sonra 45 veri-güvenlik ve 4 envanter testi ayrıca geçti.

Docs 596 dosya / 123 Markdown / 167 PNG / 306 diğer dosya; girişler konu merkezlerine indirildi. Dokuz deploy raporu tek karar/kanıt merkezinde, ayrı replay dizini ana derlemede, tamamlanmış/geniş eski planların kalıcı kararları BAKIM.md içindedir. Kanıt/fixture ve açık ürün sözleşmeleri korunur. README+docs için 631 göreli inline hedef 0 kırık; tüm depo format taraması 2.076 dosyada 1.843 geçti / 228 uyarı / 5 üretilmiş kayıt, 0 hata. Uyarılar semantik onay sayılmaz. Hedef Python 3.12 CI, canlı deploy/teslim ve uzak üretim restore bu yerel koşunun kapsamı dışındadır.

## Beş adımlı güvenlik/restore uygulaması (12 Aralık 2026)

[Ayrıntılı sahiplik, politika ve test kaydı](YASAM_DONGUSU_VE_VERI_GUVENLIGI.md) · [21 grup makine-okur tüketim izi](VERI_TUKETIM_KANITI.json).

1. Git dosya/geçmiş tutarsızlığı reset/force-push olmadan kurtarma + normal merge ile giderildi; önceki yayımlanmış geçmiş korundu ve e906184 push edildi.
2. App süreç-içi tek main-loop gate'i eklendi; yarım başlangıç cleanup + fail-closed restart sınırı, readiness temizliği. KAP hiç başlamadan stop/timeout sahipliği hataları düzeltildi. Genel app gövdesi körlemesine taşınmadı.
3. Notifier gate/prepare/submit aynı instance'da RLock ile sıralandı. DM/public/daily/card mühürleri, FIFO ve at-least-once/uncertain sınırları ayrı kaldı.
4. R-01 history sonuçları retention dışında; R-02 anchor bool/fsync; R-03 ileri ölçüm örneklemi arşivsiz silinmez; R-04 ayrı local/remote/restore makbuzu; R-05 mevcut timeout/düz kart yolu korundu.
5. 21 grup üretici/okuyucu AST referansı ve kaynak hash'i doğrulandı. Altı sentetik JSON/SQLite varlık WAL aktifken snapshot alınıp yeni dizinde gerçek okuyucularla geri yüklendi; bozuk snapshot reddedildi. Diğer 15 grup ve canlı/uzak backup doğrulanmış sayılmaz.

Yerel başlangıç yedeği: var/refactor-backups/safety-01/. Sonuçlu history/ileri test grubunda yumuşak eşik disk/bellek büyümesi riski taşır; ayrı segmentli arşiv/telemetri gereksinimi açıkça kaydedildi. Bu tur veri silinmedi veya buluta yazılmadı. Test/tatbikat çıktıları Git dışı var/dogrulama/safety-* altında. Son izole tam koşu ilk hatada durdu: **2.250 geçti, 19 atlandı, 1 başarısız (627,64 sn)**. `tests/test_ileri_test.py::test_defter_tavani_asilmaz` eski sonuçlu-kayıt silme sözleşmesini bekliyor; yeni saklama politikasıyla uyarlanması gerekiyor. Tam regresyon onayı yok. İlk koşuda testler arası süreç kilidi sızıntısı görüldü; üretim koruması korunarak test fixture izolasyonu eklendi. Etkilenen app/lifecycle ve güvenlik testleri birlikte **50 geçti**. Önceki tam koşular bu değişikliklerin tam regresyon kanıtı değildir.

## Komutlar → Grafik → Tarama uygulaması (12 Aralık 2026)

Kaynak planındaki üç hedef kontrollü sırayla uygulandı. [Ayrıntılı sorumluluk/uyum/test kaydı](KOMUT_GRAFIK_TARAMA_PARCALAMA.md).

- **Komutlar:** 25 fonksiyon/sınıf notes/ai/charts/manual_scan gövdelerine ayrıldı. Registry, yetki listeleri, tek sohbet örneği, kilit/kuyruk ve diğer komutlar commands içinde. Satır **3.563 → 2.489**.
- **Grafik:** 5 Stabil/zone yardımcısı ayrıldı; güven çizimleri/ana render/thread-local kapsam yerinde. Satır **1.542 → 918**.
- **Tarama:** 8 fetch/pacing/context yardımcısı ayrıldı; pacer/cache tek sahibi scan olarak kaldı, scan_all_stocks gövdesi kesilmedi. Satır **2.173 → 1.874**.
- Bu üç alanda alias yerine çağrı anında module context alan wrapper kullanıldı. Modül-global okumalar/yazmalar context'e gider; local/kapanım/import kapsamları korunur. Eski main yama yüzeyi dolaylı olarak aynı nesne üzerinden okunur. Yeni modüller registry/state/thread-local kopyası oluşturmaz.
- **43 yeni test:** 38 gövdenin normalize AST/imza eşitliği + config/clock/manager geç bağlama, registry/sohbet singleton, pacer global yazması, grafik state/yardımcı yaması ve geri import yasağı. Kalan commands/render/scan gövdelerinin ve özgün üst-seviye atamaların tamamı da işlem öncesiyle eşit doğrulandı.
- Özgün ve yeni gövdeler ayrıca **28 deterministik davranış senaryosunda** karşılaştırıldı: kuyruk/event geçişleri, tam evren, tazelik, göreli güç ve zone etiketi sonuçları birebir eşit. Gerçek uygulama kuyruğu yerine izole nesneler kullanıldı.
- **Hedefli geniş koşu 1.803 geçti (15,86 sn)**. Ağsız CLI+grafik smoke **94 OK / 10 uyarı / 0 hata**; PNG/direnç çizildi ve fotoğraf gönderilmedi.
- Yerel yedekler: `var/refactor-backups/{commands-01,graphics-01,scan-01}/`; kaynak/SHA256 korunur. Başlangıç commit'i 933a249. Yedekler Git dışı yereldir, uzak backup değildir.
- Uyumluluk sınırı: sohbet sınıfı fabrika içinde yaratıldığı için sınıf/metot module/qualname bilgisi değişebilir; dış pickle kullanıcıları ayrıca doğrulanmamıştır. Registry tekil nesnesi ve eski wrapper imzaları korunur.
- **Tam proje regresyonu: 6.589 geçti, 43 atlandı; 1.240,17 sn (20 dk 40 sn), exit 0.** Son docstring/introspection koruması ve ek docstring eşitlik assertion'ından sonra bütün komut/patch/grafik/tarama hedefli seti yeniden koşuldu: **1.830 geçti (195,49 sn)**. Tam koşunun uygulama gövdeleri değişmedi. Loglar Git dışı var/dogrulama/three-full-regression.log ve three-final-targeted.log altında.
- Son harita **683 Python / 2.484 yerel import bağı**. Ruff, whitespace ve harita/envanter freshness başarılı. Format taraması **2.160 dosya: 1.927 geçti, 228 uyarı, 5 üretilmiş envanter, 0 hata**. Eski veri uyarıları korunur. Yerel Python 3.11.2 ve atlanan testler canlı/Python 3.12/restore kanıtı değildir.
- Bu kapanış ilk kaynak planındaki **Komutlar → Grafik → Tarama yardımcıları** hedeflerini tamamlar. Büyük scan gövdesinin yeniden tasarımı, app/notifier sahipliği ve veri güvenliği düzeltmeleri bu kapsamda tamamlanmış değildir.

## AI istemci parçalama (12 Aralık 2026)

Doctor `bb973b5` kontrol noktası üzerine AI istemci ayrımı uygulandı. [Ayrıntılı sahiplik ve uyum kaydı](BAKIM.md#parçalama-kararları).

- `ai_prompt/client.py` **97 satırlık facade**; uygulama `providers/{types,support,wrapper,chat,gemini}.py`, `messages.py` ve `router.py` içinde. Sağlayıcılar birbirlerini/CLI facade'ını import etmez, grafik çevrimsizdir.
- Yerel başlangıç yedeği/SHA256/baz commit: `var/refactor-backups/ai-01/`. Git dışı yereldir, uzak backup değildir.
- Özgün **22 fonksiyon/sınıf** yeni yerlerinde AST olarak eşit bulundu; yalnız sağlayıcı gövdesindeki chat_state göreli import derinliği aynı hedefe ulaşacak şekilde normalize edilir. Logger kategorisi ai_prompt.client olarak korunur.
- İlk testler iç göreli import hatasını yakaladı; üretim kuralı veya test gevşetilmeden düzeltildi. Mevcut istemci/bütçe/APIWrapper seti **95 geçti (92,44 sn)**; ek **9 AST/alias/çevrim testi geçti**.
- Bütçe, varsayılan timeout/output limitleri, fallback/cooldown, kilit/cache sahipliği ve transport/clock enjeksiyonu değiştirilmedi. Eski adlar aynı nesnelere bağlı; keyfi facade global atamalarının sağlayıcı/router'a yayılması veya dış pickle tüketicileri için evrensel uyum iddia edilmez.
- **Kapanış tam regresyonu: 6.523 geçti, 43 atlandı; 1.227,67 sn (20 dk 27 sn), exit 0**. Bu koşu Doctor ve AI değişikliklerini birlikte kapsar; log `var/dogrulama/ai-tam-regresyon.log` (yerel/Git dışı). Veri/log dizinleri izole ve sağlayıcı/Telegram/Supabase credential env değerleri boşaltılmıştır. Atlanan testler başarı veya canlı doğrulama sayılmaz.
- Son statik harita **673 Python / 2.466 yerel import bağı**. Format taraması **2.146 dosya: 1.913 geçti, 228 uyarı, 5 üretilmiş envanter, 0 hata**. Ruff, whitespace ve harita/envanter freshness kontrolleri başarılı. Önceden kaydedilen veri uyarıları korunmuştur.
- AI başlangıcında client **1.858**, kapanışta **97 satır**. Uygulama sahip modüllere taşındı; işlev veya bütçe kuralı kaldırılmadı. Yerel Python 3.11.2 sonucu canlı sağlayıcı/Python 3.12 CI kanıtı değildir.

## Doctor kontrol noktası ve parçalama (12 Aralık 2026)

1. **Git kontrol noktası `962851d`** oluşturuldu: önceki envanter/belge ve KAP uygulamasının 50 dosyalık değişiklik grubu kaydedildi. Push yapılmadı.
2. **Doctor ayrımı**: tek DoctorReport sayacı + açık context protokolleri + local/graphics bileşenleri. CLI, kök çözümü, env/sır yardımcıları ve ağ kontrolleri yerinde. Eski wrapper imzaları ve main AST'si korunur; keyfi alias varsayımı yerine context üzerinden geç bağlama kullanılır.

Ayrıntılı sahiplik, yedek/geri dönüş ve sözleşme kaydı: [Doctor parçalama](BAKIM.md#parçalama-kararları).

- Yedek: Git dışı `var/refactor-backups/doctor-01/`; başlangıç kaynak/SHA256/baz commit.
- Mevcut 104 Doctor testi + 13 yeni sözleşme testi **117 geçti**. KAP/patch yüzeyi/grafik regresyonuyla birleşik set **1.788 geçti (14,48 sn)**.
- İlk birleşik koşuda yeni testin `import transport.telegram` yazımını patch-hedef statik çözümleyicisi iki kez telegram olarak yorumladı. Test açık `as telegram_transport` importuna düzeltildi; üretim davranışı veya koruyucu test gevşetilmedi. Tekrar koşu tamamen başarılı.
- Gerçek ağsız CLI+grafik smoke: **94 OK / 10 uyarı / 0 hata, exit 0**; AKBNK 4h PNG, Stabil direnç ve fotoğraf gönderilmedi kontrolleri başarılı. Seed/çıktılar izole Git dışı var dizininde, gerçek gönderim yok.
- CLI main ve taşınan beş fonksiyon için taşıma öncesi AST/imza baseline'ı testlere eklendi. Yeni kontroller REPO_ROOT, sayaç yeniden-ataması, sır maskeleme, callback yamaları ve skip-network kapılarını özellikle sınar.
- Repo Ruff, whitespace, harita/envanter freshness ve dosya format taramaları tekrar çalıştırılır. KAP snapshot'ındaki **6.464** tam paket sonucu Doctor sonrası tam paket sonucu değildir; bu turda tam paket yeniden koşulmadı.
- Uygulama sınırı: kaynak planındaki Doctor report/local/graphics hedefi tamamlandı. Diğer ağ kontrollerini sırf dosyayı küçültmek için ayırma veya politika değiştirme bu kapsamda yapılmadı.

## KAP-01–06 kapanış doğrulaması (12 Aralık 2026)

**KAP parçalama hedefi tamamlandı.** Son hedefli set **1.668 geçti (9,34 sn)**. Tam proje regresyonu aynı uygulama gövdeleri/testleri üzerinde **6.464 geçti, 43 atlandı; 1.240,95 sn (20 dk 40 sn), exit 0**. Önceki 6.388 sonucunun yerine bu turun ayrı kanıtı kullanılır. Tam koşu veri/log dizinleri Git dışı `var/dogrulama/kap-final-*` altında, credential ortam değişkenleri boşaltılarak çalıştırıldı. Atlanan testler başarı sayılmaz; canlı sağlayıcı/dağıtım/restore veya Python 3.12 kanıtı değildir (yerel Python 3.11.2).

- Tam koşu logu: `var/dogrulama/kap-tam-regresyon.log`; hedefli log: `var/dogrulama/kap-son-hedefli.log`. Bunlar yerel ve Git dışıdır.
- İlk KAP-01 yedeğindeki **125 üst-seviye fonksiyon/sınıfın tamamı**, yeni sahip dosyalarında `ast.dump(..., include_attributes=False)` ile eşit bulundu. `baglam.__all__` korunur; altı bölümün ad/gövde baseline testleri dahil bütün ekstraksiyon testleri tam koşuda geçti.
- Son harita **657 Python dosyası / 2.424 yerel import bağı**; envanter ve harita freshness kontrolü, repo Ruff ve `git diff --check` başarılı.
- Format taraması **2.126 dosya: 1.893 geçti, 228 uyarı, 5 üretilmiş envanter, 0 hata**. Önceden kaydedilen veri uyarıları refactor nedeniyle silinmedi veya düzelmiş sayılmadı.
- Değişiklikler mevcut çalışma dalındadır; otomatik commit/push yapılmadı. Önceki audit/belge çalışmaları korunmuştur.
- KAP dışı geniş plan tamamlanmış değildir; sonraki bağımsız çalışma doctor/AI/komut handler sahipliği olacaktır. Bu kapanış yalnız uygulanan KAP paketinin kaynak parçalama kapsamındadır.

## Uygulama kaydı — KAP-05/06 (12 Aralık 2026)

KAP kaynak dosyasının kalan özgün sınırları ayrıldı. `kap/baglam.py` artık üst-seviye uygulama fonksiyonu/sınıfı içermeyen, eski isimleri açık importlarla sunan **392 satırlık uyum cephesi**. KAP-05 öncesi 3.309 satırdı (KAP-04 başlık güncellemesi dahil); ilk yerel yedek 4.628 satırdır. Kod silinmedi, sahip modüllere taşındı.

| Modül | Sorumluluk | Bağımlılık yönü |
|---|---|---|
| `kap/client.py` | KAP hataları, light/detail parse, HTTP retry ve istemci | models/parsing |
| `kap/companies.py` | şirket listesi parse/fetch, ana pay seçimi | client/resolver |
| `kap/fundamentals.py` | yayın anına göre finansal tablo seçimi | models/dates |
| `kap/packet.py` | aday/kanıt paketleme | models/routing/fundamentals/parsing |
| `kap/archive_context.py` | SQLite arşiv + salt-okunur alarm bağlama birlikte | packet/companies ve alt katmanlar |
| `kap/collector.py` | kanıt çıkarımı, ingest/sync, servis | archive_context/client/companies ve alt katmanlar |

Arşiv collector'a geri bağlanmaz; hiçbir yeni modül baglam facade'ını import etmez. Arşiv/alarm bağlamı kendi içinde yeniden parçalanmadı. SQL şema/migration metinleri, sorgular, known_at kuralları, retry/default değerleri ve gövdeler taşıma öncesi AST baseline'larıyla korunur. Canlı veri taşınmadı veya silinmedi, sağlayıcı çağrısı ve mesaj gönderimi yapılmadı.

- Yerel yedekler: `var/refactor-backups/kap-05/` ve `kap-06/`; baglam, SHA256, her tur öncesi bütün HEAD çalışma farkı. KAP-06 ayrıca değişiklik öncesi layers testini içerir. Yedekler Git dışı yereldir, uzak backup değildir. Bütün HEAD patch'i yalnız son partinin ters patch'i değildir; geri dönüşte ilgili parti dosyaları hedeflenmeli, önceki çalışma toplu resetlenmemeli.
- `kap_layers_ast_baseline.json` ve `kap_archive_collector_ast_baseline.json` altı bölümün taşıma öncesi AST/ad listelerini tutar. Testler bütün eski bölüm adlarının aynı nesne olduğunu, geri import olmadığını, enjekte HTTP transport/sleep, Retry-After, dış istemci sahipliği ve şirket listesinin enjekte istemciyle çözümlenmesini denetler.
- Önceki 1.660 test seti + katman testleri ve archive/collector AST vakalarıyla **1.668 geçti**. Tam proje regresyonu üstteki kapanış kaydında raporlanmıştır.
- `__all__` önceki sürümle aynı. Ruff ve diff whitespace kontrolü başarılı.
- Uyumluluk sınırı tüm taşınan sembollere uygulanır: eski ad/nesne kimliği korunur; sınıf/fonksiyon `__module__` konumu değişir, facade üzerindeki keyfi yeniden atama modül globaline yayılmaz. Dış pickle tüketicileri ayrıca doğrulanmış değildir. Desteklenen enjeksiyon yolları (transport/client/sleep/clock) korunur.
- Bu, **KAP kaynak parçalama hedefinin** tamamlanmasıdır; bütün repo için AI/commands/doctor/graphics/scan hedeflerinin tamamlandığı anlamına gelmez. Bu katmanlar ayrı bağımlılık sahipliği ve test partileri gerektirir.

## Uygulama kaydı — KAP-04 (12 Aralık 2026)

Özgün ticker_map bölümü `kap/resolver.py` içine gövdeleri değiştirilmeden çıkarıldı. `Resolution`, `TickerResolver`, tip/sabitler ve özel yardımcılar baglam'da aynı nesnelere bağlanır. Bağımlılıklar standart kütüphane + parsing.text.name_norm ile sınırlı; şirket listesi edinimi, HTTP istemcisi, collector ve arşiv taşınmadı.

- Yerel işlem öncesi yedek: `var/refactor-backups/kap-04/` (baglam, SHA256, o andaki bütün HEAD çalışma farkı). Git dışı yerel kopya; uzak backup değildir. Patch yalnız bu partinin ters patch'i değildir, toplu reset için kullanılmamalı.
- Taşıma öncesi AST hash/ad baseline'ı `tests/fixtures/kap_resolver_ast_baseline.json` içine alındı. Eski public `kap.TickerResolver` / `kap_baglam.TickerResolver` kimlikleri ve forward annotation çözümü test edildi.
- Yeni **7 test**: gövde/alias/import yönü, exact normalizasyon/üyelik/boş evren, ASCII çakışmasında ambiguous, çekim farkında fuzzy ve cutoff, farklı marka ve iştiraklerin ana hisseye bağlanmaması. KAP/core/parser/AI/hafta sonu/patch setiyle **1.660 geçti (9,01 sn)**. Ruff başarılı.
- baglam'da kalan **63 fonksiyon/sınıf AST'si** ve `__all__` değişmedi. Satır **3.501 → 3.308**. Tam proje paketi bu parti sonrası tekrar koşulmadı.
- Sınıfların `__module__` konumu değişir; keyfi facade global yeniden-ataması taşınan fonksiyonlara yayılmaz. Dış pickle tüketicileri doğrulanmış değildir. Bunlar önceki turların aynı uyum sınırlarıdır.
- Geri dönüş yalnız bu turun baglam ve eklenen resolver/test/baseline değişikliklerini hedeflemeli; önceki turlar korunmalı.
- Sonraki sınır: şirket listesi edinimi/istemci. Ağ/clock/monkeypatch sahipliği ayrıca okunmadan taşınmayacak; canlı ağ testi veya mesaj gönderimi yapılmadı.

## Uygulama kaydı — KAP-03 (12 Aralık 2026)

`sources/base` özgün bölümü `kap/models.py`, `triage` bölümü `kap/routing.py` içine gövdeleri değiştirilmeden çıkarıldı. Dataclass/protokoller, Route enum'u, sınıflandırma sabitleri (annotated assignment'lar dahil) ve fonksiyonlar eski baglam adlarına aynı nesneler olarak bağlandı. Modeller yalnız standart kütüphaneye, routing yalnız standart kütüphane + text parser'ına bağlıdır; facade/collector/runtime'a ters import yok.

- Yerel işlem öncesi yedek `var/refactor-backups/kap-03/`: özgün baglam, SHA256 ve o andaki bütün HEAD çalışma farkı. Git dışı yereldir, uzak backup değildir; patch yalnız KAP-03'e özel ters patch sayılmaz.
- `tests/fixtures/kap_core_ast_baseline.json`: iki özgün bölümün taşıma öncesi AST hash'leri, tüm isimleri ve baglam.__all__ listesi. Önceki parser baseline'ları değiştirilmedi.
- Yeni **13 test**: AST/alias ve export kimliği, default listelerin bağımsızlığı, forward annotation çözümü, minute_precision/detail eşlemesi, runtime_checkable protokol, Route enum identity, sınıf alias'ları, rutin/mekanik/önemli/fail-open kararları. Mevcut KAP/parser/AI/hafta sonu/patch setiyle **1.653 geçti**; Ruff başarılı.
- baglam'da kalan **70 üst-seviye fonksiyon/sınıfın AST'si** işlem öncesiyle aynı; satır **3.778 → 3.501**. SQL, collector, sağlayıcı HTTP, disk yolları ve alarm politikası değiştirilmedi.
- Sınıfların gerçek `__module__` konumu değişti; eski ad/enum nesne kimlikleri test edildi fakat keyfi facade yeniden-atama ve dış pickle kullanıcıları için evrensel uyum iddia edilmez.
- Geri dönüş yalnız bu partinin baglam değişikliğini ve eklediği models/routing/test/baseline dosyalarını hedeflemeli; önceki parser turları ve belgeler toplu reset ile geri alınmamalı.
- Tam proje paketi bu parti sonrası tekrar koşulmadı. Sonraki aday ticker resolver bölümü; şirket listesi/HTTP istemci bağımlılıkları okunmadan birlikte taşınmayacak.

## Uygulama kaydı — KAP-02 (12 Aralık 2026)

HTML geçmiş ve kanıt ayrıştırma, özgün bölüm gövdeleri korunarak `kap/parsing/history.py` ve `kap/parsing/evidence.py` içine çıkarıldı. Modeller, routing, istemci, collector, SQL ve disk yolları bu partide yerinde kaldı. History yalnız text/dates, evidence yalnız text/money parser'larına bağlanır; facade/runtime'a geri import yok.

- Yerel işlem öncesi yedek: `var/refactor-backups/kap-02/` (baglam, parser baseline, SHA256 ve o andaki HEAD çalışma farkı). KAP-01 yedeği de korunur. Bunlar Git dışı yerel kopyalardır; uzak backup garantisi değildir.
- Önceki 3 parser AST baseline'ı korunup history/evidence için **taşıma öncesi** AST hash/ad listeleri fixture'a eklendi. Beş modülün tüm eski bölüm adları baglam'da aynı nesnelere bağlı. `kap` ve `kap_baglam` üzerindeki public body_text/parse_history yolları da test edildi.
- Yeni kontroller: 12 sütunlu HTML tablo, hisse/ilgili sayısı, strict bozuk satır reddi, Türkçe gövde/İngilizce kopya temizliği, sözleşme tutarı/ofseti, belirsiz birden fazla tutar, duruş olumsuzlaması ve kaynak-okuma polaritesi. Tarih hücresinin mevcut naive tarih davranışı değiştirilmedi.
- Parser testi **11**, aynı KAP/AI/hafta sonu/patch entegrasyon setiyle **1.640 test geçti**. Repo genelinde Ruff başarılı. Kalan 84 üst-seviye fonksiyon/sınıfın AST'si ve `baglam.__all__` listesi işlem öncesiyle aynı. baglam bu partide **4.223 → 3.778 satır**; kod gövdeleri silinmedi, yeni modüllerde.
- Önceki turda belirtilen `__module__` ve keyfi facade monkeypatch sınırı HistoryRow/KapTableError/EventAmount için de geçerlidir. Dış pickle kullanıcıları ayrıca doğrulanmış değildir.
- Geri dönüş: yalnız bu partinin baglam/baseline/test değişiklikleri ve eklediği iki parser hedeflenir; KAP-01 veya önceki belgelere toplu reset uygulanmaz. Yedekteki HEAD patch'i yalnız bu partiye özel ters patch değildir.
- Tam proje paketi bu partiden sonra yeniden koşulmadı. Sonraki aday model/protokol ve routing sınırları; bunlar ayrı okuma/test partisi olacak.

## Uygulama kaydı — KAP-01 (12 Aralık 2026)

İlk kontrollü refactor uygulandı: `kap/baglam.py` içindeki text/dates/money bölümleri `kap/parsing/{text,dates,money}.py` altına **gövdeleri değiştirilmeden** ayrıldı. Paket `__init__.py` yalnız açıklama içerir. Eski private/public parser adları baglam'da aynı nesnelere alias; `baglam.__all__` listesi değişmedi. Arşiv, SQL şeması, collector, veri yolları ve alarm politikası değiştirilmedi. baglam 4.628 satırdan yaklaşık 4.220 satıra indi; amaç kod silmek değil sorumluluk ayırmaktır.

- Yerel yedek: `var/refactor-backups/kap-01/` altında özgün baglam, SHA256, işlem öncesi status ve **HEAD'e göre o andaki bütün çalışma farkı** (`calisma-oncesi.patch`). Yedek Git dışıdır; uzak/kalıcı yedek olarak doğrulanmadı.
- Geri dönüşte yalnız bu parti hedeflenmeli: özgün baglam yedeği geri alınır; yalnız bu tur eklenen parsing dosyaları ve testi incelenerek kaldırılır. Toplu `reset --hard` önceki turlardaki commit edilmemiş envanter/belgeleri de kaybettireceğinden kullanılmamalı.
- `tests/fixtures/kap_parser_ast_baseline.json` taşıma öncesi üç bölümün AST hash'lerini ve eski ad listesini saklar; çalışma yedeği test bağımlılığı değildir.
- Yeni 6 test: gövde AST eşitliği, eski ad/nesne kimliği, Türkçe metin, göreli tarih/hata sınıfı, Decimal/tutar/ofset ve yaprak import yönü. İlgili KAP/AI/hafta sonu/patch testleriyle toplam **1.635 geçti**. Repo genelinde Ruff başarılı. Tam 21 dakikalık paket bu refactor sonrasında yeniden koşulmadı; önceki tam koşu bu yeni snapshot'ın tam regresyonu sayılmaz.
- Sınır: fonksiyon globals ve sınıfların `__module__` konumu artık yeni modüllerdir. Mevcut test yüzeyi geçti; facade'a keyfi isim yeniden atamanın bütün yeni modüllere otomatik yayıldığı veya dış pickle kullananların doğrulandığı iddia edilmez.
- Sonraki parti: KAP history/evidence/model bağlarını inceleyerek devam; doktor/AI/notifier henüz parçalanmadı. Kaynak okuma CSV'si refactor **öncesi** snapshot'tır; eski hash/satırlar tarihsel kesittir ve güncel dosyaya uygulanamaz.

## Sembol bazında kaynak okuması

[Doğrudan taşıma kararları](BAKIM.md#parçalama-kararları) · [8 dosya / 312 üst-seviye fonksiyon-sınıf kesiti](PARCALAMA_KESITI.csv). Kaynak hash'leri, aralıklar, hedefler ve geç bağlama riskleri. Statik kesit tam semantik okuma veya otomatik taşıma onayı değildir.

## Düzenleme ve hedef yerleşim planı

[Parçalama, düzenleme, koruma/silme kararları ve hedef ağaç](BAKIM.md#açık-işler-ve-bu-turun-sınırı): tüm dosya aileleri için P0–P11 geçiş sırası, uyumluluk ve rollback kapıları. **Plan öneridir; uygulama taşıma/silme onayı değildir.** Tam test baz çizgisi artık sonuçlandı: 6.388 geçti, 43 atlandı; yeni denetim testleri ayrıca doğrulandı.

## Tüm dosyalarda içerik doğrulaması

[Ayrıntılı doğrulama raporu](DOGRULAMA_RAPORU.md) · [Dosya bazında kontrol/uyarı ve kaynak hash'leri](envanter/DOGRULAMA.csv) · [Özet](envanter/DOGRULAMA_OZET.json).

Format kontrolü artık Python, CSV/gzip, JSON, PNG, ZIP, PDF, YAML, TOML, INI, SQL, shell ve belge hedeflerini kapsar. Bu ek doğrulama semantik onay sütununu otomatik kapatmaz. USDTRY günlük serisinde 31 OHLC sınır uyuşmazlığı ayrı bulgudur. Çalıştırma: `.venv/bin/python scripts/dosya_dogrulama.py`; bağımlılıklar `requirements-audit.txt`.

## Kurulan sistem: kapsam, kurallar ve onay

**Makine kapsamı tüm izlenen dosyalarda; semantik onay hâlâ dosya/deney bazında bekliyor.** Kurulu nitelendirme altyapısı tamamdır; bütün içeriklerin doğruluğu ve fiili kullanım denetimi tamamlanmış değildir.

- [Kural sicili](NITELENDIRME_KURALLARI.json): ilk eşleşen desenle küme/amaç/kanıt/koruma ataması. Kanıt dosyası yoksa üretim başarısız olur. `*` fallback yeni veya özel sınıfı olmayan dosyayı inceleme kuyruğuna alır; sessizce onaylamaz.
- [Küme envanteri](envanter/KUMELER.csv): her kümenin dosya sayısı, boyutu, amacı, kaynakları ve dış import/metinsel atıfları. Araştırma deneyleri ayrı alt kümeler alır.
- [Araştırma sicili](ARASTIRMA_KUME_SICILI.md): bilgi aileleri, elle aktarılmış ölçümler, uygulama köprüleri ve arşiv güvenliği.
- [Runtime sicili](RUNTIME_VERI_SICILI.md): 21 kayıt/varlık grubunun saklama, backup ve restore nitelikleri.
- `DOSYALAR.csv` içindeki `dosya_bazinda_semantik_onay=bekliyor` bilinçlidir. Küme için kanıt bulunması, her üyenin doğru/güncel/aktif olduğu anlamına gelmez.
- `rol_onerisi` basit konum/uzantı taramasıdır; `kume_rolu` kanıt bağlantılı grup atamasıdır. İkisi farklı inceleme katmanlarıdır; örneğin domain TXT kaynağı, sıradan ayar çıktısıyla aynı koruma sınıfı değildir.

### Günlük bakım akışı

1. Yeni dosyayı Git indeksine al (`git add <yol>`; henüz stage etmek istenmiyorsa `git add -N <yol>`). Araç Git dışı runtime ve gizli dosyaları taramaz.
2. Gerekirse kural sicilini güncelle. Özel sınıfı olmayanlar `kok_inceleme_kuyrugu` alanında görünür. Hiçbir kural eşleşmeyen durum ayrıca `eslesmeyen_dosyalar` olarak raporlanır.
3. Python dosyası değiştiyse `python scripts/dosya_haritasi.py` çalıştır.
4. `python scripts/nitelendirme_envanteri.py` çalıştır. İlk üretimde yeni çıktı dosyasını da Git indeksine alıp tekrar üret.
5. Envanter değişikliğinde yeni/çıkan dosyaları ve hash değişimlerini incele; raporun güncellenmesi semantik onay değildir.
6. `python scripts/nitelendirme_envanteri.py --check` ve `python scripts/dosya_haritasi.py --check` çalıştır. CI artık iki kapıyı da kontrol eder.
7. Bulgu/düzenleme kararı için aşağıdaki karar kuyruğunu ve ilgili sicili güncelle. Yeniden üretimden sonra başka kaynak/belge değişirse envanteri yeniden üret; hash'ler değişir.

### Onay ve karar kuyruğu

| Konu | Şimdiki durum | Kapanış kanıtı |
|---|---|---|
| R-01 history sonucu koruma | Düzeltildi: sonuçlu kayıt aday dışı | Sonuçlu grupta yumuşak tavan; segmentli arşiv/büyüme izlemesi açık |
| R-02 anchor yazma dönüşü | Düzeltildi: fsync+replace bool sonucu yukarı taşınır | Eski dosya disk hata testinde korunur; caller yazıcı uyarısını alır |
| R-03 ileri test kırpma | Düzeltildi: arşivsiz örneklem kaybı yok | AZAMI_KAYIT yumuşak uyarı eşiği; büyüme/segmentleme açık |
| Uzak koruma | Kod koşulları biliniyor, üretim bilinmiyor | Etkin writer + başarılı backup + yeni diskte restore |
| Aynı içerik grupları | SHA eşitliği; silme onayı yok | Bağlam/fixture/atıf ve tutulacak asıl kaynak kararı |
| Araştırma deneyleri | Tümü küme kapsamında, tek tek yöntem denetimi açık | Manifest, komut, kaynak veri, sonuç ve tüketici ilişkisi |
| Taşıma / birleştirme / silme | Kapalı | Kullanıcı onayı, gerekçe, bağlantı/test kontrolleri ve geri dönüş yolu |

### Doğrulama (kurulum dilimi)

Yeni sınıflandırma kuralı önceliği, deney ayrımı, bilinmeyen dosya ve eksik kanıt reddi de test kapsamına eklendi. İki denetim dosyasının izole testleri toplam **9 geçti**. Tam uygulama regresyonu ve gerçek servis restore testi bu kapsama dahil değildir. CI kapısı kaynakta eklendi; GitHub Actions üzerinde koştuğu henüz doğrulanmadı.

## İkinci dilim: runtime kayıtlarının ayrıntılandırılması

[Runtime veri sicili](RUNTIME_VERI_SICILI.md): 14 kayıt/varlık grubu için üretici-tüketici, saklama, uzak koruma ve restore ihtiyacı. Beş yeni izole karakterizasyonla history sonuç koruması, anchor yazma dönüşü, ileri test kırpma/backup ve AI timeout davranışları incelendi. **İlk denetimde R-01/R-02 açıkları saptanmıştı; 12 Aralık güvenlik uygulamasında düzeltildi.** Sicil tüm runtime kayıtlarını henüz kapsamıyor.

## Envanteri nasıl okuyacağız?

- [DOSYALAR.csv](envanter/DOSYALAR.csv): Git indeksindeki her dosya için bir satır; boyut, SHA256, rol/durum **önerisi**, statik import edenler ve sınırlı metinsel yol atıfları.
- [OZET.json](envanter/OZET.json): kapsam, rol sayıları ve birebir aynı içerik grupları.
- Üretim: `python scripts/nitelendirme_envanteri.py`; kontrol: aynı komuta `--check` ekleyin. Yeni dosyalar Git indeksine alındıktan sonra yeniden üretin. Araç yalnız metadata raporu yazar; uygulama modüllerini başlatmaz, ağ çağrısı yapmaz.
- Envanterin kendi çıktılarında hash/boyut ve atıf taraması dışarıda bırakılır; kendi kendini değiştiren çıktı döngüsü oluşmaz.

**Bu otomatik kapsam taramasıdır, 2.000'den fazla dosyanın tek tek semantik denetiminin tamamlandığı iddiası değildir.** Rol ve durum konum/uzantı kurallarıyla önerilir. `referans_adayi`, doğrulanmış güncellik veya arşiv kalitesi demek değildir. `uygulama_kodu_adayi`, üretimde etkin demek değildir.

### Kanıt sınırları

1. Import ilişkileri mevcut AST haritasından gelir; dinamik yükleme, facade ve CLI çağrıları eksik kalabilir. Import edilmiş olması işlevin çalıştığını kanıtlamaz.
2. Metinsel atıf, tam yol token'ı veya dosyanın konumuna göre çözülen göreli yol eşleşmesidir. Yalnız belirli metin uzantıları ve 2 MB altı dosyalar taranır. Basename, parçalı yol, glob, HTML ve sıkıştırılmış içerik kapsam dışıdır. Atıf yorum veya testten gelebilir; veri okuma kanıtı değildir.
3. Aynı SHA256, yalnız birebir aynı bayt demektir. Ayrı fixture veya bilinçli kopya olabilir; silme önerisi değildir.
4. Git'te izlenmek, push/uzak yedek/geri yükleme doğrulaması değildir. Git dışındaki runtime kayıtları aşağıda ayrı ele alınır.
5. Kod yorumları başlangıç ipucudur; çağıran kod ve yazma kapısıyla karşılaştırılmadan kalıcılık hükmü verilmez.

## İlk kaynak incelemesi: kritik veri akışları

Aşağıdaki tabloda kanıt, belirtilen dosyadaki fonksiyon/çağrıya dayanır. Koşullu kayıp, olayın yaşandığını değil, geçici disk üzerinde korumasız kalırsa doğacak sonucu ifade eder.

| Varlık / rol | Üreten → tüketen / kanıt | Koruma ve durum | Sonraki doğrulama |
|---|---|---|---|
| `karne_defteri.json`: birikimli sinyal sonuç hafızası | `karne.py::KarneDefteri`; `bot/statestore.py::_karne_al`, `_karne_uzak_kaydet`; `state/persistence.py::karne_defteri_yukle/kaydet` | Yerel defter; uzak yazım `store.writable` koşullu. `bot/app.py` ana store'u `read_only=True` açar. Uzak eski kayıt okunabilmesi yeni kayıtların yedeklendiği anlamına gelmez. **Yüksek öncelikli kalıcılık incelemesi.** | Kalıcı mount, restart/redeploy sonrası kayıt ve restore testi. `karne.py` saklama süresiyle temizlik de yapar; karne sonsuz tarihsel arşiv sayılmamalı. |
| `ai_alarm_kuyrugu.sqlite`: bekleyen iş ve sonuçlar | `bot/ai_alarm_bridge.py::baslat` içindeki `AlarmJobStore`; `ai_prompt/alarm_queue.py` SQLite iş yönetimi | Yol `AI_ALARM_KUYRUK_DIZINI` → verilen data_dir → DATA_DIR. Özel dizin adı kalıcı mount kanıtı değil. **Yüksek öncelikli kalıcılık incelemesi.** | Bekleyen/işlenen işte kapanma, yeniden açılma ve geçici disk kaybı senaryoları. |
| `notification_delivery` ve yardımcı outbox'lar | `notification_delivery.py`, `private_aux_outbox.py`, `public_aux_outbox.py`; `bot/app.py` içindeki `DeliveryOnlyStore` kurulumu | `SUPABASE_DELIVERY_WRITES` varsayılan 0. Dar yazıcı yalnız `state:notification_delivery` içindir; yardımcı kuyrukları/AI kuyruğunu kapsadığı varsayılmamalı. | Her hedef ve outbox için ayrı dosya/restore matrisi; gönderildi/sonucu belirsiz kayıtların korunması. |
| `formation_history/`, kimlikler ve tekrar durumları | `state/formation_history.py`, `state/formation_identity.py`, `state/paths.py`; `bot/app.py` `set_mirror_writes_enabled(False)` | Genel formation mirror yazımı açılışta kapatılıyor; eski uzak geçmişin hydrate edilmesi yeni geçmişin korunması değil. | History, kimlik ve mühür dosyalarının her birini ayrı incele; tekrarlı alarm ve geçmiş kaybını ayrı test et. |
| `beklenti_notlari.json`: kullanıcı bilgisi | `state/notes.py`, `state/notes_mirror.py`, `bot/notes_service.py`; `bot/app.py` not aynası kurulumu | Genel salt-okunur depodan ayrı dar yazıcı var. `NOT_UZAK_YAZMA`, anahtar ve yazma başarısına bağlı. **Tümü yalnız yerel denemez; uzakta korunduğu da doğrulanmadı.** | Not ekle/değiştir/sil işlemlerinin ayna ve restore sözleşmesi; başarısız yazım davranışı. |
| `son_tarama.json`, digest ve gönderim damgaları | `state/paths.py`, `state/persistence.py::son_tarama_kaydet`, `digest_tamponu_kaydet`, `gonderim_durumu_kaydet` | Son tarama yeniden hesaplanabilir snapshot; bekleyen digest ve gönderim damgası farklı değer taşır. Aynı DATA_DIR'de olmaları aynı saklama politikasını gerektirmez. Genel uzak yazım writable kapısına bağlı. | Snapshot / bekleyen iş / dedup damgası olarak ayrı saklama sınıfı belirle. |
| `ileri_test.json`: ileriye dönük ölçüm | `ileri_test.py::defter_kaydet`, `_kirp`, `tabloya_yaz` | Yerel JSON, writable koşullu uzak yazım ve kayıt kırpma var. Fonksiyon docstring'indeki “iki yere” ifadesi çalışma garantisi değil. | Çağıranların verdiği store ve kırpma ufku; raporlanmadan çıkan kayıtların arşiv ihtiyacı. |
| KAP arşivi | `state/paths.py::kap_arsiv_yolu`, `kap/baglam.py`, `kap/runtime.py` | Yerel SQLite yolu DATA_DIR altında. Geçmiş provider'dan aynı kapsamla tekrar çekilebilirliği bu turda ispatlanmadı. | Saklama/temizlik politikası ve bağlam kaydı–ham bildirim ayrımı. |
| Seed ve tarihsel piyasa verileri | `config.py::SEED_DATA_DIR`, `data/seed_cache.py`, `data/fetch.py`; `bot_data/`, `backfill_data/`, `capraz_piyasa_data/` | Git'teki seed, canlı cache'in güncel yedeği değildir. Tarihsel provider verisi gelecekte aynı şekilde indirilebilir varsayılmamalı. | Küme bazında provider, native/resample, zaman aralığı, manifest/hash ve tüketici eşlemesi. |
| Ampirik ölçüm → canlı metin | `ampirik_referans.py::OLCUM_SURUMU`, `OLCUM_KAYNAGI`, `KAYNAK_TABLOLARI`; `docs/arastirma/domain/ARASTIRMA_BULGULARI.md`, `FORMASYON_SONUCLARI.md` | Araştırma sayıları koda **elle aktarılmış**. Belgeler runtime'da açılmasa da kararın kaynağıdır; kullanılmayan belge sayılmamalı. Ölçüm sürümü `arsiv-2026-10`. | Tablo/kod değer paritesi, geçerli rejim ve yeni ölçümle güncelleme prosedürü. |
| Araştırma çıktısı / fixture karışımı | `docs/arastirma/README.md`, `docs/YAPI.md` veri klasörü açıklamaları; envanterde test atıfları | Bazı JSON ve görseller regresyon kanıtı veya fixture. Büyük olduğu için topluca dış depoya taşımak testleri bozabilir. | Küme bazında test tüketicisi ve yeniden üretim komutu doğrula; boyut tek başına karar değil. |
| Kompakt AI görünümü | `ai_prompt/compact.py::_prompt_zones`, `render_compact_prompt` | Zone seçimi limitli; fazla bölge sayısını döndürür. Sert bütçe aşımında `ValueError` var. Bu bir sunum seçimi; tek başına kaynak verinin silinmesi kanıtı değil. | Ham paket → seçilen alan → kullanıcı metni alan bazlı kayıp incelemesi. Alarm/manuel yolları ayrı değerlendir. |
| Hazırlanmış ama runtime'a bağlanmamış teşhis | `alarm_event_contract.py`, `alarm_lifecycle.py`, `ai_prompt/alarm_validation.py`; `docs/mimari/README.md` ve temiz alarm planındaki uygulama durumu | Saf adaptör/validatör/raporlayıcılar mevcut; tasarım belgesi bunların canlı teslim/AI kapısı olmadığını açıkça ayırır. **Atıl çöp değil: entegrasyon bekleyen altyapı.** | Her aracın gerçek çağıranını incele, uygulanmış/planlanmış sınırını koru; yalnız var diye canlı güvence sayma. |

## Önceliklendirilmiş bulgular

### N-01 — Genel yedek kapasitesi ile aktif yazma politikası farklı

**Kanıt:** `bot/app.py` ana store'u salt okunur açıyor ve formation mirror yazımını kapatıyor. `state/persistence.py` yazıcıları `writable` koşulunda. **Sonuç:** yalnız kaydetme fonksiyonu veya uzak anahtar bulunmasına bakarak güncel karne/history/digest'in uzakta korunduğu söylenemez. **Öneri:** veri bazında etkin writer ve son başarılı yazım metadata'sı doğrulansın; bu turda yazma açılmasın.

### N-02 — Kalıcı yazım ile kalıcı disk birbirine karışabilir

**Kanıt:** `config.py::_varsayilan_data_dir` Render'da `/tmp/formation-bot-data`; Blueprint Free plan ve mount tanımı yok. SQLite/atomik JSON süreç çökmesine karşı yararlı olsa da disk kaybını çözmez. **Koşullu sonuç:** aynı kurulum gerçek ortamda da kullanılıyorsa disk yenilenmesi birikimli hafızayı ve bekleyen işleri kaybettirebilir. **Öneri:** gerçek mount ve restore testi; normal sleep, process restart ve redeploy aynı olaymış gibi değerlendirilmesin.

### N-03 — Kod dışındaki bilgi de canlı sistemin bağımlılığı

**Kanıt:** `ampirik_referans.py` kaynak tablolarından elle alınan sayıları ve ölçüm sürümünü tanımlıyor. **Sonuç:** yalnız import grafiğiyle temizlik, ölçümün kaynağını görünmez yapabilir. **Öneri:** araştırma → kod sabiti → kullanıcı çıktısı zinciri ayrı kaydedilsin.

### N-04 — Bütün JSON/CSV/görseller geçici çıktı değil

**Kanıt:** mevcut depo ağacı fixture ve araştırma yeniden doğrulama bağımlılıklarını açıkça işaretliyor. **Sonuç:** dosya uzantısıyla toplu arşiv/silme güvenli değil. **Öneri:** manifest, fixture, ham veri ve türetilmiş çıktı olarak küme bazında ikinci inceleme.

### N-05 — Mevcut ağaç açıklamalarında sayısal eskime var

**Kanıt:** `docs/YAPI.md` üstte 632 Python/2.345 bağ; 10 Aralık denetimi başka sayılar veriyor. Sayıların güncelliğini dosya adı/tarih değil üretilmiş harita belirler. **Öneri:** elle yazılmış sayıları ana kaynak saymamak, bu belgelerdeki sayım tekrarlarını sonraki belge düzenleme turunda azaltmak. Bu turda tarihsel denetim sayıları geriye dönük değiştirilmedi.

## Sıradaki inceleme kuyruğu ve çıkış kapıları

| Öncelik | İş | Tamamlandı sayılması için |
|---|---|---|
| 1 | Runtime veri sicilini ayrıntılandır | Her kayıt: dosya/tablo, writer, reader, etkinlik bayrağı, saklama, backup ve restore testi |
| 2 | Araştırma kümelerini tek tek nitelendir | Her küme: soru, sonuç, veri kaynağı/manifest, native/resample, yeniden üretim, canlıya aktarım veya neden aktarılmadığı |
| 3 | Alan bazlı bilgi akışı incelemesi | Örnek paketlerde ham→hesap→karar→AI/grafik/metin alanlarının seçim ve düşme sebepleri |
| 4 | Belge ve araç yaşam durumu | Güncel ana belge, yerine geçen belge, CLI/test/dinamik tüketici kontrolü; kesin kanıtsız “ölü kod” yok |
| 5 | Onaylı düzenleme partileri | Taşıma için referans/test kontrolü; dış arşiv için hash/manifest ve geri getirme; silme için açık onay |

**Henüz yapılmayanlar:** bütün dosyaların semantik okunması, gerçek üretim aktivitesi ölçümü, uzak Supabase/GitHub/Render envanteri, veri içeriğinin tümünde doğruluk incelemesi, tam regresyon ve restore deneyi. Envanter ve bu rapor bunların tamamlandığı anlamına gelmez.

## Bu turdaki doğrulama

- İlk dilim envanteri: **2.088 izlenen dosya** (bu turda eklenen 5 dosya dahil), tekil yol satırları; **635 Python / 2.350 import bağı** o dilimdeki gezginle eşleşiyordu. Güncel sayılar `envanter/OZET.json` ve gezgindedir.
- `python scripts/nitelendirme_envanteri.py --check` ve `python scripts/dosya_haritasi.py --check`: başarılı.
- Yeni aracın izole testleri: `.venv/bin/python -m pytest --noconftest -q tests/test_nitelendirme_envanteri.py` → **2 geçti**. Testler eksiksiz listeleme, deterministik çıktı, göreli belge atfı, import satırı ve aynı içerik tespitini kontrol ediyor; uygulama kodu import edilmiyor.
- Yeni iki Python dosyasında Ruff: başarılı.
- Normal pytest çağrısı ortamda önce pytest, izole ortamda ise ortak conftest için `pytz` bulunmadığından çalışmadı. Bu nedenle yalnız bağımsız envanter testleri `--noconftest` ile çalıştırıldı; tam proje regresyonu yapılmadı.

## Saklama testi düzeltmesi ve yeniden koşu — 12 Aralık 2026

Eski sert tavan testi yeni arşivsiz-silmeme sözleşmesine uyarlandı. Sonuçlu, boş sonuçlu ve bekleyen kayıtlar ayrı parametrelerle, eşik aşım uyarısı ve eşikte uyarı verilmemesiyle sınanıyor. Üretim saklama kodu değiştirilmedi. İleri test + güvenlik + veri nitelendirme seti **45 geçti (0,52 sn)**; Ruff temiz. Tam paket yeni izole veri/log dizinleriyle tamamlandı: `var/dogrulama/retention-full.log`: **6.609 geçti, 43 atlandı, 0 başarısız; 1.227,92 sn (20 dk 27 sn), exit 0**. Önceki başarısız koşu tarihsel olarak korunur.
