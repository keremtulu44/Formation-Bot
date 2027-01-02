# CI hızlandırma, bağımlılık kapıları ve test yerleşimi — 2 Ocak 2027

Bu belge, 2 Ocak 2027'de bu depoda yapılan **CI/araç turunun** kaydıdır.
Kapsam: `.github/workflows/ci.yml`, `requirements-deploy.lock`, `LICENSE`,
`scripts/install_dev_env.sh`, `tests/regresyon/`, `ruff.toml` ve ilgili dokümanlar.
**Kapsam dışı:** depo ağırlığı (Git LFS, `docs/arastirma/` 103 MB, dış depoya
taşıma) — o dosyalara dokunulmadı. Uygulama davranışı (alarm mantığı, sağlayıcı,
gönderim) değişmedi.

## 1. Yapılanlar

| # | Değişiklik | Dosya | Gerekçe |
|---|---|---|---|
| 1 | PR pytest adımı paralel + raporlamalı: `-n auto --maxfail=1 -rs --durations=15` | `.github/workflows/ci.yml` | Seri koşu ~21 dk idi; 4 çekirdekli koşucuda xdist ile ~7 dk. `--maxfail=1` ilk hatada durur, `-rs` atlama nedenini, `--durations=15` en yavaş testleri yazar. |
| 2 | Kapsam ölçümü ayrı adıma taşındı, PR dışında koşar | `.github/workflows/ci.yml` | `--cov` koşuyu ~2 kat yavaşlatıp xdist kazancını yiyordu (ilk ölçüm **18 dk 51 sn**). Adım: `--cov=domain_engines --cov=patterns --cov=notification_delivery --cov=state --cov-fail-under=88`. |
| 3 | Haftalık `schedule` (Pazartesi 04:00 UTC) | `.github/workflows/ci.yml` | PR'da atlanan kapsam adımı ve PR'da uyarıya düşen kilit kontrolü push olmadan da bir kez koşar. |
| 4 | Action'lar SHA'ya sabit + `# vN` yorumu; `ubuntu-24.04` | `.github/workflows/ci.yml` | Tag taşınabilir; SHA sabit. `actions/checkout@3d3c42e5…` (v7.0.1), `setup-python@6d4fd22b…` (v7.1.0), `upload-artifact@cf430e03…` (v7.0.2). Node 24 çalışma zamanı koşulu testle korunur. |
| 5 | Bağımlılık kilidi kapısı | `.github/workflows/ci.yml`, `requirements-deploy.lock` | `uv pip compile requirements-deploy.txt --python-version 3.12 --generate-hashes --no-annotate` çıktısıyla repo kilidi karşılaştırılır (yorum satırları hariç). 68 paket, hash'li. |
| 6 | OSV taraması | `.github/workflows/ci.yml` | `pip-audit -r requirements-deploy.txt`. |
| 7 | Kilit kapısı davranışı: PR'da uyarı, diğer olaylarda hata | `.github/workflows/ci.yml` | PyPI'da çıkan **transitif** sürüm (2 Ocak 2027: `pyjwt 2.15.1 → 2.16.0`) ilgisiz PR'ı kırmızıya çevirmesin. Kilit hash'li pin olduğu için kurulum tekrarlanabilir kalır; bayatlık tazelik sorunudur. |
| 8 | Dependabot (yalnız `github-actions`, haftalık) | `.github/dependabot.yml` | Action yükseltmeleri PR ile gelsin; tag'ı elle değiştirmek gerekmesin. |
| 9 | MIT lisansı + README bölümü | `LICENSE`, `README.md` | Depo public ve `licenseInfo: null` idi. |
| 10 | Geliştirme ortamı kurulum betiği (`uv` + 3.12) | `scripts/install_dev_env.sh` | Yerelde 3.11.2 ile 3.12 hedefi karışıyordu; `--check` modu sürüm/env doğrular. |
| 11 | Bağımsız regresyon scriptleri `tests/regresyon/` altına taşındı | 7 script + `README.md` | `tests/test_*.py` olarak duruyorlardı ama `pytest` koşusuna girmiyorlardı (yanıltıcı). `pytest.ini` ile `test_*.py`/`*_test.py` deseni netleştirildi. |
| 12 | Yeni ruff kuralı `TID251`: `main` modülüne import yasak | `ruff.toml` | `bot/*` modülleri `main`'e `_pkg` facade'i üzerinden bağlanıyor; yeni `import main` bağımlılığı kalıcılaştırır. Mevcut 13 üretim modülü + testler `per-file-ignores` ile taşınıyor. |
| 13 | Doküman sayıları ve yolları güncellendi | `docs/README.md`, `docs/YAPI.md`, `docs/kurulum/*`, `docs/rehber/*`, `docs/tasarim/*` | Taşınan script yolları, test sayıları, yeni araçlar. |
| 14 | Üretilen kayıtlar yenilendi | `docs/mimari/DOSYA_HARITASI.html`, `KOD_KONU_DIZINI.csv`, `envanter/*` | 709 `.py`, 2.533 statik import, 1.878 envanter satırı, 373 konu girdisi. |

