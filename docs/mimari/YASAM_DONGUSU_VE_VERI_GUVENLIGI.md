# Yaşam döngüsü, teslim ve veri güvenliği — beş adım uygulama kaydı

**12 Aralık 2026.** Kapsam: uzak Git kontrol noktası → app sahipliği → notifier güvenliği → R-01…R-05 → kaynak tüketim izi ve izole restore. Canlı mesaj, gerçek sağlayıcı çağrısı, bulut veri değişikliği veya veri silme yapılmaz.

## 1. Kontrol noktası ve Git geçmişinin uzlaştırılması

Oturum başında dosyalar son refactor'u içerirken yerel HEAD başlangıç `95aa107` idi; uzak dal `933a249` seviyesindeydi. Push fast-forward olmadığı için reddedildi. Force-push/reset yerine:

1. Bütün mevcut dosyalar `0c30dc1` kurtarma commit'iyle korundu.
2. Uzak dal fetch edilip normal merge yapıldı. Çatışmalar yalnız tarihsel plan/rapor ve üretilmiş envanterdeydi; son yerel refactor kayıtları korundu. Kaynak kodunda çözülmemiş çatışma bırakılmadı.
3. `e906184` merge commit'i mevcut `arena/dedc5204-formation-bot` dalına push edildi. Önceki yayımlanmış KAP/Doctor/AI commit'leri atılmadı.

Git metadata'sının çalışma dosyalarından geri kalması ayrıca kayıt altına alındı; önceki mesajlarda geçen `b7bb900` kimliğini bu checkout'ta varmış gibi kullanmadık. Kurtarılan dosya ağacının uzak AI checkpoint'ine farkı beklenen 26 dosyalık komut/grafik/scan ayrımıydı.

Yeni güvenlik değişiklikleri öncesi kaynak kopyaları ve baz commit `var/refactor-backups/safety-01/` altında. Bu kopyalar Git dışı yereldir; uzak backup sayılmaz. Geri dönüş son güvenlik commit'ini hedeflemeli, eski refactor/veri toplu resetlenmemeli.

## 2. App sahipliği ve yaşam döngüsü

### Kaynakta doğrulanan sahiplik

| Varlık | Kurucu/sahip | Okuyan/çıkış | Sınır |
|---|---|---|---|
| Ana döngü | `bot/app.py::main_loop` | main facade, health/readiness | Süreç içinde tek kurulum; dağıtık lease değil |
| Deque/lifecycle | main_loop, `_deque_manager_ref` / `_lifecycle_manager_ref` | scan/komut/grafik; kapanış save_all | Aynı nesneler korunur |
| Ana store | main_loop, `_supabase_store_ref` | hydrate/okuma; salt okunur | Genel write izni açılmadı |
| Not/teslim/piyasa yazıcıları | ayrı dar writer kurulumları | sadece izinli anahtarlar | Tek genel writer'a birleştirilmedi |
| Telegram listener/processor | komut katmanı kurulumu | `_telegram_listener_ref` / `_telegram_update_processor_ref` | stop talebi gerçek thread join kanıtı değildir |
| KAP runner | main_loop, `_kap_runner_ref` | runner status; shutdown stop | Timeout sonrası referans korunmalı |
| AI alarm worker/store | `bot/ai_alarm_bridge.py` modül sahibi | handoff; durdur/deferred close | Yarım kalan teslimde store kilidi erken bırakılmaz |
| Menü ve piyasa worker'ı | main_loop içinde daemon thread | menü sync; piyasa scheduler | Zorla öldürme/transactional rollback eklenmedi |

### Uygulanan güvenlik sınırı

`bot/runtime_lifecycle.py::RuntimeGate` main_loop'u sarar. İkinci eşzamanlı main_loop kurulumu reddedilir; kaybeden çağrı çalışan sürecin readiness bilgisini bozmaz. Dönüş/hata sonunda readiness False olur. Başlangıç hatasında kayıtlı listener/KAP referansları best-effort durdurulur, AI köprüsü kapatılır ve webhook processor referansı temizlenir. Stop False/exception ise ilgili kaynak referansı unutulmaz.

Yarım başlangıç sonrası gate **fail-closed** kalır: aynı süreçte sessiz tekrar kurulum yerine süreç restart'ı gerekir. Normal dönüşte KAP hâlâ çalışıyorsa da yeniden kurulum engellenir. Bu, başlamış daemon işlerinin tamamını geri aldığımız veya çoklu Render instance'ını koordine ettiğimiz iddiası değildir.

Ek gerçek hata: KAP `stop()` hiç start olmadan `_thread=None` iken is_alive çağırabiliyordu. Artık idempotenttir; durmuşsa True, timeout sonrası hâlâ çalışıyorsa False döner ve referans korunur. App normal kapanışı da çalışan KAP referansını kaybetmez. Çağıranlar mevcut varsayılan timeout'u kullanmaya devam eder.

App'in büyük döngüsü sırf küçültmek için parçalara bölünmedi; orijinal kaynak planındaki sahiplik ön koşulu uygulandı ve kritik yaşam döngüsü sınırı ayrıldı.

