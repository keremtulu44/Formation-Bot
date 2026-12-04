# Depo Yapısı — Plan ve Uygulama Kaydı

> **Durum:** Yürürlükte; yerleşim ilkeleri 2026-10-20'de kayda alındı, mevcut ana ağaç 2026-12-03'te yeniden denetlendi.
> **Kapsam:** Belge/görsel yerleşimi ve ana kod paketlerinin güncel, seçilmiş haritası. Bu tam dosya dökümü değildir; çalışma zamanı ve dağıtım sözleşmesi için [Render rehberine](kurulum/RENDER_DEPLOY.md) bakın.
> **Giriş noktası:** [README.md](README.md) (belge haritası) · [../README.md](../README.md) (proje).

## 1. İlkeler

1. **Kök dizin çalıştırılabilir olsun, okunabilir olsun.** Kökte yalnız giriş noktaları
   (`main.py` vb.), yapılandırma ve `README.md` kalır. Anlatı belgeleri `docs/` altına gider.
2. **Kod yerinde kalır.** Python modülleri, testler ve `scripts/` taşınmaz; import yolları,
   `pytest` toplaması ve CI komutları aynı kalır. Yerleşim değişikliği davranış değişikliği
   üretmez (bkz. §6).
3. **Yürürlükteki belge ile tarihli kayıt ayrılır.** Karar/sözleşme belgeleri `tasarim/`,
   işletim belgeleri `operasyon/`, geçmişe ait plan ve raporlar `denetim/` + `arsiv/`.
4. **Tek harita.** Hangi belgenin güncel olduğu dosya adından değil,
   [README.md](README.md) tablosundan okunur (durum + tarih sütunları).
5. **Taşınan yol, kodda/testte kalan referanslarıyla birlikte taşınır.** Bir belge taşınıyorsa
   onu işaret eden kod, CI ve kullanıcıya basılan metinler aynı adımda güncellenir; kırık yol
   bırakılmaz. (Yalnız tarihsel test docstring'lerindeki belge adları bilinçli olarak
   bırakıldı: yorumdur, tıklanabilir bağlantı değildir — bkz. §4 A4.)

## 2. Hedef ağaç

Seçilmiş harita (tam döküm değil): her satır bir sorumluluk grubunu gösterir.

