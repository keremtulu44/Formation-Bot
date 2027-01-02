# Deploy: kararlar, dersler ve tarihli kanıtlar

**Güncel denetim kaydı: 30 Aralık 2026, dal `arena/4c13b543-formation-bot`.**
Aşağıdaki ilk bölüm bu dalın son doğrulamasıdır; sonraki bölümler tarihsel
kayıtlardır. Bu belge canlı Render servisinin yerine geçmez: gerçek servis URL'si,
Dashboard ayarları ve secret değerleri bu sandbox'tan okunmadı.

**Birleştirme: 12 Aralık 2026.** Eski koşu sayıları, dal/PR/CI bilgileri ve o gün
uygulanan yamalar gerektiğinde Git geçmişinden sorgulanır. Dokuz ayrı raporun
yerine tek giriş vardır.

## Güncel deploy zinciri denetimi — kaynak `22c7c45`, CI `52801317442`

**Karar: yerel ve CI deploy sözleşmesi geçti; canlı deploy/servis kabulü hâlâ
kanıtlanmadı.** Çalışma dalı temizdir ve `22c7c45` (`test: isolate installer call
contract from CI version gate`) `origin/arena/4c13b543-formation-bot` dalına
push edilmiştir. GitHub Actions `52801317442` aynı SHA üzerinde **success**
sonucuyla tamamlandı (`20m50s`). Başarılı adımların tamamı:

- Python `.python-version` parity (`3.12`), deploy installer, kurulu sürümler;
- Ruff, yerel import haritası ve dosya/küme envanteri;
- `pytest` unit kapısı;
- çevrimdışı deploy doktoru + grafik;
- zamanlama/ölü formasyon regresyonu;
- dört bağımsız formasyon scripti;
- gerçek entrypoint HTTP smoke (`/health`, `/ready`, kapalı `/test`/webhook).

### CI'da bulunan hata ve düzeltme

`52783783219` önce unit test adımında kırmızıydı. Log indirme ucu sandbox ağında
EOF verdiği için workflow'a tanı koyan annotation/summary kapısı eklendi
(`511aad8`). Sonraki koşuda gerçek hata görünür oldu:

```text
tests/test_deploy_workflows.py::test_live_installer_order_and_failure_propagation[-4]
AssertionError: assert 5 == 4
calls = ['-', '-m pip install pip==26.2 setuptools==84.1.0',
         '-m pip install -r requirements-deploy.txt', '-m pip check', '-']
```

Neden: CI'nin `CI=true` ortamı installer'ın gerçek Python major/minor kapısını
çalıştırıyordu; sahte `python` kullanan çağrı-sırası testi bu ek `python -`
çağrısını hesaba katmıyordu. `22c7c45`, testin CI/Render sürüm kapısını ayrı
sınanan politika testlerine bırakıp çağrı-sırası testinde CI bayraklarını
izole eder. Gerçek CI strict Python kapısı yine çalışır ve yeşildir.

Ayrıca `d077868` ile `/ai` `is_ai_configured()` kontrolü paylaşımlı HTTP
transport kurmaktan ayrıldı; konfigürasyon kapısı artık cooldown/transport yaşam
döngüsüne bağlı değildir. Bu regresyon için test eklendi ve hedefli AI/deploy
testleri geçti.

### Gerçek kabuk ve yerel sonuçlar

Aşağıdaki komutlar gerçek shell'de çalıştırıldı; secret/Telegram/Supabase isteği
yapılmadı:

```text
.env.example dışında .env yok
.venv/bin/ruff check .                         -> All checks passed!
python scripts/dosya_haritasi.py --check       -> 709 Python dosyası · 2533 yerel import bağı
python scripts/nitelendirme_envanteri.py --check -> Envanter doğrulandı.
/tmp/formation-bot-deploy-venv/bin/python -m pip check -> No broken requirements found.
/tmp/formation-bot-deploy-venv/bin/python -m compileall -q . -> exit 0
```

Temiz deploy venv'inde import smoke da geçti:

