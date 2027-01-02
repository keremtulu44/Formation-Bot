# Üretim dağıtım yolu — kaynak, CI, Render, doğrulama

> ⚠️ **2 Ocak 2027 doğrulama notu — bu belgedeki "AI alarm SQLite kuyruğu" satırları kodda karşılığı olmayan tanımlardır.** `AI_ALARM_KUYRUK_AKTIF`, `AI_ALARM_KUYRUK_DIZINI`, `AI_ALARM_KUYRUK_BEKLEME_SN`, `AI_ALARM_KUYRUK_DERINLIK` değişkenleri ve `ai_alarm_kuyrugu.sqlite` artefaktı bu checkout'ta **hiçbir Python dosyasında geçmiyor** (kök dizin + `config.py` + `.env.example` taraması; `bot/ai_alarm_bridge.py`, `ai_prompt/alarm_queue.py`, `ai_prompt/alarm_validation.py` modülleri de git geçmişinde hiç yok). Kodda var olan tek şey: `notification_delivery.py::DeliveryOutbox.reserve/reserve_public` (`ai_kuyrukta=True` ayırma satırı), `notifier/api.py::_ai_kuyruguna_devredildi` (DM ertelenmesi) ve `bot/scan.py` sayacı (`ai_kuyruk_alinan`) — işi kuyruğa koyan worker yok. Bu yüzden buradaki kuyruk satırları **işletim kararı için kullanılmamalı**; davranışı değiştirmek isterseniz önce kodu doğrulayın. Ayrıntı: `docs/mimari/NITELENDIRME.md` → "Belgelenmiş ama kodda karşılığı olmayan özellikler".

> **Durum:** Yürürlükte — depo dağıtım zinciri 2026-12-10'da yeniden denetlendi.
> Bu belge repodaki yapılandırmanın ne yaptığını açıklar; Render Dashboard'daki
> mevcut servis ayarlarını veya canlı başarıyı kanıtlamaz. Son incelemede canlı
> deploy, Telegram/API isteği yapılmadı; GitHub Actions API yanıt vermedi.

## Kısa yol

```text
aktif dal → GitHub PR / CI → main → Render Auto-Deploy (After CI Checks Pass)
                                               ↓
Python 3.12 → ortak kurulum betiği → python main.py → /health ve /ready
                                               ↓
                               veri/analiz → Telegram teslimi
```

Normal üretim yolu **Render Dashboard'ın `main` branch'ine bağlı servisi ve
`After CI Checks Pass` ayarıdır**. `.github/workflows/deploy.yml` normal yol
olmaz; yalnız main'de elle tetiklenen kurtarma hook'udur. Hook'tan önce
workflow ilgili commit için başarılı CI koşusunu ve `main` SHA eşleşmesini
GitHub API'den doğrular. Küçük bir yarış penceresi tamamen kapalı değildir:
Render hook'u bağlı branch'in isteğin işlendiği andaki son commit'ini deploy edebilir.

## 1. Kaynak ve CI kapısı

- Geliştirme/inceleme dalı GitHub PR ile `main`'e alınır. Repo ve yerel test
  başarıları tek başına Render deploy'u başlatmaz.
- [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml), `main` ve
  `arena/**` push'larında, pull request'lerde ve manuel çalıştırmada devreye girer.
  `ubuntu-24.04` üzerinde Python sürümünü [`.python-version`](../../.python-version)
  dosyasından okur (**3.12**).
- Render ile ortak dependency adımı:
  `bash scripts/install_deploy_dependencies.sh` — `pip`/`setuptools` sabitlerini,
  `requirements-deploy.txt` paketlerini kurar ve `pip check` çalıştırır.
  `requirements.txt` geçmiş araştırma/replay manifestidir, deploy kaynağı değildir.
- CI, `ruff check .`, `python -m pytest -q`, zamanlama regresyonu, bağımsız
  formasyon regresyon scriptleri, çevrimdışı kurulum/grafik doktoru ve gerçek
  entrypoint üzerinden `/health`, `/ready`, `/test` smoke kontrolünü yürütür.
  Smoke test `BOT_HEALTH_SMOKE_ONLY=1` ile ana döngüyü ve dış servis çağrılarını
  kapatır; ürünün Yahoo, ApiWrapper/AI veya Telegram ile canlı çalıştığını kanıtlamaz.