```
.
├── README.md · config.py · main.py · health_server.py · deploy_check.py
│                                    ← proje girişi, runtime ayarları, başlangıç, sağlık ve doktor
├── telegram_commands.py · telegram_menu.py · telegram_komut_menusu.py
│   acilis_metinleri.py · kanal_acilis.py
│                                    ← Telegram adaptörü, butonlu yan menü, komut menüsü + menü düğmesi,
│                                      açılış metinleri ve kanal kurulum aracı
├── test_*.py · conftest.py · pytest.ini
│                                    ← root'ta duran testler (ayrı `tests/` paketi yok)
├── canli_tarama.py · gun_simulasyonu.py · grafik_uret.py · setup*.sh · bist-bot.service
│                                    ← tek amaçlı araçlar ve kurulum betikleri (F4: `tools/` planı)
├── .python-version · requirements*.txt · render.yaml · .env.example · *.sql · ruff.toml
│                                    ← build, ortam örneği ve deploy tanımları
├── .github/workflows/               ← CI parity · manuel hook · best-effort keep-alive
├── bot/ data/ patterns/ domain_engines/ notifier/ grafik/
│                                    ← tarama/runtime, veri, formasyon/domain ve teslim
├── ai_prompt/ · market_commentary/ · kap/
│                                    ← AI istemci + alarm kuyruğu, Exa'lı günlük haberli rapor, KAP bağlamı
├── reporting/ state/ transport/ analytics/ research/
├── reporting/sakin.py   # 18:45 ve 20:00 DM mesajlarının kısa biçimi (OZET_SAKIN)
│                                    ← sunum, kalıcılık, adaptör, ölçüm ve replay
├── scripts/                          ← deploy kurulumu, teşhis, veri/backfill, araştırma
├── bot_data/ · backfill_data/ · capraz_piyasa_data/
│                                    ← seed/cache ve araştırma verileri; kalıcılık Git-ignore politikasına bağlı
├── ornek_gorseller/                  ← 4 örnek kart PNG'si; yalnız belgelerde anılır (F5 ile docs/gorseller/)
└── docs/                              ← belge haritası, mimari, kurulum, araştırma ve kayıtlar
    ├── README.md                   ← BELGE HARİTASI (tek giriş, durum + tarih)
    ├── YAPI.md                     ← bu belge: yerleşim planı ve kuralları
    ├── ALARM_AI_DENETIMI_2026-11-27.md
    ├── mimari/                     ← KOD BAĞLANTILARI: ana adres mimari/README.md
    ├── arastirma/                  ← ÖLÇÜM: arşiv araştırması (değerli çıktı)
    │   ├── README.md · ARASTIRMA_SONUCLARI.md · ARASTIRMA_BULGULARI.md · ARASTIRMA_HATTI.md
    │   ├── STABIL_REHBERI.md · ALARM_POLITIKA_*.md · *_2026-11-*.md (tarihli ölçümler)
    │   ├── sonuclar/               ← her replay için RAPOR.md + toplu_bulgular
    │   ├── samples/ · faz9_tecrube/ · stabil_*/ · ai_prompt_ornekleri/ (alt çalışma klasörleri)
    │   └── ARASTIRMA_RAPORU_DUZMETIN.txt · arastirma_ms_hatali_seriler.txt (AÇIK BULGU)
    ├── tasarim/                    ← YÜRÜRLÜKTEKİ SÖZLEŞMELER (karar belgeleri)
    │   ├── TELEGRAM_KART_FORMAT.md · BILDIRIM_TESLIM_POLITIKASI.md · FORMASYON_MANTIGI.md
    │   ├── GRAFIK_TASARIM.md · GRAFIK_GUVEN_ODAK_AYRINTI.md · PINE_FARK_ANALIZI.md
    │   ├── VERI_KAYNAGI_VE_TF_PLANI_2026-11-16.md · MODULERLESTIRME_PLANI_2026-10-26.md
    │   └── faz9_tecrube/ · FAZ3_BACKTEST_VERI_ANALIZI.md · PHASE2_TASARIM_NOTLARI.md
    ├── kurulum/                    ← KUR → ÇALIŞTIR
    │   ├── LOCAL_SETUP.md · RENDER_DEPLOY.md · DEPLOYMENT_PATH.md · AI_API_ENV_REHBERI.md
    │   └── TERMUX_BACKFILL.md · TERMUX_CAPRAZ_PIYASA.md · MIRROR_KUYRUGU.md · DEPLOY_*.md
    ├── operasyon/                  ← CANLIYA ALMA VE İŞLETİM
    │   └── KANAL_ACILIS_PAKETI.md · PUBLIC_GRUP_HAZIRLIK.md · DEPLOY_KONTROL_2026-11-21.md
    │                                  · CANLI_DOGRLAMA_PLANI_VE_RUNBOOK.md
    ├── denetim/                    ← TARİHLİ DENETİM/İNCELEME (kayıt değeri)
    │   ├── GENEL_KONTROL_2026-12-01.md · DEPLOY_VE_PROJE_TARAMASI_2026-12-03.md
    │   ├── PROJE_GENEL_DURUM_VE_YON_2026-11-27.md · MUM_AKISI_AI_VE_BILDIRIM_2026-11-27.md
    │   └── SORUN_RAPORU.md · TELEGRAM_SYSTEM_AUDIT.md · ZONE_SCORING_AUDIT.md · …
    ├── rehber/                     ← DEVİR TESLİM / AI BAĞLAMI
    │   └── MASTER_PROMPT.md · AI_PROJE_TANITIMI.md · OTURUM_PROMPTU_FAZ9_2026-11-12.md
    ├── ornekler/                   ← ÖRNEK İSTEM (AI prompt örneği)
    ├── gorseller/                  ← TÜM GÖRSELLER (belge kanıtları + demo galeri)
    │   ├── AKBNK_ODAK_MOBIL.png · ornek_*.png
    │   └── ornek_galeri/           ← üretici script'in varsayılan çıktısı
    └── arsiv/                      ← YÜRÜRLÜKTEN KALKMIŞ PLAN/NOT (silinmez, arşivlenir)
        ├── README.md · YAPILACAKLAR.md · KODLAMA_PLANI.md
        └── ASAMA4_… · MERGE_MAIN_… · DOGRULAMA_RAPORU.md · FAZ2_FINAL_AUDIT_RAPORU.md · …
```