```text
mcp: import ok (n/a)
uvicorn: import ok (0.41.0)
numpy: import ok (1.26.4)
pandas: import ok (2.2.2)
yfinance: import ok (1.7.0)
matplotlib: import ok (3.11.2)
```

Bağımsız regresyon scriptlerinin her biri ayrı shell sürecinde **exit 0** döndü
(2 Ocak 2027 notu: bu scriptler `tests/regresyon/` altına taşındı; adlar aynı):

```text
tests/regresyon/triangle.py -> exit=0 -> TÜM KONTROLLER GEÇTİ
tests/regresyon/breakout.py -> exit=0 -> TÜM KONTROLLER GEÇTİ
tests/regresyon/flag.py    -> exit=0 -> TÜM KONTROLLER GEÇTİ
tests/regresyon/pennant.py -> exit=0 -> TÜM KONTROLLER GEÇTİ
```

Önceki yerel deploy kanıtları da korundu: hedefli deploy/operasyon suite'i
`240 passed in 48.92s`, `tests/regresyon/tarama_zamani.py` `102/102`, offline doktor
`92 tamam · 13 uyarı · 0 hata`; AKBNK 4h PNG üretildi, stabil direnç çizildi ve
fotoğraf gönderilmedi. HTTP smoke'ta `/health` ve `/health?ka=1` 200/status=ok,
smoke-only `/ready` 503 (`startup_complete=false` beklenen), kapalı `/test` ve
secret'sız webhook 404 döndü. Bilinmeyen yol da 404'tür.

### Bu denetimin dışında kalan canlı kanıtlar

- Render Dashboard'da mevcut servis branch/build/start/instance/shutdown/mount
  ayarlarının salt-okunur kontrolü;
- Render'ın başarılı deploy SHA'sının `/health` commit'i ve `/ready` ile eşleşmesi;
- `RENDER_DEPLOY_HOOK`, `RENDER_HEALTH_URL` ve gerçek secret/variable varlığı;
- Telegram gerçek mesaj/webhook teslimi;
- Supabase gerçek bağlantı, yazma/okuma ve RLS/ACL doğrulaması;
- persistent disk üzerinde restart/redeploy/restore deneyi.

Bu nedenle sonuç **"CI + yerel sözleşme geçti"**, **"canlı deploy başarılı"**
değildir. Canlı kabul için aynı SHA üzerinde Render deploy logu, `/health` commit'i,
`/ready` 200 ve izinli Telegram/Supabase kanıtı ayrıca toplanmalıdır.

## Bash ile manuel deploy provası — kaynak `dfefdf1`

**Sonuç: yerel temiz Python 3.11 build/start/restart provası başarılı; hedef
Python 3.12 tam build ve canlı Render kabulü açık.** Bu bölüm önceki kaynak
incelemesinden farklı olarak gerçek shell, temiz venv, curl ve süreç sonlandırma
adımlarının uygulama kaydıdır. Üretim deploy'u veya gerçek mesaj gönderilmedi.

