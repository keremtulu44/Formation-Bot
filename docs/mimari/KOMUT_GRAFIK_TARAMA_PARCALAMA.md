# Komutlar → Grafik → Tarama uygulama ve davranış kaydı

**12 Aralık 2026.** Başlangıç kontrol noktası `933a249` (KAP, Doctor ve AI çalışmaları tamamlanmış). Bu tur kaynak planındaki üç sıradaki hedefi uygular; app/notifier sahipliği veya veri politikası düzeltmelerini kapsamaz.

## 1. Uygulama sırası ve yedekler

| Parti | Başlangıç yedeği (Git dışı yerel) | Kapsam |
|---|---|---|
| Komutlar | `var/refactor-backups/commands-01/` | commands.py, SHA256 ve baz commit |
| Grafik | `var/refactor-backups/graphics-01/` | render.py ve SHA256 |
| Tarama | `var/refactor-backups/scan-01/` | scan.py ve SHA256 |

Önce komutlar ayrılıp mevcut kullanıcı yolculukları test edildi. Sonra grafik katmanları ayrılıp çizim testleri çalıştırıldı. Son olarak scan yardımcıları ayrılıp pacing/veri/kapanmış mum testleri koşuldu. Yeni ortak sözleşme testleri ve geniş hedefli setten sonra tam proje regresyonu başlatıldı. Bu yedekler uzak backup değildir. Geri dönüşte yalnız bu turun kapanış commit'i hedeflenmeli; KAP/Doctor/AI veya veri dosyaları toplu resetlenmemelidir.

## 2. Komutlar: registry değil gövdeler taşındı

`bot/commands.py`: **3.563 → 2.489 satır**. Taşınan 25 fonksiyon/sınıf:

| Yeni modül | İçerik |
|---|---|
| `bot/command_handlers/notes.py` | `_komut_not`, `_komut_notlar`, `_komut_not_sonuc`, `_komut_not_sil` |
| `bot/command_handlers/ai.py` | `_komut_ai`, `_ai_isi_calistir`, `_ai_sohbet_chat_id`, `_SohbetKomutu` sınıf fabrikası |
| `bot/command_handlers/charts.py` | Tazelik eşiği/cache/kaynak yardımcıları, tazeleme, grafik komutu/işçileri, özet ve altyazı |
| `bot/command_handlers/manual_scan.py` | Manuel istek oluşturma, tara, mesaj/tamamlanma, istek turu ve bekleme yardımcıları |

**Yerinde kalanlar:** TELEGRAM_KOMUTLARI, public/DM listeleri, setup/listener bağlantısı, `_komut_sohbet` örneğinin oluşturulması, kilit/kuyruk/cooldown sabitleri ve diğer komutlar. Geriye kalan 56 fonksiyon/sınıfın AST'si ve bütün özgün üst-seviye atamalar işlem öncesiyle aynı doğrulandı.

`_SohbetKomutu` sınıfı, `_make__SohbetKomutu(context)` fabrikasında bir defa üretilir; eski konumunda aynı isimle bağlanır. `_komut_sohbet = _SohbetKomutu()` satırı hâlâ yalnız commands içinde çalışır. Handler modülleri ikinci bir registry veya sohbet singleton'ı oluşturmaz.

## 3. Grafik: orkestrasyon ve thread-local sahipliği değişmedi

`grafik/render.py`: **1.542 → 918 satır**.

- `grafik/stabil_layers.py`: `_stabil_katman_gorunmuyor`, `_stabil_ciz`, `_stabil_direnc_ciz`.
- `grafik/zone_layer.py`: `_zone_kunye`, `_zone_ciz`.
- `_guven_satirlari/_guven_ciz`, ana `ciz`/kare akışı ve seri/thread-local kapsam yerinde kalır. Render↔kare döngüsünü yeniden oluşturacak bir taşıma yapılmadı.
- Yeni modüller kendi PALET/SABITLER/_MOD kopyalarını oluşturmaz; context üzerinden mevcut render/core nesnelerini kullanır. Katman çağrısı aynı render kapsamının içinde kalır.
- Render'da kalan 9 fonksiyonun AST'si ve bütün özgün üst-seviye atamalar aynı doğrulandı.