## 3. Notifier teslim/dedup güvenliği

| Kilit/durum | Sahip olduğu karar |
|---|---|
| Yeni `_dispatch_lock` (RLock) | aynı notifier'da gate → prepare → submit zinciri |
| `DeliveryOutbox.lock` (RLock) | kalıcı DM metin/albüm FIFO'su, retry ve satır geçişleri |
| `_public_lck` / flush/send/persist kilitleri | public kuyruk, hedef ve makbuzlar |
| `_dm_imza_lck` | DM içerik bağlamı imzası |
| `_kart_imza_lck` | birebir kart tekrar kapısı |
| `_grafik_*` kilitleri | grafik hazırlama/gönderim işçisi |

Yeni seri dispatch, iki işçinin aynı anda aynı eski gate durumunu görüp iki kez prepare/submit yapmasını engeller. RLock aynı thread'deki mevcut tekrar girişleri destekler. DM/public ve günlük/card mühürleri ortak bir dedup'a dönüştürülmedi. Teslim FIFO'su yerel atomik kaydı ağ etkisinden önce tutmaya devam eder; uzak yazım başarısı yerel teslimin yerine geçmez.

Kaynakta incelenen AI handoff yolu, bridge runtime kilidini bıraktıktan sonra notifier'a girer; outbox flush geri çağrısı doğrudan `_gonder_metin` kullanır. Dispatch kilidi public veya delivery kilidine ters yönde bir acquire eklemez. Mevcut delivery/security/AI-handoff testleri ortak regresyonun parçasıdır.

**Sınır:** Telegram idempotency key sağlamaz. Timeout/crash kabulden sonra olursa son ACK'siz operasyon tekrar edebilir. Bu uygulama exactly-once, süreçler arası atomiklik veya tam canlı teslim kanıtı değildir. Seri kapı yavaş before_send sırasında diğer aynı-notifier dispatch'lerini bekletir; bu bilinçli güvenlik/parallelism takasıdır.

## 4. R-01…R-05 sözleşmeleri

| Bulgu | Uygulanan karar | Kanıt/sınır |
|---|---|---|
| R-01 history sonuç kaybı | `sonuc is not None` kayıtlar retention adaylarından dışlanır; boş sonuç sözlüğü de korunur | Sonuçlu kayıtlar tavanı aşabilir. MAX_KAYIT artık bu grup için yumuşaktır; segmentli arşiv ayrı çalışma |
| R-02 yanlış anchor başarısı | Atomik yazıcı bool döndürür; fsync + replace sonrası True, OSError'da False ve tür bazlı uyarı; save_anchor sonucu iletir | Disk hata testinde eski dosya korunur. Lifecycle mevcut caller sonucu kullanmasa da yazıcı açık uyarı verir |
| R-03 ileri ölçüm grubu kaybı | `_kirp` sonuçlu/sonuçsuz örnekleri silmez; AZAMI_KAYIT uyarı eşiği olur | Sonuçsuzlar zaten korunuyordu; onların kaybolduğunu iddia etmiyoruz. Disk/bellek büyümesi için arşiv/izleme gerekir |
| R-04 yerel ≠ uzak | `defter_kaydet_durumu` local_saved, remote_saved ve restore_verified alanlarını ayrı döndürür; False uzak makbuz loglanır | None uzak yazım denenmedi; legacy defter_kaydet bool'u yalnız yerel başarı olarak korunur. Restore her yazımda varsayılmaz |
| R-05 AI fallback | Mevcut pending timeout → ready/queue_timeout düz kart yolu korunur; yeniden açma/restore ve mevcut handoff testleriyle doğrulanır | Gereksiz davranış değişikliği yapılmadı; geç yanıt/çift teslim testleri esas |

Bu kararlar otomatik veri silmemeyi tercih eder. History olay/snapshot alt listesi, karne/not kapalı kayıt retention'ı ve operasyonel teslim makbuzu TTL'leri bu turda sınırsız hale getirilmedi. Raporların yeni sınırsız ileri test geçmişi üzerinde büyüyebileceği işletim riski açıktır; sessiz örneklem kaybından daha görünürdür.

## 5. Tüketim izi ve gerçek okuyucularla sentetik restore

### Statik kaynak izi

`python scripts/runtime_lineage.py --check`, [VERI_TUKETIM_KANITI.json](VERI_TUKETIM_KANITI.json) içindeki **21 varlık grubunun** temsilî üretici/okuyucu sembollerini AST ile doğrular. Kaynak SHA256 ve satır numarası tutulur; kod değişince eski kayıt check'ten geçmez. Her grup kullanıcıya görünen/hesaba katılan çıktıyla ilişkilendirilmiştir.

Bu **tam çağrı grafiği, canlı kullanım sıklığı veya her kayıt dosyasının okunduğu** kanıtı değildir. Kaynakta tüketicisi bulunan bir dosyaya “gereksiz” denip silinmez. Gerçek erişim telemetrisi veya bulut incelemesi yapılmadı. 21 gruptan 6'sı restore drill kapsamındadır; diğer 15 grubun restore'u doğrulanmış sayılmaz.