- CI yeşili, yalnız o commit'in tanımlı yerel/test kapılarını geçtiğini gösterir.
  Render deploy'un başladığı veya tamamlandığı ayrı bir gözlemdir.

## 2. Render servisi ve build/start sözleşmesi

Kaynak dosya [`render.yaml`](../../render.yaml) bir **Blueprint önerisidir**.
Mevcut Dashboard servisine otomatik uygulanmaz. Dashboard'da aynı bot için yeni
Blueprint servisi oluşturarak ikinci örnek/çift Telegram teslimi yaratmayın.
Mevcut servisin ayarlarını ayrıca doğrulayın:

| Render ayarı | Beklenen |
|---|---|
| Root Directory | repo kökü |
| Branch | `main` |
| Auto-Deploy | **After CI Checks Pass** (`checksPass`) |
| Python | repodaki `.python-version` → 3.12 |
| Build Command | `bash scripts/install_deploy_dependencies.sh` |
| Start Command | `python main.py` |
| Health Check Path | `/health` |
| Shutdown grace | Blueprint'te 120 sn; Dashboard'da ayrıca doğrulanmalı |

`main.py` giriş alias'ını ve sinyal handler'larını kurar, Render `PORT` varsa
HTTP sağlık/webhook sunucusunu **ana tarama döngüsünden önce** başlatır, ardından
`bot.app` içindeki `main_loop`'a geçer. Böylece ilk Yahoo/cache yüklemesi sürerken
Render liveness yanıtı gelebilir.

- `GET /health`: liveness/sürüm ve canlılık alanları; health handler normalde
  200 döndürür. `commit`/`branch` Render'ın gördüğü sürümü teşhis eder.
- `GET /ready`: ilk başlangıç tamamlanana kadar veya kapanışta 503; hazır olunca
  200. CI smoke-only modunda 503 **beklenen** sonuçtur.
- `/health` 200 olması taramanın başarılı olduğunu, ApiWrapper/AI anahtarının geçerli
  olduğunu ya da Telegram mesajının teslim edildiğini tek başına kanıtlamaz.
  `deploy_check.py --url https://<servis>.onrender.com` ve Telegram durum/teslim
  gözlemleri ayrı yapılır.

## 3. Environment ve secret sınırı

### Temel çalışma

- `TELEGRAM_BOT_TOKEN` secret'tır. En az bir teslim hedefi gerekir:
  `TELEGRAM_CHAT_ID` (DM) veya `TELEGRAM_GROUP_ID` / `TELEGRAM_CHANNEL_ID`
  (public). Webhook için Render `PORT`/`RENDER_EXTERNAL_URL`'i sağlar;
  sabit `TELEGRAM_WEBHOOK_SECRET` opsiyoneldir.
- `AI_WRAPPER_API_KEY` yalnız sunucu environment'ında tutulur ve ApiWrapper'a
  `Authorization: Bearer` başlığında gider. Production base URL sabittir:
  `https://apiwrapper.onrender.com`; wrapper URL'si, anahtarı veya provider
  hesapları Telegram/URL/log/client'a taşınmaz. Gemini yedekleri isteğe bağlıdır.
  `AI_WRAPPER_MODEL` genel sohbet varsayılanıdır; `/v1/ask` modunda teknik analiz
  `AI_TECHNICAL_TASK_MODEL`, piyasa sentezi `AI_MARKET_TASK_MODEL` kullanır
  (ikisinin varsayılanı `deep`). `deploy_check.py` bu ayarları doğrular.
- Günlük/haftalık piyasa yorumu için `MARKET_COMMENTARY_ENABLED` varsayılanı `1`,
  saat `20:20` TSİ'dir. `/piyasa`, `/haber` ve gölge haber yolu aynı
  `AI_WRAPPER_API_KEY` ile ApiWrapper `POST /v1/chat/completions`, `model=web`,
  `stream=false` kullanır. Anahtar chat erişimli olmalı; Bot Render servisinde
  ayrı `EXA_API_KEY` gerekmez. Arama sağlayıcısı ayarları ApiWrapper tarafındadır.
  Web hatası/boş aday yeni günlük raporu durdurur. Model çıktısındaki URL, içerik,
  yayın zamanı veya aramanın gerçekleşmesi bağımsız doğrulanmış değildir.
