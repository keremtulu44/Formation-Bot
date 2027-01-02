# Formation-Bot — BIST Formasyon Radarı

> ARGENT v0.4.6 Pine Script'in Python portu. BIST hisselerinde üçgen/kama/bayrak/flama
> formasyonlarını tespit eder, state makinesiyle takip eder ve Telegram'dan bildirir.
> Pine ile **birebir** uyum hedefi; her reddedilme sebebi Türkçe loglanır (explainable).

**[Mimari merkez](docs/mimari/README.md)** — dosya bağımlılıkları, domain → alarm → Telegram akışı ve değişiklik yapmadan önce izlenecek kontrol yolu.
**[Dokümantasyon dizini](docs/README.md)** · **[Depo yapısı](docs/YAPI.md)**

## Hızlı başlangıç

```bash
bash scripts/install_deploy_dependencies.sh  # güvenli canlı pinler + pip check
cp .env.example .env                         # TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID
python3 main.py                              # canlı bot (heartbeat + SIGTERM destekli)
python3 canli_tarama.py                      # Aktif evren x 4 TF canlı tarama raporu
python3 canli_tarama.py --cache              # internet yok: bot_data cache ile tarar
python3 -m pytest -q                         # tüm birim testleri (xdist varsa: -n auto)
python3 tests/regresyon/tarama_zamani.py      # Faz 1+2 regresyon (102 kontrol)
python3 tests/regresyon/pennant.py            # flama regresyon (6 test)
```

Profil seçimi: `.env` içinde `BOT_PROFILE=Dengeli` (Hassas / Dengeli / Seçici).
`requirements.txt` geçmiş araştırma replay'inin hash'li, eski paket kaydıdır;
**canlı kurulumda kullanmayın**. Canlı pinler `requirements-deploy.txt` içindedir.
Windows PowerShell için [yerel kurulum rehberine](docs/kurulum/LOCAL_SETUP.md) bakın.

### Geliştirme ortamı (Python 3.12, canlıyla birebir)

```bash
bash scripts/install_dev_env.sh        # uv ile .venv (3.12) + canlı + geliştirme bağımlılıkları
source .venv/bin/activate
ruff check .                           # statik kapı (CI ile aynı kural seti)
pytest -q -n auto                      # tam koşu, xdist (~7 dk; seri ~21 dk)
pip-audit -r requirements-deploy.txt   # OSV bağımlılık taraması
```

CI'da kapsam ölçümü (çekirdek paketler, eşik %88) ayrı bir adımda ve **PR
dışında** (`push`, haftalık `schedule`, elle) koşar; PR geri bildirimi hızlı
kalsın diye. Yerelde aynı ölçüm:
`pytest -q -n auto --cov=domain_engines --cov=patterns --cov=notification_delivery
--cov=state --cov-fail-under=88`.

Yerel yorumlayıcı 3.11 kalırsa `soupsieve 4.1.4` kurulamaz ve `pip-audit` onu
güvenlik açığı olarak görür; bu yüzden `.python-version` (3.12) ile aynı sürüm
kullanılır. `requirements-deploy.lock`, canlı pinlerin Python 3.12 çözümlemesinin
hash'li kopyasıdır; CI güncelliğini doğrular, bayatlarsa
`uv pip compile requirements-deploy.txt --python-version 3.12 --generate-hashes
--no-annotate -q -o requirements-deploy.lock` ile yenilenir.

