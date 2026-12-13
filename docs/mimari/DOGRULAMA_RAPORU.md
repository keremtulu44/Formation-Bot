# Tüm dosyalarda ayrıntılı doğrulama — 12 Aralık 2026

[Nitelendirme merkezi](NITELENDIRME.md) · [Dosya bazında sonuçlar](envanter/DOGRULAMA.csv) · [Makine özeti](envanter/DOGRULAMA_OZET.json)

## Ne doğrulandı?

Git indeksindeki **tüm dosyalar** türüne uygun kontrol satırı aldı. Üretilen envanter/denetim raporları kendi kendini hash'leyen döngüye sokulmamak için ayrı `uretilmis_envanter` statüsündedir; bunlar kontrolü geçmiş kaynak dosya gibi sayılmaz. Güncel kesin dosya sayıları ve her kaynağın denetim anındaki SHA256'sı CSV/JSON'dadır.

**Bu çalışma tüm dosyaların semantik olarak doğru, canlıda etkin veya silinmeye uygun olduğunu onaylamaz.** Format ve statik bütünlük kapsamı tüm dosyalarda; davranış doğrulaması testlerin kapsadığı senaryolarda; üretim/provider/restore doğrulaması ise açık durumdadır.

## Tür bazında kapsam

| Tür | Uygulanan kontrol | Kanıtlamadığı şey |
|---|---|---|
| Python | Her dosyada AST parse; repo genelinde pinli Ruff; test toplama; hedefli ve tam test koşusu aşağıda | Tüm fonksiyon yollarının çalışması, dinamik import başarısı veya canlı etkinlik |
| CSV / CSV.gz | Tüm satırlar akış halinde okunur; gzip CRC/sonuna kadar açılma, başlık ve kolon sayısı | Ölçüm yöntemi ve her rapor kolonunun istatistiksel doğruluğu |
| OHLC içeren tablo/JSON | Sonlu sayısal fiyat, pozitiflik, low/high sınırları, hacim kontrolü; tanınan zaman alanları | Provider'ın fiyatı doğru olması, split düzeltmesi, seans veya native/resample doğruluğu |
| Tek-seri veri klasörleri | backfill_data, capraz_piyasa_data ve bot_data için zaman sırası/tekrar/saat dilimi | Beklenen tüm seans/barların varlığı; arşiv güncelliği |
| Araştırma olay tabloları | OHLC geometri ve tanınan timestamp parse | Aynı mum birçok olay/model için bulunabilir: global benzersizlik/sıra şartı **uygulanmadı** |
| JSON | Parse, tekrarlı anahtar ve standart dışı NaN/Infinity uyarısı | Uygulamaya özel her şema ve alanın semantiği |
| PNG | Pillow ile her dosyanın yapı/bütünlük doğrulaması, boyutlar | Grafikteki işaretin doğru olaya konduğu veya metnin okunaklı olduğu |
| ZIP | Üye CRC kontrolü; arşiv diske çıkarılmaz | İçteki örneklerin analitik doğruluğu |
| PDF | Strict parse ve sayfa ağacı | Görsel içerik veya rapor iddiaları |
| YAML | Safe parse | GitHub Actions/Render sunucusunun ayarları kabul etmesi veya uygulanmış olması |
| TOML, INI, systemd | Parser ile okuma | Gerçek servis başlangıcı/izinler |
| SQL | pglast ile PostgreSQL gramer kontrolü | Gerçek DB migration, RLS/izin ve veri kaybı güvenliği; SQL çalıştırılmadı |
| Shell | `bash -n`; çalıştırma yok | Kurulum betiğinin hedef işletim sistemindeki etkileri |
| Markdown | UTF-8 ve raporlanan göreli inline dosya bağlantısının hedef varlığı | Anchor başlıkları, reference-style/HTML linkleri, HTTP linkleri ve kod blokları kapsam dışı |
| HTML | UTF-8 ve HTML tokenize | Tarayıcı/JS etkileşim testi |
| PowerShell | Yalnız UTF-8 okunabilirlik | Parser/Windows yürütme ortamı yok; açık uyarı olarak raporlanır |
| Diğer metinler | UTF-8 okunabilirlik | Domain TXT matematiği, bağımlılık güvenlik advisories veya bütün ayar semantiği |

## Veri taraması sonuçları

- CSV tablolarında **3.016.465 satır** okundu.
- OHLC alanları tanınan veri/olay tablolarında **1.477.908 kayıt** incelendi. Bunlar benzersiz piyasa mumu sayısı değildir; olay tabloları tekrar içerebilir.
- Kaynak içerik kontrollerinde **0 hata, 228 uyarı** (geçen dosya sayısı yeni belgelerle birlikte makine özetinde güncellenir); 5 üretilmiş envanter çıktısı öz-denetim döngüsü dışında. Uyarı başlıkları örtüşebilir. Kesin dağılım makine özetindedir.
- **227 dosyada sıfır hacim** var. Bazı sağlayıcı/sembol türlerinde beklenen olabilir; sıfır hacim tek başına dosyayı geçersiz veya kullanılmaz yapmaz. İşaretler görünür bırakıldı.
- **1 dosyada OHLC geometri uyarısı** var: aşağıdaki D-01.
- PowerShell dosyası için yürütücü/gramer doğrulaması yapılmadığı açıkça işaretlendi.
- Araştırma tablolarının çoklu olay yapısı nedeniyle ilk denemedeki global sıra/tekrar uyarıları yanlış yorumlanmaması için kontrol, tek seri klasörleriyle sınırlandı; testle korundu. Ham veri hatası ile kontrol varsayımı ayrıldı.

