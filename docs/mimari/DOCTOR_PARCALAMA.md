# Doctor parçalama uygulaması — 12 Aralık 2026

## Kontrol noktası ve kapsam

İlk adım tamamlandı: `962851d` commit'i envanter/kanıt kayıtlarını ve KAP-01–06 uygulamasını birlikte korur. Bu commit oluşturulurken çalışma ağacı temizdi; Doctor bu kontrol noktasının üzerine ayrı değişiklik grubu olarak uygulanmıştır. Otomatik push/uzak yedek oluşturulmadı.

Doctor başlangıç kaynağı, SHA256 ve baz commit kaydı ayrıca Git dışı `var/refactor-backups/doctor-01/` içindedir. Bu yerel kopya uzak yedek değildir. Doctor değişikliğini geri almak için yalnız Doctor commit'i/ilgili dosyalar hedeflenmeli; KAP veya önceki envanter çalışmasına toplu reset uygulanmamalıdır.

Bu tur kaynak planındaki Doctor sınırını uygular: ortak rapor, yerel kontroller ve grafik dumanı. Telegram/Supabase/Render kontrol gövdeleri, env okuma/sır maskeleme yardımcıları ve CLI `main` yerinde kalır. Yeni bir ağ istemcisi, CLI bayrağı veya doğrulama politikası eklenmedi.

## Dosya sahipliği

| Dosya | Sahip olduğu iş | Bilerek sahip olmadığı iş |
|---|---|---|
| `deploy_check.py` | CLI, gerçek REPO_ROOT, env/sır yardımcıları, ağ kontrolleri, eski giriş fonksiyonları | Taşınan yerel/grafik kontrol gövdeleri |
| `operations/doctor/report.py` | DoctorReport, sayaç ve mevcut satır/bölüm çıktı biçimi | Env, kök çözümü, ağ veya grafik |
| `operations/doctor/context.py` | ReportContext, LocalContext, GraphicsContext protokolleri | Çalışma durumu veya singleton |
| `operations/doctor/local.py` | kontrol_repo ve kontrol_bagimlilik_guvenligi | Depo kökünü __file__ üzerinden tahmin etmek |
| `operations/doctor/graphics.py` | kontrol_grafik ve iki grafik yardımcısı | Kendiliğinden ağdan veri çekmek veya mesaj izni vermek |

Bağımlılık yönü: CLI → kontroller/rapor; kontroller → context protokolleri. Hiçbir bileşen `deploy_check` modülünü geri import etmez. CLI hem import edildiğinde hem `__main__` çalıştığında `sys.modules[__name__]` nesnesini çağrı anında geçirir. İkinci bir deploy_check örneği yüklenmez.

## Kritik sözleşmeler

### Tek sayaç

CLI'nin `_rapor` örneği bir `DoctorReport` nesnesidir; `_sayac` başlangıçta onun `counts` sözlüğüne alias'tır. Eski test/kullanıcı `_sayac` nesnesini yeniden atarsa `satir` bu sözlüğü rapora yeniden bağlar ve aynı sözlüğü artırır. Böylece yerel/grafik/ağ kontrolleri ayrı sayaç üretmez. `bolum` sayaç artırmaz. Rapor örneklerinin default sözlükleri birbirinden bağımsızdır.

CLI özet/exit hesabı değiştirilmedi. Mevcut davranış korunur: aynı Python sürecinde art arda `main()` çağrısı otomatik sayaç resetlemez. Bu araç seri CLI kullanımına yöneliktir; paralel oturum izolasyonu eklenmiş sayılmaz. Bağımsız doğrudan bileşen kullanımında ayrı context ve rapor verilebilir.

### Depo kökü ve geç bağlama

`REPO_ROOT`, CLI'de `Path(__file__).resolve().parent` olarak kalır. Yerel kontrol `context.REPO_ROOT` kullanır; `operations/doctor` yanlışlıkla repo kabul edilmez. `metadata`, `satir`, `bolum`, grafik yardımcıları ve `_kisa` da context üzerinden çağrı anında çözülür. Eski `deploy_check.kontrol_*` imzaları aynıdır ve eski patch noktaları korunur. Fonksiyon gövdeleri yalnız bu global okumaları context erişimine dönüştürülmüştür.

### Ağ ve sır güvenliği

`--skip-network`, `--send-test-message`, `--test-endpoint`, eski `--test-key` ve bunların reddedilen birleşimleri CLI main gövdesinde aynen kalır. Grafik kontrolü yalnız cache verisi okur. Fotoğraf yalnız mevcut opt-in ve token/hedef koşullarında denenir. `_kisa` taşınmadı; yeni grafik bileşeni sır maskeleme işlevinin CLI'deki güncel halini çağırır. Bu uygulama sırasında gerçek mesaj ve canlı sağlayıcı çağrısı yapılmadı.

## Doğrulama kanıtı

- Önce mevcut Doctor testleri: **104 geçti**.
- Ardından yeni 13 vaka ile: **117 geçti (1,68 sn)**.
- Statik baseline: taşınan beş fonksiyonun gövdeleri ve `main` için işlem öncesi AST hash'i/imzalar `tests/fixtures/doctor_ast_baseline.json` içinde. Test context erişimini ters normalize edip eski gövde ile karşılaştırır; böylece kontrol mantığı/sabit/metin değişiklikleri yakalanır. `main` gövdesi doğrudan eşit olmalıdır.
- Yeni vakalar: çıktı biçimi/bağımsız raporlar, `_sayac` yeniden ataması, yamalı repo kökü ve callback, yamalı sır maskeleme, gönderimsiz grafik yolu, bütün ağ girişlerinin skip-network ile engellenmesi ve CLI'ye geri import yasağı.
- Gerçek CLI smoke: CI ile aynı AKBNK seed hazırlama yöntemi, izole DATA_DIR/LOG_DIR, olmayan env dosyası, boş Telegram/Supabase ayarları, `--skip-network --grafik-test`. Sonuç **94 OK / 10 uyarı / 0 hata, exit 0**. AKBNK 4h karesi üretildi; Stabil direnç çizildi; “Fotoğraf gönderilmedi” doğrulandı. Uyarılar atlanan/yapılandırılmamış servislerin hazır olduğu anlamına gelmez.
- Loglar Git dışı: `var/dogrulama/doctor-01-tests.log`, `var/dogrulama/doctor-01-smoke.log`.

Tam proje regresyonunun önceki KAP snapshot'ındaki 6.464 sonucu Doctor sonrası yeni tam paket sonucu olarak gösterilemez. Bu turdaki ek hedefli kontroller ve güncel statik envanter sonucu NITELENDIRME.md kapanış kaydında ayrıca raporlanır. Yerel ortam Python 3.11.2; canlı servis veya Python 3.12 CI sonucu bu çalışma tarafından kanıtlanmış değildir.
