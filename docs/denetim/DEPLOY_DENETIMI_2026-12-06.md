# Deploy zinciri denetimi — 6 Aralık 2026

> Bu belge tarihli bir gözlemdir, canlı servis için kesintisiz sağlık garantisi değildir.
> İlk denetimde çalışma dalı `arena/a89291d4-formation-bot`, taban commit `9eb5fa3ec2f4062b4afded70cb568c4013405144` idi. İlk denetim bittiğinde değişiklikler henüz commit/push edilmemiş ve deploy yapılmamıştı; sonraki GitHub/Render durumunu ayrıca doğrulayın.
>
> Yöntem: kaynak ve workflow incelemesi, yerel/sahte sağlayıcılı testler, GitHub Actions'ın salt okunur metadata'sı ve kullanıcının açtığı Supabase bağlantısıyla salt okunur proje/şema/izin kontrolleri. Denetim sırasında canlı Render ayarı, Supabase verisi veya yetkisi değiştirilmedi; gerçek Telegram/AI mesajı ya da deploy isteği gönderilmedi. Supabase sonuçları yalnız kontrol edilen proje içindir; Render'ın o projeye bağlı olduğu doğrulanmadı.

## Öncelikli sonuçlar

| Öncelik | Bulgu ve gerekli karar |
|---|---|
| **Dağıtım kapısı** | Taban commit'in [GitHub CI koşusu 47654707164](https://github.com/keremtulu44/Formation-Bot/actions/runs/47654707164) `pytest` adımında başarısızdı. Ham log erişimi TLS hatası verdiğinden hangi testin kırıldığı bilinmiyordu. İlk denetimde çalışma ağacı GitHub CI'da henüz sınanmamıştı; canlıya geçmeden ilgili yeni commit'in CI sonucunu ve Render deploy sonucunu ayrı doğrulayın. |
| **Veri/teslim sürekliliği** | Varsayılan Render `DATA_DIR` geçicidir. AI alarm kuyruğunun kabulü Telegram teslimi değildir; disk kaybında henüz gönderilmemiş işler/kartlar kaybolabilir. Ayrı bir yol yazmak, o yolun kalıcı bir mount üzerinde olduğunu kanıtlamaz. Tek örnek, kalıcı depolama ve restart/kurtarma ihtiyacını üretim ayarlarıyla doğrulayın. |
| **Belirsiz Telegram sonucu** | Normal formasyon DM teslim kuyruğu ağ/timeout sonucunu yeniden deneyebilir. İlk istek Telegram tarafından işlendi ama yanıtı kaybolduysa çift mesaj mümkündür. Bu, yerel regresyonla gösterilen bir olasılıktır; canlıda çift teslim gözlenmedi. Stabil/domain outbox'ları belirsiz sonucu, yerel kayıt korunursa, incelemeye alır. Kesin-bir-kez garantisi yoktur. |
| **Keep-alive** | Son 100 schedule başlangıcı (5 Kasım–6 Aralık 2026 UTC) arasında medyan **437 dk**, maksimum **1560,2 dk**; **99/99** aralık 15 dakikadan uzundu. Örneklemi tam kapsanan 31 gecenin **30**'unda 02:00–02:20 İstanbul penceresinde başlangıç yoktu. Örneklenen 12 GET adımının 8'i `success`, 4'ü `skipped` idi. Eski workflow sürümü ve hedef bilinmediğinden bu veriler gerçek kesinti/uptime ölçümü değildir; bağımsız izleme ve gerekirse farklı uyandırma mekanizması gerekir. |
| **Supabase rol yetkisi** | Kontrol edilen projede `service_role`, `bot_store` için `SELECT`, `INSERT`, `UPDATE` yanında **`DELETE` ve `TRUNCATE`** yetkisine sahip ve RLS'i atlayabiliyor. Koddaki dar yazıcı cepheleri veritabanı rolünü daraltmaz. Tablodaki bütün istemcileri ve erişim gereksinimlerini inceleyerek en az yetki politikasını değerlendirin; bu denetimde hiçbir `REVOKE` uygulanmadı. |

