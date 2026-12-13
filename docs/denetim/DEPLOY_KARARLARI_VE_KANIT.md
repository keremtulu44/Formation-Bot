# Deploy: kararlar, dersler ve tarihli kanıtlar

**Birleştirme: 12 Aralık 2026.** Bu belge güncel canlı servis sağlığı raporu değildir.
Önce aşağıdaki kararları okuyun. Eski koşu sayıları, dal/PR/CI bilgileri ve o gün
uygulanan yamalar gerektiğinde kapalı tarihsel eklerden sorgulanır. Dokuz ayrı
raporun yerine tek giriş vardır; yeni dış servis sorgusu veya deploy yapılmadı.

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

Bu kapılar burada yeniden doğrulanmadı. Tarihli eklerdeki “bekliyor”, “push yok”,
“CI başarısız” veya “uygulanmadı” ifadeleri **o tarihe/sürüme** aittir. Sonraki
kayıt farklı olabilir; eski test sayıları toplanıp bugünkü kapsam diye sunulmaz.
Güncel yerel güvenlik/test sonucu [nitelendirme merkezindedir](../mimari/NITELENDIRME.md).

## Tarihsel kanıt ekleri

Özgün metinler aşağıda korunur; günlük okuma için gerekli değildir. Bu ekler
sırf tarihli olduğu için silinemeyen ölçümleri, karar gerekçelerini ve bilinmeyenleri
taşır. Birleştirme sırasında metin içi bağlantılar yeni hedeflere yönlendirilir;
özgün byte sürümleri Git `f53a90d` ve yerel `var/refactor-backups/docs-final-01/` içindedir.

<a id="kanit-ai-prompt-butce-2026-12-10"></a>

<details>
<summary>AI_PROMPT_BUTCE_2026-12-10.md — tarihsel tam kayıt</summary>

# AI prompt karakter bütçesi denetimi — 10 Aralık 2026

## Karar

Uygulamadaki genel AI girdi tavanı **9.000 UTF-16 kod birimi** olarak sabitlendi. Bu, istenen 10.000 karakter mutlak üst sınırının altında 1.000 birim emniyet payı bırakır. Sayı Python `len()` karakteri veya model tokenı değildir: emoji ve diğer astral Unicode karakterleri iki UTF-16 birimi olarak ölçülür. Sistem talimatı ile kullanıcı içeriği aynı toplama dahildir.

| Yol / bütçe profili | Üst sınır | Taşma davranışı |
|---|---:|---|
| API standardı ve extended prompt paketi | 9.000 UTF-16 | Yapılandırılmış bölümler aşamalı sıkıştırılır; opsiyonel bağlam raporlanarak çıkarılır; zorunlu veri sığmazsa hata |
| Router `ask` ve tüm router sağlayıcı/fallback zinciri | 9.000 UTF-16 toplam | İlk sağlayıcıya gitmeden reddedilir; Gemini fallback'iyle tekrar gönderilmez |
| ApiWrapper `/v1/ask` son savunma hattı | 9.000 UTF-16 toplam | Kırpma yok; taşma istisnası |
| Chat mesajları | 9.000 UTF-16; router düzleştirmesi için ön fit 8.744 | Eski geçmiş önce elenir, gerekirse büyük gövdeler head/tail biçiminde kısaltılır; düzleştirilmiş toplam ayrıca doğrulanır |
| Canlı alarm API profili | 7.500 UTF-16 toplam | Genel sınıra göre daha sıkı; yapılandırılmış prompt derleyicisi sığdırır, sığmazsa güvenli alarm yedeği |
| Kompakt prompt / yapıştırma profili | 4.500 UTF-16 | Sığmazsa sessiz kesme olmadan hata |
| Yerel/offline `render_prompt` çıktısı | 9.000 UTF-16 | Sessiz kesme olmadan hata |

`market_commentary` günlük/haftalık ve `/haber`, not yorumu, hafta sonu analizi gibi ek `router.ask` çağrıları da aynı router giriş kontrolünden geçer. Promptun JSON/XML etiketleri ve system talimatı hesaplamaya dahildir; sağlayıcıya göre farklı limit veya sayım birimi kullanılmaz. Yanıt/output token kotası bu girdi karakter bütçesinden ayrı kalır.

## Güvenli davranış ve sınırlar

- Genel router, sağlayıcı denemelerine başlamadan önce system + user toplamını doğrular. Dolayısıyla limit hatası başka bir sağlayıcıya fallback olarak tekrar gönderilmez.
- ApiWrapper'ın önceki son-katman kırpması kaldırıldı; sistem yönergesi ya da kullanıcı içeriği ortadan sessizce kesilemez.
- Sohbet geçmişi en eski bağlamdan başlayarak sıkıştırılır; güncel tur korunur ve son birleşik metin ayrıca UTF-16 tavanına göre doğrulanır.
- API prompt derleyicisi zorunlu blokları kesmek yerine aşamalı sıkıştırma ve opsiyonel bölümü düşürme uygular. Temel içerik hâlâ sığmıyorsa çağrı yapılmaz.
- Arama istemcisi, KAP/web sorgusu ya da dış kaynaktan gelen çok büyük içerik router kontrolünü aşamaz; geçersiz girdi kullanıcıya gönderilmeden reddedilir.

## Değiştirilen uygulama / regresyon kapsamı

- `ai_prompt/budget.py`: extended toplam tavanı 13.500'den 9.000'e çekildi; özel user allowance toplam tavanı artıramaz.
- `ai_prompt/client.py`: global sabit, router ve wrapper fail-closed doğrulaması, UTF-16 tabanlı chat limiti.
- `ai_prompt/builder.py`: yerel tam prompt tavanı 120.000'den 9.000 UTF-16 birime indirildi.
- `tests/test_ai_prompt_budget.py`, `tests/test_ai_chat.py`, `tests/test_ai_client.py`, `tests/test_deploy_prompt_budget_guard.py`: toplam sınır, emoji sayımı, güncel tur korunması, aşımda sağlayıcı çağrısının engellenmesi ve sessiz kırpmanın olmaması.

## Doğrulama durumu

- İlgili prompt/chat/bütçe/fallback regresyonları ve güncellenen compaction testi: **78 geçti**.
- Haber, piyasa yorumu ve not yolları: **62 geçti**; hafta sonu/prompt builder: **65 geçti**.
- Ruff, `compileall` ve `git diff --check`: başarılı.
- Tam test taramasında **6.373 geçti, 43 atlandı, 1 başarısız** oldu. Tek başarısızlık, daha sıkı yeni bütçede iki prompt sürümünün aynı sıkıştırma aşamasına gelmesini hesaba katmayan compact-label regresyonuydu. Test girdisi gerçek kullanımda farklılaştırıcı kompakt bağlamı sınayacak biçimde güncellendi ve ilgili test hedefli tekrarında geçti; tam test taraması güncellemeden sonra baştan çalıştırılmadı.

Bu denetim uygulama kodu ve test kapsamıdır; üretim sağlayıcısı çağrısı, deploy veya gerçek Telegram mesajı gönderimi yapılmamıştır.


Özgün SHA256: `bddf1d0e0a756535b5e431c4be28f7277829e9bf3b93b9a3326acc94c5fe3035`

</details>

<a id="kanit-deploy-denetimi-2026-12-06"></a>

<details>
<summary>DEPLOY_DENETIMI_2026-12-06.md — tarihsel tam kayıt</summary>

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


Özgün SHA256: `89edb20fb40a65626a6b87518d36b08ca8f969ecbee6bc3c1a3c26ab6d2868bb`

</details>

<a id="kanit-deploy-denetimi-2026-12-09"></a>

<details>
<summary>DEPLOY_DENETIMI_2026-12-09.md — tarihsel tam kayıt</summary>

# Deploy denetimi — uçtan uca (2026-12-09)

> **Kapsam:** repo → GitHub Actions (`ci`/`deploy`/`keepalive`) → Render build
> (`scripts/install_deploy_dependencies.sh`, `requirements-deploy.txt`,
> `.python-version`) → start (`python main.py`) → `/health` & `/ready` →
> webhook/polling → SIGTERM kapanışı (`maxShutdownDelaySeconds: 120`) →
> env değişken sözleşmesi (`render.yaml` ↔ çalışan kod).
>
> **Yöntem:** Her iddia ya kod okumasıyla ya da **çalıştırılan bir ölçümle**
> doğrulandı. Yerel sandbox Python 3.11.2'dir; 3.12'ye özgü iddialar tekerlek
> indirme testiyle (`--python-version 3.12 --abi cp312`) kanıtlandı. Canlı
> Render servisine istek atılmadı, canlı Telegram/ApiWrapper çağrısı yapılmadı.

---

## Özet

Modelin alarm yorumunu üretme zincirinde **üretimi doğrudan etkileyen bir kusur
bulundu ve düzeltildi**: ApiWrapper'ın 7.500 karakterlik giriş tavanı ile
`API_STANDARD_BUDGET`in 9.000 birimlik toplam sınırı uyumsuzdu. Gerçek KAP
bildirimi olan sembollerde prompt derlemesi **sert hata** veriyordu; hata
`enrich_alarm_with_ai` içinde yakalanıp düz kart yedeğine düşüyordu — yani AI
yorumu **tamamen kayboluyordu**, üstelik bunu kullanıcıya söyleyen bir sinyal
yoktu. Ölçülen hata oranı, gerçekçi bir KAP gövdesiyle **28 sembol × 2 yol = 56
derlemenin 26'sı (%46)**.

Build/deploy hattının kalanı denetimde **sağlam** çıktı (aşağıda kanıtlarla).

| Alan | Durum |
|---|---|
| ApiWrapper 7.500 tavanı ↔ prompt bütçesi | ❌ **kusur bulundu → düzeltildi** |
| KAP bloğu düşünce sistem yönergesi tutarlılığı | ❌ **kusur → düzeltildi** |
| KAP alıntısının kelime ortasında kesilmesi | ❌ **kusur → düzeltildi** |
| `format_kap_for_prompt` hedef sınır aşımı | ❌ **kusur → düzeltildi** |
| İstemci kesme korumasının `len()` yerine UTF-16 sayması | ❌ **sertleştirildi** |
| Bağımlılık ağacının pinsizliği | ⚠️ **risk — öneri** |
| Python 3.12 tekerlek bulunabilirliği | ✅ 49/49 tekerlek, 0 derleme |
| CI ↔ Render build paritesi | ✅ aynı betik, aynı sürüm dosyası |
| Gerçek giriş noktası `/health`, `/ready`, SIGTERM | ✅ 200/503/2 sn |
| env sözleşmesi (`render.yaml` ↔ kod) | ✅ 81/81 anahtar okunuyor |
| `deploy_check.py` (çevrimdışı + grafik) | ✅ 94 OK, 10 uyarı, 0 hata |
| Deploy test paketi | ✅ 267 passed |