| Manuel adım | Sonuç / kapsam |
|---|---|
| Bash sözdizimi | Build betiği ve üç workflow'un bütün run shell blokları `bash -n` geçti; Actions ifadeleri syntax kontrolünde inert sabitlerle değiştirildi. |
| Deploy kapısı: yanlış dal | Gerçek deploy workflow shell'i, `REF=refs/heads/arena/...` ile exit 1; hook'a gidilmedi. |
| Deploy kapısı: eksik hook | `REF=refs/heads/main`, boş HOOK ile exit 1 ve açıklayıcı hata; hook'a gidilmedi. |
| Deploy kapısı: CI yok / main ilerlemiş | Ağ yerine yerel curl stub ile gerçek shell çalıştırıldı; iki senaryo exit 1, hook stub işareti yok. |
| Deploy kapısı: doğru CI+SHA | Aynı stub ile exit 0 ve sahte 202 kabulü. **Gerçek GitHub API veya Render hook isteği değil**; kontrol akışı testi. |
| Temiz bağımlılık kurulumu | Yeni `var/dogrulama/manual-deploy/venv` (Python 3.11.2); gerçek `bash scripts/install_deploy_dependencies.sh` çalıştı. pip/setuptools ve requirements-deploy kuruldu; ayrıca dev requirements kuruldu; pip check temiz. |
| Gerçek entrypoint | `env -i`, credential yok, dotenv kapalı, smoke-only ve izole DATA_DIR ile `python main.py`; 0.0.0.0:10001 dinledi. Render commit/branch değişkenleri **yerel olarak enjekte edildi**, canlı sürüm gözlemi değil. |
| Curl yüzeyi | health 200, health query-string 200, ready 503, kapalı test 404, bilinmeyen yol 404, secret'sız POST webhook 404; JSON status/commit ve startup_complete doğrulandı. |
| SIGTERM ve restart | Test sunucusu SIGTERM aldı (logda sinyal 15), durdu; aynı port/dizinle ikinci süreç başladı ve health yeniden 200 verdi. **Smoke-only** olduğundan tüm gerçek app queue/worker flush'ının manuel ispatı değil. |
| Yerel kayıt sürekliliği | Gerçek `oneri.kaydet` ile izole örnek yazıldı, süreç sonlandırma/yeniden başlatma sonrasında ayrı süreçte gerçek `oneri.yukle` ile eşlik doğrulandı. Aynı dosya sistemi; Render host/mount/uzak restore kanıtı değil. |
| Temiz venv testleri | **394 geçti / 1 atlandı, 24,34 sn**: deploy/health/shutdown/webhook, AST ve extraction setleri. Atlanan native 3.12 generic testi Python 3.11 koşusundadır. Tam suite yeniden çalıştırılmadı. |
| Temiz venv doktor/grafik | AKBNK 4h PNG üretildi, Stabil direnç çizildi, fotoğraf gönderilmedi. Soup Sieve 2.10 eski-sürüm uyarısı korundu; 3.11.2 marker'ı 4.1.4 pinini seçmez. Bu ortam üretim-ready sayılmaz. |

### Gerçek Python 3.12 denemesi ve çevresel engel

CPython **3.12.12** kaynağı GitHub'dan alınarak sandbox içinde derlendi.
Derleme/kurulum logları eksik OpenSSL, SQLite, zlib, libffi geliştirme
bileşenlerini gösterdi; ensurepip kurulumu başarısız oldu. Kısmi interpreter
çalışıyor, fakat SSL/SQLite vb. eksikleriyle gerçek deploy bağımlılık build'i
çalıştırılamaz. Bu **sandbox önkoşul engeli**, Render build'inin başarısız olduğu
veya requirements pinlerinin yanlış olduğu kanıtı değil.

Buna rağmen çalışan gerçek 3.12 interpreter ile 11 modülün tanım ve tam-modül
AST/hash kontrolleri (22 assertion fonksiyonu) doğrudan çağrılarak geçti;
native `def f[T]` parametresinin korunması da doğrulandı. Pytest/runtime modülleri
yüklenmeden yapısal kontroller çalıştırıldı; bu hedef ortamın tam test suite'i
olarak sunulmaz. Önceki boş type_params normalizasyonu artık yalnız sentetik
şemayla değil gerçek 3.12 AST'siyle de sınanmıştır.

Kaynak arşivin hash makbuzu ve kısmi interpreter Git dışı dizinde tutuldu;
büyük kaynak/build scratch klasörü temizlendi. Sistem Python'u değiştirilmedi.

### Güncel dış durum ve kalan kapı

GitHub `49125444937` (`dfefdf1`) son sorguda unit-test in_progress; başarı iddiası
yok. Main/PR/Render kabul kapıları önceki bölümdeki gibi açık. Yeni sadece-belge
kaydı için çalışan CI'ı iptal edecek push yapılmadı. Canlı health/ready, Dashboard,
mount ve gerçek sağlayıcı/teslim bu ortamın ağ/izin sınırları nedeniyle gözlenmedi.