### D-01 — USDTRY günlük serisinde 31 geometri uyuşmazlığı

Dosya: `capraz_piyasa_data/USDTRY_1d.csv.gz`; toplam 1.300 satır, 31 satırda `low <= open/close <= high` kuralı bozuluyor. Satır numaraları başlık dahil metin satırıdır:

| Satır | Tarih | Open | High | Low | Close |
|---|---|---|---|---|---|
| 9 | 2021-11-09 | 9.6896696091 | 9.7321100235 | 9.6861000061 | 9.6831598282 |
| 110 | 2022-03-30 | 14.5692501068 | 14.6816797256 | 14.5914497375 | 14.5692501068 |
| 113 | 2022-04-04 | 14.6740398407 | 14.7144403458 | 14.6748399734 | 14.6740398407 |

**Etki:** Low/high kullanan analizlerde kaynak kontrolü gerekir. Bunun sağlayıcı düzeltmesi, farklı fiyat tanımı veya aktarım sorunu olduğu burada belirlenmedi. Bu dosyayı kullanan bütün deneylerin yanlış olduğu sonucu çıkarılamaz. **İşlem:** Veri değiştirilmedi/silinmedi; sağlayıcı ve arşiv manifestiyle karşılaştırma bekliyor. Bu bulguya rağmen dosya `hata` değil `uyari` statüsündedir; format sağlam, finansal tutarlılık şüphelidir.

## Test ve ortam kanıtı

- Ortam Python **3.11.2**; repo hedefi `.python-version` ile **3.12**. Bu yerel sonuçlar Python 3.12 CI/deploy sonucu yerine geçmez.
- Canlı/CI bağımlılıkları `requirements-deploy.txt` ve Ruff `requirements-dev.txt` üzerinden izole `.venv` ortamına kuruldu. `pip check`: başarılı.
- Ek içerik denetimi bağımlılıkları ayrı `requirements-audit.txt` içinde; canlı deploy zincirine eklenmedi.
- Repo genelinde `ruff check .`: başarılı. **638 Python dosyasında AST** kontrolü var.
- Test toplama: **6.439 test** (bu tur eklenen 6 doğrulayıcı testi dahil) hatasız toplandı.
- Normal conftest ile hedefli set: **156 geçti**. Kapsam: karne, ileri test, history, ana teslim outbox'ı, AI kuyruğu ve yeni denetim testleri. Önceki bağımlılık eksikliği bu turda giderildi; bu set `--noconftest` olmadan çalıştı.
- Çevrimdışı kurulum/grafik doktoru (`--skip-network --grafik-test`): **94 tamam, 10 uyarı, 0 hata**, exit 0; fotoğraf gönderilmedi. Bu sonuç credentials veya canlı servisin hazır olduğunu kanıtlamaz.
- Pytest dışında tutulan bağımsız scriptlerden tarama_zamani (**102/102**), triangle, breakout, flag ve pennant **exit 0** ile geçti.
- Tam pytest süreci **exit 0** ile tamamlandı: **6.388 geçti, 43 atlandı**, **1.266,05 saniye**. Koşu başlangıcından sonra eklenen/güncellenen denetim testleri son hedefli çalışmada ayrıca doğrulandı: **15 geçti**. Sonuçlar örtüşür, toplanarak benzersiz toplam diye sunulmaz. Kaynak/test dosyaları denetim turu boyunca değiştiğinden bu, final snapshot için yeni bir tam koşu veya Python 3.12 CI yerine geçmez.

Log ve JUnit çalışma çıktıları `var/dogrulama/` altında, Git dışındadır. Rapor ham log/kimlik/secret yayımlamaz. Test komutuna Telegram ve Supabase credentials boş verilmiştir; testlerin sahte istemci kullanan provider senaryoları gerçek provider doğrulaması değildir. Ağ seviyesinde izolasyon uygulandığı iddia edilmez.

## Yeniden üretim

```bash
# İzole ortama, gerektikçe:
.venv/bin/pip install -r requirements-audit.txt
.venv/bin/python scripts/dosya_dogrulama.py
python scripts/dosya_haritasi.py
python scripts/nitelendirme_envanteri.py
python scripts/dosya_haritasi.py --check
python scripts/nitelendirme_envanteri.py --check
```