## 4. Tarama: veri/context yardımcıları ayrıldı

`bot/scan.py`: **2.173 → 1.874 satır**.

- `bot/scan_data.py`: `create_yahoo_pacer`, `_repair_intraday_1h`, `fetch_1h_stocks_paced`.
- `bot/scan_context.py`: `_load_domain_runner`, `_completed_domain_frames`, `_domain_results_for_notification`, `_endekse_gore_guc`, `_goreli_guc_satiri`.
- Pacer referansı ve init kilidi scan'de kalır. Yeni gövdenin global ataması `context._yahoo_pacer_ref` alanını günceller; ikinci bir hız bütçesi oluşmaz.
- Domain cache sahipliği ve main üzerinden geç bağlama aynı kalır. Tarama başlatma/kapanış ve manuel istek kuyruğu bu tur yeniden tasarlanmadı.
- `scan_all_stocks` büyük gövdesi kesilmedi. Geriye kalan 12 fonksiyon/sınıfın AST'si ve bütün özgün üst-seviye atamalar aynı doğrulandı.

## 5. Neden alias değil context wrapper?

Bu üç alanda eski modül ve `main` üzerinden yamalanan isimler yaygındır. KAP/AI'deki salt `from yeni import fonksiyon` yaklaşımı burada uygun değildir. Eski modüllerde aynı imzalı wrapper fonksiyonlar kalır ve yeni gövdeye `sys.modules[__name__]` verir.

Yeni gövdeler modül-global okumalarını/yazmalarını `_context.<isim>` olarak yapar. Orijinal `_pkg.X` okuması `_context._pkg.X` olur; main'deki güncel değer hâlâ çağrı anında okunur. Fonksiyon-local importlar, yerel değişkenler ve kapanım/nonlocal isimler değiştirilmez. Bu ayrım sembol tablolarıyla kontrol edilip AST baseline testiyle doğrulanır.

Eski girişlerin özgün docstring ve imzaları korunur. Wrapper bütün positional/keyword-only varsayılanları implementation'a açıkça geçirir. Böylece yeni modül, eski sabitleri import anında ikinci kez kopyalamaz. Implementation fonksiyonları iç API'dir: context ve bütün argümanlar verilmelidir; public girişler eski modüllerdeki wrapper'lardır. Modüller eski commands/scan/render veya main'i geri import etmez. Scan'in özgün fonksiyon-local `bot.app._shutdown_bekle` importu aynı kaldı.

Kaynak gövdesi yorumları/noqa açıklamaları korunmuştur; değişiklik esasen global erişimlerin context'e bağlanmasıdır. Satır aralıkları değiştiği için tarihsel PARCALAMA_KESITI.csv güncel satır haritası olarak kullanılmaz.

### Uyumluluk sınırları

- Wrapper fonksiyonlarının eski modül kimliği ve imzaları korunur; registry aynı wrapper nesnelerine bağlı kalır. Ana dosyadaki özgün registry/izin listesi atamaları AST olarak değişmemiştir.
- Sohbet sınıfı fabrika içinde doğduğu için sınıf/metot `__module__`/`__qualname__` bilgileri değişebilir. Dış pickle/isimle sınıf yükleme tüketicileri ayrıca doğrulanmış değildir. Public handler örneği tekildir.
- Yeni modüller durum sahibi değildir; ancak eski uygulamanın bütün ortak durumunu bağımsız bir servis nesnesine dönüştürmüş de değiliz. Bu, app/notifier sahipliği çalışmasının yerine geçmez.

## 6. Davranış kanıtları

Yeni `tests/test_remaining_extractions.py` **43 vaka** içerir:

- Taşınan 38 gövdenin context erişimini ters normalize ederek özgün AST ile eşitliği; eski wrapper imzalarının aynılığı.
- Not handler'ında yamalı config/clock/main manager'ın kullanılması.
- Registry wrapper kimliği ve tek sohbet örneği; handler tarafında ikinci registry/singleton olmaması.
- Pacer global atamasının eski scan modülünü güncellemesi ve ardışık çağrılarda aynı nesne dönmesi.
- Palet/thread-local kimliği, yamalı grafik tarih/ay yardımcısının yeni gövdeye ulaşması, katmanlarda yeni durum kopyası bulunmaması.
- Yeni modüllerin facade/main'e geri import yapmaması.

