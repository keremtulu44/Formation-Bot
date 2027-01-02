# Runtime veri sicili — ayrıntılı ilk dilim

> ⚠️ **2 Ocak 2027 doğrulama notu — bu belgedeki "AI alarm SQLite kuyruğu" satırları kodda karşılığı olmayan tanımlardır.** `AI_ALARM_KUYRUK_AKTIF`, `AI_ALARM_KUYRUK_DIZINI`, `AI_ALARM_KUYRUK_BEKLEME_SN`, `AI_ALARM_KUYRUK_DERINLIK` değişkenleri ve `ai_alarm_kuyrugu.sqlite` artefaktı bu checkout'ta **hiçbir Python dosyasında geçmiyor** (kök dizin + `config.py` + `.env.example` taraması; `bot/ai_alarm_bridge.py`, `ai_prompt/alarm_queue.py`, `ai_prompt/alarm_validation.py` modülleri de git geçmişinde hiç yok). Kodda var olan tek şey: `notification_delivery.py::DeliveryOutbox.reserve/reserve_public` (`ai_kuyrukta=True` ayırma satırı), `notifier/api.py::_ai_kuyruguna_devredildi` (DM ertelenmesi) ve `bot/scan.py` sayacı (`ai_kuyruk_alinan`) — işi kuyruğa koyan worker yok. Bu yüzden buradaki kuyruk satırları **işletim kararı için kullanılmamalı**; davranışı değiştirmek isterseniz önce kodu doğrulayın. Ayrıntı: `docs/mimari/NITELENDIRME.md` → "Belgelenmiş ama kodda karşılığı olmayan özellikler".

**12 Aralık 2026 uygulama güncellemesi:** R-01/R-02 düzeltildi; R-03 veri korumalı yumuşak eşiğe dönüştü; R-04 ayrı yerel/uzak makbuz API'si eklendi; R-05 fallback korundu ve restore ile doğrulandı. Aşağıdaki “Testle doğrulanan bulgular” bölümü ilk denetimin tarihsel karşı örneklerini korur; bugünkü kod davranışı diye okunmamalıdır. [Güncel uygulama/sınırlar](YASAM_DONGUSU_VE_VERI_GUVENLIGI.md) · [21 grup kaynak tüketim izi](VERI_TUKETIM_KANITI.json). Altı grup yalnız sentetik yerel restore ile doğrulandı, canlı/uzak backup kanıtı yok.


**12 Aralık 2026 · Kaynak incelemesi + izole karakterizasyon**

[Nitelendirme merkezi](NITELENDIRME.md) · [Mevcut ağaç](../YAPI.md)

## Kapsam ve karar

Bu sicil Git'teki seed/araştırma arşivini değil, bot çalışırken oluşturulan kayıtları inceler. Gerçek DATA_DIR okunmadı, dış servise bağlanılmadı. Sentetik testler yalnız geçici dizinlere yazdı. Hiçbir runtime yazma bayrağı veya saklama kuralı değiştirilmedi.

**D = gerçek DATA_DIR.** `config.py::_varsayilan_data_dir` Render ortamında varsayılanı `/tmp/formation-bot-data` yapar; operatör bunu değiştirebilir. Gerçek mount bilinmiyor. Aşağıdaki yerel/uzak değerlendirmeleri kodun imkânları ve başlangıç politikasıdır; aktif üretim konfigürasyonu veya başarılı backup kanıtı değildir.

Önem sınıfları:
- **Hafıza:** aynı geçmişi tekrar üretmek mümkün olmayabilir.
- **İş:** bekleyen olay/teslim kaybolursa kullanıcıya ulaşmayabilir.
- **Kimlik/damga:** kayıp tekrarlı iş veya yanlış eşleştirme doğurabilir.
- **Snapshot:** çoğunlukla yeniden hesaplanabilir; önceki anın aynısı garanti değildir.

## Kayıt matrisi