Tam test sonrası: hedefli AI/KAP paketi **225 passed**, deploy paketi **267
passed**, yeni regresyon dosyası **12 passed**.

---

## 1. Birincil kusur: prompt bütçesi ApiWrapper tavanını aşıyor

### 1.1 Kök neden

İki ayrı tavan aynı anda yürürlükte:

| Katman | Tavan | Kaynak |
|---|---|---|
| Prompt bütçesi (varsayılan) | **9.000** birim | `ai_prompt/budget.py:56` |
| Wrapper bütçesi (canlı yol) | **7.500** birim | `ai_prompt/service.py:645` |
| ApiWrapper istek tavanı | **7.500** karakter | `ai_prompt/client.py:46` |
| Sistem yönergesi hedefi (v3) | 4.600 / sert **5.200** | `ai_prompt/budget.py:50-51` |

v3 ile sistem yönergesi **3.558 → 4.099–4.477 birime** çıktı (karar/kanıt/eşik
sözleşmesi + yasak kalıplar + KAP kuralı). Kullanıcı paketine yer olarak geriye
`7.500 − 4.477 = 3.023` birim kalıyor; oysa KAP'lı bir alarm paketi sıkıştırma
merdiveninin en dibinde (aşama 8) bile **3.585 birim**.

Ölçüm (`TAVHL`, gerçekçi KAP gövdesi, `compact_context=True`):

```
aşama 0: user=5413   aşama 1-2: 5413   aşama 3-5: 5353
aşama 6: user=5224   aşama 7: 4292     aşama 8: 3585   <-- 3023 gerekli
```

Merdiven tükeniyor → `ValueError("API toplam prompt bütçesi aşıldı…")`.

### 1.2 İkinci kök neden: KAP yalnız geç aşamada giriyor

`_extras_for_stage` KAP bölümünü **yalnızca `stage >= 7`** iken üretiyordu.
Mantık tersine dönmüştü: KAP, bütçe en dar olduğunda devreye giriyor, bütçe
bolken hiç girmiyordu. KAP hiç girmediği için de "KAP'ı kısalt" adımı hiç
tetiklenmiyordu. Bu yüzden sıkıştırma merdiveni KAP'ı **kurtaramıyordu**.

### 1.3 Kullanıcıya etkisi

`ai_prompt/service.py` içinde `build_api_prompt` çağrısı `try/except` ile sarılı;
`ValueError` yakalanıp `{"ok": False, "reason": "prompt_error",
"fallback_to_plain_card": True}` dönüyor. Sonuç: **AI alarm yorumu yok, düz kart
gönderiliyor.** Alarmın kendisi kaybolmuyor (tasarım gereği), fakat v3
standardında üretilen yorum hiç üretilmiyor. Sinyal yalnız log satırında:
`"AI prompt derlenemedi (SYM TF): API toplam prompt bütçesi aşıldı"`.

Bu, v3'ün çözmek için yazıldığı sorunun (metin standardı) tam tersi: standart
uygulanamıyor.

### 1.4 Düzeltme

**a) KAP sıkıştırma merdivenine girdi** (`ai_prompt/api_messages.py`)

KAP gövdesi artık **her aşamada** üretiliyor ve aşamayla birlikte kısalıyor:

```python
_KAP_STAGE_CAPS = (None, 720, 720, 720, 720, 720, 640, 720, 560)
```

`None` = aşama 0'da tam gövde (küçük bağlam). Böylece KAP hem erken aşamada
mevcut oluyor hem de bütçe daraldıkça kısalarak merdivenin parçası oluyor.
640/720/560 değerleri mevcut sözleşmeleri koruyacak biçimde seçildi.

**b) Sığmazsa raporlanarak düşen opsiyonel bağlam**

Merdiven yine de yetmezse zorunlu bloklara dokunulmadan **opsiyonel ekler**
sırayla düşürülür (önce KAP, sonra diğer ekler) ve sonuç
`metadata["dropped_sections"]` içinde **açıkça raporlanır**. Zorunlu bloklar
(`meta`/`tetikleyici`/`karar_verisi`/`grafikler`/`replay`) korunur. Yani "veri
sessizce kesildi" durumu artık yok: ya veri gider, ya gittiği raporlanır.

**c) Kural/gövde tutarlılığı**

KAP bölümü düşerse sistem yönergesindeki KAP kuralları da yeniden derlenip
düşürülür. Aksi halde model var olmayan bir `<ek_baglam ad="kap_baglam">`
bloğuna atıf yapmaya çalışıyordu (v3'ün "kanıt yoksa yazma" kuralıyla çelişki).
`metadata["kap_rules_included"]` bu iki durumun ayrışmadığını garanti eder.

**d) Sonuç**

| | Önce | Sonra |
|---|---|---|
| 56 derlemenin başarısı | 30 (%54) | **56 (%100)** |
| Sert hata | 26 | **0** |
| En dar kalan pay | −1.461 (taşma) | **+35** |
| KAP bloğu gönderilen | değişken/kayıp | 54/56 (2'si raporlanarak düştü) |

---

## 2. KAP alıntısı kelime ortasında kesiliyordu

`_clean_inline` ham dilim kullanıyordu: `"…yeni ticari alan sözl…"`. Modelin
yarım sözcüğü **kanıt** sanıp karta kopyalaması v3 doğrulayıcısının
`uydurulmus_seviye` sınıfına yakın bir risktir.

Düzeltme: kesim, sınırda son **tam** kelimeye çekilir; sözcük parçası kalmaz.

## 3. `format_kap_for_prompt` hedef sınırı aşıyordu

Alt sınır (`max(60, …)`) ve yapısal satırların toplamı hedefi deliyordu:
`max_section_chars=320` istenince **631** birim üretiliyordu. Sıkıştırma
merdiveni bu yüzden hesapladığı kazancı vermiyordu. Ayrıca kırpma yalnızca ham
alıntıyı hedefliyordu; yapısal satırlar tek başına hedefi aştığında hiçbir şey
yapmıyordu.

Düzeltme: **öncelik tabanlı kırpma.** Önce kuyruktaki ikincil satırlar (bekleyen
bildirim, revizyon, alışkanlık, mali tablo, önem notu) sondan başa düşer, sonra
alıntı kısalır, en son alıntı tamamen düşer. Çekirdek `Durum:` satırı
(gelişmenin türü + zamanı) tek başına hedefi aşsa bile **korunur**.

Doğrulama (hedef → gerçek, hepsi hedefin altında):

```
 720 → 713    640 → 631    560 → 556    480 → 467    400 → 396    320 → 327
```

## 4. İstemci kesme koruması yanlış birimle sayıyordu

`_fit_api_wrapper_input` son savunma hattı `len()` kullanıyordu; ApiWrapper ise
karakter sayar. v3 başlıkları emoji içerdiği için (🧭 📊 ⚖️ 📌 UTF-16'da 2
birim) bu koruma 100+ birimlik farkı gözden kaçırabilirdi. Artık `utf16_len`
kullanılıyor ve döngüyle kesin tavan uygulanıyor.

**Not:** üretim bütçesiyle derlenen 28 sembol × 2 yolda istemci kesmesi hiç
devreye girmiyor (ölçüldü: 0/56). Bu düzeltme yalnız son savunma hattını
sağlamlaştırır.

---

## 5. Bağımlılık ağacı: 14 pin, 48 paket pinsiz — ⚠️ risk (öneri)

`requirements-deploy.txt` yalnız **doğrudan** 14 paketi pinler. Çözülen gerçek
ağaç **48 paket**. En kritik örnek: `yfinance==1.7.0` şunları sürüklüyor:
`lxml`, `curl_cffi` (C derlemesi), `peewee`, `protobuf`, `websockets`,
`beautifulsoup4`/`soupsieve`, `platformdirs`, `multitasking`.

Sonuç: aynı commit iki farklı build'de farklı sürümler kurabilir
(`curl_cffi-0.17.1`, `lxml-6.2.1`, `protobuf-7.37.0` gibi sürümler pin dışı).
"Bugün yeşil, yarın kırmızı" sınıfı risk budur.

**Yapılan doğrulama (kritik olumlu sonuç):** 49 tekerlek de
`--python-version 3.12 --abi cp312 --platform manylinux2014_x86_64` için
**hazır tekerlek** olarak çözüldü, **hiçbiri kaynak derlemesi gerektirmiyor**.
Yani Render'ın en pahalı hata sınıfı (pandas/numpy'nin cp314 tekerleği olmadığı
için kaynaktan derlenip patlaması) **şu an için** yok.

**Öneri (bu denetimde uygulanmadı, karar sizin):**

1. `pip-compile --generate-hashes` ile `requirements-deploy.txt`'i tam kilit
   dosyasına çevirmek (48 pin + hash), **veya**
2. en azından `curl_cffi`, `lxml`, `protobuf`, `websockets`, `beautifulsoup4`,
   `soupsieve`, `platformdirs`, `peewee`, `multitasking` için üst sınır pinleri
   eklemek.

1. seçenek daha güçlü ama build süresini ve bakım yükünü artırır; 2. seçenek
düşük maliyetlidir. İkisi de CI yeşilken yapılmalı.

---

## 6. Sağlam çıkan alanlar (kanıtlarla)

### 6.1 Python sürümü ve build paritesi

- `.python-version` = **3.12**; CI `python-version-file: .python-version` ile
  **aynı dosyayı** okur (`ci.yml:36`). Render de aynı dosyayı görür.
- CI ve Render **aynı** kurulum betiğini çağırır:
  `bash scripts/install_deploy_dependencies.sh`.
- Betik: `pip==26.2` + `setuptools==84.1.0` → `-r requirements-deploy.txt` →
  `pip check`; `set -euo pipefail` ile hata durdurulur.