## Web modeli düzeltmesi — 6 Aralık 2026

- `/piyasa`, akşam zamanlayıcısı, `/haber` ve hafta sonu gölge yolu artık botta ayrı `EXA_API_KEY` okumaz. Web isteği `AI_WRAPPER_API_KEY` ile `POST /v1/chat/completions`, `model=web`, `stream=false` kullanır; anahtar Bearer başlığındadır. Bu, genel AI yorumunun `/v1/ask`/Gemini yedek zincirinden ayrıdır. Anahtarın chat endpoint'ine izinli olması ve ApiWrapper tarafında çalışan bir web sağlayıcısı bulunması gerekir.
- ApiWrapper deposunun `arena/1kasim-test` dalındaki [`7029f222`](https://github.com/keremtulu44/ApiWrapper/blob/7029f2225d1818bd257491a4c1068f14c94e3aa0/app/services/completion_service.py) kaynak incelemesinde, iç web araması bazı hatalarda boş bağlamla filoya devredilebiliyor; HTTP 200 ve `model=web` aramanın gerçekleştiğine kanıt değildir. İncelenen kaynak, canlı Render servisinin o commit'i kullandığını kanıtlamaz.
- Bot yanıtı web modelinden üretilen **doğrulanmamış adaylar** olarak işler. HTTPS/KAP alanı, parse edilebilen tarih aralığı ve atıf kimlikleri kontrol edilir; bu, URL'nin varlığını, içeriği veya gerçek yayın tarihini bağımsız doğrulamaz. Yeni rapor ve haftalık kaynak sunumunda bu sınır kullanıcıya gösterilir. Sorgu/model hatası veya aday yokluğunda yeni günlük rapor üretilmez; `/haber` yerel KAP ile ayrı devam edebilir.
- Chat uyumlu istek, hata, zaman aşımı, yönlendirme, sahte KAP alanı, kaynak/atıf etiketleri ve komut/zamanlayıcı akışları yerel sahte sağlayıcılarla sınandı. Web değişikliğinden sonra Python 3.11 hedefli regresyon **301 geçti**, tam pytest **6279 geçti / 43 atlandı**; Ruff ve import haritası (**618 dosya, 2320 bağ**) geçti. Çevrimdışı grafik doktoru **96 OK / 8 uyarı / 0 hata**, zamanlama **102/102**, dört bağımsız formasyon betiği başarılıydı. Gerçek entrypoint'in smoke kipinde `/health` 200, `/ready` 503, kapalı `/test` ve webhook 404 döndü; dış sağlayıcılar çalıştırılmadı.
- Dokuz günlük web isteği en çok dört eşzamanlı çalışır; 75 saniye istek başına okuma sessizliği sınırıdır, tüm iş için kesin duvar saati değildir. Render'ın kapanış süresi içinde bütün sorguların/sentezin biteceği veya tamamlanmamış raporun korunacağı garanti edilmez.
- **Gerçek ApiWrapper anahtarıyla istek yapılmadı**; canlı modelin JSON biçimine uyması, gerçek web araması, sağlayıcı kotaları, Render ayarı ve Telegram teslimi ayrıca doğrulanmalıdır. Yeni commit'in Python 3.12 GitHub CI sonucu ayrıca doğrulanmalıdır.

## 1. Kaynak → GitHub → Render

- [CI](../../.github/workflows/ci.yml) `main`/`arena/**` push'ları, PR'lar ve manuel çalıştırmada Python 3.12, deploy bağımlılıkları, Ruff, pytest, çevrimdışı doktor/grafik ve smoke kontrollerini çalıştırır. [Manuel deploy hook'u](../../.github/workflows/deploy.yml) yalnız `main` için elle çalışır ve CI kapısını atlayabilir; hook kabulü başarılı deploy değildir.
- [`.python-version`](../../.python-version) `3.12` der; [kurulum betiği](../../scripts/install_deploy_dependencies.sh) `requirements-deploy.txt` ve `pip check` kullanır. `requirements.txt` canlı kurulum değil, tarihsel araştırma manifestidir. Doğrudan pinler olsa da tüm geçişli bağımlılıklar kilitli değildir.
- 6 Aralık'taki ek PyPI duyuru taramasında Python **3.11.2** ortamının `soupsieve==2.10` bağımlılığı için **CVE-2026-126190, CVE-2026-126191 ve CVE-2026-126193** raporlandı. Üretim hedefi Python 3.12 için çözümlenen aday `soupsieve==4.1.4` bu duyurulardan etkilenmiyordu; simüle edilen 51 paketlik 3.12 kümesinde bilinen PyPI duyurusu bulunmadı. Bu bir canlı Render taraması veya bütün güvenlik açıklarının yokluğu kanıtı değildir.
- `requirements-deploy.txt` artık Python 3.11.5+ için `soupsieve==4.1.4` pinler; doktor 4.0.0 altına uyarı verir. Python 3.11.2 gibi eski yerel yorumlayıcılar 4.x'i kuramaz ve transitif 2.x kurabilir: güvenli deploy için Python 3.12 kullanın. Gerçek Render build'indeki sürümü ayrıca doğrulayın.
- [`render.yaml`](../../render.yaml) Blueprint önerisinde build `bash scripts/install_deploy_dependencies.sh`, start `python main.py`, health path `/health`, `checksPass` ve 120 sn shutdown sınırı bulunur. Bunlar mevcut Dashboard servisinin gerçekten aynı ayarlara sahip olduğunun kanıtı değildir. İkinci bir Blueprint servisi oluşturmak aynı token ile ikinci bot çalıştırabilir.
- 5 Aralık'taki `main` CI koşusu `47550354040` yeşildi; bu eski commit'in sonucu güncel çalışma ağacının veya Render deploy'unun kanıtı değildir. GitHub secrets/variables ve branch protection metadata'sına verilen izinler yetersizdi. Render Dashboard ve resmî Blueprint API doğrulaması erişim kapsamı dışında kaldı.

## 2. Başlangıç, health ve Telegram

- Gerçek `main.py` ile sahte dış sağlayıcılar kullanılan yerel entegrasyonda `/ready` başlangıç sırasında 503, başlangıç tamamlanınca 200 döndü; SIGTERM temiz süreç çıkışı sağladı. Gerçek sağlayıcılarla veya Render Dashboard'da bu sonuç doğrulanmadı.
- `/health` liveness için 200 dönebilir; Telegram teslimi, güncel tarama, veri sağlayıcıları ve Supabase yazımı için tek başına kanıt değildir. `/ready` başlangıç veya kapanış sırasında 503'tür. Heartbeat bilinmiyorsa veya eskiyse ilgili durum ayrıca incelenmelidir.
- Webhook kurulumundan polling'e dönülürken `deleteWebhook` başarısızlığı artık uyarılır. HTTP 409 hem ikinci dinleyiciden hem kayıtlı webhook'tan kaynaklanabilir; fallback'in çalışacağı garanti edilmez. Çoklu örnekler arasında lider kilidi yoktur.
- `deploy_check.py --url …` artık ortamda `TELEGRAM_TEST_KEY` bulunsa bile kendiliğinden `/test` çağırmaz. Bilinçli `--test-endpoint` kullanımı gerçek mesaj gönderir ve anahtarı ortamdan/`.env` dosyasından okur; eski `--test-key` uyumluluğu korunmuştur. Test anahtarlı istek yönlendirmeleri izlemez. `--send-test-message` de gerçek mesaj/fotoğraf gönderebilir. Varsayılan ağ kontrolleri ve çıktıları gerçek teslim garantisi değildir.

## 3. Supabase: 6 Aralık 2026 salt okunur gözlemi

Yaklaşık 15:16–15:21 UTC'deki kontrolde bağlı hesapta, repodaki örnek proje adresiyle eşleşen tek proje görüldü. Projenin `db` ve `rest` servisleri `ACTIVE_HEALTHY` döndü. 16:55 UTC'deki tekrar kontrolde de aynı servisler sağlıklı, `bot_store` satır sayısı ve son güncellemesi aşağıdaki gibi, incelenen rol yetkileri değişmemişti. 17:32 UTC'deki salt-okunur tekrar kontrolde `db`/`rest` sağlıklı, satır sayısı ve son güncelleme yine aynıydı; bu son kontrolde rol yetkileri yeniden sorgulanmadı. Render Environment'ın gerçekten bu projeyi ve hangi anahtarı kullandığı görülemedi.

- `public.bot_store` sütunları `store_key text NOT NULL`, `payload jsonb NOT NULL`, `updated_at timestamptz NOT NULL`; primary key `store_key`. RLS açık, policy sayısı 0; `anon` ve `authenticated` rollerinin tabloda SELECT/INSERT/UPDATE/DELETE/TRUNCATE yetkisi yok.
- `service_role` RLS bypass yetkisine ve tabloda SELECT/INSERT/UPDATE/DELETE/TRUNCATE dahil geniş doğrudan grant'lere sahip. Aynı beş yetki kontrol edilen dört `f2_*` tablosunda da mevcut. `weekend_decisions` için incelenen yetkilerden SELECT/INSERT var; UPDATE/DELETE/TRUNCATE yok. Bu altı tabloda RLS açık ve `anon`/`authenticated` SELECT yetkisi yok; diğer tablolar bu sorgunun kapsamı dışındadır.
- [`supabase_schema.sql`](../../supabase_schema.sql) içindeki SELECT/INSERT/UPDATE `GRANT` ifadesi önceden verilmiş daha geniş hakları kaldırmaz. Kodun `read_only` ve dar yazıcıları, ele geçirilen güçlü bir anahtarın veritabanı izinlerini sınırlamaz.
- Yalnız toplulaştırılmış metadata okundu: 135 satırın 135'i `formation-bot:` ön ekliydi; 1 teslim kaydı, bu önek altında 0 not aynası ve 0 piyasa yorumu kaydı vardı. Tablodaki en son `updated_at` **2026-10-30 13:59:54 UTC**; teslim satırındaki zaman **2026-10-30 12:44:00 UTC** idi. Payload veya anahtar değerleri okunmadı.
- Eski zaman damgası ya da boş not/yorum sayısı tek başına kesinti veya yazma arızası kanıtı değildir: ana store genel state'i salt okunur kullanır; not/yorum üretilmemiş veya kapalı olabilir, Render başka proje/prefix kullanabilir. Buna karşılık yakın tarihli yedek bekleniyorsa operatörün ilgili ayar ve izinleri doğrulaması gerekir. Eski uzak heartbeat canlılık kanıtı değildir.
- Ana store genel yeni durum yazmaz. Not aynası, uygun kimlik bilgileri ve varsayılan açık not ayarlarıyla yalnız `state:beklenti_notlari` yazmayı dener. Teslim ve piyasa yorumu yedekleri ayrı opt-in yazıcılardır. Connector'ın ayrıcalıklı SQL ile okuması, Render'daki API anahtarının okuma/yazma başarısını doğrulamaz.

## 4. Yapılan yerel düzeltmeler

- AI kuyruğunun `max_orphans=0` değerinde tamamen durması düzeltildi. Yavaş handoff sırasında süreç yaşadığı sürece SQLite sahiplik kilidi, işin `complete`/`ready`/`review` kaydı tamamlanana kadar korunur; eski işçi döngüsü çalışırken yeniden başlatma engellenir. Zorla veya normal süreç çıkışında daemon işi yine yarıda kalabilir.
- Kuyruk durum hatası ve durmuş teslim işçisi sağlık/durum raporuna yansır. Disk kalıcılığı yol adına bakılarak varsayılmaz (`gecici_disk=null`, `disk_kaliciligi=dogrulanmadi`). Kuyruk, fallback ve belirsiz DM davranışlarının açıklamaları gerçek garanti sınırlarına göre düzeltildi.
- Supabase doktorunun alternatif secret anahtarı, env önceliği, GET-only teşhis ve sır maskeleme davranışı düzeltildi; uygulamanın canlı yazma varsayılanları değiştirilmedi. `supabase_schema.sql` ve runbook'a rol yetkisi uyarısı eklendi; SQL izni veya canlı veritabanı değiştirilmedi.
- Kurulum doktorunun örtük `/test` gönderimi açık opt-in'e bağlandı ve test anahtarlı redirect kapatıldı. Grafik duman kontrolü benzersiz geçici dizin kullanır ve dosyayı temizler. Keep-alive job'u sabit `/tmp/health.json` yerine benzersiz, temizlenen dosya kullanır; eski gövde yeni yanıt yerine kabul edilmez.
- Grafik/RVOL ve ayar okuma regresyonları, `.env`/AI kuyruk dosyaları için ignore kuralları ve ilgili dokümantasyon güncellendi. Grafik matris testi de paylaşılan `/tmp` dosyası yerine pytest geçici dizinini kullanır.

## 5. Test kanıtları ve sınırları

| Kontrol | Sonuç / kapsam |
|---|---|
| Python 3.11 tam pytest | Web modeli değişikliği sonrasındaki güncel kodda **6279 geçti, 43 atlandı**; çıkış kodu 0 (12 dk 20 sn). Yerel/sahte dış sağlayıcılar kullanıldı; canlı servis kanıtı değildir. |
| Python 3.12 ilk tam pytest | Önceki snapshot'ta **6168 geçti, 43 atlandı, 5 başarısız**. Üçü ortak `/tmp/health.json`, biri ortak grafik PNG izni, biri izole kopyada Git `HEAD` olmaması nedeniyleydi. Dosya izolasyonu ve test kopyası düzeltildikten sonra ilgili **7 senaryo geçti**; bu sonuç eski tam koşuyu geriye dönük yeşil yapmaz. |
| Python 3.12 hedefli regresyon | Kuyruk, doktor, workflow, entrypoint, shutdown, Telegram ve Supabase testlerinden **382 geçti, 1 atlandı**; daha sonraki doktor/grafik değişiklikleri için ek güncel hedefli koşuda **187 geçti**. |
| Python 3.12 önceki tam pytest | Düşük yetkili, boş secret ortamındaki ve son Soup Sieve pinu/doktor uyarısından önceki kod snapshot'ında **6213 geçti, 43 atlandı**; çıkış kodu 0 (18 dk 25 sn). Sonraki commit'in CI sonucunu ayrıca doğrulayın. Bu sonuç canlı servis veya atlanan senaryolar için kanıt değildir. |
| Atlanan testlerin kapsamı | Aynı snapshot'ta `pytest -m skip -rs` ile 43 işaretli senaryo ayrıca listelendi: **22** seans/takvim sözleşmesi için PR-C, **21** durable outbox/domain bağlantısı için PR-B gerekçesiyle işaretli. Bunlar testlerdeki mevcut gerekçelerdir; atlanan davranışlar bu koşuda doğrulanmadı. |
| Python 3.12 kurulum ve doktor | Gerçek deploy kurulum betiği yerel wheel havuzuyla ve `pip check` ile tamamlandı. CI'nın çevrimdışı grafik doktoru: **97 OK, 7 uyarı, 0 hata**, 68 mumluk örnek kare ve çizilen Stabil direnç; fotoğraf gönderilmedi. Uyarılar/atlanmış canlı kontroller başarı kanıtı değildir. |
| Python 3.12 bağımsız CI betikleri | Zamanlama/ölü formasyon **102/102**; üçgen, kırılım, bayrak ve flama betiklerinin hepsi sıfır çıkış koduyla geçti. Bunlar sahte/yerel veri testidir. |
| Python 3.12 CI HTTP dumanı | Gerçek workflow kabuğu ve `main.py` ile `/health` ve `/health?ka=1` 200, smoke modunda `/ready` 503; kapalı `/test` ve `/webhook` 404. İlk curl başlangıçtan önce bağlantı kuramadı, workflow'un sonraki denemesi başarılı oldu. Smoke ana döngüyü ve dış sağlayıcıları çalıştırmaz. |
| Statik ve harita | Web değişikliği sonrasında `ruff check .`, `git diff --check` ve `scripts/dosya_haritasi.py --check` başarılı; harita 618 Python dosyası / 2320 yerel import bağı içerir. |

Python 3.12.16 deneyinde kullanılan üçüncü taraf runtime'ın npm arşiv bütünlüğü doğrulandı ama resmî CPython binary provenansı doğrulanmadı. Düşük yetkili kullanıcı, boş secret ortamı ve yerel wheel'ler kullanıldı; ağ namespace izolasyonu platformda izinli değildi. Bu ortam Render'ın gerçek build imajının aynısı olarak sunulmamalıdır.

## 6. Operatör için güvenli doğrulama sırası

1. Her yeni commit veya merge sonrası o commit'in GitHub CI sonucunu doğrulayın. İlk denetim kendiliğinden commit, push veya deploy yapmadı; sonraki durum GitHub'dan ayrıca kontrol edilmelidir.
2. Mevcut Render servisinde branch, Auto-Deploy/CI kapısı, root directory, Python, build/start, `/health` ve shutdown ayarlarını Dashboard üzerinden kontrol edin; ikinci bot servisi oluşturmayın.
3. Render Deploys/Events'te aynı commit'in başarılı deploy edildiğini, `/health` commit/branch alanlarını ve `/ready` 200 durumunu kontrol edin. `/health` 200'ü tek başına teslim olarak yorumlamayın.
4. Güvenli ortamda `python deploy_check.py --url https://<servis>.onrender.com` ile ağ/konfigürasyon kontrollerini inceleyin. Yalnız bilinçli gerçek test mesajı için `TELEGRAM_TEST_KEY` ortamda/`.env` içinde olacak şekilde `--test-endpoint` ekleyin; sırrı komut satırına, URL'ye veya sohbete yazmayın. Sonra yetkili Telegram DM'de `/durum` ve ilgili komut yolunu ayrıca deneyin.
5. Kalıcı disk/mount, kuyruk ve outbox kurtarmasını güvenli bir staging ortamında planlı restart ile sınayın; üretimde zorunlu veya habersiz restart yapmayın. Belirsiz DM yeniden deneme politikasını ve tek örnek kuralını operasyonel olarak kararlaştırın.
6. Supabase'te Render'ın kullandığı gerçek proje/prefix, rol izinleri, dar yazıcıların etkinliği ve beklenen yedek zamanlarını kontrol edin. Yetki değişikliği veya yazma testi ancak etkilenen istemciler ve geri dönüş planı gözden geçirildikten sonra yapılmalıdır.
7. Bağımsız uptime/readiness izleme ve alarmı kurun; GitHub schedule veya yeşil ama atlanmış keep-alive job'unu uptime kanıtı saymayın.

Ayrıntılı çalışma yolu ve rollback sınırları: [DEPLOYMENT_PATH.md](../kurulum/DEPLOYMENT_PATH.md), [RENDER_DEPLOY.md](../kurulum/RENDER_DEPLOY.md).