| Kimlik / kayıt | Değer sınıfı | Üreten → okuyan / kaynak | Saklama / eksiltme | Uzak koruma ve geri dönüş |
|---|---|---|---|---|
| V01 `D/karne_defteri.json` | Hafıza + haftalık gönderim damgası | `karne.py::KarneDefteri.kaydet/yukle`; `bot/statestore.py::_karne_al`; raporlama/özet | `buda`: varsayılan `KARNE_SAKLAMA_GUN=120`; asgari 7 gün; okunamayan tarih silinmez | Genel store salt okunur. `bot/summary.py::_karne_uzak_kaydet` writable değilse False. Eski uzak defter yüklenip birleştirilebilir; güncel uzak yedek anlamına gelmez. |
| V02 `D/ileri_test.json` | Hafıza / ileri ölçüm kontrol grubu | `ileri_test.py::kaydet`, `gece`, `defter_kaydet/yukle`, `ozet` | `AZAMI_KAYIT=5000` artık uyarı eşiği; `_kirp` sonuçlu ve sonuçsuz ölçüm örneklerini arşiv olmadan silmez. Gecede varsayılan 40 hesap işi, sonuç ufku 24 bar | `state:ileri_test` yazımı writable koşullu; `tabloya_yaz` ayrı tablo yoludur, başarılı senkronizasyon bu turda doğrulanmadı. Yerel başarı dönüşü uzak başarıyı kanıtlamaz. |
| V03 `D/formation_history/{stock}_{tf}.json` | Hafıza + kimlik + sonuç bağlantısı | `state/formation_history.py::kaydet/yukle`, olay/snapshot/sonuç ekleme; lifecycle eşleştirme | MAX_KAYIT=30, MAX_OLAY=200, MAX_SNAPSHOT=40. Olay ve snapshot listeleri kırpılır. **R-01 düzeltildi: sonuc is not None kayıtlar korunur; bu grupta tavan yumuşaktır.** | `bot/app.py` formation mirror yazımını kapatır. Yerel bozuk/okunamayan kayıt boş deftere düşebilir. Restore dosyanın dışında olay/sonuç bağlantılarını da korumalı. |
| V04 `D/formation_identity.json` | Kimlik/damga | `state/formation_identity.py::save_anchor/load_anchor`; history'den ayrı eski anchor yolu | Her stock/TF için son anchor aynı slotu günceller. Eski anchor geçmişi tutulmaz | Yerel JSON. `_yukle` hatada boş harita; `_kaydet` OSError için False/uyarı döndürür. **R-02 düzeltildi: save_anchor yalnız fsync+replace başarısıyla True döner.** |
| V05 `{AI_ALARM_KUYRUK_DIZINI veya D}/ai_alarm_kuyrugu.sqlite` | İş + kısa süreli teşhis | `bot/ai_alarm_bridge.py` → `ai_prompt/alarm_queue.py::AlarmJobStore`, worker → teslim handoff | Store varsayılanı complete için 1 gün, review için 7 gün; `_prune` submit akışında çağrılır. Pending bekleme sınırı varsayılan 600 sn; aşım işi silmez, ready/düz kart yedeğine çevirir | SQLite aynı disk üzerinde yeniden açılabilir; uzak writer yolu burada yok. Canlı DB yedeği alınacaksa WAL ve tutarlı SQLite snapshot dikkate alınmalı. Dosya yolu tek başına mount garantisi değil. |
| V06 `D/notification_delivery.json` | İş + teslim/dedup bilgisi | `notification_delivery.py::DeliveryOutbox.save/__init__` → Telegram teslim katmanı | Operasyonel outbox; tam tarihsel alarm arşivi kabul edilmemeli. Ayrıntılı durum bazlı temizleme incelemesi açık | Yerel fsync + replace. Opt-in `SUPABASE_DELIVERY_WRITES=1` ve uygun writer ile yalnız `state:notification_delivery`; yerel/uzak saved_at en yenisi seçilir. Bozuk dosyada sağlam aday yoksa hata yükseltilir; sessiz boşaltma yapılmaz. |
| V07 `D/telegram_public_aux.json` | İş + makbuz | `public_aux_outbox.py::PublicAuxOutbox.submit`, `_save`, yükleme | MAX_PENDING=100. complete/cancelled makbuzları oluşturulma zamanından 7 gün sonra budanabilir; diğer statüler bu temizlikte kalır. TTL=180 dk varsayılanı veya gün değişiminde expired olabilir | Yerel fsync + replace; bu sınıfta uzak yazıcı yok. sending → uncertain, graphics_sending → graphics_uncertain açılışta dönüşür. Disk kaybında bu inceleme bilgisi de kaybolur. |
| V08 `D/telegram_dm_aux.json` | İş + makbuz | `private_aux_outbox.py` PublicAuxOutbox altyapısını filename/max_images ile kullanır | Paylaşılan outbox politikası; DM teslim taşıması ayrıdır | Ana formasyon outbox'ının dar uzak yazıcısı bu dosyayı kendiliğinden kapsamaz. Her iki yardımcı outbox ayrı yedek/restore konusu. |
| V09 `D/beklenti_notlari.json` | Kullanıcı hafızası | `state/notes.py::NotDefteri`; `bot/notes_service.py::_uzak_store/_uzak_kaydet`; `state/notes_mirror.py` | Kapanmış notlardan en yeni 200; `ACIK_DURUMLAR` hem acik hem suresi_doldu içerir, bunlar budamada korunur. Tüm değişiklik geçmişi değil snapshot | NOT_UZAK_YAZMA varsayılan 1; dar writer yalnız `state:beklenti_notlari`. Anahtar/erişim ve başarılı yazım gerekir; genel store'dan ayrı. |
| V10 `D/son_tarama.json` | Snapshot | `state/persistence.py::son_tarama_kaydet/yukle`; canlı liste | Yeni snapshot eskisini değiştirir; tarihsel tarama arşivi değil | Genel uzak writer writable koşullu. Yerel ve uzak geçerli adaylardan tarih karşılaştırması. Yeniden tarama eski anın birebir çıktısını sağlamaz. |
| V11 `D/telegram_digest_pending.json` | İş | `state/persistence.py::digest_tamponu_kaydet/yukle` | Bekleyen özet tamponu; tarama listesinden farklı olarak teslim edilmemiş bilgi taşır | Uzak `state:digest_pending` writable koşullu. Salt-okunur eski uzak tamponun geri gelmesine yönelik özel yükleme kuralı var; basit en-yeni kopya genellemesi yapılmamalı. |
| V12 `D/gonderim_durumu.json` | Damga | `state/persistence.py::gonderim_durumu_yukle/kaydet`; günlük işler | Günlük işlerin tekrarını sınırlayan durum; sonsuz olay defteri değil | Yerel atomik kayıt. Salt veri kaybı değil, aynı özetin tekrar gönderilmesi riski de var. |
| V13 `D/stabil_alarm_state.json`, `D/yeni_domain_alarm_state.json` | Kimlik/damga | `state/paths.py`; `bot/stabil_service.py`, `bot/domain_alarm_service.py` | İki ayrı alarm yolunun cooldown/olay durumları; ortak arşiv veya ortak dedup sayılmaz. Tam pruning incelemesi açık | Genel Supabase varlığıyla korunduğu söylenemez. Her iki dosyanın kaybı/restore'u AI pending ve outbox ile birlikte değerlendirilmeli. |
| V14 `D/kap_arsiv.sqlite` | Bağlam hafızası + imleç | `state/paths.py::kap_arsiv_yolu`; `kap/baglam.py` arşiv/prune; `kap/runtime.py` | `prune` varsayılan seen_days=14, version_days=30; version_days=None sürümleri korur. Her kaynağın son scan satırı korunur; bu varsayılanlar üretim çağrısıyla ayrıca eşleştirilmeli | Yerel SQLite; sağlayıcıdan aynı tarihsel sürüm/imleç bilgisinin tekrar alınabileceği kanıtlanmadı. Mantıksal yedek ve geri yükleme kapsamı belirlenmeli. |