Ham yerel loglar: `var/dogrulama/manual-deploy/` altında build.log, clean-tests.log,
doctor.log, http-results.tsv, gate-*.log, restarted-health.json ve python-*.log.
Credential içermeyen `env -i` kullanıldı. Başlatılan iki HTTP süreci kapatıldı.

## Son deploy zinciri denetimi — kaynak `fd9bd7e`

**Karar: yerel build/start sözleşmesi geçti; üretime hazır / canlı deploy edildi
onayı verilmedi.** Bu denetimde deploy hook'u, workflow dispatch, merge, Telegram
mesajı, sağlayıcı veya bulut veri yazımı yapılmadı.

| Aşama | Gözlem / kanıt | Sonuç |
|---|---|---|
| Kaynak → üretim dalı | GitHub API `main` SHA `95aa107c0bca188edf1d2c2fdce2dd231d943fdf`; aktif dal `arena/dedc5204-formation-bot`, HEAD `fd9bd7e`; açık head PR listesi boş | Son düzenlemeler main'de değil. Render'ın gerçekte hangi dalı izlediği ayrıca kontrol edilmeli. |
| Ortam ve build | `.python-version` 3.12; Blueprint ve CI aynı `install_deploy_dependencies.sh`; betik pip 26.2/setuptools 84.1.0 + deploy requirements + pip check | Kaynak sözleşmesi tutarlı. Yerel Python 3.11.2 pip check temiz; hedef Python kurulumu yerine geçmez. |
| Önceki CI | Run `49120368515` (`c5403d1`) ve `49116191317` (`72d4fdc`) unit-test adımında failure; ilkinde build/Ruff/harita/envanter success | Doktor, bağımsız regresyon ve HTTP smoke sonraki adımlar oldukları için eski başarısız koşuda atlanmış. |
| Son kaynak CI | Run `49124554158`, SHA `fd9bd7e`, son sorguda unit-test in_progress | Sonuç alınmadan yeşil kabul edilmedi. |
| Yerel deploy kontrolleri | 266 hedefli deploy/health/webhook/shutdown/keepalive/grafik testi geçti | Canlı servis veya hedef Python başarısı değil. |
| CI adımlarının yerel tekrarı | Mevcut workflow'daki doktor+grafik, zamanlama, bağımsız formasyon scriptleri, gerçek `python main.py` HTTP smoke bash gövdeleri aynen çalıştırıldı; dördü exit 0 | Python 3.11.2, izole DATA_DIR/loglar, boş credential alanları ve dotenv kapalı. |
| Smoke kapsamı | Smoke-only entrypoint: health 200, ready 503, commit alanı, query-string, kapalı test/webhook; tarama döngüsü kapalı | Liveness ve guard doğrulandı; gerçek tarama/readiness/teslim değil. |
| Deploy tetikleme | Manuel workflow yalnız main + exact-SHA başarılı CI + main SHA eşliği sonrası hook; 200/201/202 kabulü tamamlanma sayılmıyor | Kaynak kapıları doğru yönde. Hook sonrası main yarış penceresi sürüyor. |
| Dashboard | Blueprint mevcut Dashboard servisine otomatik uygulanmaz | Branch, build/start, autoDeploy checksPass, shutdown 120, instance sayısı ve mount doğrulanamadı. Yeni Blueprint servisi açılmadı. |
| Kalıcılık | Free/geçici DATA_DIR; AI SQLite ve çeşitli defterler yerel, teslim/piyasa aynaları opt-in | Restart/redeploy/host kaybında tam kurtarma kanıtı yok; dosya yolu ayarlamak kalıcı mount kanıtı değildir. |
| Gözlem | Keepalive saat penceresi dışını ping atılmadan yeşil geçirebilir; health yalnız liveness | Uptime/SLA veya başarılı alarm kanıtı değil. |

### Bulunan ve dar kapsamda düzeltilen test taşınabilirliği