Mevcut davranış testleri:

| Kontrol | Sonuç |
|---|---|
| AI sohbet + command user journeys + grafik isteği | 27 geçti (180,69 sn; ilk araç bekleme sınırından sonra logdan tamamlandığı doğrulandı) |
| Grafik gorsel5/sag_serit/gorsel9 | 48 geçti |
| Pacing + candle flow + concurrent command data + not entegrasyonu | 77 geçti |
| Yeni sözleşmeler + tarama/grafik + patch yüzeyi geniş seti | **1.803 geçti (15,86 sn)** |
| Gerçek ağsız Doctor+grafik CLI | **94 OK / 10 uyarı / 0 hata, exit 0**; AKBNK 4h PNG + Stabil direnç çizildi, fotoğraf gönderilmedi |

### Eski/yeni diferansiyel davranış karşılaştırması

Özgün fixture gövdeleri izole namespace içinde çalıştırılıp yeni wrapper çıktılarıyla **28 deterministik senaryoda** karşılaştırıldı; tamamı birebir eşit:

- 10 grafik tazelik eşiği: beş TF × açık/kapalı seans.
- 8 manuel tam-evren kararı: başarılı/hata/iptal/boş durum × iki evren sayısı.
- 3 manuel kuyruk geçişi: sırada iş varken, kuyruk boşken ve biten istek artık aktif iş değilken. Yeni gelen işin korunması ve event durumları da karşılaştırıldı.
- 4 göreli güç girdisi: yükselen/düşen/sıfır/eksik fiyatlar.
- 3 zone tarih etiketi: eksik, hatalı ve geçerli tarih.

Kuyruk senaryoları gerçek uygulama durumuyla değil ayrı Lock/Event/SimpleNamespace nesneleriyle sınandı. Sonuç JSON'u Git dışı `var/dogrulama/three-differential.json` içinde. Ek olarak kaynak sembol tablolarında aynı ad/satırla belirsiz scope eşleşmesi olmadığı kontrol edildi.

Test/veri/log çıktıları Git dışı `var/dogrulama/` altındadır: `three-targeted.log`, `three-smoke.log`, `three-full-regression.log`. Smoke, CI seed yöntemiyle izole DATA_DIR/LOG_DIR ve boş credential'larla çalıştırıldı. Canlı sağlayıcı isteği veya Telegram mesajı gönderilmedi.

**Tam proje regresyonu: 6.589 geçti, 43 atlandı; 1.240,17 sn (20 dk 40 sn), exit 0.** Son introspection kontrolünde wrapper docstring'leri de özgün haliyle korundu ve eşitlik testi eklendi. Bu son metadata düzenlemesinden sonra komut yolculukları, AST/docstring/patch, grafik ve tarama seti tekrar birlikte koşuldu: **1.830 geçti (195,49 sn), exit 0** (`three-final-targeted.log`). Tam koşunun uygulama gövdeleri değişmedi; kapanış hedefli koşusu docstring düzenlemesini de kapsar. Önceki AI snapshot'ındaki 6.523 sonucu bu turun yeni sonucuymuş gibi kullanılmaz.

Son harita **683 Python / 2.484 yerel import bağı**. Repo Ruff, diff whitespace ve harita/envanter freshness kontrolleri başarılı. Format taraması **2.160 dosya: 1.927 geçti, 228 uyarı, 5 üretilmiş envanter, 0 hata**; önceden kayıtlı veri uyarıları korunmuştur. Yeni veri silme/düzeltme kararı verilmedi. Çalışma ayrı bir kapanış commit'iyle mevcut dalda saklanır; otomatik push yapılmaz. Yerel Python 3.11.2 doğrulaması Python 3.12 CI, canlı dağıtım veya dış tüketicilerin evrensel uyumu değildir.