### Windows: yerel depo karıştıysa (tek komut)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\yerel_onar.ps1
```

Yarım kalmış birleştirmeyi iptal eder, yerel değişiklikleri `git stash`'e alır
(`git stash list` ile geri alınır), **aktif dalı** uzaktaki hâline eşitler ve ağsız
ortam teşhisini (`--mod tanis`) çalıştırır. Varsayılan dal sabit değildir; başka
dal için `-Dal <ad>` verilir. Uzaktan ileride yerel commit varsa `reset --hard`
yapmadan durur; hiçbir şey sessizce silinmez.

`config.py: needs merge`, `Pulling is not possible because you have unmerged files` ve
`--mod: invalid choice: 'tanis'` hatalarının üçü de aynı sebepten gelir: çalışma ağacı
yarım kalmış bir birleştirmeden kalmıştır. Bu betik o durumu temizler.

## Belgeler ve depo düzeni

### Stabil — analitik domain, grafik entegrasyonu ve araştırma

**[Stabil ana rehberi](docs/arastirma/stabil/STABIL_REHBERI.md)** →
[özgün Python TXT](domain_engines/05_stabil.txt) ·
[native kaynak notu](domain_engines/STABIL_KAYNAK_NOTU.md) ·
kullanılan replay hatları ·
[direnç/destek araştırması](docs/arastirma/stabil/stabil_direnc_50_model_testi_2026_11_06/RAPOR_50.md) ·
yerel direnç grafik/teslim denetimi ·
2026-11-07 genel kontrol ·
[önceki davranış modeli](docs/arastirma/stabil/STABIL_DAVRANIS_MODELI.md) ·
yeni destek sonrası soru taslağı ·
[48 soru](docs/arastirma/stabil/STABIL_DAVRANIS_SORULARI.md) ·
dosya/kurtarma envanteri.

**Mevcut durum (2026-11-07):** Stabil native runtime ve günlük destek/trend
sonuçları mevcut. Ayrı, yönce terslenmiş günlük direnç hesabı yerel `/grafik`
ve mevcut alarm grafiklerine bağlandı; direnç kendi başına yeni otomatik alarm
üretmez. Yerel test ve sahte Telegram taşımalı grafik/teslim senaryoları başarılı;
canlı Render ayarları, gerçek Telegram teslimi ve güncel sağlayıcı verisi bu
checkout'ta doğrulanmış değildir. Otomatik alarm grafikleri `TELEGRAM_GRAFIK`
ayarına bağlı ve örnek varsayılanı `yok`tur; gerçek Dashboard değeri operatörce
kontrol edilmelidir. 100-sembol/48-soru tarihsel araştırmasının eksik native
paketi ile mevcut aggregate kayıtları birbirinden ayrı tutulmalıdır; raporlanan
33 ölçüm / 8 proxy / 7 açık başlık 48 doğrulanmış kural demek değildir.


**Tek giriş noktası: [docs/README.md](docs/README.md)** — hangi belgenin güncel olduğu
dosya adından değil, oradaki **durum + tarih** tablosundan okunur.

```
docs/
├── README.md      ← belge haritası (buradan başla)
├── mimari/        ← kod bağlantıları, alarm yolları ve bakım kılavuzu
├── YAPI.md        ← dosya yerleşimi kuralları + taşıma kaydı
├── arastirma/     ← ÖLÇÜM: arşivde zone/OB/FVG/MS davranışı (değerli çıktı + açık MS bulgusu)
├── tasarim/       ← yürürlükteki sözleşmeler (grafik, kart, formasyon, teslim politikası)
├── kurulum/       ← yerel kurulum, Render dağıtımı, Termux arşiv çekimi
├── operasyon/     ← canlıya alma runbook'u, kanal/grup işletimi
├── denetim/       ← tarihli inceleme ve denetimler (karar gerekçeleri)
├── rehber/        ← projeyi başka birine/AI'ya devretme bağlamı
├── gorseller/     ← belge kanıtı PNG'ler + sentetik demo galerisi
└── arsiv/         ← yürürlükten kalkmış plan/notlar (silinmez, arşivlenir)
```

Kod, testler ve `scripts/` **yerinde** durur; yerleşim kuralı ve gerekçesi
[docs/YAPI.md](docs/YAPI.md)'de. Ölçüm sonuçlarının özeti: [docs/arastirma/README.md](docs/arastirma/README.md).

## Güncel native veri arşivi (2026-11-19)

Araştırma replay'i için **176 sembol × 4 native zaman dilimi** Termux'taki yerel
klondan üretildi ve aktif dala push edildi: `1h`/`1d` Yahoo, `2h`/`4h`
TradingView/tvDatafeed. 2h/4h **1h'den resample edilmedi**; `backfill_data/`
içinde **704/704 dosya**, `eksik=0`, `resample_kullanildi=false`.

| Ne | Nerede |
|---|---|
| Verinin gelişi + doğrulama kanıtı | [NATIVE veri gelişi raporu](docs/denetim/NATIVE_VERI_GELISI_2026-11-19.md) |
| Çekim/probe/push akışı | [TERMUX_BACKFILL.md](docs/kurulum/TERMUX_BACKFILL.md) |
| Native replay planı ve kabul kriterleri | NATIVE_TF_REPLAY_PLANI_2026-11-18.md |
| Eski türetimli sonuçların statüsü | DZ_REPLAY_SONUCLARI_2026-10-28.md |

Veriler ajan tarafında **canlı provider çağrısıyla üretilmedi**; ajan yalnızca
gelen dosyaları okudu. **Replay bu turda koşulmadı**; native seriler hazır, replay
ayrı turda yapılacak. PR ve fiili Render deploy yok.

## Tarama temposu

Varsayılan `BIST_50` evreni **48 hisse, 5 endeks ve 4 makro araçtan oluşan 57
semboldür**; `STOCK_UNIVERSE` ortam değişkeni bu listeyi değiştirebilir. KOZAL ve
KOZAA hisseleri Yahoo veri sorunları nedeniyle şimdilik çıkarılmıştır. Eksik iki
bileşen için veri sağlayıcısı doğrulaması sonrası sembol eklenmelidir. Boş/kısa
veya 5 günden eski cache için 60 günlük 1H geçmişi;
sağlıklı cache'in rutin güncellemesinde yalnızca son 5 gün indirilir ve timestamp'e
göre tekilleştirilerek eklenir. Yahoo istekleri paralel değil, seri yürütülür: en çok
10 HTTP isteğinden sonra 10–15 sn mola; istekler arasında 0,9–1,5 sn rastgele aralık.
Yalnızca geçici ağ/rate-limit hataları için tüm ilk tur bittikten sonra 30–60 sn
beklenip tek bir retry yapılır. Boş/404 veya desteklenmeyen semboller retry edilmez.
Aynı pacing ilk 1H/1D cache yüklemesinde de uygulanır.
Günlük seri, intraday güncelleme gelmediyse 6 saat dolmadan tekrar istenmez; kapanıştan
sonra aynı gün içi kısmi barı tamamlamak için bir kez daha yenilenir.

Ayarlar `.env` üzerinden değiştirilebilir: `SCAN_REQUEST_BATCH_SIZE`,
`SCAN_REQUEST_DELAY_MIN_SEC`, `SCAN_REQUEST_DELAY_MAX_SEC`,
`SCAN_BATCH_PAUSE_MIN_SEC`, `SCAN_BATCH_PAUSE_MAX_SEC`,
`SCAN_RETRY_BACKOFF_MIN_SEC`, `SCAN_RETRY_BACKOFF_MAX_SEC`.
BIST 50 bileşenleri endeks değişikliklerinde `config.py` içindeki listeyle birlikte
elle güncellenmelidir.

### Mum kapanış kuralı (bildirim ancak mum KAPANDIKTAN sonra)

`tamamlanmis_mumlar()` (`data/replay.py`) motoru yalnız kapanmış mumlarla besler;
kural tek kaynaktan (`mum_kapanis_anlari`) yönetilir:

| TF | Kapanış anı |
|---|---|
| 1h | etiket + 1 saat (17:30 etiketli günün son barı 18:00'de) |
| 2h | etiket + 2 saat; günün son kovası (17:30) seans sonunda, 18:00'de |
| 4h | etiket + 4 saat; günün son kovası (17:30) seans sonunda, 18:00'de |
| 1d | o günün seans kapanışı (normal 18:30, yarım günde 13:00) |

Kapanmamış bar hiçbir koşulda bildirime kaynak olmaz: tarama anı kayarsa (:00–:29
arası restart/telafi taraması) `bar_kapandi_mi()` güvenlik kapısı anlık push'u
sonraki tura bırakır ve durum `/durum` aday hunisinde "kapanmamış bar (ertelendi)"
olarak görünür. Anlık mesajlar hangi mumun kapandığını da yazar
(`🕒 4 saatlik mum 25.09 13:30 → 17:30 kapandı`).
Regresyon: `test_mum_kapanis_penceresi.py` (23 test) + `tests/regresyon/tarama_zamani.py`.

### Haftalık doğruluk karnesi (Supabase GEREKTİRMEZ)

Bot, sinyal defterini **tamamen yerel** tutar: `DATA_DIR/karne_defteri.json`
(atomik yazım, tek dosya). Uzak store yoksa da karne tam çalışır.

* Tarama sırasında iki olay deftere düşer: **formasyon** (hisse/TF/formasyon
  48 saat TTL ile tekilleştirilir) ve **kırılım** (giriş = teyit barının kapanışı,
  yön, kalite, ATR). Retest/tamamlanma/başarısız kırılım **huni** sayılarına girer.
* **Her Cuma** gün sonu mesajının (18:45 `📋 Günlük Özet`; gönderilemezse 20:00
  `🌙 GÜN SONU ANALİZİ`) **altına** karne otomatik eklenir; haftada bir kez
  gönderilir (kalıcı işaret). Karne uzun ve mesaja sığmıyorsa kesilmez, ayrı
  mesaj olarak gider.
* `/karne` (veya `/karnem`) ile istenildiği an alınır: `/karne 30` son 30 gün.
* Karne içeriği: formasyon sayısı + TF kırılımı, hisse listesi (adet ile),
  kırılım sayısı (yukarı/aşağı), `N bar içinde: hedef / nötr / stop`,
  "kırılım yönünde kapatan" oranı, ortalama lehte/aleyhte hareket, TF ve kalite
  performansı, en iyi/en kötü sinyaller, huni ve `n<30` uyarısı.
* Performans ölçütü ATR bazlıdır (`KARNE_HEDEF_ATR=1.5`, `KARNE_STOP_ATR=1.0`,
  `KARNE_HORIZON_BAR=10`); ilk dokunuş yarışı kullanılır, aynı barda ikisi de
  olursa muhafazakâr sayılır (stop).

Regresyon: `test_karne.py` (30 test).

**Canlı notu (Render):** `DATA_DIR` varsayılan `/tmp` olduğundan defter
redeploy/restart'ta kaybolabilir. Supabase ana deposu **salt okunurdur**:
varsa eski `state:karne_defteri` kaydı açılışta yerelle birleştirilebilir, ancak
yeni karne verisi Supabase'e yedeklenmez. Kalıcılık gerekiyorsa uygun bir kalıcı
disk ve `DATA_DIR` gerekir; Supabase tanımlamak tek başına yeterli değildir.

## Replay araştırma sonuçları

**174 hisse kırılım ve teyit Replay'i:** ayrıntılı sonuç, yöntem ve veri rehberi — aday/teyit karşılaştırması, yukarı-aşağı ve zaman dilimleri, sansür, kontrol ve ham veriler. Ölçüm tarihsel araştırmadır; canlı bildirim teslimi veya yatırım getirisi değildir.

**Yeni native arşiv (2026-11-19):** 176 sembol için 1h/2h/4h/1d native OHLCV
Termux'tan geldi ve [doğrulama raporu](docs/denetim/NATIVE_VERI_GELISI_2026-11-19.md)
ile kaydedildi. Eski 2h/4h türetimli `DZ` sonuçları native replay sonucu sayılmaz;
native replay veriler geldikten sonra ayrı turda koşulacak.

Verilerin hangi amaçlarla kullanılabileceği ve güvenilirlik sınırları: veri envanteri ve kullanım değerlendirmesi.

Tüm genel araştırmalar, kaçırılan hareket pilotu ve **deploy hisseleri × endeks/altın/gümüş** özel sonuçları: [sonuç ve veri dizini](docs/arastirma/ortak/REPLAY_ANA_DERLEMESI.md#kanit-dizini). Özel karşılaştırmanın okunabilir raporu, [tekli CSV verileri](docs/arastirma/capraz_piyasa/DEPLOY_TEKLI_PIYASA_HUCRELERI.csv) ve [tekli/ikili sıkıştırılmış verileri](docs/arastirma/capraz_piyasa/DEPLOY_PIYASA_PILOT.csv.gz) ayrı saklanır. Veriler araştırma amaçlıdır; makro kapanış saatleri doğrulanmamıştır.

## Araştırma ve replay ölçüm hattı

Motorun çıktısı arşivde ölçülür; hat **canlı kararları değiştirmeden** çalışır ve
sonuçları soru–cevap + kapı kararı biçiminde belgeler. Üç katman:

1. **DZ replay (nedensel zone oynatma)** — `python run_directional_zone_replay.py`
   lokal `bot_data` cache'inden OB/FVG bölgelerini as-of oynatır: **177 sembol × 4 TF
   = 708 seri, 0 hata** → DZ_REPLAY_SONUCLARI_2026-10-28.md.
   `dz_*` CSV çıktıları `scripts/backfill/dz_yukleme.py` ile Supabase tablolarına eşlenir.
2. **Soru seti S01–S32** — ham JSONL'i `python scripts/backfill/arastirma_kosu.py`
   üretir (`arastirma_cikti*/`, git'e girmez); sorular dış AI'a tek parça prompt
   olarak verilir (AI_SORU_URETICI_PROMPT.md),
   cevap sözleşmesi REPLAY_SORU_SETI_2026-10-29.md'de,
   motor `python research/soru_cevaplama.py` ile yanıtları
   REPLAY_SORU_YANITLARI_2026-10-29.md'ye
   yazar. Karar eşiği (§0): **<5 puan RED · 5–12 yalnız kart metni · ≥12 kural/rozet**;
   sonuç JSON'u kova bazeline
   ([SORU_KOVA_BASELINE_2026-10-29.json](docs/arastirma/ortak/SORU_KOVA_BASELINE_2026-10-29.json))
   göre `python -m research.soru_kapisi` ile denetlenir — altın toplam/kova farkı
   varsa yayın durur.
3. **Kart yorumu** — kapıdan geçen satırlar `notifier/kart_yorum.py`'deki **32 kapılı**
   ölçüm havuzundan karta yazılır: kart başına en fazla **3◇ + 1 dikkat** satırı
   (stok hafızası 8), takip kodu/soru ID'si karta girmez, hepsi düz Türkçe tam cümle;
   kapı yoksa eski kart birebir korunur. Örnek kartlar: `python scripts/ornek_kartlar.py`
   · regresyon: `test_kart_yorum.py` + `test_kart_metin.py` + `test_soru_kapisi.py`
   · dış AI'a verilecek yalnız-yorum paketi:
   AI_SONUC_YORUM_TALIMATI.md.

Kod/Supabase denetimi ve kart dışı Replay kullanım önerileri:
DENETIM_VE_REPLAY_ONERILERI_2026-10-29.md.

Belge zinciri: [docs/README.md](docs/README.md) (harita) →
[docs/arastirma/README.md](docs/arastirma/README.md) (ölçüm özeti) →
[KOLON_SOZLUGU.md](docs/arastirma/ortak/KOLON_SOZLUGU.md) §18 (yayın kanunları).

## Render ve Supabase dağıtımı

> Gerçek repo → CI → Render zinciri: **[docs/kurulum/DEPLOYMENT_PATH.md](docs/kurulum/DEPLOYMENT_PATH.md)**.
> Adım adım kurulum (Supabase, Telegram, keep-alive) ve sorun giderme:
> **[docs/kurulum/RENDER_DEPLOY.md](docs/kurulum/RENDER_DEPLOY.md)**.

Build Command `bash scripts/install_deploy_dependencies.sh`, Start Command
`python main.py`. Mevcut Dashboard servisinin build ayarı ayrıca güncellenip
kontrol edilmelidir; Blueprint başka bir servisi otomatik düzeltmez.
Python sürümü repodaki `.python-version` ile **3.12**'ye sabitlidir; Render'ın
varsayılanı 3.14'tür ve pandas 2.2.2 / numpy 1.26.4'ün cp314 tekerleği
olmadığı için build kaynak koddan derlemeye düşüp patlıyor.
Render `PORT` değişkenini verdiğinde bot `0.0.0.0:$PORT` üzerinde `/health` endpoint'i açar;
monitör yalnızca liveness JSON'u görür, token/anahtar veya portföy verisi döndürülmez.
Yanıt canlılık alanları da taşır (`heartbeat_age_s`, `heartbeat_stale`,
`tarama_suruyor`, `seans_acik`) ve komut katmanını raporlar:

```json
"komut": {"mod": "webhook|yoklama|kapali", "dinleyici_canli": true,
          "islenen": 3, "yetkisiz_sohbet": 0, "bayat_atlanan": 12, "mesgul_atlanan": 4,
          "son_komut_sn_once": 240, "son_yetkisiz_sohbet": "…1234"}