AST hash baseline'ları yerel Python 3.11 ile üretilmiş. Python 3.12,
FunctionDef/AsyncFunctionDef/ClassDef şemasına boş `type_params=[]` ekler;
ham `ast.dump` hash'i kod aynıyken değişebilir. Bu CI hedefiyle somut bir
uyumsuzluktur. `tests/ast_compat.py` yalnız **boş** bu alanı kopya AST üzerinden
normalize eder. Dolu generic parametreler, imzalar, sabitler ve gövdeler silinmez;
özgün baseline hashleri değiştirilmedi. Yedi hash kullanan test modülü ortak
normalizasyona alındı; üretim algoritması değiştirilmedi.

Düzeltme doğrulaması: **173 geçti / 1 atlandı** (4,99 sn); atlanan test native
3.12 generic sözdizimidir, hedef CI'da çalışır. Yerelde eklenmiş 3.12-şema alanıyla
normalizasyon, dolu parametrenin görünür kalması, gövde/imza farkları ve kaynak
AST'nin değişmemesi ayrıca test edildi. Bu sentetik şema testi gerçek Python 3.12
koşusu diye sunulmaz. Eski CI log gövdeleri erişilemediğinden bu kusur eski
failure'ların tek/kesin nedeni ilan edilmedi; yeni hedef CI sonucu gereklidir.

### Erişim ve doğrulama sınırları

- GitHub run/job/step API okundu. Log indirme `results-receiver.actions.githubusercontent.com`
  yönlendirmesinde EOF verdi; ortamın ağ izinleri bu hostu kapsamıyor. Annotation
  yalnız exit-code 1 içeriyor, başarısız test isimleri elde edilemedi.
- Branch protection, Actions secret **isimleri** ve variable **isimleri** API'leri
  integration için HTTP 403 döndürdü. Varlık/yokluk veya branch koruması varsayılmadı;
  secret değerleri istenmedi/okunmadı. Bu yetki sınırı, git kimlik doğrulama hatası değil.
- Render Dashboard/API ve canlı onrender health/ready/logları bu ortamdan okunmadı;
  outbound host listesi canlı servisleri kapsamıyor. Supabase/Telegram canlı durumu
  yerel testlerden türetilmedi. Transitif bağımlılıklar tam lock değil; bu denetim
  bağımsız bir güncel zafiyet taraması değildir.

### Sonraki kabul kapıları — sıralı

1. Bu test taşınabilirliği düzeltmesinin **Python 3.12 CI** sonucunu doğrula;
   varsa kalan başarısız testleri gerçek loglardan incele. Yerel son tam suite
   `fd9bd7e` üzerinde 6.911 geçti / 43 atlandı; bu test düzeltmesinden önceydi.
2. Onaylı PR/merge ile main'e al; aynı main SHA için CI yeşili olmadan deploy etme.
3. Mevcut tek Render servisinde ayar/mount/secret varlığı ve başarılı deploy SHA'sını
   salt-okunur gözlemle; health commit + ready + heartbeat ile eşle.
4. Kalıcı depolama ve izinli gerçek restart/restore deneyi; ardından ayrıca izinli
   sağlayıcı ve DM/public teslim gözlemi. `/test` veya menü eşitleme yazma/gönderme
   yan etkisi taşıyabilir; bu audit'te çalıştırılmadı.

Yerel loglar Git dışı `var/dogrulama/deploy-audit-{target,ast}.log` ve
`var/dogrulama/deploy-audit-local/{0,1,2,3}.log`; uzak yedek değildir.

## Kalıcı kararlar ve öğrenilen dersler

