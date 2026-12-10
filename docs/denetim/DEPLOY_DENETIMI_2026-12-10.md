# Deployment zinciri denetimi — 10 Aralık 2026

## Hüküm

Kod deposundaki deploy zinciri tutarlı; PR head üzerinde CI kapısı yeşil. Ancak
checkout'tan **bu değişikliklerin Render canlıya dağıtıldığını** çıkaramayız.
GitHub Actions CI ve keep-alive `/health` çağrısı doğrulandı; Render Dashboard
ayarları/commit SHA'sı ve sır yapılandırması bu oturumda doğrulanamadı. PR #71
merge öncesi, canlı deploy sonrası doğrulama ayrıca gereklidir.

| Kapı | Durum | Kanıt / sınır |
|---|---|---|
| Kaynak ağacı | ✅ PR CI kapısından geçti | Aktif dal `arena/38a9724a-formation-bot`; değişiklikler `49f1413` ve import haritası düzeltmesi `b06423a` olarak commit edildi; PR #71 açıldı. CI başarılı; merge bekliyor. Render deploy sonucu ayrıca doğrulanmalı. |
| CI | ✅ PR head üzerinde | PR #71 head `b06423aee00a017f576411b696f49750dc403f30`; CI run **48629429495** ve ikinci PR run **48629418398** tam başarı. 13 adım (Python 3.12 install, Ruff, import map, pytest, doctor, regression, HTTP smoke) yeşil. |
| Import haritası | ✅ Düzeltildi | İlk `python scripts/dosya_haritasi.py --check` eski HTML nedeniyle başarısızdı. Harita yeniden üretildi: **633 Python dosyası / 2.348 yerel import bağı**; tekrar `--check` başarılı. Bu kapı düzeltilmeden CI kırmızıya düşecekti. |
| Build sözleşmesi | ✅ Kodda eşleşiyor | `.python-version=3.12`; Render ve CI `bash scripts/install_deploy_dependencies.sh` kullanıyor; betik canlı requirements kurup `pip check` yapıyor. Yerel yorumlayıcı 3.11.2 olduğundan gerçek Render/CI Python 3.12 build'i bu oturumda yeniden koşulmadı. |
| Runtime/health | ✅ Yerel smoke | `python main.py` smoke testi CI'da `/health`, `/ready`, `/test` ve commit bilgisini kontrol ediyor. Bu oturumda CI'nin offline doctor/grafik adımları da tekrarlandı. Gerçek Render örneği değil. |
| Render ayarları | ⚠️ Kısmen doğrulandı | Blueprint Free/Frankfurt, `python main.py`, `/health`, `checksPass`, 120 sn shutdown öneriyor. GitHub keep-alive run **48478446825** (10 Ara 05:17Z) `GET /health` adımı başarılı; bu, o anda 200 + `status=ok` alındığını doğrular, deploy SHA/Render ayarını değil. Aktif servis ayarları ve canlı commit SHA'sı bilinmiyor. |
| Dış servis/mesaj | ⚠️ Sınırlı doğrulama | GitHub Actions üzerinden health ping geçti. Telegram mesajı, webhook update, Supabase yazımı, AI provider veya `/test` çağrısı yapılmadı. GitHub secret listesini ve branch protection ayarını okuma isteği API 403 ile reddedildi; secret değerlerine erişilmedi. |

## Zincir, başlangıçtan doğrulamaya

1. **Kaynak ve branch:** Normal yol feature branch → PR → `main`. CI workflow'u `main`/`arena/**` push, PR ve manuel dispatch'te çalışır. PR #71'in iki commit'i aktif dalda push'landı ve CI geçti; merge öncesi `main` hâlâ `a2c1c3f` tabanındadır.
2. **CI kapısı:** Ubuntu 24.04 / Python `.python-version` ile seçilir; ortak install script, Ruff, import-map check, tam pytest, offline grafik doktoru, bağımsız regresyonlar ve `main.py` health smoke çalışır. Workflow test ortamında Telegram/Supabase sırlarını boşaltıp geçici data/log klasörleri kullanır.
3. **Render build:** `render.yaml` build `bash scripts/install_deploy_dependencies.sh`, start `python main.py`, health path `/health`, auto-deploy trigger `checksPass` tanımlıyor. Bu yalnız Blueprint'tir; var olan Render servisine uygulanmış olduğu anlamına gelmez.
4. **Start/readiness:** Render `PORT` ile HTTP server ana tarama döngüsünden önce açılır. `/health` liveness ve commit/branch bilgisi verir; normal durumda 200. `/ready` startup tamamlanana kadar 503 döner. Dolayısıyla Render'ın `/health` kontrolünün yeşil olması ilk taramanın, provider erişiminin veya Telegram tesliminin tamamlandığını kanıtlamaz.
5. **Komut kanalı:** Render'da webhook otomatiği konfigüre edilmiş; polling/webhook seçimi başlangıçta yapılır. CI yalnız secret yokken endpoint'in kapalı olmasını smoke eder; Telegram `setWebhook` ve gerçek update cevabı bu oturumda sınanmadı.
6. **Keep-alive:** GitHub cron 5 dakikalık `/health` ping'i hedefler; schedule best-effort'tür, 60 gün repo etkinliği olmazsa schedule durabilir. Workflow, pencere dışında ping'i atlayabilir; yeşil job servis sağlığı demek değildir. Bağımsız uptime monitor veya ölçümlü denetim gerekir.
7. **Deploy sonrası:** GitHub CI başarısı → Render Deploys olayı → `/health.commit` beklenen SHA ile eşleşmesi → startup sonrası `/ready=200` → loglar ve yetkili Telegram komut/mesaj yolu ayrı ayrı kontrol edilmelidir. Bu adımlardan hiçbiri bu oturumda canlı servise uygulanmadı.