```

Yani "bot ayakta görünüyor ama DM komutları cevap vermiyor" durumunun sebebi
(yanlış `chat_id` → `yetkisiz_sohbet`, uyku → `bayat_atlanan`, kapalı katman →
`mod: kapali`, ölü dinleyici → `dinleyici_canli: false`) tek bakışta görülür.
Render'ın health check'i sorgusuz `/health` çağırır; bu uç 200 dönse bile
başlangıç veya dış servisler hazır olmayabilir. `/ready`, başlangıç tamamlanana
kadar 503 döner. `GET /health?strict=1` heartbeat **bayatsa** 503 döner, ama
heartbeat bilinmiyorsa (`null`) 200 canlı taramanın kanıtı değildir.

`TELEGRAM_TEST_KEY` tanımlıysa `GET /test` isteğinde anahtarı `X-Test-Key`
başlığında göndererek gerçek bir Telegram test mesajı yollanabilir. Anahtar
tanımlı değilse bu yol 404 döner. `?k=` varsayılan olarak kapalıdır; yalnız
`TELEGRAM_TEST_KEY_QUERY=1` ile eski yöntem açılır (sır URL'ye düşer).

`/test` ve `/webhook` için `HEALTH_RATE_LIMIT_PER_MIN` (varsayılan 60) süreç
başına kayan pencere uygular; `/health` ve `/ready` bu limite dahil değildir.
Varsayılanda iletilen IP başlığına güvenilmez: proxy arkasındaki tüm istekler
aynı socket peer sayılabilir. Gerçek istemciye göre sınır istenirse yalnız
operatörün doğruladığı ingress ağlarını `HEALTH_TRUSTED_PROXY_CIDRS` içine
virgülle girin. Başlık, ancak doğrudan peer güvenilir olduğunda ve güvenilir
zincir sağdan kontrol edilerek kullanılır. İnternete açık geniş ağları güvenilir
saymak IP sahteciliğine izin verir. Bu bellek içi sınır çoklu süreçler arasında
paylaşılmaz ve ters proxy'deki bağlantı/gövde/hız sınırlarının yerini almaz;
10 saniyelik socket timeout yavaş-yavaş veri akıtan tüm istemcileri durdurmaz.

Render Web Service'te `PORT`, `RENDER_EXTERNAL_URL` ve bot token varsa webhook
varsayılan olarak **otomatik açılır**: token'dan HMAC ile kararlı bir secret
üretilir, Telegram'a `secret_token` olarak kaydedilir ve HTTP sunucusundaki
`POST /webhook` (sırsız yol; doğrulama `X-Telegram-Bot-Api-Secret-Token`
başlığıyla) kullanılır. Secret Render Environment'a yazılmaz ve `/health`'te
ifşa edilmez. Yerel/systemd kurulumunda `PORT` olmadığından `getUpdates`
yoklaması devam eder. Elle sabit secret için `TELEGRAM_WEBHOOK_SECRET`, Render'da
sabit secret boşken yoklamaya zorlamak için `TELEGRAM_WEBHOOK_AUTO=0` kullanın. Detay:
`docs/kurulum/RENDER_DEPLOY.md` §4.6.

Bot artık **iki yönlüdür**: Telegram'dan gelen komutları yanıtlar. Komutlar
`TELEGRAM_CHAT_ID` (DM) sohbetinden **her komutla**, public grup/supergroup
hedefinden (`PUBLIC_COMMAND_CHATS`, yoksa `TELEGRAM_GROUP_ID`/`TELEGRAM_CHANNEL_ID`) ise **yalnız o
grubun doğrulanabilir gerçek kullanıcı yöneticileri** için ve varsayılan olarak **okuma komutlarıyla** çalışır
(grup yolu 2026-10-28'de açıldı). Kanal mesajları Telegram'da `channel_post`
türünde gelir ve bot yalnız `message` güncellemelerini dinlediği için
**kanalda komut yolu yoktur**. Anonim `sender_chat` veya bot gönderenler
reddedilir; geçici yönetici sorgusu hatası yetki vermez. Webhook, yanıt henüz
teslim edilmediyse veya geçici yetki sorgusu hatasında Telegram'a 503 döndürerek
tekrar isteyebilir. Bekleyen yanıtlar ve tekrar/silme kaydı süreç belleğindedir;
restart veya belirsiz ağ teslimi için exactly-once garantisi yoktur.

`/grafik` (diğer adı `/g`) grupta `PUBLIC_COMMAND_EXTRA=grafik,g` ile açılır;
açıldığında **kareler ve sonuç metni komutun geldiği gruba** gider (DM'den
çağrılırsa DM'e). İlerleme/gecikme mesajları her durumda DM'de kalır; böylece
grup sohbetine bot gürültüsü düşmez.

| Komut | Ne yapar |
|---|---|
| `/formasyonlar` | Günün canlı formasyonları (`/formasyonlar 1h`, `/formasyonlar THYAO` filtreleri) |
| `/canli`, `/c` | Canlı formasyonlar tek kompakt mesajda |
| `/panel`, `/p` | Evrendeki semboller × 4 TF slot tablosu (varsayılan 57 sembol) + sayılar + kompozit kalite/durum puanına göre en anlamlı 12 aday (`/genel`, `/tablo` diğer adları; `/panel 1h THYAO` gibi filtreler). Çağrıldığında analiz başlatır. |
| Son tarama durumu | Başarısız/eksik analiz başarılı boş sonuçtan ayrılır; önceki başarılı adaylar hata durumunda korunur. Yeniden başlatılmış snapshot güncel kabul edilmez. Supabase yalnızca opsiyonel OHLCV cache/geçmiş kaydıdır. |
| `/ozet`, `/o` | Günlük özet (tamamlanan/retest/sıkışan) |
| `/durum` | Piyasa, son tarama yaşı, canlı sayı, veri sağlığı, günlük alarm/hata |
| `/tara [HISSE]` | Şimdi analiz et (seans dışı da; mum kapanışını beklemez). Cache'teki en yeni mum timestamp'i/veri yaşı raporlanır; provider timestamp sözleşmesi doğrulanmadığı için bu, tamamlanmış mum garantisi değildir. |
| `/yardim` | Komut listesi |

`/panel` ve `/tara [HISSE]` yeni analiz ister ve bitince sonucu komutun geldiği sohbete gönderir. Analiz sürerken `/durum` ilerlemeyi, liste komutları **son tamamlanan analizi** gösterir; yarım sonuçlar yayımlanmaz. Yeni analiz istekleri tek tek çalışır; aynı sohbetin aynı isteği tekrarlanmaz, en fazla 3 istek bekler. Zamanlı işler, bekleyen manuel analizlerin arasına girebilir. Sırası geldiğinde 30 dakikayı aşmış istek çalıştırılmaz ve sahibine bilgi verilir; bildirim, önceki işler bitene kadar gecikebilir. Sıra bellektedir, bot yeniden başlarsa bekleyen istekler silinir. Yetki, eski komut ve hız sınırları geçerliliğini korur. İstanbul saatiyle `POST_CLOSE_ANALYSIS_TIME` (varsayılan 20:00) anında ayrı bir tam evren analizi yapılır.

Render Web Service'te webhook varsayılan; yerel/systemd'de komutlar
`getUpdates` uzun yoklamasıyla ayrı thread'de toplanır. Aynı token'la ikinci bir
polling kopyası (Termux/PC) çalışıyorsa `409 Conflict` alır; o kopyayı kapatın.
Webhook modunda yoklama çalışmaz. Deploy/mod geçişinde Telegram kuyruğu silinmez:
webhook isteği servisi uyandırabilir, polling açılışında 15 dakikadan eski
komutlar yaş kapısıyla atlanır, taze olanlar korunur. Eski durum-değiştirici
komutlar (örn. `/tara`) gecikmeli çalıştırılmaz. Detay:
`docs/kurulum/RENDER_DEPLOY.md` §§4.5–4.6.

Bot uykudayken yazılan komutlar sessizce kaybolmaz: 15 dakikadan eski komutlar
çalıştırılmaz ama atlandıkları tek bir mesajla bildirilir; gecikmeli teslim
edilen `/yardim`, `/durum` gibi okuma komutları "bot uykudaydı" notuyla
yanıtlanır. Komut katmanının canlı durumu `/health` içindeki `komut` alanındadır
(`mod`, `dinleyici_canli`, `yetkisiz_sohbet`, `bayat_atlanan`, `son_komut_sn_once`).

Kurulumun neresinde takıldığını tek komutla görmek için:

```bash
python deploy_check.py --url https://<servis-adin>.onrender.com
# Yalnız bilerek gerçek mesaj göndermek için; TELEGRAM_TEST_KEY ortamda/.env'de olmalı:
python deploy_check.py --url https://<servis-adin>.onrender.com --test-endpoint
```

Normal kontrolde, ortamda anahtar olsa bile `/test` çağrılmaz. `--test-endpoint`
gerçek Telegram mesajı gönderir; HTTPS kullanın, sırrı komut satırına veya URL'ye
yazmayın. Test anahtarlı istek, başlık başka sunucuya taşınmasın diye HTTP
redirect'lerini izlemez.
Her satır ✅/⚠️/❌ ile biter, ❌ satırının altında ne yapılacağı yazar; token ve
anahtar değerleri hiçbir zaman ekrana basılmaz. Özet satırındaki `TANIMLI`,
yalnızca ortam değişkenlerinin bulunduğunu gösterir; erişim ve teslim için
ayrıntılı satırları okuyun. Ağ kontrolü açıksa kanalın yönetici/mesaj izni de
sorgulanır. Çıkış kodu 0, uyarılar dahil bütün servislerin hazır olduğunu
garantilemez. GitHub CI (`.github/workflows/ci.yml`), `main`/`arena/**`
push'larında ve PR'larda Python 3.12 ile kurulum, test ve çevrimdışı `/health`
duman kontrolü yapar. Render'ın CI sonucunu deploy kapısı olarak kullanması için
Dashboard ayarını ayrıca doğrulayın; patch Python sürümü farklı olabilir.

Keep-alive iş akışında (`.github/workflows/keepalive.yml`) **5 dakikalık cron
hedefi** vardır; varsayılan ping pencereleri İstanbul saatiyle 08:00–23:00 ve
02:00–02:20'dir. Gerçek çalıştırma aralıkları garanti edilmez; `KEEPALIVE_ALWAYS=true`
yalnız saat filtresini kaldırır, 7/24 çalışma sağlamaz. Sonuçları
`python scripts/keepalive_audit.py` ile denetleyin; bağımsız monitör/sürekli
çalışan planın maliyet ve kota sınırlarını da kontrol edin.

> ⚠️ **Ölçüldü (Ekim 2026):** GitHub bu repoda cron koşularını seyrek tetikledi —
> `*/5` tanımına rağmen günde 4–6 koşu (beklenen 288), çoğu pencere dışı olduğu
> için **günde 0–3 gerçek ping**. Bu yüzden sürekli tarama/planlı işler durabilir;
> tek kontrol `gh run list --workflow keepalive.yml --limit 20`. Güncel kodda
> Render Web Service komutları otomatik webhook kullanır ve Telegram POST'u
> uyuyan servisi uyandırabilir; soğuk başlangıçta ilk yanıt gecikebilir. Render'da
> webhook görünmüyorsa canlı commit'i ve `/health` → `komut.mod` alanını kontrol edin.
> Eski deploy veya `TELEGRAM_WEBHOOK_AUTO=0` (sabit secret boşken) polling'e düşer; o durumda dış monitör
> uptime için gereklidir ama tek başına Telegram'ın polling servisini uyandırmaz.
> 6 Kasım kontrolünde de son 100 schedule başlangıcı arasındaki 99 aralığın
> tamamı 15 dakikayı aştı (medyan 290,6 dk); yeşil iş sonucu ping kanıtı değildir.
> Ayrıntılı kanıt ve operasyon adımları: deploy denetimi.

İki çalışma seçeneği:

- **Background Worker (önerilen, ücretli):** Sürekli çalışan Python döngüsüne uygun servis türü;
  dışarıdan ping gerekmez. Bot piyasa dışında/hafta sonu tarama yapmadan bekler, fakat servis açık
  kaldığından worker çalışma süresi devam eder.
- **Free Web Service:** repo iş akışı belirtilen pencerelerde `/health` pingi
  hedefler, fakat ölçülen saatlerce boşluklar nedeniyle tek başına güvenilir
  değildir. Render Free 15 dk inbound trafik yoksa uyuyabilir. Bağımsız dış
  monitör veya sürekli çalışan uygun plan gerekir; gerçek sıklık ve kota ayrıca
  doğrulanmalıdır. Güncel webhook Telegram POST'u ile uyandırmayı deneyebilir;
  ilk yanıt gecikebilir. Polling, uyuyan servisi kendisi uyandıramaz.

Telegram komutları için Render **Environment** bölümüne `TELEGRAM_BOT_TOKEN` ve
`TELEGRAM_CHAT_ID` ekleyin (secret değerleri Git'e veya sohbete koymayın).
`BOT_PROFILE` isteğe bağlıdır. Supabase entegrasyonu da isteğe bağlıdır; ana
store salt okunurdur: eski cache/durum okunabilir, fakat yeni OHLCV, karne,
heartbeat veya genel state yazılmaz. İki ayrı opt-in vardır:
`SUPABASE_DELIVERY_WRITES=1` yalnız bekleyen teslim kuyruğunu,
`SUPABASE_MARKET_COMMENTARY_WRITES=1` yalnız günlük/haftalık piyasa yorumu
arşivini yazar. Ayrıca `NOT_AKTIF=1` ve `NOT_UZAK_YAZMA=1` (varsayılanlar)
ile yalnız beklenti notları için dar bir uzak ayna kullanılabilir; kapatmak için
`NOT_UZAK_YAZMA=0` kullanın. Bu ayarlar yazma başarısını garanti etmez.
Render'ın geçici diski restart/deploy'da yerel geçmişi, bekleyen bildirimleri
ve cooldown durumunu sıfırlayabilir. AI kuyruğuna kabul edilmiş bir kart henüz
Telegram'a gönderilmemiş olabilir; disk silinirse iş ve kart kaybolabilir. Kalıcı
disk kullanılması ayrı yapılandırma ve mount doğrulaması gerektirir; yalnızca bir
dizin yolu yazmak yeterli değildir. Normal formasyon DM kuyruğu belirsiz Telegram
isteğini yeniden deneyebilir; çift teslim olasılığı vardır. Özel Stabil/domain
outbox'ları farklı olarak belirsiz sonucu incelemeye alır. Ayrıntılar:
[deploy zinciri ve teslim sınırları](docs/kurulum/DEPLOYMENT_PATH.md#6-kalıcılık-ve-rollback-sınırı).
Uzak çoklu örnek tespiti de salt okunur modda
kapalıdır. Yeniden başlatılan analiz snapshot'ı güncel sonuç diye kullanılmaz;
`/panel` yeni veriyle tarama başlatır.

### Takvim kaynağı ve sınırı

`data/replay.py` içindeki geleneksel saat/tatil yardımcılarında `config.py`'deki manuel
`BIST_TATILLER` / `BIST_YARIM_GUNLER` ile 09:50 başlangıç politikası esas alınır.
Ana otomatik scheduler ise ayrı olarak `bist_calendar.py` içindeki pinned,
offline `exchange-calendars` XIST takvimini fail-closed kullanır. XIST resmî BIST
API'si değildir; ek tatil/erken kapanışları veya seans başlangıcı statik data
helper'larıyla farklı olabilir. Bu iki politikayı birleştirmeme kararı bilinçlidir;
XIST'ten türetilen ek tarihleri manuel listeye taşımayın. Eşitlik, resmi equity
seans saati veya canlı provider davranışı doğrulaması olarak yorumlanmamalıdır.

2026 [Borsa İstanbul Official Holidays](https://www.borsaistanbul.com/en/official-holidays)
sayfası 19 Mart, 26 Mayıs ve 28 Ekim'i 13:00'e kadar yarım gün gösterir.
İncelenen [2026 tatil genelgesinin](https://borsaistanbul.com/files/41625-sayili-duyurumuz-ingilizce-04122025.pdf)
Equity Market tablosu bu kapanış saatini ayrıca belirtmedi; 13:00 equity saati
için pazar-özel teyit olarak sunulmamaktadır. Dini bayram tarihleri ve sonraki yıllar yıllık gözden
geçirme gerektirir.

## Dosya haritası

### Canlı uygulama

| Yol | Sorumluluk |
|---|---|
| `main.py` | İnce giriş noktası; `bot` paketini yükler, sinyalleri ve Render health sunucusunu başlatır. Tarama döngüsü `bot/app.py` içindedir. |
| `bot/` | Uygulama, tarama, komutlar, alarm politikası, Stabil yolu, heartbeat ve süreç durumu. Ana tarama: `bot/scan.py`; giriş/başlatma: `bot/app.py`. |
| `config.py` | Eşikler, evren, takvim, environment ayarları; ApiWrapper varsayılan hostu `https://apiwrapper.onrender.com`. |
| `data/` · `patterns/` · `domain_engines/` | Piyasa verisi/kapanmış mumlar, formasyon lifecycle'ı ve native teknik domain motorları. |
| `notifier/` · `grafik/` · `health_server.py` | Telegram teslim/kuyrukları, grafik üretimi ve `/health`, `/ready`, `/webhook` HTTP yüzeyi. `notifier` bir **pakettir**; kökte `notifier.py` yoktur. |
| `telegram_commands.py` · `telegram_menu.py` | Gelen komutların güvenlik kapısı/dağıtımı ve Telegram yan menüsü. |
| `ai_prompt/` | ApiWrapper `/v1/ask` istemcisi, sanal model seçimi, prompt doğrulama ve Gemini yedek zinciri. |
| `market_commentary/` · `kap/` | XAUUSD/XAGUSD/XU100 günlük/haftalık yorum; haber adayları ApiWrapper `web` modeliyle (`AI_WRAPPER_API_KEY`); kaynak ve tarihler bağımsız doğrulanmaz, yerel KAP/arşiv ayrı tutulur. |
| `reporting/` · `state/` · `transport/` · `analytics/` · `research/` | Sunum, durum, taşıma adaptörleri, performans ve çevrimdışı araştırma/replay araçları. |