| Konu | Sonuç / dikkat noktası | Kanıt bölümü |
|---|---|---|
| Deploy kimliği | CI yeşil, hook kabulü ve keep-alive başarısı birbirinden farklıdır. Render başarılı deploy SHA + health commit + readiness ayrı eşlenmeli. Exact-SHA kontrolüyle hook arasında main ilerleyebilir; hook exact sürüm kilidi değildir. | 6/7/10 Aralık deploy kayıtları |
| Tek servis | Blueprint Dashboard ayarını kendiliğinden değiştirmez. Aynı botla ikinci servis açmak çift çalışma riski taşır. | 4–10 Aralık kayıtları |
| Liveness | `/health` 200; tarama, taze veri, provider, teslim ve kalıcılık sağlıklı demek değildir. `/ready`, heartbeat ve gerçek hedef sonucu ayrıca gerekir. | Import/deploy ve Render logu |
| Kalıcılık | DATA_DIR veya SQLite yolu seçmek persistent mount kanıtı değildir. Kuyruk kabulü teslim değildir; restart/host kaybında bekleyen işler kaybolabilir. Yerel kayıt ≠ uzak yedek ≠ doğrulanmış restore. | 6/7/10 Aralık ve hafta sonu kayıtları |
| Belirsiz teslim | Telegram isteği işlenip ACK kaybolursa retry çift mesaj yaratabilir. Main ve yardımcı outbox'ın farklı uncertain politikalarını generic dedup'a birleştirme. | 6 Aralık denetimi |
| Yetki | Dar uygulama yazıcısı DB rolünü daraltmaz. İncelenen projede service_role geniş ACL/RLS bypass yetkiliydi; bu bugünkü üretim bağlantısının kanıtı değildir. | 3/6/7 Aralık kayıtları |
| Sağlayıcı verisi | Spot/vadeli seri eşdeğer değildir. 401/429/crumb hatası “veri yok” diye gizlenmemeli. Eksik turda önceki tam snapshot korunmalı; bütün sembollerin kimliği tek logdan doğrulanamaz. | Render logu |
| AI girdi bütçesi | System + user dahil 9.000 UTF-16; alarm profili 7.500, kompakt 4.500. Emoji Python len ile sayılmaz. Output token kotası ayrıdır; limit hatası fallback ile dolaşılmaz. | Bütçe ve 9 Aralık kayıtları |
| Prompt kaybı | KAP'ın düşmesi yalnız bütçe sorunu değildi: stage kapısı da etkiliydi. Zorunlu veri sessiz kesilmez; opsiyonel veri kaybı raporlanır. Kelime ortasında kesme sayısal anlamı bozabilir. | 9 Aralık denetimi |
| Ölçüm hatası | Eski commit karşılaştırması yapılmadan kusuru son değişikliğe bağlama. Pip --python-version marker simülasyonu gerçek yorumlayıcıyla aynı değildir. Config anahtarı başka modülde okunabilir. | 9 Aralık yanlış alarm kaydı |
| Bağımlılıklar | Üst seviye pinler tam transitif lock değildir. Yerel Python 3.11 doktor uyarısı canlı Python 3.12 ortamının raporu değildir. | 9/10 Aralık kayıtları |
| Hafta sonu ürünü | Modülün deploy edilmesi scheduler/Telegram'a bağlı olduğu anlamına gelmez. İnsan onayı, canlı/replay paritesi, kalıcılık ve teslim kapıları ayrı. Web adayları bağımsız tarihsel kaynak doğrulaması değildir. | Hafta sonu ve 6 Aralık kayıtları |

## Canlıya çıkmadan açık kanıt kapıları

- Aynı commit için hedef Python 3.12 CI ve gerçek Render başarılı deploy doğrulaması.
- Tek mevcut servisin branch/build/start, health, shutdown, instance ve secret **varlığı** kontrolü; bu belgede secret değeri yok.
- Persistent mount/uzak kayıt tercihi ve gerçek restart/redeploy kurtarma deneyi.
- Üretim botu ile incelenen Supabase projesinin gerçekten eşleşmesi; ACL ve en az yetki kararı.
- Gerçek sağlayıcı/Telegram testi ancak ayrıca izinli; `/test` mesaj gönderebilir.
- Transitif lock kararı; keep-alive'ı uptime ölçümü sanmayan bağımsız gözlem.

