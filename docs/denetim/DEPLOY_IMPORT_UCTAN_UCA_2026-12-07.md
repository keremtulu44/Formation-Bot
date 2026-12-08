# Deploy ve kaynak bağlantı denetimi — 7 Aralık 2026

**Kapsam:** Render deploy zinciri (repo → GitHub Actions → Render build/start/health), bu çalışma dalının yayın durumu, Supabase persistence sınırı, yerel import grafiği ve depo içi doküman bağlantıları.

**Çalışma koşulu:** `arena/d075a68f-formation-bot`, HEAD `4d0ad13a8af8ce86c5fba7bc70f770000fd0ac13` ile `origin/main` aynı commit'te. Çalışma ağacında önceki turlardan kalan kullanıcı değişiklikleri ve yeni denetim araçları var; bunlara dokunulmadı/geri alınmadı. Commit, push, PR, Render deploy, Telegram mesajı veya Supabase yazımı yapılmadı.

## Kısa hüküm

- Kodda tanımlı CI → Render akışı kendi ana dalındaki **son bilinen CI koşusunda** yeşil. Bu, bugün çalışma ağacındaki değişikliklerin test edildiğini veya Render'a dağıtıldığını göstermez.
- `render.yaml` geçerli bir Blueprint önerisi: tek Python web servisi, ortak kurulum betiği, `python main.py`, `/health`, `checksPass`, 120 saniye shutdown süresi. Bu dosyanın mevcut Render Dashboard servisine uygulandığı **kanıtlanamıyor**.
- Son GitHub keep-alive koşusu başarıyla `GET /health` adımını çalıştırmış. Sağlık URL'si gizli repo ayarı olduğundan hedef servis/commit bağı kontrol edilemedi; workflow commit doğrulaması yapmıyor.
- Render Blueprint'te kalıcı disk tanımı yok; `DATA_DIR` tanımlanmıyor ve varsayılan geçici disk. `SUPABASE_DELIVERY_WRITES=0`; AI SQLite kuyruğu ve diğer yerel state'in restart/redeploy sonrası korunacağı garanti değil.
- Import grafiği ve doküman linkleri yeniden üretildi/kontrol edildi. 627 Python dosyası / 2.332 yerel import bağı; 634 yerel Markdown/HTML hedefi içinde 0 bozuk dosya bağlantısı. AST statik import grafiği çalışma zamanı çağrı grafiği değildir.
- İlk tam pytest koşusu sahte, dolu Telegram/Supabase ortam değerleriyle 3 env-bağımlı testte başarısız oldu. CI workflow'u testlerde bu değişkenleri boş string olarak kullanıyor; aynı CI env'si ve geçici data/log dizinleriyle son koşu **6.316 passed, 43 skipped, 0 failed** (18 dk 14 sn). Deploy odaklı hedefli regresyon ve ayrı hedef kümeleri de geçti.

## 1. Kaynak ve dağıtım kapıları