### Ek dilim: diğer çalışma kayıtları

| Kimlik / kayıt | Rol, üretici ve tüketici | Koruma / sınır / açık nokta |
|---|---|---|
| V15 `D/market_commentary/daily/*.json`, `weekly/*.json` | `market_commentary/store.py::MarketCommentaryRepository` günlük/haftalık rapor yazıp okur | Atomik yerel dosya; uzak `state:market_commentary:` dar writer opt-in. `save_daily/save_weekly` local/remote sonucunu ayrı döndürür. Listelemedeki 120 günlük remote lookback veri silme politikası değil, arama penceresidir. |
| V16 Hafta sonu karar SQLite / `weekend_decisions` | `weekend_analysis/followup.py::save_decision/load_decision` çağıranın verdiği path; `remote_store.py::WeekendDecisionStore` uzak adaptör | Yerel insert-or-ignore ve digest çatışma kontrolü; uzak insert sonrası tekrar okuyup digest doğrular. Bunların varlığı runtime'da etkin yazıcı kanıtı değil. Sabit D yolu varsayılmamalı; CLI/caller yolu esas. |
| V17 `D/scan_evidence.json` | `bot/scan_evidence.py::save_evidence/load_evidence`, `/akis` teşhisi | En çok son 512 koşu yazılır; okuma 4 MB sınırını denetler. Gözlem sayıları tekil teslim sayısı değil. Bozuk dosya sessiz boşaltılmaz. Tam tarihsel tarama defteri değil. |
| V18 `D/telegram_public_target_review.json` | `public_target_review.py::PublicTargetReview.archive`; hedefi belirsiz/değişen public durumu karantinaya alır | En çok 100 arşiv; dolunca eskiyi silmek yerine başarısız döner. Otomatik resend kuyruğu değil. Yerel disk, hassas payload içerebilir; Git'e alınmamalı. |
| V19 `telegram_soguma.json`, `telegram_kap.json`, `telegram_son_alerts.json` | `notifier/api.py` cooldown, kota ve son alarm yükle/kaydet yolları | Mantıksal roller ayrı. Bazı yazımlar doğrudan JSON yazımı; tüm state atomik yazılıyor genellemesi yanlış. Genel persistent_store upsert yolu, salt-okunur başlangıç nedeniyle etkin uzak koruma sayılmaz. TTL/temizlik ve yeniden yükleme öncelikleri dosya bazında daha ayrıntılı doğrulanmalı. |
| V20 `D/telegram_acil_kuyruk.json` | `notifier/api.py::_kuyruk_yukle/_kuyruk_kaydet`; ertelenen acil işler | Atomik tmp+replace; varsayılan limit 20 ve TTL 180 dk config'de. Tam olay arşivi değil; TTL ile teslim kaybı ayrı metrik olmalı. |
| V21 Canlı OHLCV cache ve günlük seri | `data/seed_cache.py::StockDequeManager`, `data/fetch.py`; `SEED_DATA_DIR` alternatif okuma | Sınırlı deque ve günlük maxlen nedeniyle eski barlar düşebilir. Seed güncel backup değil; provider tekrar indirme eski anın aynı verisini garanti etmez. Düzeltilmiş OHLCV ve native/resample ayrımı araştırma manifestine taşınmalı. |