Bu kapılar burada yeniden doğrulanmadı. Git geçmişindeki tarihli kayıtlarda geçen “bekliyor”, “push yok”,
“CI başarısız” veya “uygulanmadı” ifadeleri **o tarihe/sürüme** aittir. Sonraki
kayıt farklı olabilir; eski test sayıları toplanıp bugünkü kapsam diye sunulmaz.
Güncel yerel güvenlik/test sonucu [nitelendirme merkezindedir](../mimari/NITELENDIRME.md).

## Korunacak teknik ayrıntılar

<a id="kanit-ai-prompt-butce-2026-12-10"></a>

### Bütçe

Router system+user toplamını sağlayıcıdan önce denetler; limit hatası Gemini'ye
fallback gerekçesi olmaz. Wrapper son katmanda sessiz kırpmaz. Chat ön fit sınırı
8.744 UTF-16, son düzleştirilmiş toplam 9.000; en eski geçmiş önce elenir,
güncel tur korunur. Zorunlu blok sığmazsa hata, opsiyonel düşürme metadata ile
raporlanır. JSON/XML etiketleri de hesaba dahil; 9.000 birimi tokenla karıştırma.

<a id="kanit-deploy-denetimi-2026-12-09"></a>

### Prompt hatasından ders

KAP yalnız geç sıkıştırma aşamasında üretiliyordu; geniş bütçede bile yok
olabiliyordu. KAP gövdesi her aşamada üretilip aşamayla kısaltıldı. Bölüm düşerse
sistem yönergesindeki KAP kuralları da düşmeli (`kap_rules_included`);
`dropped_sections` kaybı görünür kılar. Tarihsel 56 derlemede 26 sert hata → 0,
en dar pay +35 birimdi; bugünkü sağlayıcı başarısı veya tüm girdiler için garanti değil.
Regresyon: `tests/test_deploy_prompt_budget_guard.py`; güncel sözleşme
[alarm metin standardında](../tasarim/ALARM_METIN_STANDARDI_2026-12-09.md).

### Operasyon uyarıları

- Kapanışta bir kayıt adımı hata verince diğer save/flush/heartbeat adımları
  atlanmamalı. Best-effort kapanış geçici diski kalıcı yapmaz.
- Genel web bağlamı ile normal AI yorumunun istemci/model yolları farklıdır;
  arama sonucu ve yayın tarihi bağımsız doğrulanmış tarihsel kanıt değildir.
- Webhook secret header geçişi, dış sağlayıcı erişimi ve restart nedeni tek
  logdan varsayılmaz. Gizli değerler logdan belgeye kopyalanmaz.
- Keep-alive cron geçmişi uptime ölçümü değildir; atlanan işler ve hedef/sürüm
  belirsizliği hesaba katılmalı. Eski heartbeat doğru deploy eşleşmeden arıza kanıtı değildir.

<a id="kanit-deploy-denetimi-2026-12-06"></a>
<a id="kanit-deploy-denetimi-2026-12-10"></a>
<a id="kanit-deploy-import-uctan-uca-2026-12-07"></a>
<a id="kanit-deploy-kontrol-2026-12-04"></a>
<a id="kanit-deploy-ve-proje-taramasi-2026-12-03"></a>
<a id="kanit-hafta-sonu-deploy-import-denetimi"></a>
<a id="kanit-render-log-2026-12-04"></a>

## Eski kayıtları bulmak

Özgün dokuz raporun birleşik tam metni Git `917510e` sürümündeki bu dosyadadır.
Daha eski ayrı dosyalar Git `f53a90d` sürümündedir. Örneğin:

```bash
git show 917510e:docs/denetim/DEPLOY_KARARLARI_VE_KANIT.md
```

Eski test sayıları, dal/PR kimlikleri, tamamlanmış talimatlar ve tekrar eden
inceleme anlatıları güncel belgeden çıkarıldı. Karar/uyarılar yukarıda korunur;
tarihsel ölçümün tamamı gerektiğinde Git'ten okunur. Yerel ek kopya
`var/refactor-backups/docs-lean-01/` uzak backup değildir.