## 3. Klasör sözleşmesi

| Klasör | Neye girer | Neye girmez |
|---|---|---|
| `docs/arastirma/` | Ölçüm hattının çıktıları, yöntem, ham tablo eki, yeniden üretim komutları | Tek seferlik denetim yorumları |
| `docs/tasarim/` | Bugün de geçerli sözleşme/karar belgeleri; kodda `§` ile referans verilen metinler | Tamamlanmış iş planları |
| `docs/kurulum/` | Kurulum, dağıtım, cihazdan veri çekme adımları | Ürün/strateji notları |
| `docs/operasyon/` | Canlıya alma runbook'u, kanal/grup işletimi | Geçmiş faz planları |
| `docs/denetim/` | Tarihli inceleme/denetim raporları (karar gerekçesi olarak yaşar) | Güncel sözleşme (o `tasarim/`) |
| `docs/rehber/` | Projeyi başka birine/AI'ya devretme bağlamı | Günlük notlar |
| `docs/mimari/` | Kod bağlantıları, bakım kılavuzu, üretilen dosya haritası | Tarihli denetim raporları |
| `docs/ornekler/` | Örnek istem/çıktı metinleri (AI prompt örneği) | Sözleşme veya ölçüm |
| `docs/gorseller/` | Belge kanıtı PNG'ler + demo galeri | Üretim/runtime çıktıları (`bot_data/` dışında tutulmaz) |
| `docs/arsiv/` | Yürürlükten kalkmış plan/not; başında "arşiv" bandı taşır | Hâlâ geçerli bir kural |

**Adlandırma:** dosya adları `BÜYÜK_HARF` ve **ASCII** (Türkçe karakter yok; gövde Türkçe
kalır); tarihli belgeler adında `YYYY-MM-DD` taşır. Klasör adları küçük harf ve ASCII
(`gorseller`, `arastirma`). 2026-12-03'te son Türkçe karakterli dosya adı
(`DIGER70_TEŞHIS_2026-11-11.md`) `DIGER70_TESHIS_2026-11-11.md` yapıldı; onu işaret
eden iki referans aynı adımda güncellendi (A9).

## 4. Uygulama kaydı (adım adım)

Her adım kendi doğrulamasıyla kapandı; hiçbir adımda kod davranışı değişmedi.

