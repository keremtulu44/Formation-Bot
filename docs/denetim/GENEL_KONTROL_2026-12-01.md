# Genel Kontrol — Repo / API / Alarmlar / Menü (2026-12-01)

> **Sonraki değişiklik (2026-12-03):** Varsayılan komut menüsü `/start` ile 4 komuta çıktı;
> mesaj kutusu yanındaki menü düğmesi `setChatMenuButton` ile açıkça `commands` yapıldı;
> AI alarm kuyruğu eklendi (alarm bütçesi artık 420 sn, senkron yedek 45/20 sn). Ağaç/test
> sayıları ve §4 menü anlatımı o günün kaydıdır. Güncel durum:
> [DEPLOY_VE_PROJE_TARAMASI_2026-12-03.md](DEPLOY_VE_PROJE_TARAMASI_2026-12-03.md).
> **Durum:** Kayıt (tarihli başlangıç denetimi; §2.2'deki OpenAI-compatible geçiş anlatımı daha sonraki fixed ApiWrapper `/v1/ask` uygulamasıyla superseded edilmiştir).
> **Sonraki değişiklik (2026-12-01):** Kullanıcının ApiWrapper sözleşmesine göre canlı router varsayılanı `POST /v1/ask` SSE oldu; sabit host `https://apiwrapper.onrender.com`, varsayılan model `fleet` ve yalnız public sanal alias'lar kullanılır. Yalnız API anahtarı gizlidir ve environment'tan alınır. Önceki chat-completions yolu yalnız `AI_WRAPPER_PROTOCOL=chat` ile açıkça seçilebilir. Bu değişikliğin canlı API'ye doğrulama isteği gönderilmedi.
> **Güncel çalışma yolu (2026-12-01):** Piyasa haber araması için tek web-search sağlayıcısı Exa'dır (`EXA_API_KEY`, server-side `x-api-key`). Eski/aşağıdaki sağlayıcı-protokol anlatımları denetim anının kaydıdır, current config'in yerine geçmez. Kaynak eşlemesi için [DEPLOYMENT_PATH.md](../kurulum/DEPLOYMENT_PATH.md), paket haritası için [YAPI.md](../YAPI.md) kullanın. Canlı deploy veya Exa/ApiWrapper API isteği bu turda yapılmadı.
> **Kapsam:** Ağaç, veri + AI + Telegram API katmanları, alarm yolları, komutlar,
> testler. Yan menü incelemesinin ardından o anki dalda istenen AI değişikliği
> uygulanmıştı: teknik yorum/alarm API'si OpenAI-uyumlu `/models` +
> `/chat/completions` uçlarına geçti; `/sohbet` eklendi. Bu tarihli gözlem daha
> sonra `/v1/ask` defaultuna dönen düzeltmeyi yansıtmaz. Gemini fallback'i ve
> düz kart davranışı korundu. Remote API canlı doğrulaması yapılmadı.
> Kod değişimi: `ai_prompt/client.py`, `ai_prompt/chat_state.py`,
> `ai_prompt/service.py`, `telegram_commands.py`, `telegram_menu.py`,
> `bot/commands.py`, `bot/__init__.py`, `acilis_metinleri.py`, env/deploy
> rehberleri ve AI/Telegram regresyon testleri; ayrıca
> `test_stabil_resistance_chart_integration.py` için alarm kapanışına uygun
> test fixture düzeltmesi.

## 1. Ağaç özeti (536 Python dosyası, 219 test dosyası, 2873 test fonksiyonu)

```
main.py                 ← İNCE başlatıcı (bot/* facade; geç bağlama kuralı §3)
config.py               ← TEK KAYNAK: eşikler, alarm politikası, evren, env
bot/                    ← ana döngü: app (main_loop) · scan · commands ·
                          summary · statestore · domain_alarm_service ·
                          stabil_service · heartbeat · security
data/                   ← veri: fetch (Yahoo birincil + tvDatafeed yedek) ·
                          replay (mum kapanış) · seed_cache · backfill
patterns/               ← Pine v0.4.6 birebir: lifecycle motoru (ArgentEngine)
domain_engines/         ← MS · hacim · FVG · OB · Stabil (native motorlar)
notifier/               ← TelegramNotifier: DM/public kuyruk, kart biçimi
telegram_commands.py    ← komut dinleyici (DM + public yönetici kapısı)
telegram_menu.py        ← YENİ: yan menü tanımı (butonlar + callback çözümü)
ai_prompt/              ← AI chat API + Gemini #1/#2 fallback, model/chat state
kap/                    ← KAP bağlamı (asenkron HTTP)
health_server.py        ← /health + /webhook (Render parity)
reporting/ state/ transport/ analytics/ research/ scripts/
docs/                   ← belge haritası: docs/README.md (tek giriş)
```

**Yerleşim kuralı (docs/YAPI.md):** kod yerinde kalır, import yolları taşınmaz.
Bu turda dosya taşınmadı; yeni modül köke eklendi (`telegram_commands.py` ile
aynı katman — `bot/` ana döngü modüllerine aittir, menü tanımı dinleyici
katmanına aittir).

## 2. API katmanları

### 2.1 Veri API (Yahoo birincil, TradingView yedek)
- `data/fetch.py`: Yahoo boş/geçersiz dönerse tvDatafeed devreye girer
  (`TV_YEDEK_AKTIF=1` varsayılan); ikisi de yoksa `None` — **uydurma yok**,
  "veri yok" kapıları aynen çalışır. TV yalnız Yahoo başarısızken çağrılır.
- Pacing: seri istek, 10 istekte 10–15 sn mola, tek retry (30–60 sn bekleme).
- Mum kapanış kuralı tek kaynakta (`data/replay.py`): kapanmamış bar bildirime
  kaynak olamaz; `:00–:29` taraması anlık push'u erteler.
- Sağlayıcı etiketi (`veri_kaynagi`) her frame'de taşınır; `/akis` ve `/health`
  üzerinden görünür.

### 2.2 AI API (Telegram entegrasyonu eklendi)
- Varsayılan zincir: OpenAI-uyumlu `GET /v1/models` + `POST /v1/chat/completions`
  → `Gemini #1` → `Gemini #2` → alarm yorumunda düz kart yedeği.
  Legacy `ApiWrapperClient` (`/v1/ask`) doğrudan kullanan çağıranlar için durur;
  `AIClientRouter.from_env` artık `/v1/ask` çağırmaz.
- `/sohbet` modeli `/models` kataloğundan dinamik gösterir; sohbet seçimini süreç
  durumunda tutar, yalnız chat isteğine `model` olarak aynen geçirir ve SSE
  delta'larını aynı Telegram mesajını düzenleyerek gösterir. Alarm/teknik analiz
  kataloğun ilk kullanılabilir modelini ayrı varsayılan olarak kullanır; sohbet
  seçimi o yolu değiştirmez. Sohbet DM-only; geçmiş 240.000 karakterle,
  `max_tokens` 8.192 ile sınırlandırılır. `max_completion_tokens` gönderilmez.
- Ana API başarısızlığında paylaşılan 600 sn cooldown ardından Gemini #1/#2 sırası
  korunur. Gemini metin ayrıştırıcısı adayların hepsini dener (ilk aday boşsa
  sonraki adayın metnini kaybetmez); tüm alarm yedekleri başarısız olursa normal
  kart davranışı değişmez.
- Değişen yerler: `ai_prompt/client.py`, `ai_prompt/chat_state.py`,
  `ai_prompt/service.py`, `bot/commands.py`, `telegram_commands.py`,
  `telegram_menu.py`, env/deploy rehberleri ve AI/Telegram regresyon testleri.
  `ai_prompt/builder.py` / `api_messages.py` sağlayıcıdan bağımsız prompt kurar.
- Env adları geriye dönük uyumlu: `AI_WRAPPER_BASE_URL`, `AI_WRAPPER_API_KEY`,
  `AI_WRAPPER_COOLDOWN_SN`, `GEMINI_API_KEY_1/2`, `GEMINI_MODEL`, `GEMINI_BASE_URL`.
  Remote `/models` veya sohbet servisine canlı istek yapılmadı; protokol mock
  transport testleriyle doğrulanır, canlı deploy sonrası ayrıca kontrol gerekir.

### 2.3 Telegram API
- Giden: `notifier/api.py` (DM/public kuyruk, pacing, 429/5xx retry, 4xx'te
  tekrar yok). Gelen: `telegram_commands.py` (long polling veya webhook,
  tek modda; `transport/telegram.py` seçer).
- Yetki: DM (`TELEGRAM_CHAT_ID`) tam yetki; public grup yalnız **yönetici +
  okuma komutları** (fail-closed, `getChatMember` önbellekli). Kanal hedefi
  komut kabul etmez (teşhis sayacı + log).
- `allowed_updates` artık `message`, `edited_message`, `channel_post`,
  `edited_channel_post`, **`callback_query`** (bu turda eklendi).
- `/health` her koşulda 200 döner; canlılık alanları (`health_provider`)
  heartbeat yaşı, tarama durumu, kuyruklar, sağlayıcı durumu.

## 3. Alarmlar (kontrol edildi — politika tek kaynakta)

| Yol | Tetik | Politika |
|---|---|---|
| Klasik formasyon | `patterns/` lifecycle → `bot/scan.py` | `config.ALERT_STATES` (anında): `KIRILIM_TEYITLI`, `RETEST_BASARILI`, `KIRILIM_GECERSIZLESTI` |
| Watch/digest | aynı motor | `config.WATCH_STATES`: yalnız `SIKISMA_GUCLENIYOR` → 18:45 özet |
| Yeni domain | `domain_engines/` → `bot/domain_alarm_service.py` | `YENI_DOMAIN_ALARM_POLITIKA=P6` (P0/P6/P4; P6 operatör seçimi) |
| Stabil | `bot/stabil_service.py` | `STABIL_ALARM_DM/PUBLIC=1`, cooldown 6 bar, tekil üst sınır 3 |

Kontroller:
- `ALERT_STATES ∩ WATCH_STATES = ∅` import anında doğrulanır (çift bildirim
  sessizce olmaz).
- Kalite eşiği TF bazında (`ALERT_MIN_QUALITY`: 1h 80 / 2h 78 / 4h 75 / 1d 70);
  public eşiği DM'den türetilir (`PUBLIC_MIN_QUALITY_TF`).
- Cooldown + olay mühürleri + tekilleştirme (MTF merge 4 saat) `notifier/api.py`
  ve `notification_delivery.py` içinde; yerel teslim kuyruğu/soğuma kayıtları
  `DATA_DIR`'e yazılır. Süreç restart'ında disk kalıcıysa korunur; Render'ın
  ephemeral varsayılanında redeploy sonrası garanti yoktur.
- Makro semboller (`BRENT`, `USDTRY`, `XAUUSD`, `XAGUSD`) varsayılan **alarm
  üretmez** (`MAKRO_ALARM=0`) — seans kapanışı BIST'e göre doğrulanamaz.
- AI alarm bütçesi: toplam 45 sn, sağlayıcı başına 20 sn (`AI_ALARM_*`).

## 4. Yan menü (bu turda eklendi)

**Sorun:** Butonlu yan menü yoktu — kullanıcı 40+ komutu ezberden yazıyordu.
Slash menüsü (`setMyCommands`) varsayılanda yalnız 2 güvenli giriş komutu
taşıyordu; komut gövdelerini gösterecek butonlu menü yoktu.

**Çözüm:**
- `/menu` → butonlu yan menü (inline klavye). DM menüsü 19 buton (analiz +
  yeni analiz + bilgi + AI sohbet); public menü 13 buton (yalnız okuma).
- Butonlar yazılmış komutla **aynı yetki kapısından** geçer: DM/public ayrımı,
  yönetici doğrulaması, public komut listesi, hız sınırı. DM'e özel
  (`ai`, `sohbet`, `test`) butonlar public menüde yoktur ve public callback'te reddedilir.
- Sonuç mesajı "↩️ Ana menü" butonuyla gelir; `/menu` tam klavyeyi yeniler.
- Slash menüleri düzenlendi (`acilis_metinleri.py`): varsayılan 2 → 3 güvenli
  giriş komutu (`/menu`, `/durum`, `/yardim`); public yönetici 11 → 14; sahip DM
  13 → 17 komut. DM'e özel (`/ai`, `/sohbet`, `/test`) komutlar default/public listede yok.
  Telegram'a yazmak için: `python kanal_acilis.py --komutlar-uygula`.
- `callback_query` izlenen güncellemelere eklendi (polling + webhook ikisi de).
  Geçici yönetici API hatasında dedup kaydı açılır; aynı callback yeniden
  doğrulanabilir ve ACK edilmez.

**Menü/AI yanıt davranışı:** Normal menü komutları yeni sonuç mesajı gönderir;
AI model seçimi aynı katalog mesajını düzenler. `/sohbet` yanıtı önce tek bir
Telegram mesajı açar, sonra SSE delta'ları `editMessageText` ile aynı mesajda
ilerler. Düz metin outbox akışa message_id vermediğinden outbox etkin kurulumda
streaming yerine sınırlı metin fallback'i kullanılır; ana kurucu outbox hook'unu
bağlamaz.

## 5. Test durumu

- AI/Telegram hedef paketi (istemci, fallback, `/sohbet`, DM-only gate, Telegram
  akışı, eski AI regresyonları ve açılış menüsü): **161 passed**.
- Tam repo paketi (`.venv/bin/python -m pytest -q`): **5395 passed, 43 skipped**
  (1161.57 sn). Ruff, `git diff --check` ve ilgili Python dosyalarının
  `py_compile` kontrolü temiz.
- Önceki regresyon tabanı **5361 passed / 43 skipped**; mevcut artış AI client,
  chat-state, streaming ve DM komut regresyonlarını kapsıyor. Alarm üretim
  politikası için kapsam dışı fixture düzeltmesi korunmuştur.
- Bağımsız yerel mock denetimleri de geçti: `ai_client_test.py --mock` 4/4
  senaryo, gerçek TCP loopback `ai_e2e_deploy_audit.py` 7/7 aşama. Bunlar
  protokolün yerel testidir; public remote API/Telegram sunucusuna çıkmaz.
- Remote `/models`, `/health` veya sohbet servisine canlı istek yapılmadı;
  canlı uyumluluk iddiası yoktur.

## 6. Riskler / açık noktalar

1. **Kalıcılık:** Render varsayılanı `DATA_DIR=/tmp/formation-bot-data`; karne,
   yerel mühürler ve arşiv durumu redeploy/ephemeral disk silinmesinde kaybolabilir.
   Kalıcı disk + `DATA_DIR` gerekir. Supabase varsayılanı salt okunur; bildirim
   kuyruğu (`SUPABASE_DELIVERY_WRITES=1`) ve piyasa yorumu arşivi
   (`SUPABASE_MARKET_COMMENTARY_WRITES=1`) ayrı dar opt-in yazıcılardır.
2. **AI sağlayıcı değişimi** henüz yapılmadı — operatör söyleyince §2.2'deki
   4 dosyada uygulanacak.
3. **Menü + `PUBLIC_COMMAND_EXTRA`:** extra ile açılan komutlar menüye otomatik
   girmez (menü görünüm, kapı komut listesidir). Extra komut istenirse
   `telegram_menu.py`'ye buton eklenmeli.
4. **Evren büyürse** pacing/panel/digest limitleri yeniden ölçülmeli
   (`EVREN_BUYUME_UYARI_ESIGI=51`).