**Kapsam sınırı:** 21 varlık grubu ana çalışma kayıtlarını kapsar; dinamik isimli her dosyanın ve bütün pruning çağrılarının eksiksiz denetlendiği iddia edilmez. Dosya bazında semantik onay, gerçek yazma/restore ve tüm caller yolları açık inceleme işleridir.

## İlk denetimde testle doğrulanan bulgular (tarihsel, düzeltme öncesi)

Karakterizasyon testleri: `tests/test_runtime_veri_nitelendirme.py`. Bunlar mevcut davranışı saptar; davranışın doğru veya kalıcı sözleşme olması gerektiğini söylemez. Düzeltme aşamasında test de hedef sözleşmeye çevrilmelidir.

### R-01 — Sonucu bağlanmış history kayıtları mutlak korunmuyor

- **Kaynak:** `state/formation_history.py::_silme_onceligi`, `_retention_temizle`.
- **Açıklama:** Yorum/docstring “ASLA silinmez” diyor. Kod ise sonucu olanlara düşük silme önceliği veriyor ama tüm kayıtları sıralayıp fazla olanı kesiyor; sonuçlu kayıtları aday listesinden dışlamıyor.
- **Tekrar:** MAX_KAYIT+1 (31) kaydın tamamının sonucu bağlıyken `_retention_temizle` 1 kayıt siliyor; 30 kalıyor. İzole test geçti.
- **Etki:** Sonuç bağlantısı taşıyan geçmiş, uygun koşulda yerel retention tarafından düşebilir. Canlıda gerçekleştiği veya kaç defa olduğu bilinmiyor.
- **Karar gerekiyor:** 30 katı tavan mı, sonuçlu kayıtlar mutlak korunsun mu, yoksa budamadan önce uzun vadeli arşiv mi? Bu turda kural değiştirilmedi.

### R-02 — Anchor yazımı başarısız olsa da üst fonksiyon True dönebiliyor