| # | Adım | Ne yapıldı | Doğrulama |
|---|---|---|---|
| A1 | Plan | Bu belge + hedef ağaç + klasör sözleşmesi | Gözden geçirme |
| A2 | Belgeleri taşı | 25 kök belge + `docs/` içi 9 belge yerine taşındı (`git mv` — geçmiş korunur) | `git status` yalnız `R` (rename) gösterir |
| A3 | Görselleri topla | Kök `AKBNK_ODAK_MOBIL.png` + `docs/*.png` + `docs/ornek_galeri/` → `docs/gorseller/` | Galeri üreticisi yeni varsayılan yolla çalışıyor |
| A4 | Referansları güncelle | Taşınan yolları işaret eden docstring/print/CI yorumu satırları (`deploy_check.py`, `research/rapor.py`, `scripts/backfill/*`, `scripts/ornek_gorsel_uret.py`, `canli_tarama.py`, `config.py`, `grafik.py`, `reporting/format.py`, `state/formation_history.py`, `analytics/backtest.py`, `keepalive.yml`) | `grep` ile eski yol kalmadı; testler yeşil. **Bilinçli istisna:** `test_*.py` içindeki tarihsel belge adı geçen docstring'ler (yorum) değiştirilmedi |
| A5 | Harita | `docs/README.md`: tek tabloda konum + durum + tarih; eski→yeni yol karşılığı | Tüm satırların hedefi mevcut (link denetimi) |
| A6 | Arşiv bandı | `docs/arsiv/*` belgelerinin başına "ARŞİV — yürürlükte değil" bandı | 9 belgede band var, gövde değişmedi |
| A7 | Temizlik | `.coverage` silindi; `.coverage`, `.ruff_cache/`, `.pytest_cache/` `.gitignore`'a; PNG istisnası yeni klasöre taşındı | `git ls-files -ci --exclude-standard` boş |
| A8 | Doğrulama | Tam `pytest` paketi + belge bağlantı denetimi | §5 |
| A9 | 2026-12-03 düzeni | (1) `docs/arastirma/DIGER70_TEŞHIS_2026-11-11.md` → `DIGER70_TESHIS_2026-11-11.md` (`git mv`; iki referans güncellendi). (2) Yeni kök modülü `telegram_komut_menusu.py` ağaca ve §8'e eklendi. (3) Hedef ağaç gerçek `docs/` alt klasörlerine (`mimari/`, `ornekler/`, `sonuclar/`) hizalandı. | `git status` yalnız `R`; `grep` ile eski ad kalmadı; ruff + pytest yeşil |

## 5. Doğrulama sonuçları

| Kontrol | Komut | Sonuç |
|---|---|---|
| Tam test paketi | `.venv/bin/python -m pytest -q` | **1494 passed, 43 skipped** (taşıma öncesiyle aynı) |
| Belge bağlantıları | tek seferlik Python denetimi (göreli markdown linkleri + kod/CI `.md` yolları) | **0 kırık bağlantı** (42 belge) |
| Yol referansı | `grep` eski konumlar | Kodda eski yol kalmadı |
| Git geçmişi | `git log --follow` | Taşımalar `R` (rename) olarak izlenir |
| Görsel üretici | `scripts/ornek_gorsel_uret.py` (test) | Yeni varsayılan dizin `docs/gorseller/ornek_galeri` |
| 2026-12-03 tam paket | `.venv/bin/python -m pytest -q` | **5588 passed, 43 skipped** (822 sn). Not: koşu başladıktan sonra `test_telegram_komut_menusu.py` içine eklenen 29. test ayrı koşuda geçti (29 passed). |
| 2026-12-03 statik | `.venv/bin/ruff check .` | Tüm kontroller geçti |
| 2026-12-03 dosya adı | `git -c core.quotePath=false ls-files \| LC_ALL=C grep -P '[^\x00-\x7F]'` | 0 Türkçe karakterli yol |
| 2026-12-03 belge bağlantıları | tek seferlik Python denetimi (`docs/**/*.md` göreli bağlantıları) | **0 kırık bağlantı** (1105 bağlantı; 7 eksik görsel bağlantısı metin notuna çevrildi) |

## 6. Bilerek yapılmayanlar (sonraki faz)

Aşağıdakiler **planlandı ama bu turda uygulanmadı**; gerekçe: her biri import yolu / test
toplaması gibi çalışma zamanı sözleşmelerine dokunur ve ayrı bir doğrulama turu ister.

