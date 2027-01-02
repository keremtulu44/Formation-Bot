# Yerel Kurulum ve Test Rehberi

## 🚨 Termux İçin Önemli - 2 Farklı Build Hatası

### Hata 1: Pandas Build Hatası
Termux'ta Python 3.14 ile `pandas==2.2.2` build hatası:
```
npy_math_complex.c.src:432 cpowf undeclared
```
**Çözüm:** `pkg install python-numpy python-pandas` + venv `--system-site-packages`

### Hata 2: Borsapy / Jiter / Rust Hatası (YENİ)
```
borsapy -> openai -> jiter -> maturin -> rustc
Target triple not supported by rustup: aarch64-unknown-linux-android
ERROR: Failed to build 'jiter'
```
**Çözüm:** Borsapy'yi Termux'ta kurma! Yfinance yeterli. İstersen `--no-deps` ile.

### Termux Hızlı Kurulum (Önerilen - Güncel)

```bash
# Termux'u aç

pkg update -y
pkg install python python-numpy python-pandas git -y

cd ~
cd Formation-Bot
git checkout main
git pull origin main

# Venv --system-site-packages ile (pkg paketlerini görsün)
python -m venv venv --system-site-packages
source venv/bin/activate

# Sadece yfinance ve hafif paketler (borsapy YOK!)
pip install --upgrade pip
pip install yfinance python-dotenv pytz requests

# Klasörler
mkdir -p bot_data logs
cp .env.example .env

# Test
python -c "import pandas, numpy, yfinance; print('ok')"
python tests/regresyon/triangle.py
PYTHONPATH=. python scripts/diagnostics/collective_test.py
```

**Borsapy opsiyonel (gerek yok):**
```bash
# Sadece ticker için, openai olmadan
pip install borsapy --no-deps
```

**Otomatik script:**
```bash
bash setup-termux.sh
# Script borsapy'yi sormadan atlar, yfinance ile devam eder
```

### Neden?

- `pkg install python-numpy python-pandas` = Termux'un kendi derlediği prebuilt, build yok
- `pip install pandas==2.2.2` = Kaynaktan derlemeye çalışıyor, clang hatası
- `--system-site-packages` = venv içinde system paketleri görünsün
- `borsapy` = openai -> jiter -> Rust gerektiriyor, Termux aarch64 desteklemiyor, o yüzden yfinance yeterli

---

## 🚀 Windows PowerShell Hızlı Kurulum

### 1. Repo'yu Çek

```powershell
# PowerShell'i aç (Windows Terminal veya PowerShell 7)

# Klonla
git clone https://github.com/keremtulu44/Formation-Bot.git
cd Formation-Bot

# Varsayılan dal (main) üzerinde çalış
git pull origin main
```

### 2. Kurulum

> **Not (Batch 7 / C7):** Windows'a özel `setup.ps1` ve `local_test.ps1` kaldırıldı;
> Linux/Render hattında kullanılmıyorlardı ve bakımsız kalmışlardı. Aşağıdaki
> komutlar Windows PowerShell'de de çalışır.

```powershell
# Python venv
python -m venv venv
.\venv\Scripts\Activate.ps1

# Paketler: Linux/Render kurucusuyla aynı sürümler (PowerShell'de Bash gerekmez)
python -m pip install pip==26.2 setuptools==84.1.0
python -m pip install -r requirements-deploy.txt
python -m pip check

# requirements.txt tarihsel replay ortamıdır, canlı kurulumda kullanmayın.
# borsapy isteğe bağlıdır ve deploy'a dahil edilmez.

# .env
Copy-Item ".env.example" ".env"
notepad .env   # Token bilgilerini gir

# Klasörler
mkdir bot_data
mkdir logs
```

### 3. Ortam ve Klasörler