- `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` eski uzak veriyi okumak için
  opsiyoneldir; servis anahtarı secret'tır (`SUPABASE_SECRET_KEY` de desteklenir).
  Ana store yeni genel durum yazmaz. `NOT_AKTIF=1` ve `NOT_UZAK_YAZMA=1`
  varsayılanları, uygun kimlik bilgileri varsa yalnız `state:beklenti_notlari`
  için dar bir yazıcı kurar. `SUPABASE_DELIVERY_WRITES=1` yalnız
  `state:notification_delivery`, `SUPABASE_MARKET_COMMENTARY_WRITES=1` yalnız
  `state:market_commentary:*` için ayrı opt-in yazıcılardır. Bu kısıtlar
  **uygulama katmanındadır**, veritabanı rolünün yetkilerini daraltmaz:
  `service_role` RLS'i atlayabilir ve mevcut ACL'lerde daha geniş yetkilere sahip
  olabilir. `supabase_schema.sql` içindeki GRANT, eski fazla hakları kaldırmaz.
  Ayarların varlığı, tablo izinleri veya yazma başarısının kanıtı değildir;
  erişimi ve olası yetki daraltmayı diğer istemcilerle birlikte gözden geçirin.

Environment örneği ve kodla karşılaştırma: [`.env.example`](../../.env.example),
[`config.py`](../../config.py), [`deploy_check.py`](../../deploy_check.py) ve
[AI/API rehberi](AI_API_ENV_REHBERI.md). Anahtarları Git'e, sohbet mesajına,
komut satırı URL'sine veya loga kopyalamayın.

## 4. İsteğe bağlı manuel hook ve keep-alive

- [`.github/workflows/deploy.yml`](../../.github/workflows/deploy.yml) yalnız
  `workflow_dispatch` ile çalışır, `main` dışındaki ref'i reddeder ve
  `RENDER_DEPLOY_HOOK` Actions secret'ını ister. Hook'un HTTP 200/201/202 yanıtı
  **deploy talebinin kabulü** demektir, deploy başarısı değil; Render Deploys ve
  `/health` içindeki commit'i ayrıca kontrol edin. Workflow exact `github.sha`
  için CI başarısı arar ve isteğin hemen öncesinde `main` SHA'sını karşılaştırır;
  yine de hook bağlı branch'in son commit'ini deploy ettiğinden dar bir yarış
  penceresi kalır. Yalnız bilinçli kurtarma/operasyon adımı olarak kullanın.
- [`.github/workflows/keepalive.yml`](../../.github/workflows/keepalive.yml)
  `/health`'e en iyi çaba ping'i hedefler. GitHub cron garantili değildir; Render
  Free uyku/cold-start, cron boşluğu veya 60 günlük workflow durması mümkündür.
  Yeşil ama pencere dışında atlanmış bir job servis sağlığı ya da kesintisiz uptime
  kanıtı değildir.

## 5. Yerel preflight ve deploy sonrası doğrulama

### Yerel/CI ile aynı kapılar

```bash
bash scripts/install_deploy_dependencies.sh
ruff check .
python -m pytest -q            # xdist kuruluysa (requirements-dev): -n auto
python tests/regresyon/tarama_zamani.py
python deploy_check.py --skip-network
python scripts/diagnostics/ai_e2e_deploy_audit.py
```

AI denetim scripti yerel/mocked sözleşmeyi doğrular; canlı ApiWrapper
kimlik doğrulaması değildir. Bu betikler yerel çalışma ağacını sınar; Render'a
deploy etmez.

### Canlı deploy gözlemi

1. GitHub Actions'ta ilgili CI commit'inin yeşil olduğunu doğrulayın.
2. Render Dashboard → **Events/Deploys**: aynı `main` commit'i için build ve
   deploy'un başarılı olduğunu doğrulayın.
3. `GET https://<servis>.onrender.com/health` içindeki `commit`/`branch` alanını
   beklenen deploy commit'iyle eşleştirin; startup tamamlandıktan sonra `/ready`
   için HTTP 200 bekleyin.
