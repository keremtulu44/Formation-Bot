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