```
Formation-Bot/
├── main.py                  # İnce giriş: health server/sinyal ve bot.app.main_loop
├── config.py                # BIST evreni, profiller, ortam ve runtime politikaları
├── bot/                     # Ana döngü, tarama, komutlar, alarm servisleri ve heartbeat
├── data/                    # Veri çekme, kalite/kapanış, seed cache ve backfill
├── patterns/                # Formasyon adayları ve lifecycle/state makinesi
├── domain_engines/          # Market Structure, hacim, FVG, OB ve Stabil
├── notifier/                # Telegram teslim API/kuyrukları ve kart biçimleri (paket)
├── ai_prompt/               # ApiWrapper /v1/ask, Gemini fallback ve sohbet durumu
├── market_commentary/       # ApiWrapper web adayları + günlük/haftalık DM raporu/arşivi
├── kap/                     # Alarm öncesi KAP bağlamı ve yerel SQLite arşivi
├── telegram_commands.py     # Gelen update, yetki kontrolü ve komut dağıtımı
├── telegram_menu.py         # Yan menü düğmeleri/callback çözümü
├── health_server.py         # Render /health, /ready, /test, /webhook
├── reporting/ state/ transport/ analytics/ research/
├── tests/                   # pytest ve bağımsız regresyon testleri (tests/test_*.py)
├── requirements-deploy.txt  # Render/CI canlı bağımlılık pinleri
├── requirements.txt         # Tarihsel replay için hash'li eski pinler
├── .python-version          # Render/CI Python 3.12
├── render.yaml              # İsteğe bağlı Blueprint; Dashboard'a otomatik uygulanmaz
├── .github/workflows/       # CI, manuel deploy hook ve best-effort keep-alive
├── setup.sh                 # Linux kurulum (Oracle Cloud)
├── bist-bot.service         # systemd service
├── .env.example             # Env örneği (gerçek secret yok)
├── docs/                    # Kurulum, mimari, tasarım ve araştırma belgeleri
├── bot_data/                # Seed verisi; mevcut JSON'lar Git'te izlenir
└── logs/                    # Yerel log yolu; deploy dosyaları değil
```

> **Batch 7 / C4:** Canlı veri artık repo dışında tutulur. `DATA_DIR` boşsa sırasıyla
> `RENDER` ortamı → `/tmp/formation-bot-data` → `/var/lib/formation-bot/data` →
> `~/.formation-bot/data` → `./bot_data` denenir; yazma **her zaman** `DATA_DIR`'e gider,
> `SEED_DATA_DIR` (varsayılan `./bot_data`) yalnız okuma yedeğidir.

## 🔌 API Kullanımı - Ne Kullanıyoruz?

### Primary: yfinance (Önerilen)

```python
import yfinance as yf

# BIST için .IS suffix
ticker = yf.Ticker("THYAO.IS")
df = ticker.history(period="60d", interval="1h")
print(df.head())
# Sütunlar: Open, High, Low, Close, Volume
# Bizim kod open/high/low/close küçük harf bekliyor, data/fetch.py çeviriyor
```

**Avantaj:**
- Ücretsiz, stabil (TradingView ban riski yok)
- 60 gün 1H için yeterli (Yahoo 730 gün 1H verir)
- Sen daha önce tvdatafeed ile fark yok demiştin

**Dezavantaj:**
- Bazen BIST için 1H boş dönebilir (tatil, düşük hacim)
- Rate limit var ama 45sn bekleme ile çözülüyor

### Seçmeli ölçüm: borsapy (İş Yatırım + TradingView)

`requirements-optional.txt` içindeki `borsapy` yalnız yerel ölçüm/deneme içindir;
**üretim fetch hattında import edilmez ve otomatik yedek değildir**.

```python
import borsapy as bp

t = bp.Ticker("THYAO")
df = t.history(period="1ay", interval="1s")  # interval seçenekleri farklı
print(df.head())
```

