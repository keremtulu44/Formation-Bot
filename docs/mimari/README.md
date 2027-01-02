# Formation-Bot mimari merkezi

**Ana adres: `docs/mimari/README.md`** · Durum: Yürürlükte · Alarm/AI/teslim kaynak incelemesi: 7 Aralık 2026; piyasa yorumu web yolu 6 Aralık 2026'da güncellendi. Bu sayfa **kodun nasıl bağlandığını** anlatır. 7 Aralık'ta Supabase'e salt-okunur bakıldı; erişilen mirror kayıtları Ekim/Kasım tarihli olduğundan çalışan deploy ile ilişkilendirilemedi. Üretim ortamı değişkenleri ve güncel Telegram teslimatı doğrulanmadı. Belge yerleşimi için [depo düzenine](../YAPI.md), deploy için [dağıtım haritasına](../kurulum/DEPLOYMENT_PATH.md), hangi kuralın yürürlükte olduğu için [belge dizinine](../README.md) bakın.

**Dosya ve veri nitelendirmesi:** [Envanter ve ilk kritik akış incelemesi](NITELENDIRME.md) — kullanım kanıtı, koruma koşulları ve açık inceleme kuyruğu.

**KAP kullanımı:** [KAP kullanım planı](KAP_KULLANIM_PLANI.md) — alarm AI sonrası KAP'ın dört yüzeyi (DM ipucu, `/ai` promptu, `/kap`, `/haber`), nedensellik kuralı ve kalan işler.

**Dış MCP erişimi:** [MCP kullanım kılavuzu](MCP_KULLANIMI.md) — buluttaki yapay zeka ajanının HTTP ile veri sorgulaması ve opt-in asenkron işlemler (araç kataloğu, token/işlem kapıları, job takibi).

## İhtiyaca göre giriş