| Katman | Bulgu | Ne kanıtlanıyor / ne kanıtlanmıyor |
|---|---|---|
| Dal ve iş ağacı | Dal `arena/d075a68f-formation-bot`; HEAD, `origin/main` ile aynı base commit. Uncommitted değişiklikler mevcut. Bu dal için GitHub Actions run'ı ve açık PR listesi boş. | Mevcut yerel değişikliklerin GitHub'a gönderilmediğini ve mevcut bir deploy adayına dönüşmediğini gösterir. |
| CI | `main` üzerindeki `47682563139` run'ı (`4d0ad13…`, 6 Aralık 18:00:43Z) `success`. Adım metadata'sında kurulum, Ruff, import map, tam pytest, çevrimdışı doktor/grafik, zamanlama, formasyon scriptleri ve entrypoint `/health` smoke adımlarının tamamı başarılı. | Bu kesin commit'in GitHub CI kapısıdır; şu anki kirli çalışma ağacını kapsamaz. Render deploy'u değildir. |
| Keep-alive | `47859799003` (`4d0ad13…`, 7 Aralık 15:54:30Z) başarılı; `GET /health` adımı çalıştı ve başarılı bitti. | Workflow kodu yalnız HTTP 200 + JSON `status=ok` koşulunda başarılı çıkar. Ancak hedef commit'i kıyaslamaz; secret/variable içindeki URL ve hedef Render servisi burada görülemiyor. Log arşivi `results-receiver.actions.githubusercontent.com` isteğinde EOF döndürdü, step metadata'sı alınabildi. |
| PR / branch koruması | Bu dal için PR yok. GitHub branch-protection, Actions secrets ve Actions variables metadata uçları `403 Resource not accessible by integration` döndürdü. | Gerekli status check, review kuralı, deploy secret/health URL varlığı bu oturumdan doğrulanamıyor. Secret **değerleri** talep edilmedi ve okunmadı. |
| Manuel deploy hook | `.github/workflows/deploy.yml` yalnız `workflow_dispatch`, yalnız `refs/heads/main`; `RENDER_DEPLOY_HOOK` ister. Güncel sürüm GitHub API'den `ci.yml` başarı durumunu tam `github.sha` için kontrol eder, `main` SHA'sının aynı kaldığını doğrular ve ancak sonra hook'a POST atar. HTTP 200/201/202 yalnız isteğin kabulini sayar. | CI atlama riski workflow seviyesinde kapatıldı ve sahte GitHub API/Render yanıtlarıyla kabuk testleri eklendi. GitHub gerçek API izinleri ve Render deploy'u bu turda denenmedi. |
| Render canlı servis | Bu oturumda Dashboard servis ayarı, servis ID'si veya Render deploy event'i okunamadı. `render.yaml` opsiyonel Blueprint ve mevcut serviyi otomatik yönetmez. | Gerçekte aktif branch, build/start komutu, instance, auto-deploy, env değerleri, health commit'i ve deploy sonucu bilinmiyor. |

Normal yol: PR → `main` merge → `main` CI → mevcut Render servisinde `After CI Checks Pass` ayarlıysa build/start/deploy → Render Deploys'te başarı ve `/health` commit karşılaştırması. Manuel kurtarma workflow'u artık CI ve exact SHA kapısından geçmeden hook çağrısı yapmaz. Bu dalda merge/deploy yapılmadı.

## 2. Build, runtime ve sağlık uçları

- `.python-version` `3.12`; `scripts/install_deploy_dependencies.sh` sabit pip/setuptools kurar, `requirements-deploy.txt` kurar ve `pip check` yapar. `render.yaml` ve CI aynı build betiğini kullanır; live paket kaynağı `requirements.txt` değildir.
- `render.yaml` YAML parse edildi; duplicate key yok, tek servis var. Build `bash scripts/install_deploy_dependencies.sh`, start `python main.py`, `healthCheckPath=/health`, `autoDeployTrigger=checksPass`, `maxShutdownDelaySeconds=120`; plan `free`, region `frankfurt`.
- `.github/workflows/{ci,deploy,keepalive}.yml` duplicate-key denetimli YAML parser ile parse edildi; üçünde de job var. Workflow'ların son bilinen GitHub koşuları/step metadata'sı ayrıca yukarıda.
- CI, deploy ile aynı kurulum betiğinin ardından Ruff, tüm pytest, çevrimdışı doktor/grafik, bağımsız regresyonlar ve gerçek `main.py` entrypoint smoke testi çalıştırıyor. Smoke `BOT_HEALTH_SMOKE_ONLY=1` ile dış sağlayıcıları ve ana döngüyü kapatır; Yahoo, AI, Telegram/Supabase gerçek bağlantısını test etmez.
- `main.py` Render `PORT`'unu dinleyen health/webhook sunucusunu `main_loop` öncesinde başlatır; SIGTERM/SIGINT kapanışı ve servis stop adımları vardır. `/health` liveness/sürüm bilgisi verir ve normal durumda 200; `/ready` startup tamamlanana dek 503. Blueprint health check `/health` kullanıyor. Bu yüzden health 200 tek başına tarama, taze heartbeat, AI, Telegram veya Supabase sağlığı değildir; stale heartbeat'te 503 için ayrı `?strict=1` gerekir ve Render config bunu kullanmıyor.
- `/test` yalnız `TELEGRAM_TEST_KEY` kurulmuş ve doğru başlıkla çağrılmışsa gerçek Telegram mesajı gönderebilir. Bu auditte `/test`, webhook, `--send-test-message` veya gerçek dış servis gönderimi yapılmadı.
- Yerel `deploy_check.py --skip-network --grafik-test`: **93 OK / 11 uyarı / 0 hata**. Grafik kare üretildi (71,5 KB), fotoğraf gönderilmedi. Uyarılar beklenen boş yerel Telegram/AI/Supabase env'i, Python 3.11.2'de eski pip/setuptools/Soup Sieve ve local provider secret eksikliğidir; bu çıktı Render Environment raporu değildir. Yerel `pip check` temiz.
- CI'nin Build Command'i mevcut Render Dashboard'da eski kalmış olabilir; Blueprint apply olmadan ayar değişmez. İkinci Blueprint servisi yaratmak aynı Telegram botuyla çift çalışma riski taşır.