4. `python deploy_check.py --url https://<servis>.onrender.com` ile dışarıdan
   health/commit ve yapılandırılmış servis kontrollerini çalıştırın. Bu varsayılan
   kontrolde test anahtarı ortamda bulunsa da `/test` çağrılmaz; uyarılar ve
   atlanan kontroller gerçek Telegram teslimini tek başına ispatlamaz. Bilerek
   gerçek test mesajı istenirse ortamda/.env'de `TELEGRAM_TEST_KEY` ile ayrıca
   `--test-endpoint` kullanılabilir; sırrı komut satırına yazmayın.
5. Render loglarında startup hatası/worker hatası olmadığına bakın. Sonra özel
   Telegram DM'de `/durum` ve uygun durumda `/piyasa` ile ürün yolunu ayrıca
   kontrol edin. ApiWrapper ve Telegram gerçek istekleri ancak bu açık canlı
   kontrol sırasında gerçekleşir; çıktıdaki web adaylarını ayrıca doğrulayın.

## 6. Kalıcılık ve rollback sınırı

Render'daki varsayılan `DATA_DIR` (`/tmp/formation-bot-data`) geçicidir; yeniden
başlatma/redeploy sonrasında yerel raporlar, KAP arşivi, teslim/outbox durumu veya
cache kaybolabilir. Bekleyen AI işi kabul edildiğinde kart **henüz gönderilmemiş**
olabilir; geçici disk silinirse hem iş hem gönderilmemiş kart kaybolabilir. Dar
DM teslim yedeği AI SQLite kuyruğunu veya public/diğer yerel kuyrukları yedeklemez.
Blueprint tek başına kalıcı disk bağlamaz. İhtiyaç varsa uygun disk/mount ile hem
`DATA_DIR` hem ayrı ayarlanmışsa `AI_ALARM_KUYRUK_DIZINI` doğrulanmalıdır. Bir yol
belirlemek, o yolun kalıcı olduğunu kanıtlamaz. Yalnız belgelenen Supabase dar
aynalara güvenilebilir; genel state yazımı açılmış sayılmaz ve her aynanın yazma
başarısı ayrıca doğrulanmalıdır.

**Teslim/yeniden deneme sınırı:** AI işinin `complete` olması, sonucun teslim
katmanına aktarıldığını gösterir; Telegram mesajı ulaştı demek değildir. Özel
Stabil/domain outbox'ları belirsiz sonucu yerel dosya korunursa incelemeye alır.
Normal formasyon DM teslim kuyruğu ise timeout gibi belirsiz hatalarda yeniden
deneyebilir; Telegram ilk isteği işlemişse çift mesaj mümkündür. Politikayı
operasyon gereksinimine göre ayrıca değerlendirin; kesin-bir-kez garantisi yoktur.
Kapanışta işçi en çok 5 saniye beklenir; devam eden teslimin depo kilidi süreç
yaşadığı sürece tutulur, ama süreç normal çıkarsa veya zorla durdurulursa daemon
iş de yarıda kalabilir. Bu süre Render'ın kapanış sınırını veya kalıcı diski
kanıtlamaz.

Sorun halinde önce Render **Deploys/Events** ve `/health` commit alanını kontrol
edin. Gerekirse Dashboard'dan önceki bilinen iyi commit/deploy'a geri dönüp aynı
`/health`, `/ready` ve ürün kontrollerini tekrarlayın. Manuel hook'u çalıştırmak
rollback değildir; bağlı branch'in son commit'ini yeniden deploy edebilir.

## Kaynak dosyalar

- Render: [`render.yaml`](../../render.yaml), [`.python-version`](../../.python-version),
  [`requirements-deploy.txt`](../../requirements-deploy.txt),
  [`scripts/install_deploy_dependencies.sh`](../../scripts/install_deploy_dependencies.sh),
  [`main.py`](../../main.py), [`health_server.py`](../../health_server.py)
- GitHub: [`ci.yml`](../../.github/workflows/ci.yml),
  [`deploy.yml`](../../.github/workflows/deploy.yml),
  [`keepalive.yml`](../../.github/workflows/keepalive.yml)
- Ops/runbook ayrıntıları: [RENDER_DEPLOY.md](RENDER_DEPLOY.md),
  [AI/API ortam rehberi](AI_API_ENV_REHBERI.md)
