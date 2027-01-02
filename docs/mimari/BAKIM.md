# Mimari haritayla değişiklik yapmak

← [Mimari merkeze dön](README.md) · Durum: Yürürlükte · 7 Aralık 2026

## 1. Değişikliği doğru katmanda başlat

| Yapılacak iş | İzlenecek yol | İlk kontrol |
|---|---|---|
| Bir domain olayını yeni kart gerekçesi yapmak | [`runner.py`](../../domain_engines/runner.py) sonucunda alan var mı? → [`evaluate_domain_alarm_candidates`](../../bot/domain_alarm_service.py#L458) bunu okuyor mu? → Formasyon ya da Stabil yolu aynı olayı zaten taşıyor mu? | [`test_domain_alarm_service.py`](../../tests/test_domain_alarm_service.py): koşul var/yok, eski bar, eksik domain ve karşı örnek. |
| Sadece kartın ifadesini düzeltmek | Önce kart türünü belirle. Birleşik kart: `format_domain_alarm_card`; Stabil 4s: `format_stabil_reclaim_alert_card`; ana formasyonun domain bağlamı: `notification_context.py`. | Aday seçimini ve tetik zamanını değiştirmeden metin ve satır tavanını kontrol et: [`test_kart_metin.py`](../../tests/test_kart_metin.py), ilgili kanal testi. |
| Stabil ve formasyon aynı taramayı farklı yorumluyor | [Tarama önbelleği](../../bot/scan.py#L530) → zaman diliminin kapanışı → [Stabil adayı](../../bot/stabil_service.py#L240). Aynı hisse, TF ve **aynı kapanış** üzerinden karşılaştır. | [`test_stabil_scan_context_order.py`](../../tests/test_stabil_scan_context_order.py). Replay’de desteklenen ama canlıda kapalı olan periyodu ayrıca belirt. |
| Tekrar veya kayıp bildirim incelemek | Önce üç kanalı ayır: formasyon, Stabil 4s, yeni domain. Aday kimliği → kanalın tekrar anahtarı → `dispatch` → AI/kuyruk handoff'u → DM/public outbox → hedefe gönderim → varsa görsel. | [`test_tekrar_alarm_korumasi.py`](../../tests/test_tekrar_alarm_korumasi.py), `notification_delivery.py::DeliveryOutbox.reserve` (ayırma) ve `notifier/api.py::_ai_kuyruguna_devredildi` (DM ertelenmesi) — bu yolda ayrık test dosyası yok; sözleşme `tests/test_notification_delivery.py` içinde dolaylı kapsanır), [`test_notification_delivery.py`](../../tests/test_notification_delivery.py), [`test_domain_alarm_service.py`](../../tests/test_domain_alarm_service.py). Gerçek gönderim iddiası için ayrıca zaman/hedef eşleşen teslim kaydı gerekir; kuyruk kabulü teslim değildir. |
| Replay fikrini değerlendirmek | Önce [araştırma kaydını](../arastirma/README.md), sonra [canlı domain tablosunu](README.md#hangi-domain-kullanıcıya-nasıl-yansıyor) oku. | Aynı zaman dilimi, kapanış ve olay tanımını doğrulamadan araştırma eşiğini canlı ayara taşıma. |

**Örnek — “OB kartı niye tekrar çıktı?”** Dosya gezgininde `bot/domain_alarm_service.py` ile başla. `_bolge_sebepleri` yeni bir temas mı arıyor, yoksa fiyatın bant içinde olmasını mı? Ardından `dispatch_domain_alarm_candidates` içindeki anahtarı **aynı barın yeniden taranması** ve **sonraki barın da bantta kalması** için ayrı kontrol et. En son DM/public teslim satırlarına bak. Aynı gerekçeyi iki mumda bulmak, aynı Telegram mesajının iki kez teslim edildiğini göstermez.

## 2. Harita hangi değişiklikte nasıl yenilenir?

| Ne değişti? | Güncellenecek kayıt | Doğrulama |
|---|---|---|
| Python dosyası, import hedefi veya importun satırı | [Dosya gezgini](DOSYA_HARITASI.html) | Aşağıdaki üretim ve yazmasız kontrol komutları. |
| Motor çıktısı, aday kapısı veya teslim rotası | [Ana haritanın](README.md) katman tablosu, domain satırı ve uçtan uca alarm akış şeması | Okun yönünü hem çağıran hem tüketen kodda doğrula; formasyon/Stabil/domain yollarını ve AI açık/kapalı yedeğini ayrı izle. İlgili testi seç; kaynak linki fonksiyonun bulunduğu yeri göstermeli. |
| Dört kaynak modülde fonksiyon bağlantıları | [GitNexus çağrı kesiti](ALARM_CAGRILARI.csv) | Kaynak ağacını yeniden indeksle; [ana haritada kayıtlı sürüm, kapsam ve Cypher sorgusuyla](README.md#nasıl-üretildi-sınırı-ne) dört sütunu aynı sırada dışa aktar. Yenilenmediyse eski tarihli kayıt olarak bırak. |
| Yeni belge veya giriş yolu | [Belge dizini](../README.md) ve [mimari merkez](README.md) | Durum ve inceleme tarihi ekle. İkinci bir ana harita kopyalama; merkezden bağlantı ver. |

Repo kökünde, harici paket kurmadan:

```bash
python scripts/dosya_haritasi.py          # HTML'yi çalışma ağacından yeniden üretir
python scripts/dosya_haritasi.py --check  # yazmaz; eksik/eski HTML'de sıfırdan farklı kod döner
```

`--check` yalnız import gezgininin üreticiyle aynı olduğunu doğrular; GitNexus CSV’sini, açıklama metnini veya üretimde teslimatı doğrulamaz. GitNexus isteğe bağlıdır; geçici indeks/veritabanını depoya eklemeyin. Kaynak kod değişmiyorsa bir doküman düzeltmesi için yeni indeks gerekmez.

## 3. Değişiklik kaydında bulunması gerekenler

- **Kapsam:** Hangi domain, TF ve kart yolu değişiyor? Diğer yollar aynı mı kalıyor?
- **Sözleşme:** Üreten dosya/fonksiyon → tüketen dosya/fonksiyon → değişen koşul veya alan nedir?
- **Kanıt:** Statik import, kaynakta izlenmiş çağrı, test/replay veya gerçek teslim kaydı mı? Birini diğerinin yerine yazma.
- **Kapanış:** İlgili harita satırı ve test güncellendi mi? Doğrulanmayan kısmı açık bırak. Bir değişiklik yalnız araştırma veya belge ise bunu ayrıca belirt.

## Parçalama kararları

12 Aralık 2026: tamamlanmış kaynak planının kalıcı kararları burada; uygulama
sonuçları [nitelendirme kaydında](NITELENDIRME.md), komut/grafik/tarama ayrıntıları
[uygulama kaydında](KOMUT_GRAFIK_TARAMA_PARCALAMA.md). Bu bölüm yeni taşıma talimatı değildir.

| Alan | Korunacak karar ve nedeni | Kontrol yüzeyi |
|---|---|---|
| Komutlar | `commands.py` dosya olarak kalır; handler gövdeleri notes/ai/charts/manual_scan içinde. Registry, public/DM yetki listesi ve tek sohbet örneği commands sahibinde; ikinci singleton/handler kimliği yaratma. Telegram kurulumunu yeniden yazma; mevcut transport delegasyonu korunur. `_pkg` bağımlılığı çağrı anında çözülür; düz alias monkeypatch garantisi değildir. | patch_yuzeyi, command_user_journeys, ai_chat_telegram_commands, grafik_istegi ve yetki testleri |
| KAP | Özgün 14 kaynak sınırı bağımsız modül kanıtı değildir. Decimal/regex/decorator/default sabitleri sahipleriyle taşınır; HTTP retry yardımcısının default'u importta çözülür. `ArchiveCandidate` paket/routing bağı taşır; `Origin` arşivde de kullanılır. Archive/context birlikte tutulur; storage döngüsü oluşturma. | kap_integration, ai_prompt_kap_integration, kap_dm_ve_sektor_yogunlugu ve hafta sonu testleri; export/exception kimliği, SQL migration ve known_at değişmez |
| Grafik | `render.py` güven fonksiyonları render↔kare döngüsünü kırar: sırf küçültmek için çıkarma. Stabil/zone yardımcıları ayrıldı; ciz/kare orkestrasyonu, aynı PALET/SABITLER thread-local ve Matplotlib seri çizimi korunur. Sade modda gizlenen katman metadata'sını veri kaybı diye değiştirme. | gorsel5, sag_serit, veri_guvenilirligi, teslim, paralel render ve patch testleri |
| Tarama | scan_data fetch/onarma/pacing; scan_context domain/göreli güç. Fetch, shutdown/clock/logger/main bağımlılığı nedeniyle saf `data/` modülü değildir. Pacer ve tur domain cache'ini çoğaltma. `scan_all_stocks` kurulum, boşluk tamiri, sayaç, aday ve telafi sahipliği nedeniyle rastgele bölünmez; önce aşama giriş/çıkışları ve tur sonucu tasarlanmalı. | candle_flow_reliability, concurrent_command_data, domain/Stabil sırası, kapanmış mum/cache/fallback, send_alerts=False |
| App | Başlangıç/readiness, store/notifier ve runtime referansları tek sahipte kalmalı; bootstrap sonucu ve kapanış sahibi belli olmadan kurulum kesilip taşınmaz. Sonraki güvenlik çalışması süreç-içi gate ekledi; app kapsamlı parçalandı sayılmaz. | startup/SIGTERM, başarısız başlangıç ve kalan işçi; yaşam döngüsü güvenlik kaydı |
| Notifier | Kart ve DM imzası farklı anahtar/TTL/gün anlamındadır. Generic dedup veya birleşik main/auxiliary outbox davranış değişimidir. İkinci parçalama öncesi self alanı, lock ve worker sahipliği çıkarılmalı. Dispatch kilidi bu incelemenin yerine geçmez. | kısmi/uncertain teslim, farklı hedef, retry/restart/cooldown ve auth |

**Tarihsel kesit sınırı:** [PARCALAMA_KESITI.csv](PARCALAMA_KESITI.csv), sekiz
eski kaynakta 312 üst-seviye sembolün hash/satır/ad bağlarını tutar; güncel satır
haritası, tam serbest-değişken/çağrı grafiği veya otomatik kes-yapıştır listesi
değildir. Sınıf yöntemleri ayrı kayıt olmayabilir. 2.100+ dosyanın semantik
okunduğunu kanıtlamaz. Kaynak hash'i değişmiş aralıklardan taşıma yapılmaz.

### AI istemcisi: sahiplik ve uyum

- `ai_prompt/client.py` eski isimleri sunan alias cephesi; gerçek sahipler:
  `providers/types.py` (sonuç/protokol/katalog hatası), `support.py` (env/timeout,
  sabit/logger), `messages.py` (chat/kırpma/prompt), wrapper/chat/gemini
  sağlayıcıları ve `router.py` (env, zincir, cooldown/fallback/doğrulama).
- Provider → ortak tip/support/messages; router → provider yönü korunur.
  Provider'lar birbirini veya router/client cephesini geri import etmez.
  messages yeni bütçe standardı yaratmaz; mevcut UTF-16/token ölçümünü kullanır.
- `AIClientResult is AIAskResult`; aynı sınıf/exception nesneleri, eski import
  yolları ve `ai_prompt.client` logger kategorisi korunur. 9.000 UTF-16 sınırı,
  çıktı/chat bütçesi, default'lar, transport/clock enjeksiyonu değişmez.
- Kilit, cooldown, model cache ve paylaşılan istemci sahipliği çoğaltılmaz.
  Sır redaksiyonu, URL/model/auth denetimi, stream callback ve zaman sınırları
  parçalama gerekçesiyle gevşetilmez; model/ücret/prompt politikası ayrı iştir.
- **Sınır:** facade helper/factory yeniden ataması router globaline yayılmaz.
  Provider/transport/clock enjeksiyonunu kullan; aynı sınıfa metot yaması görünür.
  `__module__` değişti; dış pickle tüketicileri doğrulanmadı.
- **Öğrenilen hata:** ilk çıkarım 30 test hatası verdi; alt pakette `.chat_state`
  yerine `..chat_state` gerekiyordu. Testleri gevşetmek yerine import düzeltildi.
  Özgün AST gövdeleri, alias/logger ve çevrimsizlik 9 yeni test ve
  `tests/fixtures/ai_client_ast_baseline.json` ile korunur; import derinliği
  karşılaştırmada normalize edilir.

### Doctor: sahiplik ve uyum

- `deploy_check.py`: CLI/main, gerçek REPO_ROOT, env/sır yardımcıları ve ağ
  kontrolleri. `operations/doctor`: report (DoctorReport), context protokolleri,
  local (repo/bağımlılık kontrolleri), graphics (cache-only grafik ve iki yardımcı).
  Context durum veya ikinci singleton değildir; bileşenler CLI'yi geri import etmez.
- Çağrı anında `sys.modules[__name__]` context verilir; import ve `__main__`
  aynı sözleşmede. Kök CLI'nin `Path(__file__).resolve().parent` değeridir;
  alt modülün __file__ konumu depo kökü sanılmaz. Callback/metadata/_kisa geç
  çözülür; eski imza ve patch yüzeyi korunur.
- **Tek sayaç:** `_sayac`, `_rapor.counts` alias'ıdır; eski kullanıcı sözlüğü
  yeniden atarsa satir bunu rapora bağlar. bolum artırmaz; ayrı raporların
  sözlükleri bağımsızdır. Ardışık main() otomatik sıfırlamaz; paralel oturum
  izolasyonu eklenmedi. Ayrı doğrudan kullanımda ayrı context/rapor verilir.
- `--skip-network`, mesaj opt-in'i, test endpoint/key ve reddedilen birleşimler
  CLI'de kaldı. Grafik yalnız cache okur; izin/token/hedef olmadan fotoğraf
  gönderilmez. Maskeleme CLI'deki güncel `_kisa` üzerinden yürür.
- Beş taşınan gövde ve main için `tests/fixtures/doctor_ast_baseline.json`;
  context erişimleri ters normalize edilir, main doğrudan eşit kalır. Ek testler
  callback/kök/sayac yeniden ataması, maskeleme, ağ engeli ve geri import yasağını sınar.

### Tarihsel doğrulama ve geri dönüş izi

Bunlar bugünkü tam regresyon sonucu değildir; canlı servis/Python 3.12 CI kanıtı da değildir.
AI: hedefli 95 geçti (92,44 sn), 9 yeni test; Doctor+AI tam paket 6.523 geçti,
43 atlandı (1.227,67 sn). Doctor: önce 104, sonra 13 yeni vakayla 117 geçti
(1,68 sn). Ağsız izole CLI/grafik smoke: 94 OK, 10 uyarı, 0 hata; AKBNK 4h
üretildi, fotoğraf gönderilmedi. Atlanan/yapılandırılmayan servisler hazır sayılmaz.
Eski KAP 6.464 sonucu Doctor sonrası tam başarı diye taşınmaz. Ayrıntılı koşu
sonuçları NITELENDIRME.md içinde; yerel loglar `var/dogrulama/doctor-01-{tests,smoke}.log`.

Başlangıç zinciri: KAP `962851d` → Doctor `bb973b5` → AI. Yerel kaynak/hash/base
kopyaları `var/refactor-backups/{doctor-01,ai-01}/`; uzak yedek değildir.
Geri dönüş yalnız ilgili commit/dosya grubunu hedefler: KAP/Doctor dahil toplu
reset veya eski/yeni modüllerle yarım dönüş yapılmaz. Uygulamalar sırasında
canlı sağlayıcı/Telegram çağrısı yapılmadı. Eski Doctor kaydındaki “push yok”
yalnız o aşamaya aittir; bugünkü Git uzak durumu değildir.

**Belge sadeleştirme izi:** `KAYNAK_OKUMA_PLANI.md`, `AI_ISTEMCI_PARCALAMA.md`
ve `DOCTOR_PARCALAMA.md` okunup tamamlanmış talimatları çıkarıldı; kalıcı karar,
sınır, ders, doğrulama ve geri dönüş bilgisi bu bölüme aktarıldı. Özgün tam
metinler Git `5e1e76a` sürümünde ve yerel `var/refactor-backups/docs-plans-01/`
kopyasında bulunur. Yeni kod taşıması veya üretim davranışı değişikliği yoktur.

Özgün belgelerin SHA256 değerleri:

- `AI_ISTEMCI_PARCALAMA.md`: `78fe879f7a2edcaeeaf4b5510f2bffec5512eec135b8583e5d134442bb171b9a`
- `DOCTOR_PARCALAMA.md`: `9eda62733f5d327caaac2c84eb8ce2b841a7fc302d0d6dc5e4f45f20da6105b0`
- `KAYNAK_OKUMA_PLANI.md`: `a60a029b71619c8cfc9c09dc075b29f1481255077367859497c8648b1a00d82d`

## Son mimari kapanış: sahiplik ve ilk ayrım — 12 Aralık 2026

Kaynak kesiti `c5403d1`. Bu kayıt tam bir yeniden yazım planı değil, incelenmiş
sahiplik sınırıdır. ECC'nin sorumluluk/alternatif/doğrulama yaklaşımı kullanıldı;
kurulum/hook yapılmadı, genel satır hedefleri uygulanmadı.

| Alan | Kaynaktaki sahip / koruma | Ayrım kararı |
|---|---|---|
| App kurulumu | `bot.app.main_loop`; `bot.runtime_lifecycle.MAIN_RUNTIME.owns` süreç-içi gate | Manager/notifier/store/listener/KAP referansları `_pkg` üstünde kalır. Yeni ikinci context veya worker sahibi oluşturulmaz. Gate dağıtık lease değildir. |
| App kapanışı | `bot.app` stop/save/flush akışı; `cleanup_failed_start` yarım başlangıç | Save veya worker stop sırası kozmetik refactor'a karıştırılmaz; tek adım hatası diğer cleanup adımlarını atlamamalı. |
| Ana notifier dispatch | `TelegramNotifier._dispatch_lock` RLock; DM ve kart mühürlerinde ayrı kilitler | Gate/prepare/submit aynı instance'da kalır; ikinci notifier veya kopya sayaç çıkarılmaz. |
| Ana teslim | `self._delivery` → `notification_delivery.DeliveryOutbox` | Kalıcı FIFO ve at-least-once/uncertain sınırı korunur; yardımcı outbox'la tekleştirilmez. |
| Public bülten | `_public_kuyruk`, `_public_lck`, `_public_flush_lck`, `_public_send_lck`, `_public_persist_lck` | Queue/send/persist sahipliği aynı instance; lock sırasını değiştirecek büyük bölme bu kapanışta yok. Tüm olası lock sıraları biçimsel ispatlanmadı. |
| Grafik işçisi | `_grafik_gonderim_baslat`, `_grafik_gonderim_isi`, `_grafik_gonderim_lck`; kuyruk `_grafik_lck` | Legacy picture-only yol; canlı formasyon FIFO'su yerine konmaz. Thread nesnesi ve yaşamı notifier'da kalır. |
| Summary kalıcılığı | `_ozet_isaretlerini_yukle`, `_ozet_isaret_kaydet`; state persistence + opsiyonel uzak store | Gönderildi mühürü, gün sınırı ve karne/ileri-test kayıtları bu tur ayrılmadı. |
| Summary saf politika | Üç saat çözümleyici ve gün-sonu fark metni | **İlk düşük-riskli ayrım olarak uygulandı:** `bot/summary_policy.py`; I/O, state, lock, queue, worker sahibi yok. |

### İlk ayrımın gerekçesi ve alternatifleri

- Seçilen dört iş: `_parse_summary_hours`, `_parse_deferred_alert_digest_time`,
  `_parse_post_close_analysis_time`, `_format_post_close_diff_report`.
- Sorumluluk: ayar saatini çözmek ve verilmiş olay anahtarlarından metin üretmek.
  Parse uyarısı çağıranın logger'ıyla sürer; dosya/ağ erişimi eklenmedi.
- Alternatif: önce app/notifier gövdesini bölmek. State/worker/teslim riski daha
  yüksek olduğu için seçilmedi. Hiç ayırmamak uyum riskini azaltır ama saf
  politika sınırını büyük summary gövdesinde saklar.
- Eski `bot.summary` fonksiyonları aynı imza/docstring ile wrapper olarak kaldı.
  Bağımlılıklar çağrı anında mevcut summary modülünden okunur; yeni `_pkg`, saat,
  logger veya etiket snapshot'ı alınmaz. `main`/`bot` dışa aktarımları değişmedi.
- Maliyet: dört küçük wrapper ve module-context parametresi. Genel RuntimeContext,
  yeni servis fabrikası veya dinamik proxy katmanı eklenmedi.
- Test: özgün dört gövde AST/imza/docstring eşliği ve özgün gövdelerle parse/fark
  karşılaştırması; hatalı/boş ayar, kapanış alt sınırı, tekrar olay ve geç yama.
  Başlangıç kaynağı Git dışı `var/refactor-backups/summary-final/` içinde.

### Research/tests: konu gruplaması ve yol koruma

[Üretilmiş konu dizini](KOD_KONU_DIZINI.csv), `research/` ve `tests/` altındaki
Python dosyalarını tek tek listeler: rol, **dosya adından önerilen** konu ve
statik runtime importçuları. Karışık sorumlulukları bilimsel/semantik olarak
onaylamaz; aynı dosya birden fazla konuya dokunabilir. Dinamik/harici CLI yokluğu
kanıtı değildir. JSON/CSV fixture'lar bu Python dizininin dışında; mevcut genel
envanterde izlenir.

Bu tur **fiziksel toplu taşıma yapılmadı**: araştırma işlevleri AI ve hafta sonu
ürünlerinde kullanılıyor; test isimleri ve fixture göreli yolları da CI/komut
sözleşmesi. İkinci bir uyum ağacı kurmak yerine gezinme diziniyle sınıflandırma
uygulandı. Önceki 11 bütün-modül taşıması korunur. Bu, kod dizinlerinin fiziksel
olarak bütünüyle yeniden düzenlendiği anlamına gelmez.

Üret: `python scripts/kod_konu_dizini.py`; kontrol: aynı komut `--check`.
Var olan harita/envanter/lineage kontrolleriyle beraber çalıştırılır. Bir dosyanın
tek başına uzunluğu, sıfır statik okuyucusu veya benzerliği silme/bölme gerekçesi
değildir. Eski CLI/facade silmek ve kalıcı veri göçü bu kapanışın dışında.

## Açık işler ve bu turun sınırı

12 Aralık 2026: geniş hedef-ağaç planı kaldırıldı; önerilen ağaç mevcut ağaç
sanılmamalı. KAP/Doctor/AI ve komut/grafik/tarama ilk ayrımları uygulandı;
app/notifier ikinci parçalama turu veya aşağıdaki öneriler bu temizlikte yapılmadı.

| Kalan iş / öneri | Ön koşul / karar |
|---|---|
| App/notifier, alarm_context_packet, notification_context, summary, config ve Telegram protokolünün ikinci sorumluluk ayrımı | Önce gerçek state/lock/queue/worker sahipliği, public/DM ve eski patch/CLI sözleşmeleri; ayrı tasarım ve test. Bu temizlik için zorunlu değil. |
| Kök ölçüm/alarm/Telegram/replay dosyalarını measurements/alarms/telegram_ui/research ailelerine alma | Yalnız gerekçeli bağımlılık yönü, eski import/CLI geçişi ve ölçüm kaynak zinciri korunursa. Yeni src namespace'i veya dev utils/RuntimeContext torbası hedef değil. |
| Research aileleri ve tests alt grupları | Önce weekend_analysis'in kullandığı araştırma işlevlerinin runtime bağı belirlenmeli; toplama sayısı/CI/fixture/Termux/PowerShell yolları kaybolmamalı. |
| Gerçek disk/uzak restore | 21 grupta asıl kopya, retention, hassasiyet ve backup kaynağı; üretim mount/yazıcı seçimi ve ayrıca izinli deneme. Altı sentetik grup bunun tamamı değildir. |
| USDTRY geometri ve kaynak anomalisi | Orijinal seri sessiz düzeltilmez/silinmez; gerekirse sürümlü düzeltme ve karşılaştırma. Bulgular format raporunda açık tutulur. |
| Sonuçlu history/ileri test büyümesi | Arşivsiz silmeme korundu; segmentli arşiv/disk-bellek gözlemi ayrıca tasarlanmalı. |
| Büyük native/çapraz piyasa arşivini dış depoya alma | İndirme+hash+restore doğrulanmadan kaynak kopya kaldırılmaz; depo küçültmek tek başına gerekçe değil. |
| Domain matematiği, özgün TXT, şema ve seed | İlk turda genel konum korunur. bot_data yalnız test fixture sanılıp topluca taşınmaz; çevrimdışı kullanım da var. |
| Eski facade/shim kaldırma | Statik import yokluğu yetmez: dinamik, CLI, monkeypatch ve dış uyumluluk + geçiş dönemi doğrulaması gerekir. |
| **Ruff kural seti genişletme (`B023` 182, `BLE001` 308, `UP006` 722)** | Kural seti bu turda aynı kaldı (`F`, `E9`, `S110`, `TID251`). `B023` gerçek hata sınıfı, ayrı PR'da: her bulgu parametre olarak geçirilir ya da gerekçeyle işaretlenir. `BLE001` açılmıyor: depoda 502 `# noqa: BLE001` işareti zaten var, geniş yakalama kasıtlı fallback. `UP006` kozmetik. Karar ve sayımlar: `docs/denetim/CI_HIZLANDIRMA_VE_BAGIMLILIK_KAPILARI_2027-01-02.md` §4.3. |
| **AI alarm SQLite kuyruğu: belge var, kod yok (2 Ocak 2027)** | `AI_ALARM_KUYRUK_*` env değişkenleri ve `ai_alarm_kuyrugu.sqlite` hiçbir `.py` dosyasında geçmiyor; `bot/ai_alarm_bridge.py`, `ai_prompt/alarm_queue.py`, `ai_prompt/alarm_validation.py` git geçmişinde hiç yok. Ayırma/erteleme altyapısı (`notification_delivery.reserve`, `notifier/api.py::_ai_kuyruguna_devredildi`, `bot/scan.py` sayacı) var, işi kuyruğa koyan worker yok. Karar: (a) kuyruğu gerçekten uygula (ayrı tasarım: SQLite şeması, worker, bekleme tavanı, düz kart yedeği, restore testi) ya da (b) belgelerdeki kuyruk iddialarını "tasarım niyeti" diye açıkça işaretle. Bu turda (b) yapıldı: `docs/mimari/README.md` düzeltilip uyarı bloğu 4 belgeye eklendi, ayrıntı `NITELENDIRME.md` → "Belgelenmiş ama kodda karşılığı olmayan özellikler". |

**Her partinin kapısı:** tek gerekçe; önce giriş/çıkış/hata sözleşmesi; hedefli
ve gerekiyorsa tam regresyon; Ruff/harita/envanter/link; test sayısı farkının
izahı; hassas veri/sır korunması; disk değişiminde sürümlü dual-read/tek-write
ve restore; teslim değişiminde partial/uncertain ve farklı hedefler. Algoritma,
kod taşıma ve disk migration aynı değişiklikte karıştırılmaz. Python 3.11 yerel
sonuç hedef 3.12 CI veya canlı dağıtım yerine geçmez.

Kök build/requirements/şema ve yaygın entrypoint'ler araçların beklediği yerde
kalır. `requirements.txt` tarihsel ölçüm hash'i taşıyabilir; deploy requirements
ile kör birleştirilmez. Git dışı var/log/cache temizliği tek kopya veri ve aktif
iş kontrolü olmadan yapılmaz. Paket cepheleri ve mevcut ağaç esas alınır;
yeni bir hedef ağacı gerçekleştirmek adına toplu taşıma yapılmaz.

Kaynak: eski `DUZENLEME_PLANI.md` (Git `f53a90d`, yerel
`var/refactor-backups/docs-final-01/`). Tekrarlayan hedef ağaç ve tamamlanmış
uygulama talimatları çıkarıldı; bekleyen öneriler yeni iş emri sayılmaz.