- Pinler PyPI'de doğrulandı (`pip-26.2` ve `setuptools-84.1.0` indirildi).
- `requirements.txt` (tarihsel replay manifesti) **hiçbir** deploy yolunda
  kullanılmıyor (`grep` ile doğrulandı: workflow/render/install script'te yok).

### 6.2 Gerçek giriş noktası sözleşmesi

CI'ın çalıştırdığı duman testinin aynısı elle koşuldu
(`BOT_HEALTH_SMOKE_ONLY=1 PORT=10000 python main.py`):

| Kontrol | Sonuç |
|---|---|
| `/health` | `200`, `{"status":"ok","service":"formation-bot",…}` |
| `commit` alanı (`RENDER_GIT_COMMIT=deadbeefcafe`) | `"deadbee"` ✅ |
| `/health?ka=1` (keepalive cache-buster) | `200` ✅ |
| `/ready` (smoke modunda) | `503`, `startup_complete: false` ✅ |
| SIGTERM → kapanış | **2 saniye** (120 sn sınırının çok altında) ✅ |
| `bildirim` gözlemlenebilirlik alanı (`durum` + `nedenler[]`) | mevcut ✅ |

`/health` `main_loop`'tan **önce** başlıyor; ilk veri yüklemesi sürerken
Render'ın health check'i yanıt buluyor. Webhook/port yoksa polling'e düşüyor.

### 6.3 Workflow güvenlik kapıları

- **`deploy.yml` yalnız manuel** (`workflow_dispatch`) — normal yol Dashboard'ın
  `After CI Checks Pass` ayarı. Hook çağrılmadan önce (a) `refs/heads/main`
  doğrulanır, (b) ilgili SHA için **başarılı CI run** aranır, (c) `main`'in
  hâlâ o SHA'da olduğu doğrulanır, (d) hook URL'i **asla loglanmaz**
  (yalnız HTTP kodu). Bu, "başarısız/eski CI üzerinden deploy" sınıfını kapatır.
- **`keepalive.yml`** `/health?ka=…` ile cache-buster kullanır; sorgu dizesinin
  404'e yol açmadığı CI'da ayrıca kilitlenmiş (`/health?ka=1 → 200`).
  GitHub cron'un "en iyi çaba" olduğu ve 60 gün hareketsizlikte kapanma riski
  dosyanın başında açıkça yazılı.
- **`ci.yml`** gerçek `/health` dumanını, `/ready` 503 beklentisini, `/test`
  sözleşmesini ve `commit` alanını doğrular; bağımsız regresyon script'lerini
  **non-zero çıkışla** çalıştırır (eskiden `❌` basıp exit 0 ile çıkıyorlardı).

### 6.4 env sözleşmesi

`render.yaml`'daki **81 anahtarın tamamı** çalışan kodda okunuyor. `config.py`
dışında okunanlar da doğrulandı (yanlış alarm değiller):

| Anahtar | Gerçek okuma yeri |
|---|---|
| `AI_TECHNICAL_TASK_MODEL` | `ai_prompt/service.py:684` |
| `AI_MARKET_TASK_MODEL` | `market_commentary/service.py:29` |
| `HEALTH_RATE_LIMIT_PER_MIN` | `health_server.py:530` |
| `SUPABASE_URL` / `_SERVICE_ROLE_KEY` | `deploy_check.py`, Supabase modülleri |
| `TELEGRAM_KOMUT_MENUSU_OTO` | `bot/app.py:451` |
| `TZ` | Render ortam değişkeni (Python `time`/`pytz`) |

### 6.5 Doktor aracı

`deploy_check.py --skip-network --grafik-test`: **94 OK, 10 uyarı, 0 hata**.
Grafik karesi üretildi (AKBNK 4h, 74.9 KB, 555 ms), stabil direnç çizildi,
fotoğraf gönderilmedi. Uyarıların hepsi beklenen "token/target yok" sınıfı.

---

## 7. Değişen dosyalar

| Dosya | Değişiklik |
|---|---|
| `ai_prompt/api_messages.py` | KAP aşama takvimi, raporlanan opsiyonel düşürme, kural/gövde tutarlılığı, `dropped_sections` |
| `ai_prompt/kap_bridge.py` | Kelime sınırında kesme, öncelik tabanlı kırpma, hedef sınır garantisi |
| `ai_prompt/client.py` | `_fit_api_wrapper_input` UTF-16 sayımı + kesin tavan |
| `tests/test_ai_prompt_budget.py` | "sessizce kesilmedi" sözleşmesi → "raporlanarak düşürüldü" |
| `tests/test_deploy_prompt_budget_guard.py` | **yeni** — 12 regresyon testi |

## 8. Denetimde kapatılan yanlış alarmlar

Kayda değer, çünkü bunlar ilk bakışta kusur gibi görünüyor:

1. **"Prompt ortasından kesiliyor"** — `_fit_api_wrapper_input` gerçekten
   ortadan kesiyor, ama üretim yolu (`service.py`, `total_hard_max=7_500`)
   devreye girdiğinde bu kod **hiç çalışmıyor**. Varsayılan 9.000 bütçeyle
   ölçüm yapmak yanıltıcıydı.
2. **"KAP bloğu bütçe yetersizliğinden düşüyor"** — düşme nedeni bütçe değil,
   `stage >= 7` kapısıydı. Bütçe bolken de düşüyordu.
3. **"TAVHL taşması v3 regresyonu"** — v3 öncesi commit `26601f6` temiz bir
   worktree'de ölçüldü: taşma **orada da vardı**. v3 sistem yönergesini
   büyütüp payı daralttı, ama kusurun kendisi daha eski.
4. **"soupsieve güvenlik pini kayboluyor"** — `--python-version` pip 23'te
   environment marker'larını etkilemiyor; bu bir ölçüm yapaylığıydı. Gerçek
   3.12 ortamında marker eşleşir.
5. **"config.py'de 8 anahtar tanımsız"** — hepsi başka modüllerden okunuyor.

## 9. Açık kalan işler

1. **Bağımlılık kilidi** (§5) — karar sizin; iki seçenek sunuldu.
2. **Dashboard ayarları uzaktan doğrulanamadı** (bu ortamda Render erişimi yok):
   mevcut serviste `Build Command`, `Health Check Path`,
   `Max Shutdown Delay = 120 sn` ve `Auto-Deploy = After CI Checks Pass`
   ayarlarının elle teyidi gerekir. `render.yaml` bir **Blueprint önerisidir**;
   mevcut servise uygulamak **ikinci servis/çift bot** yaratabilir. Uygulamayın;
   yalnız karşılaştırma kaynağı olarak kullanın.
3. **Canlı uçtan uca doğrulama** yapılmadı: `python deploy_check.py --url
   https://<servis>.onrender.com` ile `/health`, webhook ve (varsa) Supabase
   okuması teyit edilmeli.


Özgün SHA256: `077cfc4214f057202e453676deaa32bf1cb2005f70ce28042efaa187103d0fdb`

</details>

<a id="kanit-deploy-denetimi-2026-12-10"></a>

<details>
<summary>DEPLOY_DENETIMI_2026-12-10.md — tarihsel tam kayıt</summary>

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


Özgün SHA256: `e121d9af2291a56a49cbfca5c0ee9c48ef302f52f78630dca7a7a119980a7bd7`

</details>

<a id="kanit-deploy-import-uctan-uca-2026-12-07"></a>

<details>
<summary>DEPLOY_IMPORT_UCTAN_UCA_2026-12-07.md — tarihsel tam kayıt</summary>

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


Özgün SHA256: `6d64258959e579cbf7a6c76c85b572b861aa055f246ac8af4f9de93712ec2494`

</details>

<a id="kanit-deploy-kontrol-2026-12-04"></a>

<details>
<summary>DEPLOY_KONTROL_2026-12-04.md — tarihsel tam kayıt</summary>

# Deploy kontrolü — 4 Aralık 2026

## Akış

- Blueprint: `scripts/install_deploy_dependencies.sh`, `python main.py`,
  `/health`; blueprint yalnızca onunla yönetilen servise uygulanır. Dashboard
  üzerinden oluşturulan mevcut servisin ayarları ayrıca kontrol edilmelidir.
- CI: Python `.python-version` (3.12), deploy bağımlılıkları, Ruff, pytest,
  çevrimdışı grafik doktoru, bağımsız regresyonlar ve gerçek entrypoint smoke.
- Deploy hook manuel ve yalnızca `main` için; HTTP 200/201/202 yalnız isteğin
  kabulüdür, dağıtımın başarıyla tamamlandığının kanıtı değildir.
- `/health` liveness, `/ready` başlangıç hazırlığı; bağımlılık sağlığı ve veri
  kalıcılığı ayrıca izlenmelidir. Salt okunur Supabase + geçici disk, teslim
  kuyruğunun ve diğer durumların deploy/restart arasında kalacağını garanti etmez.

## Düzeltilenler

- Kapanışta mum önbelleği kaydetmesi hata verirse son tarama, digest, mirror
  flush ve heartbeat adımlarının atlanması engellendi; her adım ayrı denenir.
  Hata loglanır, kayıt başarılıymış gibi gösterilmez. Bu, süreç zorla
  sonlandırılırsa veya geçici disk silinirse kalıcılık garantisi değildir.
- AI yorumundaki önceki kabul davranışı değişikliğiyle çelişen ve CI'ı
  durduran eski test güncellendi: 120 kelimeden uzun ama Telegram sınırına
  sığan yanıt korunur. Gerçek mesaj uzunluğu ve tehlikeli yönerge sınırları
  ayrıca test edilmeye devam eder.

## Yerel doğrulama

- Deploy kurulum betiği ve `pip check`: başarılı.
- Ruff: başarılı; tüm pytest: **5930 geçti, 43 atlandı**.
- Gerçek entrypoint HTTP smoke testleri ve deploy iş akışı/kapanış testleri:
  başarılı. Çevrimdışı doktor ve grafik: başarılı.
- `test_tarama_zamani.py`, `test_triangle.py`, `test_breakout.py`,
  `test_flag.py`, `test_pennant.py`: başarılı.
- Sandbox Python **3.11** kullanıyor; Render/CI Python **3.12** olduğundan bu
  koşu birebir sürüm eşliği veya gerçek Render deploy testi değildir. Canlı
  Yahoo, Gemini, wrapper, Telegram ve Supabase erişimleri denenmemiştir.

## Canlıda kontrol

1. Dashboard'da build komutunun `bash scripts/install_deploy_dependencies.sh`,
   start komutunun `python main.py` ve health yolunun `/health` olduğunu kontrol
   et. Kullanıcı logunda eski `pip install -r requirements.txt` komutu
   göründüğü için blueprint değişikliklerinin mevcut servise uygulanmış olduğu
   varsayılmamalı.
2. Onaylanan commit dağıtıldıktan sonra Render Deploys ile `/health` içindeki
   commit değerini karşılaştır; `/ready` ve başlangıç logunu da kontrol et.
3. Gemini 404, Yahoo spot/vadeli ayrımı ve Supabase yazma/kalıcılık tercihleri
   canlı yapılandırma ve sağlayıcı erişimiyle ayrıca doğrulanmalıdır.


Özgün SHA256: `975c08a6d83528f181b3b0d63618a258de3c019156f6b0b17ed684cf7436dd79`

</details>

<a id="kanit-deploy-ve-proje-taramasi-2026-12-03"></a>

<details>
<summary>DEPLOY_VE_PROJE_TARAMASI_2026-12-03.md — tarihsel tam kayıt</summary>

# Deploy Süreci ve Genel Proje Taraması — 2026-12-03

> **Durum:** Kayıt (tarihli inceleme). Bu belge o günkü dalın (`arena/b48ec459-formation-bot`)
> durumunu ölçer; yürürlükteki kurallar için [RENDER_DEPLOY.md](../kurulum/RENDER_DEPLOY.md),
> [DEPLOYMENT_PATH.md](../kurulum/DEPLOYMENT_PATH.md) ve [YAPI.md](../YAPI.md) kullanılır.
> **Yöntem:** Salt okunur inceleme (kaynak, CI, `render.yaml`, runbook, `deploy_check.py`,
> `/health` alanları) + bu dalda uygulanan düzeltmeler. **Canlı deploy, gerçek Telegram
> çağrısı ve gerçek AI sağlayıcı çağrısı yapılmadı.** Doğrulama: `.venv` (Python 3.11.2)
> üzerinde ruff + tam pytest; CI parity için Python 3.12 koşusu yapılmadı.

## 1. Deploy zinciri (bugün nasıl çalışıyor)

```
dal → push → GitHub Actions CI (ubuntu-24.04, 45 dk tavan)
        ├─ bash scripts/install_deploy_dependencies.sh   (Render ile aynı kurulum)
        ├─ ruff check . · tam pytest · çevrimdışı doktor · 4 regresyon betiği
        └─ /health duman testi (BOT_HEALTH_SMOKE_ONLY=1)
   → main'de CI yeşilse Render otomatik deploy ("After CI Checks Pass")
   → python main.py → /health · /ready · /webhook · /test
   → elle kurtarma: deploy.yml (yalnız main, RENDER_DEPLOY_HOOK)
   → uyanık tutma: keepalive.yml (5 dk'da bir, 08:00–23:00 ve 02:00–02:20 TSİ hedefi, en iyi çaba)
```

**Güçlü yanlar**

- Kurulum tek betikten gelir; CI ile Render aynı `requirements-deploy.txt`'i kullanır
  (`requirements.txt` tarihsel replay ortamıdır, deploy'a girmez).
- `.python-version` 3.12'yi sabitler (3.14'te pandas/numpy tekerleği yok).
- Sağlık ucu zengin: `startup_complete`, heartbeat/tarama bayatlığı, teslim kuyruğu,
  AI istemcisi, KAP bağlamı, komut modu. `deploy_check.py` bunları tek komutla okur.
- Webhook otomatik ve sırsız yoldan çalışır; secret token'dan HMAC ile türetilir,
  `drop_pending_updates=False` ile kuyruk silinmez, 15 dakikadan eski durum-değiştirici
  komutlar çalıştırılmaz.
- Sırlar loga yazılmaz; `deploy_check.py` yalnız varlık/uzunluk gösterir.

## 2. Deploy bulguları

| # | Bulgu | Etki | Durum |
|---|---|---|---|
| D1 | Free planda varsayılan `DATA_DIR` geçici | AI kuyruğundaki bekleyen işler, teslim kuyruğu, karne defteri ve KAP arşivi disk silinirse kaybolabilir. **2026-12-06 düzeltmesi:** kuyruk kabulü gönderim değildir; AI işi kaybolduğunda düz kart da henüz gönderilmemiş olabilir | **Açık risk**. Çözüm seçenekleri §6 Ö1 |
| D2 | `render.yaml` yeni `AI_ALARM_*` değişkenlerini listelemiyordu | Blueprint ile kurulan yeni serviste kuyruk varsayılanları görünmezdi (davranış yine varsayılanlarla çalışır) | **Düzeltildi**: 12 `AI_ALARM_*` + `TELEGRAM_KOMUT_MENUSU_OTO` eklendi |
| D3 | Keep-alive en iyi çaba | GitHub cron gecikebilir/iptal olabilir; 15 dk inbound yoksa servis uyur, uyanış ~1 dk tarama durdurur | **Açık**; runbook birincil yol olarak harici izleyici (cron-job.org/UptimeRobot) öneriyor |
| D4 | Tek örnek varsayımı; lider kilidi yok | Aynı token'la ikinci örnek 409 Conflict ve çift mesaj üretir | **Açık**; runbook "ikinci servis yok" kuralını koyuyor, kod bunu zorlamıyor |
| D5 | Build komutu geçişi bakım gerektirir | Eski build komutuyla yeni dal dağıtılırsa bağımlılık farkı | Runbook §B'de tek bakım planı kuralı var; **bu dalda build komutu değişmedi** |
| D6 | Free plan saat sınırı (750 saat/ay) | Sürekli uyanık tutma bütçeyi tüketebilir | **Açık**; keep-alive 08:00–23:00 ve 02:00–02:20 hedefleriyle sınırlı |
| D7 | CI süresi ~14–15 dk (tam pytest) | Yavaş ama 45 dk tavanın altında; saate bağlı kırılganlık sentetik fixture ile azaltılmış | **İzlemde**; Ö7'ye bakın |
| D8 | `deploy_check.py` çıkış kodu 0 = "kritik hata yok" | Uyarılar (WARN) okunmazsa sorun kaçar | **İyileştirildi**: menü/düğme kontrolü eklendi (§4) |
| D9 | Komut menüsü hiçbir yerde doğrulanmıyordu | "Menü düğmesi görünmüyor" sorunu tek komutla yanıtlanamıyordu | **Düzeltildi**: `kontrol_komut_menusu` (yalnız okuma) |

## 3. Genel proje taraması

**Ölçüm (2026-12-03):** 554 Python dosyası (548 izlenen + 6 yeni), 187.071 satır,
227 test dosyası, 235 Markdown, 0 Türkçe karakterli dosya adı, 0 açık `TODO/FIXME`.

**Güçlü yanlar**

- Test kültürü: 5.500+ ağsız test, ruff temiz, CI'da Render parity.
- Yapılandırma tek kaynakta (`config.py`), alarm politikası ve teslim sözleşmesi belgelerle
  bağlı; "düz karta düş" ve "belirsiz gönderimi tekrarlama" gibi güvenli varsayılanlar açık.
- Belge haritası tek girişli (`docs/README.md`), tarihli denetimler silinmeden yaşar.
- Seed veri (`bot_data/`) ile çalışma zamanı verisi (`DATA_DIR`) ayrı; testler geçici dizine
  izole.

**Zayıf yanlar / riskler**

| # | Konu | Ayrıntı |
|---|---|---|
| P1 | Kök modül kalabalığı | 266 kök `.py`; testler ve betikler düz import kullanıyor. F2–F4 planı bunu bilinçli erteliyor |
| P2 | Büyük modüller | `kap/baglam.py` 4626, `bot/commands.py` 3368, `notifier/api.py` 3170 satır; değişiklik etkisi geniş |
| P3 | Kalıcılık | D1 ile aynı kök: tek örnek + geçici disk |
| P4 | Gözlemlenebilirlik | `/health` zengin ama dışarıdan izleyen/uyaran yok; hatalar yalnız logda |
| P5 | AI kotası | Wrapper dış kotası günde 15 çağrı (UTC); %80'de uyarı var, **sert tavan yok**. Alarm yoğunluğunda kota tükenebilir |
| P6 | Belge hacmi | 234 Markdown; tarihli kayıtlar güncel değildir, harita iyi ama konu dizini yok |

## 4. Telegram komut menüsü + menü düğmesi (araştırma ve uygulama)

**Araştırma özeti (kaynaklar: core.telegram.org/bots/api, api/bots/menu, python-telegram-bot
belgesi, gramio, Bot API changelog):**

- Mesaj kutusunun yanındaki düğme **menü düğmesi**dir: `setChatMenuButton`.
  `menu_button={"type":"commands"}` komut listesini açar, `web_app` Mini App açar,
  `default` sıfırlar. `chat_id` verilmezse tüm özel sohbetlerin varsayılanı değişir.
  Düğme **yalnız özel sohbetlerde** çalışır; `getChatMenuButton` okur.
- Liste `setMyCommands` ile yazılır: kapsam başına ≤100 komut, ad 1–32 karakter `[a-z0-9_]`,
  açıklama 1–256 karakter. Kapsamlar `default`, `all_private_chats`, `all_group_chats`,
  `all_chat_administrators`, `chat`, `chat_administrators`, `chat_member`; en özel kapsam
  kazanır, dar kapsam geniş olanı ezer.
- Varsayılan davranış zaten "komut listesi"dir; ancak daha önce `web_app` ayarlanmışsa
  `default` onu geri almaz → açıkça `commands` yazılır.
- Bot API 10.2 (14 Temmuz 2026) `BotCommand.is_ephemeral` ekledi: grupta komut ve yanıtı
  yalnız komutu yazana görünür; yönetici olmayan bot 15 sn içinde yanıt vermek zorundadır,
  teslim garanti değildir. **Bu turda kullanılmadı** (davranış değişmedi).

**Uygulama**

- Yeni modül `telegram_komut_menusu.py`: tanımı doğrular, `getMyCommands` ile okur,
  **yalnız fark varsa** yazar; menü düğmesini `commands` yapar. Tek yol hem açılışta
  (arka plan thread'i, hata yutmalı, `TELEGRAM_KOMUT_MENUSU_OTO=0` ile kapalı) hem
  `python kanal_acilis.py --komutlar-uygula` ile kullanılır.
- `acilis_metinleri.py`: üç menüye de `/start` eklendi (varsayılan 3 → 4, grup yöneticisi
  14 → 15); DM menüsüne grupta olan `/sikisanlar`, `/kirilim`, `/retest` eklendi
  (19 → 23), böylece grup listesi DM'in alt kümesi oldu. DM-özel komutlar
  (`/ai`, `/piyasa`, `/sohbet`, `/test`, `/grafik`, `/tara`) gruba sızmıyor.
- `deploy_check.py`: `kontrol_komut_menusu` — üç kapsamı ve düğme tipini Telegram'dan
  **okur**, eksikleri ve `web_app` durumunu uyarır; token yazdırmaz.
- `render.yaml` ve `.env.example`: `TELEGRAM_KOMUT_MENUSU_OTO`.
- Runbook: `RENDER_DEPLOY.md` §4.7 (yeni), §A satır 9–10, §6 satırları.
- Testler: `test_telegram_komut_menusu.py` (29 test) + `test_kanal_acilis.py` güncellendi.

**Elle doğrulama (canlıda, bu turda yapılmadı):** `python kanal_acilis.py --komutlar`
→ üç kapsamın sayısı ve düğme tipi; `--komutlar-uygula` → `yazildi/ayni` durumları.
İstemci listeyi önbelleğe alır; görünmezse sohbeti kapatıp açın.

## 5. Bu dalda uygulanan düzeltmeler (özet)

| Alan | Değişiklik |
|---|---|
| Telegram menüsü | `telegram_komut_menusu.py`, `acilis_metinleri.py`, `kanal_acilis.py`, `bot/app.py`, `conftest.py`, testler |
| Deploy | `render.yaml` (13 env: 12 `AI_ALARM_*` + `TELEGRAM_KOMUT_MENUSU_OTO`), `.env.example`, `deploy_check.py` (okuma kontrolü), `RENDER_DEPLOY.md` (§A/§4.7/§6) |
| Dosya düzeni | `docs/arastirma/DIGER70_TEŞHIS_2026-11-11.md` → `DIGER70_TESHIS_2026-11-11.md` (2 referans güncellendi) |
| Belge bağlantıları | `docs/` içinde 7 kırık görsel bağlantısı (dosyalar depoda yok) metin notuna çevrildi: `ALARM_POLITIKA_SONUCLARI.md`, `GRAFIK_ORNEKLERI.md`, `ORNEK_MESAJLAR.md`. Denetim: 1105 göreli bağlantı, 0 kırık |
| Belgeler | `YAPI.md` (ağaç, sözleşme, A9, ölçüm), `docs/README.md` (yeni satır), bu belge |

## 6. Öneriler (öncelik sırasıyla)

**Ö1 — Kalıcılık kararı (P3/D1).** Üç seçenekten birini bilinçli seçin: (a) ücretli kalıcı disk
+ `DATA_DIR`/`AI_ALARM_KUYRUK_DIZINI`; (b) Supabase yazma kapsamını kuyruk + karne için
genişletmek (şu an yalnız iki dar anahtar açık); (c) geçiciliği kabul edip günlük özet
mesajına "yeniden başlatmada kaybolan iş" sayacı eklemek. Seçim yapılmadan yapılacak
her şey bu belirsizliğin üstüne biner.

**Ö2 — Dış izleyici (P4/D3).** UptimeRobot/cron-job.org ile `/health` yoklaması ve
`startup_complete`/`heartbeat_stale` alanlarına göre uyarı. Keep-alive'ı izleyicinin
yerine geçirmeyin; ikisi farklı iş yapar.

**Ö3 — AI günlük sert tavan (P5).** `ai_kuyruk_alinan` sayacı var; buna günlük çağrı tavanı
ve tavan aşılınca kuyruğa alınmadan düz karta düşme ekleyin. Böylece 15 çağrılık dış kota
haberli günlük raporu da boğmaz.

**Ö4 — Grup komutlarında `is_ephemeral` (isteğe bağlı).** Grup yöneticisi komutları bugün
herkese görünür yanıt veriyor. 10.2 ile yanıt yalnız komutu yazana görünür; ancak 15 sn
yanıt kuralı ve teslim garantisizliği nedeniyle önce `/durum` gibi hızlı komutlarda
deneyin.

**Ö5 — Modül bölme (P2).** `bot/commands.py` ve `notifier/api.py` için sorumluluk haritası
çıkarın; bölme işini F2/F3 ile aynı dala yığmayın.

**Ö6 — Kök düzeni (P1).** F2–F5 planı hazır; uygulamadan önce `tests/_yol.py` yardımcısı ve
CI komutlarının güncellenmesi gerekiyor. Her adımı ayrı dalda doğrulayın.

**Ö7 — Test paketini ikiye ayırma (D7).** Hızlı paket (ağsız birim) ve yavaş paket (entegrasyon)
işaretleyin; yavaş paketi gece koşusuyla veya `main` öncesi zorunlu kapıyla çalıştırın.

**Ö8 — Belge konu dizini (P6).** `docs/README.md` zaten tek harita; tarihli kayıtların
başına "superseded" notu düşmeyi sürdürün (bu turda 2026-12-01 kaydına eklendi).

## 7. Doğrulama ve kanıt sınırı

- `.venv/bin/ruff check .` → tüm kontroller geçti.
- `.venv/bin/python -m pytest -q` → **5588 passed, 43 skipped** (822 sn). Not: koşu başladıktan sonra `test_telegram_komut_menusu.py` içine eklenen 29. test ayrı koşuda geçti (29 passed).
- `git diff --check` → temiz.
- Belge bağlantı denetimi (`docs/**/*.md`, göreli bağlantılar) → 1105 bağlantı, 0 kırık.
- **Doğrulanamayanlar:** gerçek Telegram menü düğmesi ve komut listesi (canlı token ile
  çağrı yapılmadı), gerçek AI sağlayıcıları, Render üzerinde deploy, kalıcı disk davranışı,
  Python 3.12 CI parity'si.

---

## 8. İkinci tur (aynı gün): sakin mesajlar, itiraz bölümü, beklenti notu, sicil, ders, genişlik

Bu bölüm aynı dalda, §1–7'den sonra yapılan çalışmanın deploy/bağlantı denetimini
kaydeder. Sözleşme: [BEKLENTI_NOTU.md](../tasarim/BEKLENTI_NOTU.md).

### 8.1 Uygulananlar

| Alan | Değişiklik |
|---|---|
| Kısa mesajlar | `reporting/sakin.py` (18:45 ve 20:00 DM), `OZET_SAKIN*` bayrakları, `docs/tasarim/SAKIN_OZET.md` |
| AI itiraz (A) | `ai_prompt/commentary.py`, `api_messages.py`, `client.py`, `service.py`, `config.py` (`AI_ITIRAZ`), `budget.py` |
| Beklenti notu | `state/notes.py`, `state/notes_mirror.py`, `bot/notes_service.py`, `ai_prompt/not_yorumu.py`, `state/persistence.py`, `state/paths.py`, `bot/commands.py`, `bot/app.py`, `acilis_metinleri.py`, `telegram_commands.py` |
| Kırılım sicili + ders | `reporting/sicil.py`, `bot/summary.py` (`_karne_ekleri`) |
| Piyasa genişliği | `reporting/genislik.py`, `reporting/sakin.py`, `/genislik` |
| Bölge haritası | `reporting/bolgeler.py`, `/bolgeler` (sektör bazında 20 günlük pay) |
| Deploy | `render.yaml` (+11 env), `.env.example`, `deploy_check.py`, `RENDER_DEPLOY.md`, `docs/README.md`, `YAPI.md` |

### 8.2 Bulgular

| # | Bulgu | Etki | Durum |
|---|---|---|---|
| D10 | Yeni notlar için kalıcılık boşluğu: Render Free'da kalıcı disk yok, bot Supabase'i **salt okunur** açıyor (D1'in notlar için doğrudan etkisi) | `/not` ile girilen beklenti her deploy/uyku sonrası silinirdi; kullanıcının "giriş tarihi Supabase'de" beklentisi karşılanmazdı | **Düzeltildi**: `state/notes_mirror.py` yalnız `state:beklenti_notlari` anahtarını okuyup yazan dar cephe; `NOT_UZAK_YAZMA=1` varsayılan; ayna kurulamazsa açılışta uyarı; `deploy_check` ve runbook güncellendi |
| D11 | pytz LMT tuzağı: `datetime(..., tzinfo=ISTANBUL_TZ)` +01:56 ofseti verir | Hatırlatma 18:45 yerine 19:49'a kayardı; giriş saati 1 saat 4 dakika şaşardı | **Düzeltildi**: `localize`/`astimezone`; `test_zaman_dilimi_tuzagi.py` üretim modüllerini tarar. Mevcut kodda başka ihlal yok (diğer modüller ZoneInfo, sabit ofset ya da `localize` yedeği kullanıyor) |
| D12 | Kompakt istemin yazım talimatı not AI'sıyla çelişiyordu ("120–180 kelime, üç başlık") | Model uzun yazar, doğrulama katmanı (≤2 cümle) yanıtı reddeder, not "özet üretilemedi" ile kaydedilirdi | **Düzeltildi**: `_veri_kesiti()` yalnız `GRAFİK VERİSİ` satırından sonrasını alır |
| D13 | AI sistem istemi bütçesi: itiraz talimatı sistem istemini 3086 → 3705 UTF-16 birimine çıkarmıştı (`system_target` 3200) | `effective_user_max = min(…, total_hard_max − system)` daralıyor, bütçe testleri kırılıyordu | **Düzeltildi**: talimat 281 birime kısaltıldı, `system_target` 3500 (sert tavan 4000 ve toplamlar aynı); en büyük varyant 3427 |
| D14 | 18:45 not kontrolü ana döngüyü kilitleyebilirdi (not başına 45 sn'ye kadar AI çağrısı) | Günlük özet ve diğer zamanlı işler gecikirdi | **Düzeltildi**: 150 sn duvar saati bütçesi; aşılınca kalan notlar açık kalır, sonraki çalıştırmada işlenir |
| D15 | `AI_ITIRAZ` bayrağı `render.yaml`/`.env.example`/`deploy_check.py` içinde yoktu | Davranış varsayılanla açık ama operatör panelden göremez/değiştiremezdi | **Düzeltildi** (üç dosya) |
| D16 | DM-özel komutlar için son savunma hattı (`telegram_commands.DM_ONLY_KOMUTLARI`) yeni beş komutu içermiyordu | Yalnız `_public_komut_adlari()` kapısı vardı; menü/ekstra yolunda sızma riski | **Düzeltildi**: beş komut eklendi + test |
| D17 | `deploy_check` özeti not aynası açıkken "Yeni durum Supabase'e yedeklenmez" diyordu | Yanlış uyarı; operatör notların yedeklendiğini sanmazdı | **Düzeltildi**: özet ve uyarı metni üç duruma ayrıldı, iki test eklendi |
| D18 | Yardım metni sınırdaydı: beş komut eklenince mobil sarmadan sonra 4001 karakter (`MAX_MESSAGE_LEN` 4000) | `/yardim` sessizce kesiliyordu ("mesaj sınırı nedeniyle kesildi") | **Düzeltildi**: metin 3897 karaktere indirildi; 3900 payını zorunlu tutan test eklendi |
| D19 | Açılış testi süreç geneli önbelleğe bağlıydı: `not_yazici()` sonucu modül düzeyinde saklanır; test sırasına göre "not aynası kuruldu mu" sonucu değişiyordu | Tam pakette test yeşil, tek dosya koşusunda kırmızı (sıraya bağlı kırılganlık) | **Düzeltildi**: test açılış öncesi önbelleği sıfırlar, üç durumu açıkça sınar (ayna açık / `NOT_AKTIF=0` / yazılabilir anahtar yok) |
| D20 | `deploy_check` isteğe bağlı env listesinde `OZET_SAKIN*` ve `TELEGRAM_KOMUT_MENUSU_OTO` yoktu | Operatör bu bayrakları doktor çıktısında göremezdi | **Düzeltildi**: dört değişken listeye eklendi |

### 8.3 Riskler

| # | Risk | Azaltma |
|---|---|---|
| P7 | Not aynası yazılamazsa (anahtar yok, RLS, ağ) notlar geçici diskte kalır | Açılış uyarısı + `deploy_check` uyarısı; yerel dosya çalışmaya devam eder |
| P8 | AI "Karar veremedim" derse not açık kalır | Durum `suresi_doldu` (açık ama bir daha sorulmaz); kullanıcı `/not_sonuc` ile kapatır |
| P9 | Seviye koşulu yalnız kapanış fiyatına bakar | Bilinçli sınır; hacim/haber koşulu yok. Belgede yazılı |
| P10 | Ayna tek satır JSONB; defter büyüdükçe her yazım tüm payload'ı gönderir | `NotDefteri.buda()` kapanmış kayıtlardan en yeni 200'ü tutar; açık notlara dokunmaz |
| P11 | Aynı gün çok sayıda notun hatırlatması gelirse bütçe aşılır | Kalan notlar açık kalır ve ertesi işlem günü hatırlatılır; loglanır |

### 8.4 Öneriler

**Ö9 — Not aynasını canlıda doğrulayın (P7).** İlk deploy sonrası Supabase
`bot_store` içinde `formation-bot:state:beklenti_notlari` satırının oluştuğunu
ve açılış logunda "Beklenti notu aynası AÇIK" satırını görün.

**Ö10 — `render.yaml` için ayrıştırıcı (P2).** PyYAML ne yerel `.venv`'de ne de
sistem Python'unda var; dosya yalnız satır düzeyi denetimle doğrulandı (83 env,
tekrar yok, sekme/CRLF yok). CI'ye `pyyaml` eklenip `yaml.safe_load` kapısı konmalı.

**Ö11 — Karne defteri için aynı dar ayna (D1).** `state:karne_defteri` hâlâ yalnız
geçici diskte; notlar için kurulan `NotesOnlyStore` modeli karneye de uygulanabilir.

**Ö12 — `/notlar` sayfalama (P3).** Şimdi son 10 kayıt gösteriliyor; defter büyürse
`/notlar N` ile sayfa seçimi eklenebilir.

### 8.5 Doğrulama ve kanıt sınırı (ikinci tur)

- `.venv/bin/ruff check .` → tüm kontroller geçti.
- `.venv/bin/python -m pytest -q` → **5823 passed, 43 skipped** (798 sn, `EXIT=0`) — önceki tam koşu 5793; bu turda +30 test.
- `python deploy_check.py` → 88 tamam · 10 uyarı · 0 hata (ortam değişkenleri boş
  kum havuzunda; ağ kontrolleri atlandı).
- `render.yaml` satır denetimi: 83 env girdisi, tekrar yok, sekme/CRLF yok.
- **Doğrulanamayanlar:** Supabase'e gerçek not yazımı, gerçek AI sağlayıcılarıyla
  giriş özeti/sonuç kararı, Telegram'da beş yeni komutun ve DM menüsünün görünümü,
  Render deploy davranışı, Python 3.12 CI parity'si.

---

## 9. Üçüncü tur (aynı gün): Telegram bağlantı denetimi ve deploy zinciri

Kapsam: gelen yol (`health_server.py`, `telegram_commands.py`), giden yol (`notifier/api.py`,
`notifier/util.py`, `transport/telegram.py`, `notification_delivery.py`, `telegram_alert_flow.py`),
menüler (`telegram_menu.py`, `telegram_komut_menusu.py`, `acilis_metinleri.py`, `kanal_acilis.py`),
sağlık/denetim (`bot/heartbeat.py`, `bot/commands.py`, `deploy_check.py`) ve deploy zinciri
(`main.py`, `render.yaml`, üç workflow, kurulum betiği, pinler).

Yöntem: statik okuma, yeniden üretim betikleri ve ağsız testler. **Canlı Telegram çağrısı
yapılamadı**: kum havuzundan `api.telegram.org` erişilemiyor (`SSL_ERROR_SYSCALL`), `.env` yok.

### 9.1 Bulgular

| # | Bulgu | Etki | Durum |
|---|---|---|---|
| T1 | Yoklama/webhook ortak yolunda kalıcı teslim hatası (429 dışı 4xx) ya da yetki doğrulaması hatası update'i süresiz bekletiyordu: offset ilerlemiyor, sıradaki güncellemeler işlenmiyordu | Bot ayakta ve `/health` 200 iken DM'den gelen hiçbir komut çalışmazdı | **Düzeltildi**: `MAKS_YENIDEN_DENEME = 6`, `kalici_teslim_hatasi()`, üstel geri çekilme (≤30 sn); sınırda cevap bırakılır, update ACK edilir, sıradaki işlenir. `durum()` → `teslim_edilemedi`, `yetki_hatasi_bitti`, `bekleyen_cevap` |
| T2 | `/webhook` hız sınırı kimlik doğrulamasından ÖNCE uygulanıyordu; vekil arkasında bütün dış istekler aynı kaynak IP kovasında sayılır | Yoğun grupta ya da sahte trafikte Telegram'ın kendi güncellemeleri 429 alıp aç kalırdı | **Düzeltildi**: kimlik önce doğrulanır, hız sınırı yalnız kimliksiz isteklere uygulanır (`_kimliksiz_reddet`) |
| T3 | Mesaj sınırı kod noktasıyla sayılıyordu (`len()`, `caption[:1024]`); Telegram UTF-16 birimi sayar | Emoji yoğun uzun kart ya da albüm başlığı HTTP 400 ile **tamamen** kaybolurdu | **Düzeltildi**: `utf16_birim()`, `kirp`/`_kirp`/`baslik_kirp` UTF-16 birimiyle sınırlar; BMP metinde davranış eskisiyle birebir aynı |
| T4 | Hipotez: "yeni abone bekleyen cevapların geri çekilmesini bekliyor" | — | **Elendi**: yoklama bekleyen cevap varken de `getUpdates` çağırıyor; T1 sınırı yeterli. Değişiklik yapılmadı |
| T5 | Teslim FIFO'sunda kalıcı hatalı satır `break` ile bütün bildirimleri kilitliyordu; metin hatası kareyi haksız yere düşürebiliyordu (ortak `attempts` sayacı) | Bot ayakta iken Telegram'a hiçbir alarm gitmezdi | **Düzeltildi**: art arda 3 başarısızlıkta satır "zehirli" olur; diğer hisselerin olayları devam eder (aynı hissenin sırası korunur), satır 5 dk'da bir denenir ve **silinmez**. `hazirlik_hatalari` ayrı sayılır; `status()["zehirli"]` |
| T6 | Yeni kişisel komutlar (`/notlar`, `/genislik`, `/bolgeler`) yan menüde yoktu | `/menu` üzerinden keşfedilemezdi | **Düzeltildi**: DM menüsünün "Performans ve durum" bölümüne eklendi; public menüde yok; DM-only testleri 11 komuta genişletildi |
| T7 | `deploy_check` canlı `/health` için T1/T5 sayaçlarını göstermiyordu | Operatör kilitlenmeyi/zehirli satırı göremezdi | **Düzeltildi**: üç komut sayacı ve zehirli satır uyarısı eklendi |

### 9.2 İncelenen ama değiştirilmeyen noktalar

- **Deploy zinciri.** Render Free web servisi (Frankfurt, Python 3.12), derleme
  `bash scripts/install_deploy_dependencies.sh`, başlatma `python main.py`, sağlık yolu `/health`,
  kalıcı disk yok, 120 sn kapanış. `render.yaml` PyYAML ile ayrıştırıldı: 84 env (14 `sync:false`,
  70 `value`), tekrar/çakışma/boş değer yok. Üç workflow da ayrıştırılıyor; CI `ubuntu-24.04`,
  `actions/checkout@v7`, `actions/setup-python@v7` (PyPI/GitHub güncel ana sürümler).
- **Gelen yol.** Webhook sırrı başlıkta (`X-Telegram-Bot-Api-Secret-Token`); eski `/webhook/<sır>`
  yolu yalnız geriye dönük kabul edilip loglanıyor. Polling ve webhook aynı `handle_update`
  kapısını kullanıyor; bekleyen cevap yeniden işlenmez, yalnız yeniden teslim edilir. Yetki:
  DM kimliği, public sohbette `getChatMember` ile yönetici doğrulaması (300 sn önbellek, fail-closed).
- **Giden yol.** `send_text` 4xx'i kalıcı sayıp yeniden denemiyor; teslim FIFO'su metin ve albümü
  ayrı kaydediyor (kısmi teslimde metin tekrarlanmıyor). `_gonder_metin` yalnız bool döndürür;
  HTTP kodu sınıflandırması T5'te bilinçli olarak kullanılmadı (403/401 gibi ortam hatalarında
  bildirim kaybetmemek için tek kural: "3 deneme, sonra yavaş tempo").
- **`bot/heartbeat.py`.** Heartbeat yerel dosyaya ve (yazılabilir store varsa) Supabase'e yazılıyor;
  `_render_runtime_status_init` yalnız yerel dosyayı okuyor. Render Free'da disk geçici olduğu için
  uyku sonrası `previous_heartbeat_at` çoğu kez `None` kalır (Ö13).
- **`telegram_alert_flow.py`.** `restore()` üretimde ve testlerde kullanılmıyor; İngilizce anahtarlı
  ikinci bir snapshot biçimi (`date`/`pending`/`reported`) taşıyor. `snapshot()` (Türkçe anahtarlar)
  ile karıştırılırsa sessizce 0 döner (Ö14).

### 9.3 Supabase (salt okunur denetim, yazma yapılmadı)

Proje `pzbuqlvehiokeondvrdq` (eu-west-1, ACTIVE_HEALTHY, PG 17.6.1), 17 public nesne. `bot_store`
135 satır, tamamı `formation-bot:` önekli; son yazım 2026-10-30. **`state:beklenti_notlari` satırı
yok** (not aynası henüz çalışmamış). RLS her yerde açık ve politika sayısı sıfır; `bot_store` ve
`f2_*` yalnız `postgres` + `service_role` yetkisine sahip. Buna karşılık `gece_raporu`, `ileri_test`
ve görünüm `v_ileri_test_ozet` için `anon` + `authenticated` rolleri **tüm yetkilere** sahip
(şu an yalnız RLS reddediyor) ve görünüm `security_invoker` değil. Düzeltme SQL'i veritabanı yazımı
gerektirir; onay olmadan uygulanmadı (Ö15).

### 9.4 Bağımlılık güncelliği (PyPI, 2026-12-04)

Tüm pinler PyPI'de var. Güncel olmayanlar: `exchange-calendars` 4.13.2 → 4.13.4, `httpx` 0.28.1 →
0.29.0, `numpy` 1.26.4 → 2.5.5, `pandas` 2.2.2 → 3.1.2, `pytest` 9.0.3 → 9.2.0, `python-dateutil`
2.9.0.post0 → 4.0.0, `pytz` 2024.1 → 2026.6, `tabulate` 0.9.0 → 0.10.0, `yfinance` 1.7.0 → 1.8.0.
`matplotlib`, `python-dotenv`, `requests`, `tradingview-datafeed`, `websocket-client` güncel.
`requirements.txt` replay manifestidir; `test_live_pins_keep_historical_manifest_but_upgrade_known_advisories`
paket kümesinin aynı kalmasını zorunlu tutar. Majör sıçramalar (pandas 3, numpy 2, dateutil 4)
davranış değişikliği riski taşır; küçük sürümler için Ö16.

### 9.5 Öneriler

**Ö13 — Uyku boşluğu için uzak heartbeat.** `_render_runtime_status_init`, yerel dosya yoksa
`state:heartbeat` satırını (salt okunur store) okuyarak `previous_heartbeat_at` alanını doldurabilir;
"bot uykudaydı" mesajı Render'da daha doğru olur.

**Ö14 — `DeferredAlertBuffer.restore()` ya kaldırılmalı ya da `yukle()` ile tek biçime çekilmeli.**
İki snapshot biçimi yan yana duruyor; yeni kod yanlış olanı çağırırsa sessiz kayıp olur.

**Ö15 — Supabase yetkileri.** `anon`/`authenticated` için `gece_raporu`, `ileri_test` ve
`v_ileri_test_ozet` üzerindeki yetkiler geri alınmalı; görünüm `security_invoker = true` olmalı.
Politika eklenmeden önce yetki daraltması yapılmalı (RLS tek başına savunma değil).

**Ö16 — Bağımlılık yükseltmesi.** Önce yama sürümleri (`exchange-calendars`, `httpx`, `tabulate`,
`yfinance`, `pytz`) ayrı bir dalda yükseltilip tam paket koşulmalı; majör sürümler (pandas 3,
numpy 2, python-dateutil 4) ayrı değerlendirilmeli.

### 9.6 Doğrulama ve kanıt sınırı (üçüncü tur)

- `.venv/bin/ruff check .` → tüm kontroller geçti.
- `git diff --check` → temiz.
- `python deploy_check.py --skip-network` → 88 tamam · 8 uyarı · 0 hata (uyarılar boş ortamdan).
- Telegram grubu ve teslim testleri tek tek yeşil (T1–T7 dosyaları ayrı ayrı koşuldu). Tam paket bu
  bölüm yazılırken henüz koşuyordu; T1–T7 öncesi son tam koşu **5823 passed, 43 skipped**.
- **Doğrulanamayanlar:** canlı Telegram (getMe, getWebhookInfo, getMyCommands, sendMessage),
  gerçek AI sağlayıcıları, Render deploy davranışı, Python 3.12 CI parity'si, Supabase yazımı.

### 9.7 CI sonucu ve düzeltme (T8)

PR #63, CI sonucu beklenmeden `main`'e birleştirilmişti. Sonuç: `ruff`, **tam pytest paketi** ve
kurulum doktoru/grafik adımları **yeşil**; **"Zamanlama / ölü formasyon regresyonu"** adımı kırmızı
(exit 1) olduğu için sonraki iki adım (formasyon regresyon scriptleri, Render duman testi) atlandı.

| # | Bulgu | Kök neden | Düzeltme |
|---|---|---|---|
| T8 | `test_tarama_zamani.py` içindeki "heartbeat tarama süresi alanı içeriyor" kontrolü kırmızı (101 geçti, 1 kaldı) | Kontrol kaynak metni birleştirip `split('payload = {')[1]` ile **ilk iki geçiş arasındaki** dilime bakıyordu. Bu dalda eklenen `bot/ai_alarm_bridge.py` üç `payload = {` taşıdığı için dilim heartbeat sözlüğü değildi; alan payload'da duruyordu | Kontrol artık `write_heartbeat()` ile **gerçek** payload'ı geçici dizine yazıp okuyor (`son_tarama_suresi_dk`, `telegram_kap`, `veri_sorunlari`); kaynak metin taraması yalnız ana döngü taban uyku kontrolünde kaldı |

Yerel doğrulama: `test_tarama_zamani.py` **102/102**; CI'da atlanan adımlar elle koşuldu — dört
formasyon regresyon scripti yeşil, Render duman testi yeşil (`/health` 200, `/ready` 503,
`/health?ka=1` 200 + commit, `/test` 404, `/webhook/<x>` 404, tarama izi yok).


Özgün SHA256: `c2cb08df971d7b3bf1876fe344917141eb303bb16650ed6a0d67df5de7dcf502`

</details>

<a id="kanit-hafta-sonu-deploy-import-denetimi"></a>

<details>
<summary>HAFTA_SONU_DEPLOY_IMPORT_DENETIMI.md — tarihsel tam kayıt</summary>

# Hafta sonu çalışması — bağlantı ve deploy denetimi

> **6 Aralık güncellemesi:** Bu belge geçmiş denetimleri ve o anki koşulları
> kaydeder. Exa ile ilgili tarihli maddeler güncel bağlantıyı anlatmaz; gölge
> haber yolu şimdi ApiWrapper `web` modelini kullanır ve ayrı bot Exa anahtarı
> istemez. Güncel kapsam ve canlı doğrulama sınırları için
> [deploy denetimine](DEPLOY_KARARLARI_VE_KANIT.md#kanit-deploy-denetimi-2026-12-06) bakın.

## Mimari ve tetiklenmeler

- Yerel import haritası yeniden oluşturuldu: [dosya haritası](../mimari/DOSYA_HARITASI.html). Python dosyalarının AST üzerindeki statik importlarını gösterir; dinamik importu, çağrı yolunu veya teslimi kanıtlamaz.
- Yeni akış `weekend_analysis.runtime` → `service` → `candidates/decisions`, `news`, `kap_context`, `draft`; takip `followup` ayrı. Bu modülleri mevcut `bot/app.py`, komutlar veya zamanlayıcı henüz çağırmıyor. Deploy kodu mevcut özelliği **kendiliğinden tetiklemez**; sıklık seçilmedi ve gölge sonuçlar insan incelemesi olmadan gönderime uygun değil.
- Teknik veri son tamamlanmış seans kesitinde; haber/KAP ayrıca analiz saatine kadardır. Tarihsel araştırmada daha sonra alınmış web içeriğinin geçmişte aynı olduğu doğrulanamaz. Hiçbir otomatik geçmiş AI dersi yok.

## Deploy yolu

- `render.yaml`: `bash scripts/install_deploy_dependencies.sh` → `python main.py`, `/health`, `autoDeployTrigger: checksPass`. Kurulum scripti `requirements-deploy.txt` ve `pip check` kullanır. `.python-version` 3.12.
- `.github/workflows/ci.yml`: main ve arena dal push'ları, PR, manuel CI; Python 3.12, kurulum, Ruff, pytest, grafik doktoru, bağımsız regresyonlar ve HTTP smoke. Gerçek Render Dashboard ayarı ve hangi branch'e bağlı olduğu burada doğrulanmadı.
- `.github/workflows/deploy.yml`: yalnız `workflow_dispatch` ve yalnız main; Render deploy hook yanıtı dağıtımın başarıyla tamamlandığı anlamına gelmez. Bu çalışmada workflow veya deploy tetiklenmedi.
- Render'da yerel DATA_DIR geçici olabilir. Yeni SQLite takip kaydı kendi başına redeploy kalıcılığı sağlamaz; uzak yazma veya kalıcı disk kurulumu yapılmadı.

## Yerel doğrulama

- Python **3.11** ortamında, yeni çalışma sürerken başlayan tam pytest: **5997 passed, 43 skipped** (başlangıcından sonra eklenen/değişen dosyalar bu toplamın kapsamı dışındadır).
- Son sürümde ilgili hafta sonu ve köprü testleri **31 passed**; deploy/hedef testleri ve o sıradaki hafta sonu testleri **138 passed**. Sonraki küçük takip şeması güncellemesinin ayrı testleri **2 passed**. Ruff tüm repo temiz; import haritası `--check` ve `git diff --check` temiz.
- Beş CI bağımsız regresyon scripti başarılı, `pip check` temiz. İzole offline deploy doktoru 0 hata, 7 uyarı: kasıtlı boş servis anahtarları/hedefleri ve atlanan ağ kontrolü. Grafik smoke AKBNK 4h kart üretimi ve Stabil direnç çizimi başarılı, fotoğraf gönderilmedi.
- Gerçek `main.py` smoke girişinde `/health?ka=1` 200 ve commit bilgisi, `/ready` 503, kapalı `/test` ve `/webhook` 404 doğrulandı; süreç kapatıldı.

## Bilinmeyenler / yayın engelleri

Bu sandbox Render Dashboard, gerçek üretim ortam değişkenleri, Python 3.12 kurulum sonucu, gerçek Exa/KAP/AI erişimi veya Telegram teslimini doğrulamaz. Canlı veri ve 1d domain paritesi, AI'nın sayısal doğruluğu, takip kaydının kalıcılığı, çoklu örnek eşzamanlılığı ve çift hedefe idempotent teslim tamamlanmadı. Otomatik zamanlama/sıklık kullanıcı kararı gerektirir. Bu nedenle yeni özellik deploy edilse bile etkin bir hafta sonu yayını olarak hazır olduğu iddia edilemez.
- Son kod sürümünde deploy/sağlık ve yeni araştırma dosyalarının birleşik hedefli koşusu: **146 passed**.

## Ek gölge bileşenler — 4 Aralık 2026
`weekend_analysis` içine plan, salt-eklemeli Supabase adaptörü, insan incelemeli karar/takip arayüzü ve opt-in CLI eklendi. Bağlı Supabase projesinde `weekend_decisions` tablosu RLS etkin ve service_role SELECT/INSERT ile oluşturuldu; anon/authenticated erişimi, UPDATE ve DELETE yok. Projenin üretim botuna ait olduğu veya REST üzerinden gerçek yazma doğrulanmadı; gerçek karar satırı yazılmadı. Üretim zamanlayıcısı ve Telegram teslimi bağlı değildir. Yerel ortamda Python 3.12 ve gerçek servis kimlik bilgileri yoktur; canlı deploy yapılmamıştır. Hedefli test ve statik kontrollerin son sonucu için oturum çıktısına bakılmalı; önceki tam test koşusu sonraki kod değişikliklerini kapsamaz.

## Baştan sona tekrar denetim — 4 Aralık 2026

1. **Çalışma ağacı ve kaynak:** dal `arena/44031c3e-formation-bot`, taban `84281f8dee085ade38f5caf4f90792eb8d9f2bf0`; çalışma ağacında commit edilmemiş ve Git tarafından henüz izlenmeyen çok sayıda dosya var. Bunlar push edilmediği sürece GitHub CI veya Render bu sürümü göremez. Dosyalar korunmuştur, deploy/push yapılmamıştır.
2. **Ağaç:** `scripts/dosya_haritasi.py --check` 613 Python dosyası, 2.312 statik yerel import ile başarılı. Bu analiz dinamik importları ve çalışma zamanı bağlantısını kanıtlamaz. CI'a haritanın güncellik kontrolü eklendi; ancak henüz uzakta çalıştırılmadı.
3. **Kurulum/konfigürasyon:** Blueprint `requirements-deploy.txt` kurulum scripti, Python 3.12, `python main.py`, `/health`, `checksPass`; 84 env anahtarı içinde tekrar yok. Blueprint mevcut Dashboard servisini otomatik değiştirmez. Yerel Python 3.11 ortamında `pip check`, Ruff ve `git diff --check` başarılı; Python 3.12'de kurulum bu sürüm için doğrulanmadı.
4. **CI/deploy:** GitHub API'ye göre taban main commitindeki son CI (`47357010580`) pytest aşamasında başarısız; önceki main CI başarılıydı. Job logunun indirildiği GitHub Actions sonuç alan adına ortam erişemediğinden hangi testin hata verdiği saptanamadı; başarının/çözümün varsayılmaması gerekir. Manuel deploy workflow yalnız main'de hook çağırır ve CI'ı atlayabilir; hook kabulü deploy tamamlandığını ispatlamaz. Bu dal için yeni CI yok. En son listelenen keep-alive koşusunda GET adımı başarılıydı; bu güncel deploy veya bu çalışma ağacı için kanıt değildir.
5. **Yerel kapılar:** hafta sonu, araştırma köprüleri ve sağlık/shutdown odaklı **77 test geçti**; izole ağsız doktor 89 OK, 7 beklenen yapılandırma/ağ uyarısı, 0 hata verdi. Boş önbellekle CLI `no_eligible_candidate` ve exit 1 döndürdü; yayın yapılmadı. Önceki tam pytest 5997 passed/43 skipped idi; yeni tam test halen devam ediyor ve başlatıldıktan sonra yapılan tüm değişiklikleri içermez.
6. **Canlıya çıkış:** Render Dashboard'da branch, build/start komutları, Python, environment secrets, tek örnek, disk/kalıcılık, deploy sonucundaki commit ve health/readiness kontrol edilmeli. Gerçek Telegram/AI/Exa/KAP, Supabase REST ve bağlı projenin eşleşmesi bu ortamda sınanmadı. Hafta sonu akışı scheduler/Telegram'a bağlı değildir; deploy edilse de otomatik yayın oluşturmaz. Araştırma sonuçları ve AI metni yayın öncesi insan denetimi gerektirir.

## Test sonucu — son kontrol

- Önceki oturumda başlatılan izole tam pytest koşusu: **6030 passed, 43 skipped**, Python 3.11, 1187 saniye. Koşu başladıktan sonra eklenen/değişen kodları tam kapsamıyla doğrulamaz.
- Daha sonra güncel dosyalarda hafta sonu, araştırma köprüleri, deploy/shutdown/health ve AI istemci/kuyruk birleşik testleri: **167 passed**. Ruff, `git diff --check`, import haritası `--check` ve `pip check` başarılı.
- Python 3.12 GitHub CI ve canlı sağlayıcı testleri bu yerel sonuçlardan çıkarılamaz; main'deki başarısız CI'nın nedeni log erişimi bulunmadığından hâlâ bilinmiyor.


Özgün SHA256: `7252f61fb2efd76c305a44d2804e371d5ac6240c640c6b66b32f944cedb4afba`

</details>

<a id="kanit-render-log-2026-12-04"></a>

<details>
<summary>RENDER_LOG_2026-12-04.md — tarihsel tam kayıt</summary>

# Render log incelemesi — 4 Aralık 2026

Kaynak: kullanıcı tarafından verilen `render_loglar_17_21.txt`; 4.406 satır,
14:00:19–17:59:07 UTC (17:00:19–20:59:07 Türkiye saati). Bu bir tek günlük
örneklem; canlı sistemin tamamının doğrulandığını göstermez. Ham log veya sırlar
bu rapora eklenmemiştir. İncelenen dağıtım `84281f8` commit'idir; aşağıdaki kod
onarımları dağıtılana kadar canlı sistem değişmez.

## Bulgular ve yapılan düzeltmeler

1. **KAP taraması:** 48 tekrarlanan hata: finansal raporun hisse eşlemesinde
   `_resolve_single_ticker` gerekli iki sözlük olmadan çağrılıyor. Ardından bir
   tuple tek sembol gibi ele alınıyordu. Eksik argümanlar ve finansal veri
   tazeleme sembollerinin filtrelenmesi düzeltildi. Çok kodlu aynı şirket ve
   evren filtresi için test eklendi. Bu dönem için KAP verisinin tam olduğuna
   dair bir sonuç çıkarılamaz; düzeltmeden sonra arşiv/kapsam kontrol edilmeli.
2. **İleri test:** 20 gece işi hatası, zaman dilimli alarm zamanı ile saat
   dilimsiz `now` karşılaştırması. Saat dilimsiz değerler İstanbul saati olarak
   ele alınıyor, gece varsayılan saati de İstanbul. Ayrıca karşıt zaman dilimi
   durumlarında bar karşılaştırması `Timestamp` ile yapılıyor. Gece işinin
   gerçekten sonucu hesapladığı test edildi; eski raporlar otomatik onarılmadı.
3. **Health bağlantıları:** logda 55 `BrokenPipeError` görüldü; yanıt gövdesi
   yazılırken istemcinin bağlantıyı kapatması yığın izlerini çoğaltıyor. Gövde
   yazımındaki kopmalar yönetiliyor. Yeniden başlatmaların nedeni bu logdan
   kesin belirlenemez.
4. **AI veri kapsamı:** tarih indeksi olmayan saatlik veri, kapsam hesabında
   istisna üretebiliyordu. Böyle bir veri için kapsam bilinmiyor kabul ediliyor;
   sahte kapsam veya mum üretilmiyor.
5. **Günlük veri uyarıları:** aynı sembol ve aynı tatil tarihleri için grafik
   hesabının her adımında tekrarlanan uyarı, süreç içinde bir saatlik aralıkla
   sınırlandı; farklı sembol/tarih ya da sonraki aralık tekrar görünür. Günlük
   satırlar yine aynı kuralla filtrelenir; veri kalitesi kontrolü gevşetilmez.
6. **Telegram:** tekrar, soğuma ve kota gibi bildirim kuralları gerçek ağ
   hatası gibi loglanıp `alerts_failed` sayacına ekleniyordu. Bunlar bilgi
   düzeyinde ve kendi engel sayaçlarında kalır; gerçek/öngörülemeyen hata yine
   uyarı ve hata sayacına girer. Gönderim ve tekrar engelleme kuralları değişmedi.
7. **AI:** altı alarmda ve bir diğer analizde wrapper `validation_failed`, iki
   doğrudan Gemini yedeği `http_error` görünüyor. Logda Gemini yanıtları HTTP
   404; nedeninin model erişimi, model adı veya API yapılandırması olduğu bu
   logdan belirlenemez. Önceki düzeltmeler teknik yorumdaki biçim hatası
   nedeniyle yanıtın atılmasını önlüyor; yasak doğrudan al/sat ve Telegram
   uzunluk kontrolü korunuyor. Sağlayıcı hata loguna HTTP kodu eklendi. Wrapper
   istek protokolü bu incelemede değiştirilmedi. Gerçek yanıtları ve canlı
   Gemini erişimini bu dosyadan doğrulamak mümkün değil.

## Veri ve sembol denetimi

- Altın ve gümüş için `XAUUSD=X` ve `XAGUSD=X` yedişer kez boş dönmüş,
  `GC=F` ve `SI=F` vadeli yedekleri kullanılmış. Spot ve vadeli **aynı seri
  değildir**; bunları sessizce eşdeğer saymak doğru değil. Logda `XAGUSD.IS`
  veya `XAUUSD.IS` denemesi görülmüyor. Bu log dışındaki yollar veya farklı
  sağlayıcılardaki gerçek sembol uygunluğu bu kayıtla kanıtlanamaz. Eşleme
  doğrulanmadan değiştirilmedi.
- Yahoo tarafında tekrarlanan `Invalid Crumb` / HTTP 401 ve crumb HTTP 429
  kayıtları var; açık geçici hata ve “no data” birlikte raporlanırsa geçici
  hata öncelikli sınıflandırıldı. Yahoo hata metni koda iletilmezse teşhis
  hâlâ mümkün olmayabilir. Bu kayıtlar dış sağlayıcı/kota koşullarıyla ilişkili olabilir.
  Koddaki 1 saatlik veri alımı ve yedekler denense de tüm sembollerin fiyat ve
  kimlik doğruluğu bu logdan garanti edilemez.
- 18:35 Türkiye saati planlı turda 57 sembolden 19'u işlendi, 38'i atlandı;
  eksik sonuç yayımlanmayıp önceki snapshot korunmuş. Kayıt, 38 atlanmanın tek
  bir nedenini ispatlamıyor. 20:00 manuel analizinde 57/57 işlenmiş; bu tur
  `analysis_only`, alarm taraması değil. Eski veri ve seans boşluğu uyarıları
  ayrıca incelenmeli; bir kısmı piyasa seansı veya sağlayıcı geçmişinden
  kaynaklanabilir. Son beklenen BIST kapanışı mevcut olduğu doğrulanan seans
  dışı verilerde yanlış yaş uyarısı bastırıldı. Boşlukların tamamı içeride
  korunurken çok sayıda boşluk logda örnek ve toplamla özetleniyor.

## Operasyonel konular

- Supabase salt okunur; kalıcı yazma ve örnek koordinasyonu kapalı. Geçici
  diskteki yeni durum ve bekleyen işler kaybolabilir. Yetki ve kalıcılık
  tercihi işletim ortamında çözülmeli; log tek başına veri kaybını kanıtlamaz.
- Sırlı eski webhook yolu kullanım uyarısı var. `/webhook` + Telegram secret
  header için işletim ayarları ve geçiş doğrulanmalı; loglardan gizli değer
  kopyalanmamalı.
- Render 17:03, 18:15, 18:16, 18:30 ve 19:12 Türkiye saatlerinde instance
  yeniden başlaması bildiriyor; 17:44 civarında ayrıca deploy kaydı var.
  Restart nedenleri bu kesitte belirtilmiyor. Render olayları, health check
  kayıtları ve kaynak grafikleri ile kontrol edilmeli.
- Bu incelemede web, Supabase veya canlı Yahoo/Gemini hesabına sorgu
  gönderilmedi. Canlı kota, API erişimi, veri kimliği ve uçtan uca Telegram
  teslimi ancak gerçek dağıtım sonrası doğrulanabilir.


Özgün SHA256: `312c95e54bcfbf4771b973b10780c6d333d223c59215371aebc128949c34d350`

</details>