- **Kaynak:** `state/formation_identity.py::_kaydet`, `save_anchor`.
- **Tekrar:** `os.replace` sentetik OSError ürettiğinde `save_anchor=True`; `load_anchor=None`. Geçici dizinde test geçti.
- **Etki:** Dönüş değerini kalıcılık makbuzu saymak yanlış. Kimlik sürekliliği zayıflayabilir; mevcut çoklu history yolunun bu olayda hangi fallback'i kullandığı ayrıca incelenmeli.
- **Öneri:** Ayrı düzeltme turunda yazma sonucu/log davranışı ve çağıran sözleşmesi belirlenmeli. Bu turda hata davranışı değiştirilmedi.

### R-03 — İleri test defteri tavanı mutlak değil; sonuçlu bilgi önce düşüyor

- **Kaynak:** `ileri_test.py::_kirp`.
- **Tekrar:** Tavan 2 iken 3 sonuçsuz kaydın tamamı korunuyor; sonuçlu kayıt eklenirse o düşüyor. Test geçti.
- **Etki:** Bu defter ne kesin boyut limitli kuyruk ne de tam uzun vadeli performans arşivi. Sonuçlu kontrol grubu eskiyince rapor tabanı değişebilir.
- **Öneri:** Kırpma öncesi arşiv ihtiyacı ve rapor dönemi tanımı netleşmeli; doğru tercih ölçüm amacına bağlı.

### R-04 — Yerel başarı dönüşü uzak yedek başarısını taşımıyor

- **Kaynak:** `ileri_test.py::defter_kaydet`.
- **Tekrar:** Writable sahte store `upsert=False` döndürürken dosya yazılıyor ve fonksiyon True dönüyor. Test geçti.
- **Etki:** True değerini “iki yere yazıldı” olarak yorumlamamak gerekir. `notification_delivery.py::save` ise uzak başarısızlığı ayrıca logluyor; tüm kayıtların sinyali aynı değil.
- **Öneri:** Daha sonra operasyon raporunda local_saved / remote_saved / restore_verified ayrı gösterilsin.

### R-05 — AI bekleme aşımı veri silme değil, kontrollü fallback

- **Kaynak:** `ai_prompt/alarm_queue.py::expire_stale_pending`.
- **Tekrar:** Süresi geçmiş sentetik pending iş ready durumuna, error=queue_timeout ve boş AI sonucuna geçiyor. Test geçti.
- **Sonuç:** “Kuyrukta bekledi ve AI yorumu yok” doğrudan olay kayboldu demek değildir. Sonraki handoff/teslim sonucu ayrı izlenmelidir. Buna karşılık complete/review retention'ı teşhis geçmişini zamanla gerçekten siler.

## Restore kabul matrisi — henüz uygulanmadı

| Deney | Beklenen kanıt |
|---|---|
| Aynı dosyalarla süreç yeniden açma | Karne sayıları, notlar, stable_id, pending işler ve hedef durumları korunuyor |
| Bozuk JSON + sağlam yedek / yedeksiz | Her sınıfın boş başlama veya fail-closed davranışı ve operatör uyarısı |
| Uzak yazım başarısız | Yerel kayıt korunuyor; yedek başarısızlığı ayrıca görünür |
| Tamamen yeni disk | Yalnız gerçekten doğrulanmış yedekten restore; eski seed güncel backup gibi sunulmuyor |
| Gönderimden hemen sonra çökme | uncertain ile teslim edildi birbirinden ayrılıyor; otomatik çift gönderim politikası belli |
| Retention sınırı ve arşiv | Silinen kaydın türü, nedeni ve varsa geri getirileceği arşiv doğrulanıyor |

Bu deneyler aynı şey değildir: normal uyku, process restart, redeploy ve disk yenilenmesi ayrı olaylardır. Beş küçük karakterizasyon testi bütün restore matrisinin yerine geçmez.

## Bu turdaki doğrulama

`.venv/bin/python -m pytest --noconftest -q tests/test_runtime_veri_nitelendirme.py tests/test_nitelendirme_envanteri.py` → **7 geçti** (5 yeni karakterizasyon + önceki 2 envanter testi). `--noconftest`, mevcut ortak conftest'in bu izole iş için gerekmeyen uygulama bağımlılıklarını yüklememesi için kullanıldı. Tam proje regresyonu yapılmadı. Yeni test dosyasında Ruff başarılı. Üretim servisleri/gerçek veriler sınanmadı.
