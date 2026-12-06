# Hafta sonu çalışması — bağlantı ve deploy denetimi

> **6 Aralık güncellemesi:** Bu belge geçmiş denetimleri ve o anki koşulları
> kaydeder. Exa ile ilgili tarihli maddeler güncel bağlantıyı anlatmaz; gölge
> haber yolu şimdi ApiWrapper `web` modelini kullanır ve ayrı bot Exa anahtarı
> istemez. Güncel kapsam ve canlı doğrulama sınırları için
> [deploy denetimine](DEPLOY_DENETIMI_2026-12-06.md) bakın.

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