### Build, deploy ve doğrulama

| Yol | Sorumluluk |
|---|---|
| `.python-version` · `requirements-deploy.txt` | Render/CI Python 3.12 ve canlı bağımlılık pinleri. `requirements.txt` tarihsel araştırma ortamıdır; deploy için kullanılmaz. |
| `scripts/install_deploy_dependencies.sh` | Render ve CI'ın ortak build adımı; araçları/bağımlılıkları kurar ve `pip check` çalıştırır. |
| `render.yaml` | İsteğe bağlı Render Blueprint; mevcut Dashboard servisini kendiliğinden değiştirmez veya ikinci servisi önlemez. |
| `.github/workflows/ci.yml` | `main` ve `arena/**` push'ları/PR'lar için bağımlılık, Ruff, pytest, çevrimdışı doktor ve health smoke kontrolleri. |
| `.github/workflows/deploy.yml` | Manuel Render Deploy Hook; yalnız `main` referansını kabul eder. Normal production yolu Render'ın `main` branch'ine bağlı **After CI Checks Pass** ayarıdır. |
| `.github/workflows/keepalive.yml` | En iyi çaba `/health` pingi; uptime veya cron zamanlaması garantisi değildir. |
| `deploy_check.py` | Ortam/dependency doktoru; `--skip-network` ağsızdır, normal/`--url` modu dış servisleri denetleyebilir. |
| `scripts/diagnostics/` · `test_*.py` | Mock/local-server entegrasyon kontrolleri ve root'taki regresyon testleri. Testler `tests/` altına taşınmamıştır. |
| `docs/kurulum/DEPLOYMENT_PATH.md` · `docs/kurulum/RENDER_DEPLOY.md` | As-built repo→CI→Render yolu, kurulum/runbook, secret'lar, health doğrulama ve rollback rehberi. |