| Sorunuz | Başlangıç noktası | Nasıl okuyacaksınız? |
|---|---|---|
| Bu dosyayı kim kullanıyor? | [Dosya gezgini](DOSYA_HARITASI.html) | HTML’yi indirip tarayıcıda açın; internet gerekmez. Sol sütun seçilen dosyanın kendi importları, sağ sütun onu import edenlerdir. Bir komşuya tıklayıp ilerleyin. |
| Alarm fonksiyonunu kim çağırıyor? | [Çağrı listesi](ALARM_CAGRILARI.csv) | `cagrilan_fonksiyon` ile gelenleri, `cagiran_fonksiyon` ile gidenleri süzün. Dört kaynak dosyanın statik kesitidir. |
| Bir motorun çıktısı ne zaman karta dönüşüyor? | [Akış şeması](#alarm-akışı) → [domain tablosu](#hangi-domain-kullanıcıya-nasıl-yansıyor) | Önce hangi bildirim yolunda olduğunuzu bulun; sonra tetik, ön koşul ve kart metnini ayırın. |
| Hangi dosyada değişiklik yapmalı, neyi kontrol etmeliyim? | [Değişiklik ve bakım kılavuzu](BAKIM.md) | Amaca göre üreticiyi, tüketiciyi ve regresyon testini birlikte izleyin. |

## Sistem katmanları

| Katman | Sorumlu kod | Sonraki katmana verdiği şey / sınır |
|---|---|---|
| Başlatma ve zamanlama | [`main.py`](../../main.py), [`bot/app.py::main_loop`](../../bot/app.py#L267) | Ana döngü taramayı çağırır. `_pkg` üzerinden yapılan geç çağrılar salt import listesinden görünmeyebilir. |
| Veri ve mum kapanışı | [`data/fetch.py`](../../data/fetch.py), [`bot/scan.py::_completed_domain_frames`](../../bot/scan.py#L469) | Sağlayıcıdan gelen veri ile alarm hesabına giren kapanmış mum çerçevesi aynı aşama değildir. |
| Motor ve durum | [`domain_engines/runner.py`](../../domain_engines/runner.py), [`patterns/lifecycle.py`](../../patterns/lifecycle.py) | İlki domain sonuçlarını, ikincisi formasyon durumunu üretir. İkisi de tek başına gönderim değildir. |
| Karar ve kart | [`bot/scan.py`](../../bot/scan.py), [`bot/stabil_service.py`](../../bot/stabil_service.py), [`bot/domain_alarm_service.py`](../../bot/domain_alarm_service.py), [`notification_context.py`](../../notification_context.py) | Üç ayrı aday yolu bulunur. Kartta görünen bağlamın kendi başına alarm olması gerekmez. |
| Kuyruk, teslim ve görsel | [`notifier/api.py`](../../notifier/api.py), [`notification_delivery.py`](../../notification_delivery.py), [`grafik/`](../../grafik) | Ana formasyon teslimi ve özel alarm kuyrukları farklıdır. Metin ile görselin sonucunu ve DM ile public hedefini ayrı kontrol edin. |
| Akşam piyasa yorumu | [`bot/app.py`](../../bot/app.py), [`market_commentary/runtime.py`](../../market_commentary/runtime.py), [`market_commentary/news.py`](../../market_commentary/news.py), [`market_commentary/service.py`](../../market_commentary/service.py) | Zamanlanmış worker ve DM `/piyasa` akışı; ApiWrapper web modeli, aday kaynaklar/tarih filtresi, AI sentezi, yerel arşiv ve isteğe bağlı dar Supabase kopyası; arama ve adaylar bağımsız doğrulanmaz. Bu ürün alarm taramasından ayrı çalışır. |
| Araştırma ve doğrulama | [`research/`](../../research), [`docs/arastirma/`](../arastirma), [`test_domain_alarm_service.py`](../../tests/test_domain_alarm_service.py) | Replay bir davranışı ölçer, test bir sözleşmeyi kontrol eder; ikisi de dağıtımdaki botun mesaj gönderdiğini kanıtlamaz. |

## Alarm akışı

Okları soldaki bileşenin sağdakine veri vermesi veya onu çağırması olarak okuyun; bunlar teslim kaydı değildir. Taramanın giriş fonksiyonu: [`scan_all_stocks`](../../bot/scan.py#L697).

```mermaid
flowchart TD
  LOOP[bot/app.py · main_loop] --> SCAN[bot/scan.py · scan_all_stocks]
  SCAN --> CLOSED[Kapalı mum / tazelik kapıları]
  CLOSED --> PAT[patterns/lifecycle.py · formasyon state'i]
  CLOSED --> ENG[domain_engines/runner.py · MS / OB / FVG / hacim / Stabil]

  PAT --> FORM[Ana formasyon adayı · quality + kapanış teyidi]
  FORM --> FCTX[alert_data + domain bağlamı + grafik]
  FCTX --> FAI{Uygun AI hedefi var mı?}
  FAI -->|evet| FQ[ai_prompt/service.py · yorum üretimi; kuyruk ayirmasi notification_delivery.reserve]
  FAI -->|hayır| FPLAIN[Düz teknik kart]
  FQ --> FTXT[AI yorumu veya hata/bütçede düz kart]
  FPLAIN --> FDEL[notifier.send_with_prepare · state / mühür / cooldown / içerik kapısı]
  FTXT --> FDEL
  FDEL --> FOUT[notification_delivery · DM ve public bağımsız]
  FOUT --> TG[Telegram]

  ENG --> ST[evaluate_stabil_4h_candidate · ayrı 4s yolu]
  ST --> STG[Aynı bar + 6 kapanmış bar cooldown + state]
  STG --> STQ[AI yorumu veya senkron/duz kart yedegi; ayirma reserve_public]
  STQ --> STO[PrivateAuxOutbox / PublicAuxOutbox]
  STO --> TG

  ENG --> DS{YENI_DOMAIN_ALARM açık mı?}
  PAT -. isteğe bağlı formasyon gerekçesi .-> DS
  DS -->|evet| DC[evaluate_domain_alarm_candidates · Stabil hard gate + tetik kanalları]
  DS -->|hayır| OFF[Yeni domain kartı üretilmez]
  DC --> DP[Politika (varsayılan P6) + bar_key tekilleştirme + sembol/TF cooldown]
  DP --> DQ[AI kuyruğu veya senkron/düz kart yedeği · burst sınırı]
  DQ --> DO[PrivateAuxOutbox / PublicAuxOutbox]
  DO --> TG
```

**Okuma:** Formasyon, ayrı 4s Stabil geri alım ve yeni domain üç ayrı aday/tekrar politikasıdır; ortak Telegram hedefi tek başına ortak tekilleştirme demek değildir. AI kuyruğu yalnız hazırlama/iş devridir: kuyruğa kabul veya AI sonucunun oluşması Telegram teslim makbuzu değildir. AI hata/bütçe durumunda düz kart yedeği vardır. DM ve public teslimi ayrı izlenir.

## AI alarm yorum zinciri — 10 Aralık 2026 kaynak izi

Bu bölüm AI'ın hangi dosyalardan geçtiğini ve çıktının neden düz karta benzeyebildiğini kod üzerinden haritalar. Çalışan API anahtarı/modeli veya canlı Telegram mesajı bu checkout'tan doğrulanmış değildir.

| Aşama | Dosya / giriş | Görevi |
|---|---|---|
| Alarm çağıranı | [`bot/scan.py`](../../bot/scan.py), [`bot/stabil_service.py`](../../bot/stabil_service.py), [`bot/domain_alarm_service.py`](../../bot/domain_alarm_service.py) | Üç ayrı alarm hattı uygun hedef varsa AI işini sıraya koyar; kuyruk yoksa senkron yedeğe geçer. |
| İş devri (ayırma) | [`notification_delivery.py`](../../notification_delivery.py) (`DeliveryOutbox.reserve`, `reserve_public`), [`notifier/api.py`](../../notifier/api.py) (`_ai_kuyruguna_devredildi`) | AI işi için teslim defterinde `ai_kuyrukta=True` satır ayırır; DM teslimi ertelenir. **Bu satırda adı geçen `bot/ai_alarm_bridge.py` ve `ai_prompt/alarm_queue.py` bu checkout'ta yoktur** (2 Ocak 2027 kontrolü): kuyruğa iş *koyan* üretici/worker modülü depoda bulunamadı, yani bu yolda ayırma ve erteleme altyapısı var, işi besleyen taraf doğrulanamadı. |
| Bağlam oluşturma | [`ai_prompt/service.py`](../../ai_prompt/service.py), [`ai_prompt/builder.py`](../../ai_prompt/builder.py), [`ai_prompt/api_messages.py`](../../ai_prompt/api_messages.py), [`ai_prompt/karar.py`](../../ai_prompt/karar.py) | Alarm için `alarm_focus_v1` seçilmiş olay paketi üretir; geniş grafik/replay dökümü göndermez. Kısa/uzun TF rolü, TF'ye özgü son mum hacmi ve kaynaklı olay bilgisi eklenir. Sohbet/manuel analiz ayrı v3 paketini korur. |
| Model ve metin kapısı | [`ai_prompt/client.py`](../../ai_prompt/client.py), [`ai_prompt/commentary.py`](../../ai_prompt/commentary.py), [`ai_prompt/kap_bridge.py`](../../ai_prompt/kap_bridge.py) | Model çağrısı ve metin sözleşmesi; `kap_bridge.py` KAP/mali bağlam bloğunu üretir. `alarm_validation.py` diye bir modül yok (2 Ocak 2027); `BAĞLAM`/`İZLENECEK` başlık denetimi de kodda bulunamadı — aşağıdaki nota bakın. |
| Kart ve teslim | [`ai_prompt/service.py::format_ai_alarm_message`](../../ai_prompt/service.py), [`notifier/api.py`](../../notifier/api.py), [`notification_delivery.py`](../../notification_delivery.py), [`private_aux_outbox.py`](../../private_aux_outbox.py), [`public_aux_outbox.py`](../../public_aux_outbox.py) | AI metnini üstbilgi/altbilgiyle kart yapar; sonra ilgili DM/public teslim yoluna verir. |

**Doğrulanamayan iddialar (2 Ocak 2027 kontrolü):** bu bölümün 10 Aralık 2026 sürümünde geçen `bot/ai_alarm_bridge.py`, `ai_prompt/alarm_queue.py` ve `ai_prompt/alarm_validation.py` dosyaları bu checkout'ta ve git geçmişinde hiç yok. Kodda `🧠 BAĞLAM` / `⚠️ İZLENECEK` başlık denetimi de bulunmadı; `ai_prompt/kap_bridge.py` yalnız KAP/mali bağlam üretir. Bu yüzden "AI kuyruğu SQLite işine çevirir", "yapısız alarm reddedilir" ve "sayısal kaynak eşleşmesini denetleyen ayrı modül" cümleleri **kanıtlanamadı**; silinmedi ama doğrulanmış kabul edilmemelidir. Doğrulanabilen kısım: `notification_delivery.py` ayırma satırı (`ai_kuyrukta=True`), `notifier/api.py` DM ertelenmesi, `bot/scan.py` sayacı (`ai_kuyruk_alinan`) ve `ai_prompt/service.py` üzerinden üretilen yorum.

**Güncel yorum sözleşmesi (10 Aralık 2026 — yalnız metin tarafı, yukarıdaki sınırlamayla):** Canlı alarm ve sohbet/manuel analiz artık ayrı davranır. Alarm, olay odaklı küçük bir snapshot ve `🧠 BAĞLAM` / `⚠️ İZLENECEK` başlıklarını kullanır; doğrulanmış ve prompt'a eklenmiş KAP bağlamı yoksa KAP bölümü reddedilir. Alarm yolunda yapısız yanıt kabul edilmez. Manuel/sohbet hattı eski dört bölümlü v3 biçimini ve esnek ayrıştırmayı korur. Beş senaryolu test örnek metinlerin sözleşmesini doğrular; gerçek sağlayıcının canlı çıktısını/analiz faydasını ölçmez. Ayrıca bu belgede adı geçen `alarm_validation.py` diye bir modül yoktur (2 Ocak 2027); sayı/yön denetimi iddiası doğrulanamadı.

## 7 Aralık 2026 uçtan uca kaynak kontrolü

Kaynakta şu hat doğrulandı: zamanlayıcı yalnız alarm tarama penceresinde `scan_all_stocks(..., send_alerts=True)` çağırır; gün sonu analiz yolu `send_alerts=False` kullanır. Sembol için önce tamamlanmış/taze çerçeveler hazırlanır. Formasyon yolu kapanmış bar ve kapanış teyidini kontrol eder; sonra olay bağlamı ve grafik ekler, uygun AI hedefi varsa AI kuyruğuna devreder (kuyruk yoksa senkron yedek), ardından `send_with_prepare` repeat/cooldown/içerik kapılarından geçer. Stabil 4s ve yeni domain kendi evaluator, state ve dispatcher'larına gider. Bu kontrol kod çağrı yoludur; canlı taramanın belirli bir olayı seçtiği ya da Telegram'ın teslim aldığı iddiası değildir.

| Yol | Kaynakta doğrulanan tekrar/kapı | Varsayılan notu ve sınır |
|---|---|---|
| Ana formasyon | Kapanmış mum + kapanış teyidi; `notifier/api.py` olay mührü, cooldown ve içerik değişimi kapısı; AI işi `formasyon:` event kimliğiyle ayrılır. | Mühür aynı formasyon/state olayını bastırır; başarılı retest gibi farklı lifecycle state'i ayrı bildirim olabilir. Telegram belirsiz ağ sonucunda kesin bir kez teslim garantisi yoktur. |
| Stabil geri alım | Aynı 4s barı tekrar etmez; varsayılan 6 kapanmış bar cooldown ve sembol bazlı bekleyen AI işi kontrolü. DM/public için özel outbox yolları. | `STABIL_GERI_ALIM_ALARM` varsayılan açık; çalışan prosesin env ve state kalıcılığı bu denetimde görülmedi. |
| Yeni domain | `bar_key` aynı sembol/TF/bar adayını birleştirir; kalıcı `symbol|TF` slotu varsayılan 6 kapanmış bar cooldown uygular; AI kuyruğundaki iş de hesaba katılır. | `YENI_DOMAIN_ALARM` kod varsayılanı kapalı. **Açılırsa** `YENI_DOMAIN_ALARM_IMMEDIATE_TEKRAR` varsayılanı açık olduğundan formasyonun anlık state'i ayrı `🆕 YENİ` domain kartına da gerekçe olabilir. Bu olası çapraz-yol çift bildirimi engellenmiş değildir; P6/Stabil kapıları da kartı ayrıca süzer. Üretim env'i doğrulanmadı. |

**Temiz alarm açısından bulunan açık nokta:** tekrar engeli yol başına güçlüdür; ancak üç yol arasında tek ortak olay kimliği/tekilleştirme defteri yok. Özellikle yeni domain yolu üretimde açılmışsa formasyon + domain iki ayrı kart üretebilir (ayar kapatılabilir; başka OB/BOS/FVG/hacim gerekçeleri etkilenmez). Gerçekten yaşanmış kopya olduğunu söylemek için aynı sembol, TF, bar, hedef ve teslim kayıtları gerekir; burada bu kayıtlar yok. AI kuyruğu, event/outbox state dosyaları ve deploy diskinin restart sonrası kalıcılığı da canlı ortamdan doğrulanmalıdır.

**Salt-okunur hazırlık araçları:** [`alarm_event_contract.py`](../../alarm_event_contract.py) route payload'larını v1 ortak görünüme çevirir; [`scripts/diagnostics/alarm_overlap_matrix.py`](../../scripts/diagnostics/alarm_overlap_matrix.py) redakte edilmiş JSON'dan aynı-bar çapraz-yol inceleme matrisi üretir; [`alarm_lifecycle.py`](../../alarm_lifecycle.py) ile [`scripts/diagnostics/alarm_trace_report.py`](../../scripts/diagnostics/alarm_trace_report.py) açık trace kayıtlarından event-global ve hedef başına durumu ayrı raporlar. Bu araçlar çalışma zamanında çağrılmaz; mevcut event ID'lerini değiştirmez, `same_bar_review_required` sonucunu duplicate saymaz, metni düzeltmez, teslim kararı vermez ve hiçbir olayı bastırmaz. Numeric eşleşme semantik doğruluğu ispatlamaz; trace doğrulaması atomik kalıcılık veya gerçek Telegram makbuzu değildir.

Kontrol kapsamındaki regresyonlar: [`test_tekrar_alarm_korumasi.py`](../../tests/test_tekrar_alarm_korumasi.py), [`test_domain_alarm_service.py`](../../tests/test_domain_alarm_service.py), [`test_stabil_domain_and_integration.py`](../../tests/test_stabil_domain_and_integration.py), [`test_notification_delivery.py`](../../tests/test_notification_delivery.py). (Bu bölümün eski sürümünde geçen `tests/test_ai_alarm_queue.py` dosyası da yoktur.) 10 Aralık 2026 yerel tam test koşusu: **6.366 geçti, 43 atlandı** (`.venv/bin/pytest -q`); gerçek servis/Telegram teslimi bu sayıya dahil değildir. Koşu bu sandbox'taki Python 3.11.2 ile yapıldı; repo `.python-version` 3.12 istediğinden Python 3.12 CI/deploy sonucu ayrıca ölçülmelidir.

### Supabase salt-okunur kontrolü (7 Aralık)

Connector'da görünen tek proje `ACTIVE_HEALTHY`; DB ve REST sağlık kontrolleri başarılıydı. Bu yalnız Supabase servislerinin ayakta olduğunu söyler, Formation-Bot'un şu an bu projeye bağlı olduğunu kanıtlamaz.

- `bot_store` içindeki formation cache ve runtime state mirror'larının en yeni kaydı **30 Ekim 2026 UTC**. `heartbeat.last_scan` da 30 Ekim 2026 16:49 İstanbul. Bu eski heartbeat'te `alerts_attempted=8`, `alerts_sent=0`, `alerts_failed=8`; **bugünkü arıza kanıtı değildir**, çünkü kayıt bugünü göstermiyor.
- `notification_delivery` mirror'ı **23–30 Ekim** arasında 39 satır içeriyor; 39 benzersiz ID ve `symbol|TF|state|bar_time` anahtarında 39 benzersiz olay, aynı-ledger duplicate grubu yok. 39 satır `done/prepared/text_sent=true` işaretli. Bu yalnız o eski ana-formasyon DM ledger snapshot'ı; Stabil/domain auxiliary outbox'larını, Ekim sonrası trafiği veya bağımsız Telegram makbuzunu kapsamaz.
- `ai_yorum_test` tablosunda yalnız 3 kayıt var; son güncelleme **27 Kasım**, üçü de `api-v1` ve `telegrama_gitti=true`. İçerik okunmadan alınan metadata'ya göre biri manuel BIMAS 4h, biri TAVHL 1h `RETEST_BASARILI`, biri HALKB 1h `KIRILIM_TEYITLI`; ALARK kaydı yok. Bu, 7 Aralık ALARK/TAVHL örneklerini doğrulayacak canlı alarm paketi değildir.
- `f2_events`, `f2_formations`, `f2_snapshots` ve `ileri_test` mirror'larının son güncellemesi **30 Ekim**. `bot_store` içindeki gördüğümüz anahtarlar arasında AI alarm SQLite kuyruğu veya Stabil/yeni-domain state'i yok; kaynakta bu state'lerin yerel dosya kalıcılığı kullanmasıyla uyumludur, fakat deploy disk ömrünü ispatlamaz.
- Sorgular SELECT/metadata ile sınırlı kaldı; hiçbir Supabase satırı değiştirilmedi. Ham AI yorumları, private mesaj içeriği ve key/secret değerleri okunmadı.

**Karar:** Supabase bu aşamada alarmın güncel canlı izini sağlamıyor. Üretim deploy'unun Supabase project ref'i ve salt-okunur güncel heartbeat/teslim kaydı ayrıca eşleştirilmeden bu eski satırlardan aktif ayar veya bugünkü tekrar alarmı sonucu çıkarılmamalı.

## Hangi domain kullanıcıya nasıl yansıyor?

Burada **tetik**, birleşik domain kartına gerekçe olan koşul; **bağlam**, başkasının tetiklediği kartın içeriği demek. “Tek başına tetik değil” → “projede hiç kullanılmıyor” anlamına gelmez.

| Üreten | Tetikleyen / kararı etkileyen | Üretilen ama aynı şey olmayan bilgi |
|---|---|---|
| **Market Structure** → [`runner._run_market_structure`](../../domain_engines/runner.py#L178) | [Son iki mumdaki aktif, teyitli BOS/CHoCH](../../bot/domain_alarm_service.py#L348) yönüyle gerekçe olabilir. | `external_swings`, `internal_candidates` ve yapı geçmişi var; **her swing yeni kart değildir**. Aynı bilgi Stabil tarafında karşı yapı kontrolüne de girebilir. |
| **Order Block** → [`_run_order_block`](../../domain_engines/runner.py#L307) | [Export’taki boğa/ayı bandı kapanışı içeriyorsa](../../bot/domain_alarm_service.py#L385) OB gerekçesi var. | Motor `records` ve `active_records` da üretir. Bu kapı tüm kayıtları taramaz; **ilk ziyaretle devam eden ziyaret arasında ayrım yapmaz**. |
| **FVG** → [`_run_fvg`](../../domain_engines/runner.py#L247) | Aynı bölge okuyucusu: kapanış bandın içinde **veya** FVG reaksiyon durumunda (`abs(state)==8`). | **Yeni bir gap oluşması tek başına bu kontrol değildir.** Canlı runner varsayılanıyla 1s FVG yok, 2s açıkça etkinleştirilmedikçe atlanır. Araştırma replay’inin kapsadığı TF’leri otomatik olarak canlıya yazmayın. |
| **Hacim** → [`_run_volume`](../../domain_engines/runner.py#L208) | [Motor RVOL, yoksa yerel hacim/SMA20](../../bot/domain_alarm_service.py#L438). Varsayılan 5×/10× dilimi başlı başına gerekçe. | `metrics_history` ve `lifecycle_export` da dönüyor. **Aynı seans saatine göre araştırma RVOL’ü bu canlı eşik değil.** Veri şüphesi ayrıca işaretlenir. |
| **Stabil** → [`run_stabil_symbol_bundle`](../../domain_engines/runner.py#L560) | [Birleşik kartta ön koşul](../../bot/domain_alarm_service.py#L237): geçerli `dist_atr`, varsayılan alt sınır −3 ATR. [Ayrı 4s yolu](../../bot/stabil_service.py#L264): `multi_bar_recovery` veya `intrabar_sweep_reclaim` ve diğer kontroller. | Birleşik kartta destek ilişkisi ve gösterim metni de üretir. **Her destek/direnç değişimi bağımsız bir bildirim değil.** |
| **Formasyon** → [`PatternLifecycleManager`](../../patterns/lifecycle.py#L1224) | [Ana taramada durum politikası](../../bot/scan.py#L1330); ayrıca [yeni domain kartında kaliteyi geçen formasyon kaydı](../../bot/domain_alarm_service.py#L486) gerekçe olabilir. | Aynı kayıt izleme/panel, ana formasyon bildirimi veya yeni kartın gerekçesi olabilir. `YENI_DOMAIN_ALARM_IMMEDIATE_TEKRAR` bu örtüşmenin bir kısmını yönetir; gerçekleşmiş çift teslim kanıtı değildir. |

## Kodda elle izlenen üç kritik bağlantı

1. **Motor → aday:** [`_load_domain_runner`](../../bot/scan.py#L451) `run_domain_engines` fonksiyonunu `_pkg` üzerinde saklar. [`_domain_results_for_notification`](../../bot/scan.py#L595) bunu `runner(...)` olarak çağırır, günlük veri varsa Stabil'i TF sonuçlarına ekler ve sonuçları tarama turunda önbelleğe alır. [Tarama](../../bot/scan.py#L1857) izin varsa `evaluate_stabil_4h_candidate` ve `evaluate_domain_alarm_candidates` çağrılarını ayrı yapar. Yani `_pkg` adı grafikte görünmüyor diye motor kopuk değil.
2. **Aday → kart:** [`evaluate_domain_alarm_candidates`](../../bot/domain_alarm_service.py#L617) TF/tazelik ve Stabil ön koşullarından sonra BOS, bölge, formasyon, hacim gerekçelerini **VEYA** ile birleştirir; ardından [`_politika_gecer`](../../bot/domain_alarm_service.py#L586) seçili alarm politikasını (varsayılan **P6**: sıkışma ≥1,0 veya 6 bar koşu ≥1,0 ATR) uygular — P0 filtresiz eski davranıştır, `YENI_DOMAIN_ALARM_POLITIKA` ile değiştirilir ([karar belgesi](../arastirma/alarm/ALARM_POLITIKA_CANLI_2026-11-21.md)). [`dispatch_domain_alarm_candidates`](../../bot/domain_alarm_service.py#L1158) tekilleştirip puanla sıralar. Varsayılan tekil sınırı 3; aşılırsa ilk iki tekil, kalanlar sayfalı özet. [Tekil kart](../../bot/domain_alarm_service.py#L929) ilk iki gerekçeyi yazıp gerisini sayıyla özetler. **Bir bilgi hesaplanmış ama tam adı mesajda görünmemiş olabilir.** Başlıca ayarlar [`config.py`](../../config.py#L958) içinde; ortam değerleri dağıtımda farklı olabilir.
3. **Kart → teslim:** [`_deliver_message`](../../bot/domain_alarm_service.py#L1026) notifier yeteneğine göre yönetilen DM/public kuyruğunu veya doğrudan gönderimi seçer. [`notifier/api.py`](../../notifier/api.py#L803) yönetilen çağrıları iki ayrı `submit` yoluna bağlar. [`PublicAuxOutbox`](../../public_aux_outbox.py#L48) metin, bekleme, belirsiz sonuç ve görsel durumlarını ayırır; [`PrivateAuxOutbox`](../../private_aux_outbox.py#L82) aynı mantığı DM adaptörüyle kullanır. Ana formasyon DM’inin [`DeliveryOutbox`](../../notification_delivery.py#L207) yolu ayrıdır. **Kuyruk kabulü, DM teslimi, public teslimi ve grafik teslimi dört ayrı iddia.**

## Nereden başlamalı?

- **“Bu neden tekrar aday?”** İlk bakılacak yer [`DomainAlarmCandidate.dedup_key`](../../bot/domain_alarm_service.py), `_zaten_gonderildi` ve `_isaretle`. **27 Kasım güncellik düzeltmesi:** kalıcı slot anahtarı artık **sembol + TF**; ayrı `bar_key` bar açılışını içerir. Aynı bar ve mumlar arası cooldown ayrı kontrol edilir; rolling pencere için yakın bar zamanları da kullanılır. Eski bar-anahtarlı cooldown sorunu düzeltilmiş, ardışık bar/rolling pencere/kalıcı state regresyonları [`test_domain_alarm_service.py`](../../tests/test_domain_alarm_service.py) içinde mevcut. Tekrarı değerlendirirken önce hangi alarm yolu olduğunu, etkin cooldown'u ve state'in restart/disk kaybında korunup korunmadığını kontrol edin; adayın yeniden hesaplanması tek başına çift teslim değildir.
- **“Araştırmadaki davranış neden canlı alarm değil?”** `research/` içindeki sonucu değil, yukarıdaki tablodaki okuyucuyu izleyin. Örneğin OB’nin kaçıncı ziyareti olduğunu ölçmek ile `_bolge_sebepleri` içinde şu an bandın içinde olmak farklıdır.
- **“Kart değişsin ama tetik değişmesin.”** Birleşik kanal için `format_domain_alarm_card`; formasyon bağlamı için [`notification_context.py`](../../notification_context.py); 4s geri alım için [`format_stabil_reclaim_alert_card`](../../bot/stabil_service.py#L454). Tek bir kart şablonu yok. Başlangıç testleri: [`test_domain_alarm_service.py`](../../tests/test_domain_alarm_service.py), [`test_stabil_scan_context_order.py`](../../tests/test_stabil_scan_context_order.py), [`test_notification_delivery.py`](../../tests/test_notification_delivery.py).

## Nasıl üretildi, sınırı ne?

- **GitNexus 1.6.12 referansı:** Önceden kaydedilen indeks bu 7 Aralık denetiminde yeniden üretilmedi; aşağıdaki düğüm/bağ/akış sayıları güncel checkout istatistiği değildir. GitNexus grafiği için ayrıca indeks ve CSV yenilemesi gerekir. “Grafikte yok” ≠ “çalışmıyor”.
- **Fonksiyon CSV’si:** `ALARM_CAGRILARI.csv` önceki GitNexus sorgusunun dört çağıran dosyaya (`bot/scan.py`, `bot/stabil_service.py`, `bot/domain_alarm_service.py`, `domain_engines/runner.py`) ait statik kesitidir. Bu denetimde CSV yeniden indekslenmedi; dinamik dispatch veya tüm repo çağrıları kapsam iddiası yoktur.
- **HTML dosya gezgini:** Python standart kütüphanesinin AST çözümlemesi; bu checkout'ta 7 Aralık 2026'da yenilendi: **619 Python dosyası / 2.324 yönlü yerel import bağı** (`python scripts/dosya_haritasi.py`), ardından `--check` başarılı. İki dosya arasındaki birden çok import tek yönlü bağ sayılır ve satırlar kaynakta izlenir. Test, araştırma ve koşullu importlar dahil; dış kütüphane, dinamik import, string konfigürasyon, HTTP çağrısı ve veri dosyası bağı dahil değil. Bu yüzden HTML import bağları ile GitNexus düğüm/bağ sayıları aynı evren değildir.

- [Doctor parçalama: kontrol noktası, sorumluluklar ve uyum testleri](BAKIM.md#parçalama-kararları)

- [AI istemci parçalama: sağlayıcılar, bütçe ve router](BAKIM.md#parçalama-kararları)

- [Komutlar → Grafik → Tarama: uygulama ve davranış doğrulaması](KOMUT_GRAFIK_TARAMA_PARCALAMA.md)

- [Yaşam döngüsü, notifier, R-01…R-05 ve izole restore uygulaması](YASAM_DONGUSU_VE_VERI_GUVENLIGI.md)
- [21 runtime varlığının üretici/okuyucu kaynak kanıtı](VERI_TUKETIM_KANITI.json)