| Faz | İş | Neden ertelendi | Ön koşul |
|---|---|---|---|
| F2 | `test_*.py` (225 dosya) → `tests/` | Testler `Path(__file__).parent` ile repo köküne ve `bot_data/`'ya göreli erişiyor; 7 script tarzı test doğrudan `python test_x.py` ile koşuyor | Yol varsayımlarının tek yardımcıya (`tests/_yol.py`) çekilmesi, CI komutlarının güncellenmesi |
| F3 | Kök modüller → `formation_bot/` paketi | 40+ test dosyası ve `scripts/` düz import kullanıyor; `main.py` giriş noktası, Render start command ve service dosyası değişir | Önce F2, sonra tek dalda import + entrypoint göçü |
| F4 | `canli_tarama.py`, `gun_simulasyonu.py`, `deploy_check.py` gibi tek amaçlı araçlar → `tools/` | Testler bunları modül adıyla import ediyor; paket olmadan `tools/` import edilemez | `tools/__init__.py` + test import güncellemesi |
| F5 | Kök `ornek_gorseller/` (4 PNG) → `docs/gorseller/` | Yalnız belgelerde anılıyor; üretici modül adı `research/stabil_ok_ornek_gorseller.py` yol bağımsızdır | İki belge referansının güncellenmesi (düşük risk) |

## 7. Yeni belge eklerken

1. Doğru klasörü seç (§3).
2. Tarihliyse adına `YYYY-MM-DD` koy, gövdesinde "Durum" satırı bulundur.
3. [README.md](README.md) tablosuna **bir satır** ekle (yol + durum + tarih).
4. Belgeyi koda bağlayan bir yol varsa (üretici script, komut çıktısı) aynı commit'te güncelle.
5. Yürürlükten kalkan belgeyi silme; `arsiv/` altına taşı ve başına arşiv bandı koy.

## 8. Kod paket yapısı (2026-10-26 modülerleştirme; 2026-12-01 ağaç kontrolü)

> 2026-10-26'da büyük runtime dosyaları (`main.py`, grafik, notifier ve data)
> davranış sözleşmesini koruyarak paketlere bölündü; ayrıntı ve o tarihteki sapmalar
> [modülerleştirme planında](tasarim/MODULERLESTIRME_PLANI_2026-10-26.md) kayıtlıdır.
> Güncel giriş hâlâ `python main.py`; kökte `notifier.py`/`data.py` değil,
> `notifier/` ve `data/` paketleri vardır.

```
main.py                 # İnce giriş; bot facade, sinyal/kapanış ve Render health sunucusu
config.py               # Ortam, evren, eşikler ve runtime politikası
bot/
├── __init__.py         # dış facade / __all__; main namespace yama uyumluluğu
├── app.py              # setup_logging ve main_loop
├── scan.py             # scan_all_stocks ve tarama hattı
├── commands.py         # bot komut handler'ları ve arka plan işleri
├── statestore.py       # süreç ref'leri ve durum depoları
├── domain_alarm_service.py · stabil_service.py · domain_alarm_events.py
├── ai_alarm_bridge.py  # AI alarm kuyruğu köprüsü: yaşam döngüsü, üç alarm yolu, teslim devri
├── notes_service.py    # beklenti notu: /not komutları, 18:45 hatırlatma, AI özeti ve kararı
├── counters.py · heartbeat.py · lifecycle_events.py · summary.py · security.py
data/                   # fetch, replay, seed_cache, backfill, quality
patterns/               # formasyon adayları, lifecycle ve seçim/politika
domain_engines/         # market-structure, volume, FVG, OB, Stabil motorları
grafik/                 # grafik geometry, indicator, panel, render modülleri
notifier/               # Telegram API/kuyruk adapter'ı ve kart/özet biçimleri
telegram_commands.py    # gelen Telegram updates, rol/yetki ve komut dağıtımı
telegram_menu.py        # yan menü tanımı ve callback çözümü
telegram_komut_menusu.py  # setMyCommands kapsamları + setChatMenuButton eşitlemesi (açılış/CLI ortak)
acilis_metinleri.py     # kanal açıklama/bio metinleri ve üç komut menüsü tanımı (tek kaynak)
kanal_acilis.py         # kanal kurulum aracı: açıklama, sabit mesaj, komut menüsü, menü düğmesi
ai_prompt/              # ApiWrapper /v1/ask, Gemini fallback, chat/model state
├── alarm_queue.py      # kalıcı SQLite AI alarm kuyruğu + paralel işçi
├── not_yorumu.py       # beklenti notu AI yanıtları: giriş özeti, sonuç kararı, haftalık ders
market_commentary/      # Exa Search + taze kaynak filtresi + günlük/haftalık rapor/store
kap/                    # alarm öncesi resmi KAP bağlamı ve yerel SQLite arşivi
health_server.py        # /health, /ready, korumalı /test ve /webhook
reporting/              # sakin.py (kısa özet), sicil.py (kırılım sicili), genislik.py (20/100/200), bolgeler.py (sektör)
state/                  # notes.py (not defteri), notes_mirror.py (dar Supabase aynası), persistence/paths
transport/ analytics/ research/ scripts/
```