## 3. Kalıcılık, yedekler ve çalışma zamanı ayarları

- `render.yaml` içinde `disk`/mount tanımı yok; `DATA_DIR` env değeri de set edilmiyor. Kodun Render varsayılanı `/tmp/formation-bot-data` ve geçicidir. AI SQLite kuyruğu, JSON state, cooldown/tekrar state'i ve diğer yerel kayıtlar yeniden başlatma/redeploy/host değişiminde kaybolabilir.
- `SUPABASE_DELIVERY_WRITES=0` ve `SUPABASE_MARKET_COMMENTARY_WRITES=0`; bunlar Blueprint'te teslim ve piyasa yorum aynalarını kapatıyor. `NOT_UZAK_YAZMA=1` yalnız beklenti-notu aynasına izin verir; tüm runtime state'i kalıcılaştırmaz. `AI_ALARM_KUYRUK_DIZINI` secretsiz, kullanıcı tarafından girilecek bir ayar (`sync:false`), ancak persistent mount ile eşleştirilmiş olduğu doğrulanmadı.
- DB'nin sağlıklı olması Render deploy'un o DB'yi kullandığını göstermez. 7 Aralık Supabase salt-okunur kontrolünde DB/REST `ACTIVE_HEALTHY`; `bot_store` heartbeat'i hâlâ 30 Ekim, `ai_yorum_test` en yeni kayıt 27 Kasım. Bu proje ref'i ile çalışan Render deployment'ı eşleştiren kanıt yok. Eski heartbeat güncel arıza göstergesi sayılmaz.
- Önceki salt-okunur izin denetiminde Supabase `service_role` geniş ACL/RLS-bypass yetkisine sahipti. Dar uygulama yazıcı bayrakları DB rolünü daraltmaz. Bu turda veritabanı yetkisi değiştirilmedi.

## 4. Environment / blueprint paritesi

- `render.yaml`: **83 aktif env girdisi, 83 benzersiz**, yinelenen anahtar yok.
- `.env.example`: **150 aktif atama**; 83 Render anahtarının tamamı örnekte yer alıyor. Örnekte olup Render Blueprint'te bulunmayan anahtarlar local-only/opsiyonel ayarları ve Render tarafından enjekte edilen değerleri içeriyor; bu iki dosyanın bire bir eşit olması beklenmiyor.
- `render.yaml` AI, Telegram, Supabase ve webhook secret'larını `sync:false` ile kullanıcı tarafından sağlanan ayar olarak tutuyor. Bunların şu an Dashboard'da tanımlı olup olmadığına dair metadata izni alınamadı. Değerleri bu raporda yok.
- Blueprint'teki belirgin defaultlar: Stabil 4s alarm açık; yeni domain alarm satırı yok (kod varsayılanı kapalı); AI yorum/kuyruk açık; Telegram otomatik webhook açık; otomatik grafik kapalı; Supabase delivery yedeği kapalı. Bunlar Blueprint önerisinin değerleridir, **canlı env kanıtı değildir**.

## 5. Dosya ağacı, import ve link denetimi

