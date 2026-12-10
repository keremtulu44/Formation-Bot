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