**Geç bağlama kuralı (modülerleştirme planı §3):** `bot/*` bazı runtime
bağımlılıklarını çağrı anında `_pkg.X` üzerinden okur ve değiştirilebilir referansları
aynı namespace'e yazar. Bu yüzden statik import grafiği tek başına çalışma zamanındaki
tüm bağları göstermez; `test_patch_yuzeyi.py` bu facade/yama sözleşmesini korur.

**Girişler:** `python main.py` · `BOT_HEALTH_SMOKE_ONLY=1` (yalnız HTTP liveness; ana döngü/dış servisler kapalı) · `python -m data` · `python deploy_check.py`.


## Stabil kayıtlarının yerleşimi (2026-11-01)

- Matematiğin özgün [TXT kaynağı](../domain_engines/05_stabil.txt) ve
  [köken notu](../domain_engines/STABIL_KAYNAK_NOTU.md) domain kaynaklarının yanındadır.
- Yöntem/model/soru/geçmiş/kanıt belgeleri [Stabil rehberinde](arastirma/STABIL_REHBERI.md)
  ve [belge kataloğunda](README.md) birbirine bağlıdır.
- Eksik runtime/veri paketleri için hayali klasör veya boş sonuç dosyası üretilmez;
  [envanter](arastirma/STABIL_DOSYA_ENVANTERI.md) tutulur. Büyük veri kalıcılığı
  manifest/erişim ve geri kurma kontrolü gerektirir; geçici dizin yeterli değildir.

## 9. Güncel ölçüm (2026-12-03, ikinci tur)

| Ölçüm | Değer |
|---|---|
| Python dosyası | 548 izlenen + bu dalda eklenen 20 (10 modül + 10 test) |
| Python satırı (izlenen) | 187.599 |
| Kök `.py` | 274 |
| `test_*.py` | 233 |
| Markdown | 236 (yeni denetim, sakin özet ve beklenti notu belgeleri dahil) |
| En büyük modüller (satır) | `kap/baglam.py` 4626 · `bot/commands.py` 3368 · `notifier/api.py` 3170 · `bot/scan.py` 2097 · `research/soru_cevaplama.py` 1902 · `ai_prompt/client.py` 1739 · `telegram_commands.py` 1604 |
| Türkçe karakterli dosya adı | 0 |
| Açık `TODO/FIXME/HACK/XXX` | 0 (yalnız iki tarihsel yorum: `patterns/pole.py`, `patterns/pivots.py`) |

Bu turda eklenen modüller: `bot/ai_alarm_bridge.py`, `bot/notes_service.py`,
`telegram_komut_menusu.py`, `ai_prompt/not_yorumu.py`, `reporting/sakin.py`,
`reporting/sicil.py`, `reporting/genislik.py`, `reporting/bolgeler.py`,
`state/notes.py`, `state/notes_mirror.py`.

Ölçüm komutları: `git ls-files '*.py' | wc -l`, `git ls-files '*.py' | xargs wc -l | tail -1`,
`git -c core.quotePath=false ls-files | LC_ALL=C grep -P '[^\x00-\x7F]'`.