### Snapshot/restore aracı

- `operations/runtime_snapshot.py`: açık listelenen JSON/SQLite dosyaları, SHA256/boyut manifesti, JSON parse ve SQLite integrity_check doğrulaması.
- SQLite kaynak açık ve WAL aktifken online backup API kullanılır; yalnız `.sqlite` ana dosyasını körlemesine kopyalama yok.
- Restore yalnız **yeni hedef dizine**, staging üzerinden yapılır; mevcut üretim DATA_DIR'i üzerine yazılmaz. Eksik/bozuk/tutarsız snapshot yayımlanmaz. Path traversal, gizli yol, symlink ve tekrar/rezerve manifest yolu reddedilir.
- Manifest SHA256 doğrulaması bozulmayı saptar; imzalı otantiklik/şifreleme veya düşmanca aynı-host yarışlarına karşı güvenlik sınırı değildir. Snapshot hassas veri taşıyabilir; Git'e konmaz.

`python -m operations.runtime_restore_drill --report var/dogrulama/safety-restore.json` yalnız TemporaryDirectory içindeki sentetik kayıtları üretir. Altı varlık: anchor, history sonuç bağlantısı, ileri test kontrol grubu, kullanıcı notu, bekleyen teslim ayırması ve AI SQLite timeout/fallback işi. Yeni dizinde **gerçek okuyucularla** yeniden açılır. Bozuk snapshot negatif kontrolü de yapılır. Hiçbir üretim veri dizini okunmaz, ağ/mesaj gönderilmez.

Çıktı: files_verified=6, restore_verified=True, remote_verified=False. Bu, yerel sentetik geri yüklemedir; gerçek disk kaybı tatbikatı veya Supabase restore kanıtı değildir. Canlı backup etkinliği ve remote restore, bağlı servis erişimi ve ayrıca izinli bir tatbikat gerektirir; bu turda yapılmış sayılmaz.

## Test ve kapanış

Yeni `tests/test_runtime_safety_completion.py`: eşzamanlı gate, yarım başlangıçta stop/restart, eşzamanlı notifier dispatch, anchor disk hatasında eski değerin korunması, sonuçlu/boş sonuç history koruması, uzak makbuz varyasyonları, altı okuyucuyla WAL restore, path/bozuk/eksik snapshot ve KAP idempotent/timeout stop vakaları.

İlk hedefli veri seti **42 geçti / 1 atlandı**; mevcut teslim/lifecycle seti **53 geçti**; yeni güvenlik+history/forward/delivery seti **96 geçti / 1 atlandı**; KAP yaşam döngüsü dahil yeni set **32 geçti**. Son KAP kapanış düzeltmesinden önceki erken tam koşu durduruldu; başarı sonucu olarak kullanılmaz. Tam koşuda testler arası singleton gate sızıntısı bulundu: her test ayrı süreç başlangıcını temsil edecek şekilde yalnız test fixture durum izolasyonu eklendi. Üretimde reset kapısı açılmadı; aynı test içindeki fail-closed davranışı korunuyor. Etkilenen app/lifecycle + yeni güvenlik seti **50 geçti (26,12 sn)**. Ek davranış seti **146 geçti (34,30 sn)**. Durdurulan tam koşular başarı sayılmaz. Süreç aracı durduktan sonra pytest alt süreçlerinin çalışmayı sürdürdüğü fark edildi; eski PID’ler sonlandırıldı. Çakışan koşudaki grafik hataları ayrı test setinde yeniden üretilemedi (**155 geçti / 25,02 sn**). Tek pytest süreciyle izole tam regresyon (`-x`) ilk hatada durdu: **2.250 geçti, 19 atlandı, 1 başarısız (627,64 sn)**. Eski `test_defter_tavani_asilmaz` sonuçlu kayıtların silinmesini bekliyor; yeni koruma sözleşmesine uyarlanması gerekiyor. Bu koşu tam başarı değildir. Sonuç `var/dogrulama/safety-first-failure.log` üzerinden izlenir.

## Saklama testi düzeltmesi ve yeniden koşu — 12 Aralık 2026

Eski sert tavan testi yeni arşivsiz-silmeme sözleşmesine uyarlandı. Sonuçlu, boş sonuçlu ve bekleyen kayıtlar ayrı parametrelerle, eşik aşım uyarısı ve eşikte uyarı verilmemesiyle sınanıyor. Üretim saklama kodu değiştirilmedi. İleri test + güvenlik + veri nitelendirme seti **45 geçti (0,52 sn)**; Ruff temiz. Tam paket yeni izole veri/log dizinleriyle tamamlandı: `var/dogrulama/retention-full.log`: **6.609 geçti, 43 atlandı, 0 başarısız; 1.227,92 sn (20 dk 27 sn), exit 0**. Önceki başarısız koşu tarihsel olarak korunur.