### Veri ve dokümantasyon

| Yol | Sorumluluk |
|---|---|
| `bot_data/` · `backfill_data/` · `capraz_piyasa_data/` | Seed/cache ve araştırma verileri; hangi dizinin Git'te taşındığını `git status` ile ayrıca doğrulayın. Render geçici diski kalıcı depolama değildir. |
| `supabase_schema.sql` · `supabase_store.py` | Tek JSONB store şeması ve istemcisi. Ana store salt okunur; not aynası varsayılan açık, diğer dar yazıcılar opt-in'dir. |
| `docs/README.md` · `docs/YAPI.md` · `docs/mimari/README.md` | Belge indeksi, depo düzeni ve runtime bağımlılık/çağrı haritası. |
| `directional_zone_replay.py` · `run_directional_zone_replay.py` · `research/` | OB/FVG ve alarm davranışları için as-of replay/ölçüm; canlı teslim kanıtı değildir. |

## Canlı tarama raporu nasıl okunur (Pine karşılaştırması)

`canli_tarama.py` çıktısı TradingView'daki Pine overlay'iyle karşılaştırmak için tasarlandı:

- Başlıkta **"Veri son bar: <tarih> (<N> saat once)"** — TradingView'da tam olarak hangi ana bakılacağını söyler.
- Her formasyon: tip, kalite, state, üst/alt çizgi seviyeleri, daralma %, başlangıç tarihi.
- **Bayrak/flamada ek detay:** `Pine varyanti` (standart/eğik), `Direk` (yön/süre/büyüklük/kalite), `Flama olculeri` (derinlik, yükseklik/süre oranı — Pine eşikleri parantezde).
- Rapor sonunda **PINE KARSILASTIRMA REHBERI**: kaç bayrak/flama bulundu + tüm eşikler.
- Not: Pine ekranında eski TAMAMLANDI/BASARISIZ formasyonlar da çizili kalabilir — rapor yalnız **canlı** olanları listeler.