- `python scripts/dosya_haritasi.py` sıfırdan üretildi; `--check` başarılı: **627 Python dosyası / 2.332 yönlü yerel import bağı**. CI'daki map check ana commit'te de yeşildi.
- Repo Markdown/HTML içinde kod blokları dışındaki **634 göreli yerel link hedefi** tarandı; **0 bozuk dosya hedefi**.
- AST tabanlı ek import hedef denetimi 627 dosyada **2.982 aday yerel import ifadesi** buldu; çözülmeyen yerel modül hedefi **0**. Bu statik analiz dynamic import, string tabanlı plugin, HTTP/service veya conditional runtime yolunu kanıtlamaz.
- Güçlü bağlı bileşen analizi statik kaynak ağında paket cepheleri çevresinde döngüler buldu: module-scope import modelinde **4 SCC / 31 dosya**; bütün AST importlarının katıldığı modelde **3 SCC / 53 dosya**. Özellikle `main.py` ↔ `bot` facade, `data`, `notifier` ve grafik paketleri statestore/monkeypatch uyumluluğu için geç bağlamayı kullanıyor. Bunlar otomatik hata değildir; gerçek `main.py` CI smoke ve yerel runtime testleri geçmiştir. Harita runtime çağrı grafiği değildir; bu paket cephelerini ileride refactor ederken import sırası regresyonu için ayrı kapı gerekir.
- Ruff `0.17.2`: **All checks passed**. Ruff bu denetimde `/tmp` altına geçici kuruldu; repo dependency dosyası değiştirilmedi.

## 6. Test sonucu ve sınırlar

- Deploy odaklı hedef: `pytest -q tests/test_deploy_workflows.py tests/test_render_runtime.py tests/test_deploy_check.py tests/test_deploy_bildirim_denetimi.py tests/test_deploy_restart_safety.py tests/test_deploy_shutdown.py tests/test_deploy_missed_digest.py tests/test_deploy_nightly_refresh.py` → **194 passed**.
- Alarm/prompt/event/tekrar/teslim odaklı ayrı hedef seti → **284 passed**. Test kümeleri örtüşebilir; sayılar toplanıp tek toplam yapılmamalı.
- İlk tam pytest koşusundaki üç başarısız test, test komutuna verilmiş sahte ve dolu Telegram/Supabase değişkenlerinden etkilendi. CI workflow'unun kullandığı gibi bu değerler boş string ve veri/log dizinleri geçici verildiğinde tam paket **6.316 passed, 43 skipped, 0 failed** (18 dk 14 sn). Bu yeni sonuç önceki timeout kaydının yerini alır.
- Manuel deploy CI/SHA koruması değişikliği ve ilgili env/deploy kontrolleri ayrıca **159 passed**; Telegram mesajı, webhook, Yahoo/backfill, weekend analysis, zaman dilimi ve zone scoring seçili kuyruğu **248 passed**, Telegram menü dosyası **52 passed**. Kümeler örtüşebilir; sayılar toplanıp tek toplam yapılmamalı.
- Local runtime Python **3.11.2**, Render/CI pin'i **3.12**. Yerel `pip check` temiz olsa da doctor bu yorumlayıcıda `pip 23.0.1`, `setuptools 66.1.1`, `soupsieve 2.10` uyarıları verdi. Üretim pinleriyle sürüm eşitliği GitHub CI'nin 3.12 başarılı run'ında görüldü; canlı Render build logu bu turda okunamadı.

## Önceliklendirilmiş sonraki kontrol listesi

1. Üretim commit'ini ana dala almadan önce bu çalışma ağacını CI'da çalıştır; branch protection ve required checks ayarını erişim sahibi Dashboard/GitHub rolüyle doğrula.
2. Render Dashboard'da **tek mevcut servis** için branch `main`, build/start, Python 3.12, `After CI Checks Pass`, health `/health`, shutdown 120s ve servis instance sayısını karşılaştır. Yeni Blueprint servisi oluşturma.
3. Deploy sonrası `Render Deploys: succeeded` + `/health.commit == beklenen SHA` + `/ready` 200'ü ayrı kanıtla. Keep-alive success bunu yapmaz.
4. `DATA_DIR`/AI kuyruk dizini için ya kalıcı disk mount'u ve restart/redeploy testi belirle ya da bekleyen iş/state kaybını açık operasyon kuralı yap. Supabase teslim yedeğini açma kararı öncesinde tek instance, ACL ve hedef başına durum doğrula.
5. Gerçek dış bağlantı testi gerekiyorsa yalnızca yetkili servis üzerinde planlı ve açıkça onaylanmış test anahtarıyla yap; `/test` mesaj gönderir. Bu rapor canlı deploy ya da Telegram testi değildir.