## Bulgu ve riskler

### P1 — Canlı deployment durumu bilinmiyor

GitHub Actions API erişimi bu denetimde çalıştı: main CI run **48483525966**
`a2c1c3fb3424b2c99afe5beb8a985584846ae231` için 10 Aralık 2026 05:57Z'de
başladı ve build/install, Ruff, import haritası, pytest, offline doktor, bağımsız
regresyonlar ve `/health` smoke dahil bütün adımlar `success` oldu. Keep-alive
run **48478446825** 05:17Z'de gerçek `/health` ping adımını başarıyla tamamladı.
Bunlar main tabanındaki son CI ve ping kanıtlarıdır. PR #71 için ayrıca CI
run'ları **48629429495** ve **48629418398**, head `b06423a` üzerinde tüm adımlarla
başarılıdır. Render Deploys'teki deploy SHA, Dashboard branch/`After CI Checks
Pass` ayarı veya `/ready` canlı sonucu ise doğrulanmış değildir. GitHub secret ve
branch-protection API sorguları integration için HTTP 403 verdi; secret adları/
değerleri deşifre edilmedi. Bu yüzden canlı ayarları ve Render commit'i hâlâ
bilinmiyor. `render.yaml` veya yeşil GitHub health ping'inden varsayım yapmak
hatalı olur.

**Kabul kapısı:** GitHub Actions'ta aynı `main` commit'inin CI sonucu ve Render
Deploys'te aynı commit için başarılı deploy görülmeli; `/health.commit` ve
startup sonrasında `/ready` ayrıca eşleşmeli.

### P1 — PR CI geçti; merge ve canlı deploy doğrulaması bekliyor

İlk PR CI denemeleri import haritası kontrolünde durdu: Python kaynaklarına
önceki uygulama değişiklikleri eklenmişti ancak üretilmiş `DOSYA_HARITASI.html`
aynı SHA'da güncel değildi. Harita `python scripts/dosya_haritasi.py` ile
633 Python dosyası / 2.350 import bağına yenilendi ve `--check` tekrar başarılı
oldu. Güncellenen PR head `b06423a` üzerinde CI'nin 13 adımının tamamı geçti.
PR #71 şu anda merge için hazırdır; bu, Render'ın deploy ettiği anlamına gelmez.
Merge sonrası canlı commit ve startup `/ready` ayrıca doğrulanmalıdır.

### P2 — Geçici disk nedeniyle restart/deploy'da bekleyen iş kaybı

Blueprint `Free` planda kalıcı disk/mount tanımlamıyor. Render varsayılanı
`DATA_DIR=/tmp/formation-bot-data`; AI SQLite kuyruğu etkin ve bekleyen AI işleri
henüz Telegram'a teslim edilmemiş olabilir. Restart, redeploy veya host değişimi
bu kuyruk/state'i silebilir. `AI_ALARM_KUYRUK_DIZINI` tanımlamak tek başına
kalıcılık sağlamaz; gerçek mount ve yeniden başlatma testi gerekir. Supabase dar
yazıcıları AI SQLite kuyruğunun yerine geçmez.

**Öneri:** Ya kalıcı disk ve aynı disk üzerindeki `DATA_DIR`/kuyruk diziniyle
restart/redeploy deneyi yapın ya da kuyruk kaybını kabul edilen operasyonel risk
olarak belgeleyip gözlemleyin.

### P2 — `/health` liveness; ready/provider/teslim kontrolü değil

Health server `/health`'i normalde 200 tutar. CI `/ready` davranışını ayrıca
sınar ama Render Blueprint'in healthCheckPath'i `/health`. Servis henüz hazır
değilken veya tarama/provider/Telegram sorunu yaşarken health check yeşil
kalabilir. Bu bilinçli liveness/readiness ayrımıdır, fakat operasyon paneli
olarak `/health` tek başına yeterli değildir.

**Öneri:** `/health` liveness, `/ready` startup durumu ve heartbeat/komut/teslim
alanları için ayrı alarm/monitor kullanın; Render health path'ini readiness'e
çevirmeden önce startup süresi ve Render'ın retry politikasını test edin.

### P2 — Requirements tam kilitli değil

`requirements-deploy.txt` doğrudan bağımlılıkları sürümle sabitliyor; çözümleyici
transitif paket ağacının tamamını hash'li lock dosyasıyla sabitlemiyor. Aynı
Python hedefinde yeni bir build, upstream transitif sürümleri farklı seçebilir.
Önceki 9 Aralık deploy denetimi bu riski ayrıca kaydetti; bu denetimde full lock
üretimi yapılmadı.

**Öneri:** Ayrı, tekrarlanabilir bir dependency-lock çalışmasıyla Python 3.12
hedefi için transitif pin/hash üretin ve Render/CI'da aynı lock'u kullanın.

### P2 — Manuel deploy hook exact-SHA garantisi vermiyor

`deploy.yml` yalnız `workflow_dispatch` ve `main` kabul ediyor; hook'tan önce
GitHub API'de tam `github.sha` için başarılı `ci.yml` arıyor ve `main` SHA'sını
karşılaştırıyor. Hook URL'ini loglamıyor, yalnız HTTP kodunu yazıyor. Ancak Render
hook'u bağlı branch'in en son commit'ini deploy eder; CI kontrolü ile POST
arasında `main` ilerlerse daha yeni, henüz CI doğrulaması tamamlanmamış commit
seçilebilir. Bu dar TOCTOU penceresi normal Dashboard `After CI Checks Pass`
yolunda bulunmaz; hook'u yalnız kurtarma için kullanın ve Deploys/health SHA'sını
kontrol edin.

### P3 — Local doctor uyarıları deploy ortamı bulgusu değil

CI ile aynı offline doctor/grafik adımları yerel çalıştırmada **94 OK, 10 uyarı,
0 hata** verdi; örnek grafik üretildi, Telegram fotoğrafı gönderilmedi. Uyarılar
beklenen boş Telegram/AI/Supabase credentials ile yerel `pip`/`setuptools` /
`soupsieve` sürümlerini içeriyor. Doktor local Python 3.11.2'yi okur; Render
Python 3.12 ortamını veya secret'ları doğrulamış sayılmaz.

## Denetimde yapılanlar ve tekrar komutları

- `python scripts/dosya_haritasi.py` ve `python scripts/dosya_haritasi.py --check`
  — 633 dosya / 2.350 import; check başarılı (PR'de güncel map).
- CI offline doktor ve grafik assertions — başarılı; 0 FAIL; 94 OK / 10 uyarı.
- Deployment hedef testleri (`test_deploy_workflows`, `test_render_runtime`,
  `test_deploy_check`, bildirim/restart/shutdown/missed digest/nightly/keepalive)
  — **204 passed**.
- PR head `b06423a` üzerinde GitHub CI: Python 3.12 kurulumundan başlayarak tüm
  13 ana adım, tam pytest, Ruff, import-map, offline doktor/grafik, bağımsız
  regresyonlar ve Render HTTP smoke — başarılı (**run 48629429495**, 15m 08s).
  Eşzamanlı ikinci PR run'ı da başarılı (**48629418398**).
- PR öncesi çalışma ağacındaki tam test taraması: **6.373 passed, 43 skipped,
  1 failed** (compact-context testi daha sıkı yeni bütçeye göre ayarlanmamıştı).
  Girdi, kompakt label farkını test edecek biçimde düzeltildi; ilgili test ve son
  prompt/chat regresyon paketi hedefli tekrarda geçti.
- `ruff check .`, `git diff --check`, Python compile checks — başarılı.
- Gerçek `/test`, webhook update, Telegram mesajı, Supabase yazımı, AI sağlayıcı
  çağrısı veya Render deploy'u **çalıştırılmadı**.

## Yayın öncesi kısa kontrol listesi

- [ ] Değişiklikleri aktif dalın CI'sına gönderin; `scripts/dosya_haritasi.py --check` CI'da yeşil olmalı.
- [ ] PR/merge sonrasında `main` CI run'ının aynı SHA için başarılı olduğunu görün.
- [ ] Mevcut tek Render servisini kontrol edin: branch `main`, Python 3.12, ortak build/start, `/health`, `After CI Checks Pass`, 120 sn shutdown.
- [ ] Kalıcı disk/kuyruk tercihini netleştirin; iki bot örneği/çift mesaj riskini önlemek için servis instance sayısını teyit edin.
- [ ] Render Deploys başarılı SHA'sını `/health.commit` ile eşleyin; startup sonrası `/ready=200`, heartbeat ve Telegram webhook/komut yolunu kontrol edin.
- [ ] Gerçek Telegram test mesajı gerekiyorsa yalnız yetkili ve açıkça onaylı `TELEGRAM_TEST_KEY` testi kullanın; bu denetimde gönderim yapılmadı.