## 2. CI kanıtları

| Koşu | Olay | SHA | Sonuç |
|---|---|---|---|
| 53305642219 | pull_request | `e468b5a` | **failure** — adım 11 "Dosya ve küme nitelendirmesi güncel mi?" (envanter yalnız izlenen dosyaları sayıyordu; `git ls-files -z --cached --others --exclude-standard` ile düzeltildi, `98bc3d2`) |
| 53305970394 | pull_request | `98bc3d2` | **success** |
| 53305966492 | push | `98bc3d2` | (iptal edilemedi, 403) — `a39c29d` push'u ile gereksiz kaldı |
| 53308515256 | pull_request | `a39c29d` | **failure** — kilit kapısı: `pyjwt 2.15.1 → 2.16.0` PyPI yayını. Kilit tazelendi + kapı PR'da uyarıya çevrildi. |
| 53308511280 | push | `a39c29d` | **failure** — aynı kilit bayatlaması (push'ta kapı bilerek hata verir). |
| **53310486849** | **pull_request** | `5518965` | **success — 7 dk 51 sn** (kapsam adımı PR'da atlandı; kilit kapısı, pip-audit, ruff, envanter, pytest, regresyon, duman yeşil) |
| **53310481676** | **push** | `5518965` | **success — 22 dk 47 sn** (kapsam adımı dahil; `--cov-fail-under=88` geçti) |

`98bc3d2` push koşusunda adım süreleri: toplam **20 dk 05 sn**; pytest adımı
**18 dk 51 sn** (kapsam ölçümüyle), ruff 4 sn, pip-audit 9 sn, envanter 13 sn,
regresyon/duman 4–7 sn. Kapsam adımının ayrılmasının gerekçesi budur.

Sonuç: PR koşusu **20 dk 05 sn → 7 dk 51 sn** (kapsam PR dışında olduğu için),
push koşusu 22 dk 47 sn (kapsam + testler birlikte). Yani PR geri bildirimi ~2,6 kat
hızlandı, kapsam zorunluluğu kaybolmadı (push + haftalık schedule).

Sonraki commit'lerde aynı desen tekrarlandı: `b79b28d` PR koşusu success
(15:02:38Z), `4f19490` PR koşusu success (15:12:35Z) ve push koşusu success
(15:30:48Z). PR/push koşuları aynı anda başladığı için süreler ~8–10 dk ve
~26 dk'ya çıktı; tek başına koşan push'ta 22 dk 47 sn idi. Süre farkı koşucuyu
paylaşmaktan, kapsam adımından değil.

## 3. Yerel doğrulama (Python 3.11.2 — hedef 3.12 DEĞİL)

`DATA_DIR=/tmp/fb-data`, `LOG_DIR=/tmp/fb-logs`, Telegram/Supabase env alanları boş.

- İlk koşu (`pytest -q -n 2`): 6.775 geçti / 44 atlandı; 3 test + 2 setup hatası
  yalnız `mcp`/`uvicorn` kurulu olmadığı içindi.
- **Aynı ortamda `bash scripts/install_deploy_dependencies.sh` çalıştırıldıktan
  sonra** (mcp 1.30.0, uvicorn 0.41.0, pyjwt 2.16.0 kuruldu):
  `tests/test_mcp_server.py` **22 passed**,
  `tests/test_python_environment_policy.py` **5 passed**. Yani bu iki kırmızı
  depodan değil, sandbox ortamından geliyordu.
- **Son tam koşu** (`pytest -q -n auto --maxfail=1 -rs --durations=15`):
  **6.785 geçti / 44 atlandı / 0 başarısız**, 471,82 sn (7 dk 51 sn).
- Kapsam koşusu (`--cov=…`, eşik 88): TOTAL **%91,01** (11.794 ifade / 1.060
  karşılanmayan) — eşik geçti.
- `ruff check .` temiz; `scripts/dosya_haritasi.py --check`,
  `scripts/nitelendirme_envanteri.py --check`, `scripts/kod_konu_dizini.py --check`
  temiz; `scripts/dosya_dogrulama.py` 1.877 dosyada **0 hata**, 228 uyarı
  dosyası (tür sayıları: 227 `bar_sifir_hacim`, 1 `bar_ohlc_geometri`,
  1 PowerShell kontrolü yok).
  `yerel_belge_hedefi_yok` **0** (bu turdan önce 2 idi).

## 4. Kararlar

### 4.1 Kapsam eşiği 88, ölçüm PR dışında

Ölçülen taban %91. Eşik 88, küçük kaymalar kırmızıya dönüşmesin diye. Dal
kapsamı (`--cov-branch`) bilinçli kapalı: koşuyu ~2 kat daha yavaşlatıyor
(15 dakikada %5 ilerleme ölçüldü, durduruldu).

### 4.2 Kilit kapısı: PR'da uyarı

Kilit, canlı kurulumun çözümlemesini hash'li pinler. Bayatlaması kurulumu bozmaz;
yalnız kilit eskimiştir. PR'da `::warning`, `push`/`schedule`/`workflow_dispatch`
olaylarında `::error`. Yenileme komutu hata mesajında yazılıdır.

**Yerel tuzak:** `uv pip compile -o requirements-deploy.lock` **var olan çıktı
dosyasını tercih olarak kullanır**; kilidi yerinde yenilerken yeni transitif sürüm
kilide girmez (bu turda iki kez denendi, iki kez `pyjwt 2.15.1` kaldı). Tazelemek
için dosyayı silin ya da geçici yola yazıp taşıyın. Not `requirements-deploy.lock`
başlığına da yazıldı.

### 4.3 Ruff kural seti genişletilmedi

`ruff check . --select B023,BLE001,UP006` sayımları: **B023 182, BLE001 308,
UP006 722**. Karar: kural seti **aynı** (`F`, `E9`, `S110`, `TID251`).

| Kural | Bulgu | Karar | Gerekçe |
|---|---|---|---|
| `B023` (döngü değişkeni closure'a kaçıyor) | 182 | Kapalı — takip işi | Gerçek hata sınıfı; ancak 182 düzeltme tek turda yapılmaz. Ayrı PR: her bulgu ya parametre olarak geçirilir ya da gerekçeyle işaretlenir. |
| `BLE001` (`except Exception`) | 308 | Kapalı — bilinçli | Depoda **502 `# noqa: BLE001`** işareti zaten var; yani geniş yakalama kasıtlı fallback'lerin parçası. Açmak 308 yeni `# noqa` ya da 308 davranış değişikliği demek. Bu turda kapsam dışı. |
| `UP006` (`typing.List` → `list`) | 722 | Kapalı — kozmetik | 3.12'de çalışma zamanı etkisi yok; 722 satırlık modernizasyon gerçek hataları gölgeler. |

`RUF100` (kullanılmayan `noqa`) seçili olmadığı için 502 `BLE001` işareti bugün
etkisizdir; `BLE001` açılırsa anlamlı hâle gelirler. Bu, bilinçli bir borçtur.

### 4.4 Belgelenmiş ama kodda karşılığı olmayan "AI alarm SQLite kuyruğu"

Ayrıntı: `docs/mimari/NITELENDIRME.md` → "Belgelenmiş ama kodda karşılığı
olmayan özellikler — 2 Ocak 2027". Özet: `AI_ALARM_KUYRUK_*` env değişkenleri,
`ai_alarm_kuyrugu.sqlite`, `AlarmJobStore`, `bot/ai_alarm_bridge.py`,
`ai_prompt/alarm_queue.py`, `ai_prompt/alarm_validation.py` ve
`tests/test_ai_alarm_queue.py` bu checkout'ta **yok**; üç modül `git log
--diff-filter=D` ile de arandı, geçmişte hiç var olmamış. Kodda var olan:
`notification_delivery.py::DeliveryOutbox.reserve/reserve_public`,
`notifier/api.py::_ai_kuyruguna_devredildi`, `bot/scan.py` sayacı — yani ayırma
ve erteleme altyapısı var, işi kuyruğa koyan worker yok. `docs/mimari/README.md`
ve `BAKIM.md` düzeltildi; 4 belgeye uyarı bloğu eklendi.

## 5. Bu turun sınırı

- Yerel Python **3.11.2**; hedef 3.12. 3.12 CI/canlı kanıtı bu belgeden çıkmaz.
- Render Dashboard ayarları, gerçek Telegram teslimi, Supabase canlı bağlantısı
  doğrulanmadı.
- Depo ağırlığı (LFS, `docs/arastirma/` 103 MB, dış depoya taşıma) kapsam dışı.
- `gh repo edit --description` 403 döndü (token admin değil); repo açıklaması boş.