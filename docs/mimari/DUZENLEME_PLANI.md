# Depo düzenleme ve sorumlulukları ayırma planı

**12 Aralık 2026 · Tarihsel geniş hedef önerisi; aşağıdaki ağaç uygulanmış yapı değildir.**

KAP/Doctor/AI ve komut-grafik-tarama ilk ayrımları sonradan uygulandı; veri güvenliği yamaları da ayrı işlendi. Güncel sonuçlar [nitelendirme kaydında](NITELENDIRME.md), kalıcı sınırlar [bakım kılavuzunda](BAKIM.md#parçalama-kararları). Aşağıdaki “ilk yapılacak” ve “silme yok” ifadeleri başlangıç aşamasını anlatır; yeni talimat veya bugünkü genel durum olarak okunmamalı. Bu geniş planın kalan önerileri topluca tamamlanmış/onaylanmış değildir.

[Nitelendirme merkezi](NITELENDIRME.md) · [Mevcut ağaç](../YAPI.md) · [Doğrulama](DOGRULAMA_RAPORU.md) · [Runtime sicili](RUNTIME_VERI_SICILI.md) · [Araştırma sicili](ARASTIRMA_KUME_SICILI.md)

**Kaynak okumasıyla daraltılmış uygulama kesiti:** [Kaynak okumasından korunan kararlar](BAKIM.md#parçalama-kararları). Bu sonraki okuma özellikle komut dosyasını paketle değiştirmek yerine koruma, grafik güven fonksiyonlarını yerinde tutma ve KAP arşiv/bağlamını ilk adımda ayırmama kararlarıyla aşağıdaki geniş hedef ağacı daraltır. İlk refactor partilerinde bu kaynak kesiti önceliklidir.

## 1. Karar özeti

1. Baştan yazma veya tek PR'da `src/` dönüşümü **yapılmayacak**. Mevcut paketler ve kaynak ağacı değerli; düzen onların üzerinde kurulacak.
2. İlk işlem dosya taşıma değil, kayıp/kalıcılık sözleşmelerini netleştirmek ve doğrulanmış tutarsızlıkları ayrı yamalarla çözmek.
3. Büyük dosyalar satır sayısına değil **değişme nedeni ve bağımlılık sınırına** göre ayrılacak. Var olan katmanlara uygun işlevler önce oraya alınacak; aynı işi yapan yeni paketler çoğaltılmayacak.
4. Eski import, CLI ve monkeypatch yüzeyleri geçiş boyunca uyum katmanında kalacak. Yeni koda eski `main` global bağımlılığı taşınmayacak.
5. Araştırma, ham veri, sonuç, test fixture'ı ve tarihsel kanıt birbirinden ayrılacak; hiçbir değerli geçmiş yalnız görünmediği için silinmeyecek.
6. Şu anda kanıtla onaylanmış bir uygulama/veri dosyası silme listesi **yok**. SHA eşitliği ve import yokluğu yeterli gerekçe değildir.

### Başlangıç kanıtı

Tam pytest süreci exit 0 ile bitti: **6.388 geçti, 43 atlandı**, 1.266,05 saniye. Koşu sırasında sonradan eklenen denetim testleri ayrıca hedefli koşularda doğrulandı; 156 testlik hedefli set ve son 15 denetim testi başarılı. Bu sayılar toplanıp benzersiz test toplamı diye sunulmaz. Yerel Python 3.11.2, hedef Python 3.12; CI sonucu ayrıca gerekir. Tüm dosya taramasındaki USDTRY geometri uyarıları ve runtime sicilindeki R-01/R-02 açıkları refactor ile gizlenmeyecek.

## 2. Hedef dosya yapısı

Bu ağaç **önerilen son yerleşimdir**, bugün mevcut olduğu iddiası değildir. Parantezli uyum dosyaları geçicidir ama kaldırılmaları ayrı kabul kapısına bağlıdır. Yeni alt modül ancak anlamlı bir sorumluluk taşıyorsa açılır.

```text
Formation-Bot/
├── main.py                         # İnce giriş; CLI ve eski yamalama yüzeyi geçişte korunur
├── config.py                       # app_settings'e uyum cephesi; env davranışı korunur
├── canli_tarama.py                  # Yaygın CLI girişi, ince kalır
├── deploy_check.py                  # operations/doctor için ince CLI
├── <eski_import_uyum_dosyalari>.py   # Süreli geçiş; yalnız kanıtla kaldırılır
├── README.md                       # Başlangıç + güncel ana bağlantılar
├── requirements*.txt               # Canlı / dev / audit / tarihsel ayrımı
├── render.yaml / bist-bot.service / .github/
│
├── app_settings/                    # Ortam okuma + doğrulama; config cephesi üzerinden geçiş
│   ├── env.py                      # Tek tip env parser, başlangıç doğrulaması
│   ├── market.py                   # Evren, provider eşlemeleri, seans ayarları
│   ├── alerts.py                   # Bildirim/AI bayrakları
│   ├── storage.py                  # Veri/log/seed yolları ve kalıcılık ayarları
│   └── profiles.py                 # Formasyon parametre profilleri
├── bot/                            # Uygulama orkestrasyonu; saf domain matematiği değil
│   ├── app.py / bootstrap.py       # Ana döngü ile bağımlılık kurulumu ayrılır
│   ├── scheduler.py / maintenance.py
│   ├── scan.py                     # İnce tur orkestrasyonu
│   ├── scan_data.py                # Pacing/fetch/onarma ve tamamlanmış frame hazırlığı
│   ├── scan_context.py             # Domain ve göreli güç bağlamı
│   ├── scan_evidence.py / heartbeat.py / counters.py
│   ├── commands/                   # Uygulama komut handler'ları
│   │   ├── status.py / analysis.py / charts.py / ai.py / notes.py
│   │   └── setup.py                # Handler kayıtları, webhook kurulumu
│   ├── domain_alarm_service.py / stabil_service.py / ai_alarm_bridge.py
│   └── summary.py                  # Özet orkestrasyonu; bakım ve ölçüm işleri ayrılmış
├── alarms/                         # Ortak alarm olgusu, bağlam ve saf teşhis
│   ├── contract.py / lifecycle.py
│   ├── context/                    # Paket şeması, domain adaptörleri, text render
│   └── presentation.py             # notification_context'teki ortak kart bağlamı
├── notifier/                       # Bildirim politikası/uygulama servisi
│   ├── api.py                      # İnce TelegramNotifier uyum cephesi
│   ├── service.py / policy.py
│   ├── delivery/                   # Ana ve yardımcı outbox'lar farklı rollerini korur
│   │   ├── main.py / auxiliary.py / private.py / target_review.py
│   ├── state/                      # Kota/cooldown/mühür kalıcılığı
│   └── format_kart.py / format_summary.py / kart_yorum.py
├── transport/telegram.py            # HTTP taşıma, retry hata sınıfları; politika kararı değil
├── telegram_ui/                     # Komut protokolü, polling/webhook update, stream cevabı
│   ├── updates.py / replies.py / callbacks.py / parsing.py / menu.py
│   └── onboarding.py               # Kanal açılış ve karşılama metinleri
├── measurements/                    # Canlı ölçüm ve rapora temel olan ampirik bilgi
│   ├── karne.py / forward.py / consistency.py / refresh.py
│   ├── empirical.py / continuation.py / zone_scoring.py / suggestions.py
│   └── sources.json                # Yalnız doğrulanmış ölçüm kaynağı/sürümü sicili
├── state/                          # Kimlik/history/not ve genel persistence
├── data/                           # Provider, cache, frame/zaman kalitesi; arşiv verisi değil
├── patterns/                       # Matematik/lifecycle; ilk dalgada taşınmaz
├── domain_engines/                 # Motorlar + hash'li özgün TXT kaynakları YERİNDE kalır
├── kap/                            # Modeller, parsing, clients, archive, evidence, collector
├── ai_prompt/                      # Şema/bağlam/prompt ve iş kuyruğu
│   ├── client.py                   # Eski API cephesi
│   ├── providers/                  # Wrapper, chat completions, Gemini, ortak tipler
│   ├── router.py / message_budget.py
│   └── <mevcut builder/service/validation modulleri>
├── grafik/                         # Geometri / kadraj / çizim katmanları ayrı
│   ├── render.py                   # İnce render akışı
│   ├── layers/                     # Stabil, direnç, zone ve güven çizimleri
│   └── <mevcut geometry/overlays/panels/kare modulleri>
├── reporting/ / market_commentary/ / weekend_analysis/ / analytics/
├── operations/doctor/               # Deploy doktorunun yerel/env/servis/grafik kontrolleri
├── scripts/
│   ├── diagnostics/ / backfill/ / operational/ / research/
│   ├── dosya_haritasi.py / nitelendirme_envanteri.py / dosya_dogrulama.py
│   └── <yaygin CLI uyum_girisleri>
├── research/                        # Çevrimdışı deneyler; aileler bazında alt paketler
│   ├── formations/ / zones/ / stabil/ / cross_market/ / weekend/ / shadow/
│   └── <eski_import_uyum_modulleri>
├── tests/
│   ├── conftest.py
│   ├── unit/ / integration/ / contracts/ / regression/ / fixtures/
│   └── <eski_test_yollari_gecis_suresince>
├── bot_data/                        # Mevcut seed; canlı çalışma kaydı yazılmaz
├── backfill_data/                   # Native kaynak arşiv YERİNDE; tek kaynak kararı bekler
├── capraz_piyasa_data/              # Kaynak arşiv YERİNDE; USDTRY bulgusu kayıtlı
├── docs/
│   ├── README.md / YAPI.md
│   ├── mimari/                      # Tek merkez + siciller; envanter/ üretilen metadata
│   ├── arastirma/                   # Okunabilir referans, yöntem, sonuç ve manifestler
│   ├── tasarim/ / kurulum/ / operasyon/ / denetim/ / rehber/ / gorseller/ / arsiv/
└── var/                             # Git dışı yerel çalışma/test/replay çıktıları
```

**Neden şimdi `src/formation_bot/` değil?** `main`/facade/monkeypatch ilişkileri ve yüzlerce mevcut import var. Tüm kodu aynı anda yeni namespace'e taşımak sorumluluk sorununu çözmeden kırılma yüzeyini büyütür. Paket sınırları ve bağımlılık yönleri düzeldikten sonra paketleme ayrı ihtiyaç olarak değerlendirilir; bu planın zorunlu çıktısı değildir.

## 3. Neler parçalanmalı? Kaynağa dayalı modül planı

Satır sayıları inceleme anındaki yaklaşık büyüklüktür, mekanik bölme eşiği değildir. Önce aşağıdaki somut girişlerin üretici/tüketici sözleşmeleri sabitlenir.

| Mevcut dosya | Ayırma sınırı / dayanak | Önerilen hedef | Sıra ve risk |
|---|---|---|---|
| `bot/commands.py` (~3.563) | `_komut_durum/_saglik_ozeti`, grafik işi, AI sohbeti, analiz/listeler ve webhook kurulumu farklı sorumluluklar | `bot/commands/{status,charts,ai,analysis,notes,setup}.py` | İlk refactor adayı; önce saf format/okuma handler'ları. Modül→paket geçişinde eski adlar ve monkeypatch sözleşmesi test edilir. |
| `kap/baglam.py` (~4.628) | Money/model/protocol, tarih/HTML parsing, KapClient, TickerResolver, packet, AlarmArchive, evidence ve collector aynı yerde | `kap/{models,parsing,client,resolver,packet,archive,evidence,collector}.py`; baglam.py facade | Büyük ama sınırları belirgin. Önce modeller/parser, sonra I/O. SQL migration ve arşiv şeması ayrı değişmez. `kap_baglam.py` eski shim korunur. |
| `ai_prompt/client.py` (~1.858) | ApiWrapperClient, ChatCompletionsClient, GeminiFreeClient, AIClientRouter ve mesaj bütçesi | `providers/{types,wrapper,chat_completions,gemini}.py`, `router.py`, `message_budget.py` | İstemci API'si sabit; timeout/retry/cooldown/sayı bütçesi davranışı değişmeden. Model/prompt değişikliği aynı PR'a girmez. |
| `deploy_check.py` (~1.690) | kontrol_repo/env/Supabase/Telegram/grafik/Render ve CLI | `operations/doctor/{local,environment,storage,telegram,graphics,render,cli}.py` | CLI/çıktı/exit kodu korunur. Önce saf yerel kontroller. Ağlı kontroller import sırasında çalışmaz. |
| `grafik/render.py` (~1.542) | Kadraj/pixel hesabı, zone çizimi, güven şeridi, Stabil destek ve direnç | Mevcut geometry/overlays/panels uygunluğu kontrol edilerek `grafik/layers/` | PNG karşılaştırma + semantik çizim testleri. Matplotlib font/sürüm farkı nedeniyle yalnız piksel hash'i kabul ölçütü olamaz. |
| `alarm_context_packet.py` (~1.419) | JSON güvenliği/şema, domain özetleri, replay provenance ve text render | `alarms/context/{schema,domains,replay,render}.py` | Timestamp/future guard ve kaynak kimlikleri golden paketlerle korunur. Alarm/manuel paketler tek biçime zorlanmaz. |
| `notification_context.py` (~1.371) | MS/OB/FVG/hacim/Stabil açıklaması ve ortak format yardımcıları | `alarms/presentation.py` veya büyüklük gerektirirse presentation alt paketi | Önce mevcut reporting/notifier biçimleyicileriyle gerçek tekrar aranır; benzer görünen farklı semantik birleştirilmez. |
| `bot/summary.py` (~1.285) | Özet zamanlama/teslim, karne köprüsü, gece cache yenileme ve ileri ölçüm işleri | summary'de özet kalır; `bot/maintenance.py`, `measurements/` adaptörleri | Günlük damga, cuma telafisi ve kısmi teslim testleri gerekli. |
| `config.py` (~1.161) | Env parser/yol, evren, profil, bildirim ve store ayarları | `app_settings/` + config.py facade | Import-zamanı değerler ve test monkeypatch'leri sebebiyle orta/yüksek risk. Env adları/default'lar bu taşımada değişmez. |
| `notifier/api.py` (~3.194) | TelegramNotifier transport, policy, kota/mühür, outbox, grafik ve format işleri | Yukarıdaki notifier/transport sınırı | Yüksek risk; erken tek seferde bölünmez. Önce state/policy saf yardımcılar, sonra koordinasyon. Outbox migration ayrı fazdır. |
| `telegram_commands.py` (~1.735) | Listener polling/update/auth, callback, reply/stream ve parsing | `telegram_ui/` | Dış paket `telegram` ile isim çakışmasın. Eski modül facade; auth/backlog/webhook davranışı aynen korunur. |
| `bot/scan.py` (~2.173) | fetch pacing/frame hazırlama, domain context, tek büyük scan_all_stocks | `scan_data.py`, `scan_context.py`, ardından küçük orchestration adımları | Çok yüksek risk; tur/state/kapanmış bar ve göndermeme kapıları korunmalı. Satır kesip dağıtma yapılmaz. |
| `bot/app.py` (~1.370) | main_loop içinde kurulum, zamanlama, döngü ve kapanış | `bootstrap.py`, `scheduler.py`, ince app.py | Global runtime bağımlılıkları azaltıldıktan sonra. SIGTERM, startup readiness ve gecikmiş iş kurtarma testleri gerekir. |
| `patterns/lifecycle.py`, domain motorları | Uzunluk tek başına bölme gerekçesi değil | İlk dalgada yerinde | Matematik/kapanış/parite sabit kalır; ihtiyaç varsa daha sonra özel tasarım. |
| `research/soru_cevaplama.py`, `domain_alarm_replay.py`, `stabil_bhv48.py` | Ölçüm/girdi/aggregate/rapor/CLI ayrımı | İlgili research aileleri içinde | Manifest ve yeniden üretim sözleşmesi doğrulanmadan sırf büyük diye bölünmez. |

### Bağımlılık yönü

Hedef: `CLI/komut → uygulama servisi → domain/ölçüm → repository/transport adaptörü`. Saf domain, Telegram veya `main` import etmez. Store/provider/clock gerektiğinde açık parametre veya küçük context nesnesiyle verilir. Her şeyi tek bir dev `RuntimeContext` veya ortak `utils.py` torbasına toplamak da yapılmayacak.

`from old import function` ile basit re-export, eski modüle yapılan monkeypatch'in yeni modül globals'ını değiştireceğini garanti etmez. Uyum cephesi için çağrı anında delegasyon veya açık bağımlılık köprüsü gerekir; mevcut patch yüzeyi regresyonları geçmeden taşıma tamamlandı sayılmaz.

## 4. Bütün dosya ailelerinin yerleşim kararı

Bu tablo 80 kümenin aile düzeyindeki planıdır. Dosya bazında mevcut üyeler `envanter/DOSYALAR.csv`, araştırma alt kümeleri `KUMELER.csv` içinde izlenir. **Bütün dosyalar için otomatik taşı/sil kararı üretilmez**; korunacak kapsam ve koşullu düzenleme tanımlanır.

| Aile / mevcut yer | Plan |
|---|---|
| Kök girişler `main.py`, `canli_tarama.py`, `deploy_check.py` | İnce CLI olarak kalır. Kullanıcı/Render/systemd komutları ilk aşamada değişmez. |
| Kök alarm/teslim dosyaları | Contract/lifecycle/context → alarms; outbox ve hedef review → notifier/delivery. Önce sadece kod yerleşimi, disk dosya adları değişmez. |
| Kök ölçüm dosyaları | karne, ileri_test, tutarlilik, olcum_tazele, oneri, ampirik_referans, devamlilik, zone_scoring → measurements. Eski import cephesi ve ölçüm kaynağı sicili korunur. |
| Kök grafik dosyaları | chart_experience/chart_report/grafik_ayar/grafik_uret uygun grafik modüllerine; yaygın grafik CLI ince wrapper kalabilir. |
| Kök Telegram/açılış dosyaları | Komut protokolü/menu/ölçü/onboarding → telegram_ui; uygulama handler'ları bot/commands altında. |
| Kök replay/simülasyon | Uygulama mantığı ilgili research ailesine; eski CLI uyum girişleri geçişte kalır. |
| Kök runtime/altyapı | live_state → bot/state veya mevcut state sorumluluğuna göre; health server → bot/health; calendar/pacer → data içindeki mevcut zaman/veri sorumluluklarıyla değerlendirilir. supabase_store → state/adapters. Ayrı taşıma PR'ları. |
| Kök ayar/şema/requirements/deploy | Araçların tanıdığı dosyalar kökte kalır. Supabase şemaları migration stratejisi olmadan taşınmaz. Audit requirements yalnız denetim ortamına ait kalır. |
| bot, notifier, kap, ai_prompt, grafik | Yukarıdaki somut bölme planı; servis API'leri ve davranış sabit. |
| patterns, domain_engines, data, state, transport | Genel konum korunur; yalnız gerekçeli iç sınır iyileştirmeleri. Özgün domain TXT'leri ve hash kontrolleri özellikle yerinde. |
| reporting, market_commentary, weekend_analysis, analytics | Paketler korunur; tekrar varsa testle doğrulanarak servis/sunum ayrımı iyileştirilir. Tek başına az kullanılmak silme nedeni değil. |
| research (89 modül + yeni eklenecekler) | formations/zones/stabil/cross_market/weekend/shadow aileleri. **Ön koşul:** weekend_analysis'in kullandığı saf araştırma fonksiyonları runtime'a uygun ortak katmana ayrılır; eski araştırma modülleri adapter kalır. research'ün tümünü runtime'dan kopuk sanıp taşıma yapılmaz. |
| scripts/diagnostics, backfill, operational | Mevcut gruplar korunur; kökteki kalan araştırma CLI'ları scripts/research'e. CI/README/Termux/PowerShell yolları güncellenir, eski yaygın girişler süreli wrapper. Üç harita/denetim üreticisi şimdilik aynı yerde. |
| tests | Davranış değişmeden önce aynı yerde. Daha sonra unit/integration/contracts/regression ayrımı; bütün alt ağaçta tek toplama. testpaths/ignore, CI bağımsız script yolları, fixture ve monkeypatch kökleri birlikte güncellenir. |
| bot_data | Küçük seed/fixture rolü açıkça yazılır; runtime state yazılmaz. Dosyalar incelenmeden tests/fixtures'a topluca taşınmaz, kullanıcı için çevrimdışı kullanım var. |
| backfill_data ve capraz_piyasa_data | Şimdilik konum/hash korunur. Kaynak veri deposu olarak manifest/tüketici bağları tamamlanır. Dış arşiv seçilirse release/object storage + indirme/hash/restore mekanizması ayrı onayla. Yerel native veriyi sırf küçülmek için silmek yok. |
| docs/arastirma altındaki 40+ deney/referans kümesi | Aile bazında indeks, her kümede soru/girdi/komut/manifest/bulgu/tüketici veya kullanılmama nedeni. Yeni aynı sonucu tekrar anlatan rapor yerine mevcut sicil güncellenir. |
| docs/arastirma fixture/örnekleri | Araştırma kanıtı ve test fixture rolü ayrılır. Gerçekten yalnız test fixture olanlar ileride tests/fixtures'a; araştırmanın dayanağı olan kaynak bağlantısı korunur. |
| docs/gorseller | Kanıt ile yeniden üretilebilir demo ayrımı. Tarihli kanıtı otomatik yeniden üretip üstüne yazmak yok. Aynı hash grupları bağlam bazında incelenir. |
| docs/denetim | Tarihsel kanıt yerinde kalır, geçmiş sonuçlar güncelmiş gibi yeniden yazılmaz. Yalnız “koşu bekliyor” gibi bu oturumun açık durumu sonuçla kapatılır. |
| docs/tasarim, kurulum, operasyon, rehber | Tek güncel ana sözleşme + durum/tarih + yerine geçen belge bağlantısı. Aynı bilgi tekrarları ana belgeye bağlanır; benzersiz içerik taşınmadan silinmez. |
| docs/arsiv | Yürürlük dışı bilgi; yeniden aktif sayılmaz. İndeks ve yerine geçen belge yeterli, gereksiz yeni rapor üretilmez. |
| docs/mimari/envanter | Yalnız yeniden üretilen dosya/küme/denetim metadata'sı. Elle düzenlenmez; çalışma logları buraya taşınmaz. |
| .github / render / systemd | Giriş ve build sözleşmeleri korunur. Path değişikliği sonrası aynı test sayısı/entrypoint smoke; canlı dashboard'a otomatik uygulanmış varsayılmaz. |
| var ve ignore edilmiş yerel çıktılar | Git dışı kalır; yeniden üretim ve çalışma kaydı ayrımı yapılır. Geçici dosya temizliği ayrı izinli işlem; içlerinde tek kopya önemli sonuç olmadığından emin olunur. |

## 5. Ne silinmeli, ne silinmemeli?

### Silme onayı olmayanlar

- **13 birebir aynı içerik grubu:** yalnız inceleme adayı. Özellikle önce/sonra görselleri veya ayrı deney baselineları aynı bayt olabilir; bağlam bağlantısı koparılamaz.
- **Eski import shim'leri:** `kap_baglam.py` dahil, gerçek/dinamik/CLI tüketicileri ve dış kullanıcı uyumluluğu incelenmeden silinmez.
- **Import edilmeyen betikler:** elle, CI, systemd, Termux veya doküman komutuyla çağrılabilir.
- **Olumsuz veya canlıya alınmamış araştırmalar:** karar hafızasıdır; yeniden aynı başarısız deneyi yapmayı önler.
- **Native OHLCV, manifest, ölçüm kaynağı ve özgün TXT:** yeniden üretilebilir diye varsayılmaz; tekil kanıt korunur.
- **USDTRY uyarılı seri:** sessiz düzeltme/silme yok; orijinal korunup gerekirse sürümlü düzeltilmiş kopya, yöntem ve karşılaştırma hazırlanır.
- **requirements.txt:** tarihsel replay hash bağı var; deploy dosyasıyla birleştirilmez veya silinmez.

### Koşullu kaldırma adayları

| Aday | Kaldırılabilmesi için |
|---|---|
| Birebir kopya dosya | Tutulacak asıl kaynak belli; tüm bağlantı/fixture/hash tüketicileri taşınmış; bağlamsal kanıt kaybı yok; kullanıcı onayı |
| Yürürlükten kalkmış taslağın aynı içerik tekrarı | Benzersiz karar/yöntem yok; yerine geçen belgeye kaynak izi korunmuş; tarihsel raporun orijinal kanıtı bozulmuyor |
| Eski facade/wrapper | Statik + dinamik + CLI + monkeypatch tüketici kontrolü; en az bir geçiş doğrulama dönemi; belgeler ve testler güncel; kaldırma açıkça onaylı |
| Yeniden üretilebilir büyük demo/ara çıktı | Komut + girdi + sürüm/hash doğrulanmış; hiçbir test/araştırma tek kopya olarak kullanmıyor; gerekiyorsa restore denenmiş dış arşiv |
| `__pycache__`, test cache, geçici grafik/log | Yalnız yerel üretilmiş ve Git dışı; aktif iş/tek kopya ölçüm bilgisi içermiyor. Temizlik kullanıcı verisine yayılmaz. |

**İlk refactor PR'larında silme yok.** Satırların eski dosyadan yeni modüle alınması refactor farkıdır; bilgi/işlev kaldırılması ayrı karardır. Depo küçültmek birincil başarı ölçütü değildir.

## 6. Uygulama sırası — küçük ve geri alınabilir partiler

| Faz / parti | Yapılacak iş | Çıkış kanıtı | Geri dönüş |
|---|---|---|---|
| P0 Kanıtı sabitle | Bu plan, kaynak hash'leri, mevcut test sayıları ve CLI/env sözleşmelerini kaydet | Harita/envanter güncel; tüm atlanan/uyarılı alanlar açık | Yalnız belge değişikliği |
| P1 Veri güvenliği kararları | R-01 history koruma, R-02 anchor yazma sonucu, R-03 ileri test arşiv hedefi ve D-01 USDTRY inceleme | Kullanıcıyla ayrı karar; sentetik karşı örnek + hedef sözleşme testleri | Her bulgu ayrı patch; veri yerinde |
| P2 Saklama ve restore | 21 runtime varlığı için asıl kopya, retention, backup, hassasiyet; mount/uzak writer seçimi | Yeni diskte restore ve belirsiz teslim senaryosu; gerçek canlı ayar ancak izinli incelemeyle | Önceki path/read desteği; backup açma ayrı onay |
| P3 Belge sadeleştirme | README'yi girişe indir, tekrarları ana sözleşmeye bağla, araştırma küme indeksi | Benzersiz bilgi korunmuş; yerel linkler; deney kaynak zinciri | Eski içerik Git geçmişi ve açık taşıma kaydı |
| P4 Düşük bağlılık refactor | Deploy doktorunun yerel kontrolleri; saf KAP model/parser; AI provider sınıfları ayrı PR'larda | İlgili kontrat testleri, import yüzeyi, offline doktor | Uyumluluk cephesi; parti bazlı revert |
| P5 Komut/sunum refactor | bot/commands alt paketi, grafik katmanları, kart bağlamları | Auth/DM/public, gerçek handler ve golden paket/PNG semantik testleri | Aynı adlarla eski cepheye dönüş |
| P6 Ölçüm ve kök düzeni | measurements/ ve alarms/; kök dosyaları ince facade yap | Ölçüm sabit/parite, source manifest ve disk yolu değişmez; import/CLI testleri | Disk formatı aynı, eski facade korunmuş |
| P7 Notifier ve Telegram | Policy/state/transport ayrımı; outbox'lar görevlerini korur | Partial/uncertain, aynı olay farklı hedef, restart, cooldown ve auth regresyonları | Outbox schema migration yoksa kod revert; varsa P9 ayrı plan |
| P8 Orkestrasyon | scan data/context ayrımı, bootstrap/scheduler, main global bağımlılığını azaltma | Tam tur, kapanmamış/stale veri, send_alerts=False, startup/SIGTERM ve telafi işleri | Aynı entrypoint ve uyum context'i |
| P9 Gerekliyse veri migration | Yalnız gerçekten değişmesi gereken disk yolu/şema | Versiyonlu format, dual-read/tek-write, hash/sayım/digest, gerçek restore | Eski asıl kopya korunur; rollback prosedürü |
| P10 Araştırma/scripts/tests yerleşimi | Runtime'a bağımlı araştırma fonksiyonlarını ayır, aileleri grupla, test dizinlerini taşı | Önce/sonra toplama farkı açıklanmış, bağımsız scriptler aynı, deney yeniden üretim örnekleri | Eski import/CLI wrapper'ları |
| P11 Arşiv ve temizlik | Onaylı kopya/eskimiş facade kaldırma; büyük arşiv için ayrı karar | Kaynak/tüketici/restore kanıtı ve kullanıcı onayı | İçerik hash'li arşiv veya izlenebilir Git revert |

P4–P6 içindeki bağımsız küçük işler sıralanabilir; **kod taşıma, algoritma değişimi ve disk migration aynı PR'da yapılmaz.** Her parti tek gerekçeye dayanır. Kritik P7/P8 adımlarından önce P1/P2 ve ilgili sınır testleri tamamlanmalı.

## 7. Her partinin zorunlu kontrol kapısı

1. Değişen sorumluluğun mevcut giriş/çıkışını ve hata davranışını kaydet.
2. İlgili sözleşme testleri + `tests/test_runtime_veri_nitelendirme.py` karakterizasyonlarını çalıştır. Bulguyu bilerek düzeltiyorsak karakterizasyonu hedef sözleşmeye dönüştür; sessizce testi silme.
3. Eski/yeni import, CLI, monkeypatch yüzeyi ve dinamik çağıranları kontrol et. SQL/TXT/manifest/hash/relative path tüketicilerini de izle.
4. Ruff, import haritası, dosya/küme envanteri ve içerik doğrulaması güncel olsun. Dosyalar taşındığında hash değişimi ile yol değişimini ayır.
5. Kaynak test baz çizgisine göre test sayısı farkını açıkla. Bir taşıma yüzünden test kaybolması, skip artışı veya pytest ignore genişlemesi kabul edilmez.
6. Büyük/kritik partide tam pytest, bağımsız regresyonlar ve offline doctor/grafik smoke. Release öncesi hedef Python 3.12 CI zorunlu; bu yerel rapor onun yerine geçmez.
7. Kalıcılık değişiminde yeni-disk restore; teslim değişiminde DM/public partial ve uncertain senaryosu; canlı iddiasında gerçek commit/readiness/teslim kanıtı ayrı.
8. Uygulanan her parti için kısa değişiklik/taşıma kaydı mevcut sicilde güncellenir; aynı şeyi anlatan yeni denetim raporları çoğaltılmaz.

## 8. Başarı ölçütleri ve ilk uygulanacak parti

Başarı: bir dosyanın sorumluluğu anlaşılır; veri asıl kopyası ve korunma biçimi belli; araştırmanın nerede kullanıldığı veya neden kullanılmadığı bulunabilir; eski girişler çalışır; test kapsamı kaybolmaz. Kök dosya ve satır sayısı azalması yan sonuçtur, tek başına kalite ölçüsü değildir.

**İlk uygulanacak iş: P1 için R-01/R-02 kararını ve test sözleşmesini netleştirmek; ardından küçük, ayrı bir `kap` model/parser veya deploy doktoru yerel kontrol çıkarımı.** Tek hamlede 80 kümeyi taşımak değil, her partide kanıtı korunmuş bir sorumluluğu ayırmak. Bu plan kullanıcı tarafından kabul edilmeden uygulama dosyaları taşınmayacak/silinmeyecek.