## Güncel işletim notları (2026-11-19)

README dışındaki belgeler için güncel durum/yaş etiketi **[docs/README.md](docs/README.md)**
tek kaynaktır. Son deploy incelemesi: DEPLOY_STABIL_KONTROLU_2026-11.md;
son genel kontrol: GENEL_KONTROL_2026-11-18.md;
tam TV + Yahoo deploy yolu: DEPLOY_HAZIRLIK_2026-11-18.md;
native veri arşivinin gelişi: [NATIVE_VERI_GELISI_2026-11-19.md](docs/denetim/NATIVE_VERI_GELISI_2026-11-19.md).
Üretim veri hattı **Yahoo birincil + tvDatafeed reaktif yedek** olarak deploy'a
hazır; TV pinleri CI/Render manifestlerinde, kaynak etiketi `/health` içinde,
39 yeni ağsız senaryo, tam pytest **4525 passed / 43 skipped** ve Python 3.12
CI run `44346289337` (**success**, 15 dk 8 sn) ile doğrulandı.
Fiili Render deploy/PR bu çalışmada yapılmadı. Araştırma tarafında ise 176 sembollü
native arşiv 2026-11-19'da Termux'tan geldi; replay ayrı turda koşulacak.
Eski 2026-09-30 durum tablosu ve “yeni oturum için” maddeleri güncel branch'i
ve mevcut özellikleri yansıtmadığı için kaldırıldı; eski tarihli denetimler
`docs/denetim/` ve `docs/arsiv/` altında tarih etiketiyle okunmalıdır.