**Avantaj:** BIST'e özel, İş Yatırım API · **Dezavantaj:** TradingView kısmı bazen
SSL hatası, dokümantasyon az, ağır bağımlılık zinciri (Render build'ına alınmaz).

### tvDatafeed: Yahoo'nun reaktif yedeği (üretimde)

`TV_YEDEK_AKTIF=1` varsayılandır: Yahoo boş/geçersiz veri döndürürse BIST
hisse/endeks sembolleri için TradingView anonim WS denenir. Yahoo başarılıyken
**hiçbir TV çağrısı yapılmaz**. İkisi de veri vermezse uydurma yoktur; mevcut
"veri yok" kapıları aynen çalışır. Aynı paket ölçüm/araştırma scriptlerinde de
kullanılır: `scripts/saglayici_karsilastirma.py` (TF/bar ölçümü) ve
`scripts/backfill/capraz_piyasa_cek.py` (günlük çapraz piyasa arşivi).

`tvdatafeed` **adıyla** PyPI paketi yoktur; aynı `tvDatafeed` import modülünü
sağlayan iki doğrulanmış dağıtım vardır. Deploy/CI için PyPI çatallı dağıtımı
`requirements-deploy.txt` içinde sabitlenmiştir:

```powershell
python -m pip install tradingview-datafeed==2.1.1
# veya sabit GitHub commit'i (dağıtım adı tvdatafeed==2.1.0):
python -m pip install "git+https://github.com/rongardF/tvdatafeed@e6f6aaa7de43"
```

Ham kütüphaneyi doğrudan çağırmayın: 2.1.x POSIX zamanları yerel naive duvar
saati olarak verir. Ortak istemci sürümü doğrular, UTC'ye çevirir ve WS'i kapatır:

```python
from scripts import tvdatafeed_client as tv

df = tv.get_hist(symbol="THYAO", exchange="BIST",
                 interval="in_4_hour", n_bars=360)  # UTC-aware index
```

**Üretim kararı:** yfinance birincildir; sembol yedeği yine Yahoo içindedir,
ikinci sağlayıcı tvDatafeed'dir. Geçtiğinde `frame.attrs["veri_kaynagi"] =
"tvdatafeed"` yazılır, `/health` → `veri_saglayicilari` alanından izlenir.
`TV_GERCEK_4S_AKTIF=1` ise TradingView gerçek 4s barları türetilmiş 4s yerine
kullanılır. borsapy üretimde import edilmez. Kapatmak için `TV_YEDEK_AKTIF=0`.

### data/ paketinde Nasıl Değiştirilir?

Modülerleştirme sonrası kök `data.py` yoktur; iş `data/` paketinde hazır gelir:

```python
from data import fetch_yfinance_1h, fetch_yfinance_1d   # canlı veri
from config import MARKET_SUFFIX                        # ".IS" (env: MARKET_SUFFIX)

# fetch_yfinance_1h/1d: yfinance (auto_adjust=False) birincil, tvDatafeed
# reaktif yedek. Sütunları küçük harfe çevirir, MARKET_SUFFIX /
# PROVIDER_SYMBOL_MAP ekini kendisi uygular. Aynı Yahoo içindeki ikinci sembol
# adayından sonra TV denenir; borsapy'ye düşmez.
df = fetch_yfinance_1h("THYAO")     # ~60 gün, 1 saatlik
# df.attrs["veri_kaynagi"] -> "yahoo" veya "tvdatafeed"
```

## 🧪 Test Komutları

> **Batch 7 / C7:** Sahte veri üreteci (`mock_fetch_60d_1h`) kaldırıldı; zaman
> mantığı ve veri katmanı testleri artık gerçek/önbellek verisiyle çalışır.

```bash
# Venv aktif olmalı:  source .venv/bin/activate

# 1. Kapsamlı zaman/tarama kontrol listesi (çevrimdışı, veri gerektirmez)
python tests/regresyon/tarama_zamani.py

# 2. Tüm test paketi (xdist kuruluysa: -n auto)
python -m pytest -q

# 3. Veri katmanı duman testi (çevrimdışı)
python -m data

# 4. Kaynak/şablon güvenlik kontrolleri
python -m pytest -q tests/test_kaynak_ve_guvenlik.py

# 6. Gerçek BIST verisi ile tek hisse test (internet gerekli)
python -c "
import yfinance as yf
from patterns import find_best_triangle_candidate
ticker = yf.Ticker('THYAO.IS')
df = ticker.history(period='60d', interval='1h')
print(f'THYAO: {len(df)} bar')
df.columns = [c.lower() for c in df.columns]
cand, logs = find_best_triangle_candidate(df, profile='Dengeli', verbose=True)
print(logs[0])
if cand:
    print(f'BULUNDU: {cand.pattern_type} {cand.raw_quality:.1f}')
"
```

## 🔐 .env Ayarı

```powershell
notepad .env
```

İçine:

```
TELEGRAM_BOT_TOKEN=1234567890:AAH_senin_tokenin
TELEGRAM_CHAT_ID=123456789
BOT_PROFILE=Dengeli
```

Token yoksa boş bırak, mock modda çalışır (sadece log).

## 📤 Git Komutları (PowerShell)

```powershell
# Durum
git status

# Branch kontrol
git branch

# Bizim branch
git checkout main

# Güncelle
git pull origin main

# Değişiklik yapınca
git add -A
git commit -m "mesaj"
git push origin main

# Main ile karşılaştır
git log --oneline --graph --all -10
```

## 🚀 Oracle Cloud Deployment (Sonra)

```powershell
# setup.sh Linux için, Windows'ta değil
# Oracle'da:
# scp -r Formation-Bot ubuntu@<ip>:/opt/bist-bot
# ssh ubuntu@<ip>
# cd /opt/bist-bot
# bash setup.sh
# sudo cp bist-bot.service /etc/systemd/system/
# sudo systemctl enable bist-bot --now
```

## ❓ Sorun Giderme

**yfinance SSL hatası:**
```powershell
pip install --upgrade yfinance curl_cffi
```

**borsapy hatası:**
```powershell
pip install --upgrade borsapy
# Veya yfinance kullan
```

**Pivot bulunamadı:**
- Veri yetersiz (min 50 bar)
- Mock data kullan

**Telegram göndermiyor:**
- .env'de token boş mu?
- Mock modda sadece log basar

## 📞 Sonraki Adım

Canlı BIST verisi ile test edince bana logları at, false positive varsa eşiği ayarlarız.