Yeni dosyalar önce Git indeksine alınır; denetim yeni çıktılar eklenince yeniden çalıştırılır. Kontrol aracı hata olan dosyaları raporlayıp exit 1 verir; uyarıları saklamaz ama exit 0 bırakır. Uyarı sayısı kalite puanı değildir. Denetim çıktıları da inceleme kaydıdır; kaynağın SHA256'sı değişmişse önceki doğrulama yeni içerik için kanıt değildir.

## Açık kalan doğrulamalar

Her dosyanın iş amacının/algoritmasının satır satır semantik incelemesi; her araştırmanın yöntem/anti-lookahead/manifest yeniden üretimi; gerçek provider fiyat paritesi ve tam seans eksiksizliği; PowerShell parser/Windows deneyi; SQL migration ve RLS; canlı deploy SHA, teslim ve yeni diskte restore. Bu sınırlar varken bütün dosyalar için koşulsuz “doğru ve güvenli” onayı verilemez.

## Kapanış durumu

Dosya format/statik taraması, hedefli kontroller ve başlatılmış tam pytest süreci tamamlandı. Tam koşu 6.388 geçti / 43 atlandı ile exit 0 verdi; test çıktısı `var/dogrulama/pytest.log`, JUnit `var/dogrulama/pytest.xml`. Son 15 denetim testi de ayrıca geçti. Python 3.12 CI, gerçek restore ve semantik inceleme açık kapılardır.

## Belge sadeleştirmesi kapanış kontrolleri — 12 Aralık 2026

- Docs girişi 596 dosya / 123 Markdown / 167 PNG / 306 diğer dosyayı ve okuma rotalarını gösterir. Başlangıç 687 dosyaya göre net 91 azalma; Git geçmişi temizlenmedi.
- Dokuz tarihsel deploy raporu tek karar/kanıt merkezinde; özgün gövdeler (yönlendirilen inline link hedefleri hariç) ve SHA256 izleri karşılaştırıldı. Yeni ana sonuçlar ile tarihli ekler ayrıdır.
- Geniş eski hedef-ağaç planı kaldırıldı; kalan öneri/uyarılar BAKIM.md açık işler bölümünde. Aktif AI/hafta sonu/temiz-alarm ürün sözleşmeleri açık kapılar taşıdığı için korunur.
- Araştırma girişi yedi konu rotasıdır. Ayrı replay çıktı dizini ana derlemeye alındı. Alt klasör raporları özgün ölçüm/test kanıtı olarak korunur; bütün araştırma sonuçlarının bilimsel yeniden değerlendirmesi yapılmış sayılmaz.
- Araştırma CSV/JSON/CSV.gz içerik hash taramasında iki birebir tekrar grubu bulundu: iki koşudaki hacim_0930.json ve gölge zincirde kapi_karari/kapi_karari_faz8.json. Ayrı deney/faz kaynak kimliği nedeniyle silinmedi. Diğer özgün CSV/JSON kaynakları da korunur; dosya türleri için sayısal kota uygulanmaz.
- Kalan pano/üretici girdi yolları ve açıklamalı örnekler korundu. Görsel çalışma boyunca 77 PNG kaldırıldı; temsilî gerçek veri, önce/sonra ve sentetik örnek ayrımı belgelerde açık.
- README + docs Markdown kod blokları dışındaki 631 göreli inline dosya hedefinde 0 kırık bağlantı. Anchor, dış HTTP erişimi ve reference-style/HTML hedefler bu sayıya dahil değil.
- Hedefli veri/saklama/güvenlik seti 45 geçti (0,47 sn); envanter sözleşmesi 4 geçti (0,18 sn). Ruff, import haritası ve 21 grup lineage check geçti. Format/envanter dosyaları yeniden üretildi; eski replay kesitleri güncel satır haritası sayılmaz.
- Tam regresyon tamamlandı: **6.609 geçti, 43 atlandı, 0 başarısız; 1.227,92 sn (20 dk 27 sn), exit 0**. Log: var/dogrulama/retention-full.log. Bu yerel Python 3.11 sonucu hedef Python 3.12 CI veya canlı sağlayıcı/teslim doğrulaması değildir. Log ve yerel yedekler Git dışıdır, uzak üretim backup kanıtı değildir.

## İkinci sadeleştirme — 12 Aralık 2026

Deploy merkezindeki 1.332 satırlık tarihsel tekrar 94 satırlık karar/ders/uyarı metnine indirildi; eski tam metin Git `917510e` sürümünde. Eski bölüm anchor kimlikleri geçiş için korunuyor. SHA256 eşitliğiyle 13 ek PNG kopyası kaldırıldı; açıkça isimlendirilmiş Python/pano girdileri korundu. Eşlemeler grafik tasarımında, ek kopyalar/hash listesi Git dışı `var/refactor-backups/docs-lean-01/` içinde. JSON sayımları özgün koşu kaydıdır, mevcut PNG sayısı diye sunulmaz. Üretim kodu ve özgün CSV ölçümleri değiştirilmedi. Docs güncel toplamı 583 dosya / 123 Markdown / 154 PNG. Önceki tam regresyon 6.609 geçti / 43 atlandı sonucu bu belge turunda yeni bir tam koşu yapılmış sayılmaz.