### Canlı Telegram komutları yanıt vermiyorsa

1. `https://<servis>.onrender.com/health` içindeki `commit` değerinin deploy
   ettiğiniz sürümle eşleştiğini, `startup_complete: true` olduğunu kontrol edin.
2. Güncel Render Web Service'te beklenen komut yolu `komut.mod: "webhook"` ve
   `komut.dinleyici_canli: true`'dur. Yerelde/systemd'de polling beklenir.
3. `mod: "kapali"` ise `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` (DM için
   @userinfobot'un **sayısal** kimliği) veya public grup ayarları eksiktir.
   `yetkisiz_sohbet > 0` ise mesaj beklenen `TELEGRAM_CHAT_ID` sohbetinden gelmiyor.
4. Webhook kayıt/teslim durumunu ve masked komut sayaçlarını birlikte görmek için:
   `python deploy_check.py --url https://<servis>.onrender.com`.
   Loglarda HTTP 401 token hatası, HTTP 409 (ikinci polling kopyası), webhook
   teslim hatası ve `bayat_atlanan` sayacına bakın.
5. Render Web Service'te webhook varsayılan olarak otomatik kurulur; sabit secret
   gerekmez. `TELEGRAM_WEBHOOK_AUTO=0` sabit secret boşken polling'e döndürür.
   Polling, Render Free
   uykuya geçtiğinde servisi uyandıramaz. Webhook güncellemeleri restart sırasında
   silinmez; 15 dakikadan eski `/tara` gibi durum-değiştirici komutlar güvenlik
   nedeniyle çalıştırılmadan kullanıcıya bildirilir.

Ağ/sır gerektiren canlı test bu checkout'ta yapılmadı; deploy ayarları ve gerçek
Telegram teslimatı kullanıcı hesabındaki Render/Telegram ortamında
`deploy_check.py` ve Render Logs ile doğrulanmalıdır.

### Kalıcılık ve doğruluk sınırları

- Render'ın varsayılan `DATA_DIR`'i geçici olabilir; restart/redeploy yeni yerel
  cache, bildirim kuyruğu, cooldown ve karne verisini kaybettirebilir. Supabase
  ana store'u salt okunurdur; iki ayrı opt-in teslim kuyruğu veya piyasa yorumu
  arşivine yazabilir. Not aynası da varsayılan açık ayrı bir dar yazıcıdır.
- Public metin kuyruğu, günlük sayaç ve serileştirilebilen bekleyen grafik
  snapshot'ı yerel günlük duruma yazılır; ancak yazım/serileştirme başarısızsa,
  gün değişirse veya yerel disk silinirse restart'ta korunacağı garanti edilmez.
  Kilitler yalnız aynı süreçtedir; iki bot örneği güvenle koordine edilmez.
- Grafikte tek kare `sendPhoto`, 2–10 kare albüm kullanır (foto başına 10 MiB,
  albüm toplam 40 MiB). Albüm yalnız **kesin ret**te tek tek yeniden denenir.
  Timeout/ağ/429/5xx gibi belirsiz sonuçta, çift görseli önlemek için otomatik
  tekil tekrar yapılmaz: karşılığında ulaşmamış bir görsel kaybolabilir. Canlı
  DM alarmının dayanıklı outbox'ı ise teslimi garanti etmeye çalışırken albümün
  **tamamını** sonradan tekrar deneyebilir; timeout sonrası çift albüm mümkündür
  (at-least-once, exactly-once değil). Metin ve görselin karşı tarafa ulaştığı
  canlı ortamda ayrıca doğrulanmalıdır.
- Stabil `▼`, dikey/kademeli destek proxy'sinde yukarı deneme için yapı risk
  uyarısıdır; kesin düşüş/satış tahmini değildir. Proxy görsel çizginin kesin
  geometrisi olarak doğrulanmış değildir; yatay `▲` kuralları korunur. Detay:
  STABIL_DIKEY_UYARI_2026-11-05.md.
  Kapanmış arşiv mumlarıyla ok/hacim/OB/FVG araştırması: [Stabil replay raporu](docs/arastirma/stabil/stabil_ok_replay_2026_11_05/RAPOR.md).
- `/health` liveness ve komut modunu bildirir; veri tazeliği, Telegram mesajının
  kullanıcıya ulaştığı veya taramanın yatırım sonucu verdiği garantisi değildir.
- Replay/ölçüm sonuçları geçmiş veriyi betimler; canlı performans ya da yatırım
  tavsiyesi değildir. Mum kapanış/veri sağlayıcı sınırları ilgili runbook ve
  araştırma belgelerinde kayıtlıdır.

### Telegram'da yönlendirmeli kullanım

Yetkili sahip DM'inde `/start` veya `/menu` kategorili ana menüyü açar.
**Hisse incele** → **Grafik / AI Yorum / Tara** → hisse kodu akışını izleyin;
Grafik ve AI için zaman dilimini seçin, Tara için isteği onaylayın. `/iptal`
seçimi iptal eder. Akış 10 dakika geçerlidir, süreç belleğindedir ve yeniden
başlatmada sıfırlanır. Seçimi bitirmek sohbet modunu kapatmaz. Eski seçim
butonları yeni bir işi başlatamaz. Mevcut `/grafik THYAO 4s`, `/ai THYAO`
gibi komutlar çalışmaya devam eder. `/yardim` kısa rehber, `/yardim detay`
tam komut listesidir.

Yapılandırılmış public grupta menü yalnız izinli yöneticiye ve izin verilen
komutlara açıktır; özel DM araçları grupta kullanılamaz. Kanal gönderileri
komut kabul etmez. Telegram'ın kendi `/` komut menüsü bu uygulamanın inline
menüsünden ayrıdır; güncel kapsam listelerini **uygulamak** için yetkili
operatör `python kanal_acilis.py --komutlar-uygula` kullanabilir. Bu komut
Telegram ayarlarını değiştirir; incelemek için önce `--komutlar` kullanın.

## Lisans

[MIT](LICENSE) — kopyalama, değiştirme ve dağıtım serbesttir; garanti verilmez.
Ayrıntı ve koşullar: [`LICENSE`](LICENSE).
