# Depo Yapısı — Plan ve Uygulama Kaydı

> **Durum:** Yürürlükte; yerleşim ilkeleri 2026-10-20'de kayda alındı, mevcut ana ağaç 2026-12-01'de yeniden denetlendi.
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

```
.
├── README.md · config.py · main.py · health_server.py · deploy_check.py
│                                    ← proje girişi, runtime ayarları, başlangıç ve sağlık
├── telegram_commands.py · telegram_menu.py · acilis_metinleri.py
│                                    ← root-level Telegram adapter/menu assets
├── test_*.py · conftest.py · pytest.ini
│                                    ← root'ta duran testler (ayrı `tests/` paketi yok)
├── .python-version · requirements*.txt · render.yaml · .env.example · *.sql
│                                    ← build, ortam örneği ve deploy tanımları
├── .github/workflows/               ← CI parity · manuel hook · best-effort keep-alive
├── bot/ data/ patterns/ domain_engines/ notifier/ grafik/
│                                    ← tarama/runtime, veri, formasyon/domain ve teslim
├── ai_prompt/ · market_commentary/ · kap/
│                                    ← AI istemci, Exa'lı günlük haberli rapor, KAP bağlamı
├── reporting/ state/ transport/ analytics/ research/
│                                    ← sunum, kalıcılık, adaptör, ölçüm ve replay
├── scripts/                          ← deploy kurulumu, teşhis, veri/backfill, araştırma
├── bot_data/ · backfill_data/ · capraz_piyasa_data/
│                                    ← seed/cache ve araştırma verileri; kalıcılık Git-ignore politikasına bağlı
└── docs/                              ← belge haritası, mimari, kurulum, araştırma ve kayıtlar
    ├── README.md                   ← BELGE HARİTASI (tek giriş, durum + tarih)
    ├── mimari/                     ← KOD BAĞLANTILARI: ana adres mimari/README.md
    ├── YAPI.md                     ← bu belge: yerleşim planı ve kuralları
    ├── arastirma/                  ← ÖLÇÜM: arşiv araştırması (değerli çıktı)
    │   ├── README.md               ← kilit bulgular + açık bulgu + yeniden üretim
    │   ├── ARASTIRMA_SONUCLARI.md            (yorum: soruların cevapları)
    │   ├── ARASTIRMA_BULGULARI.md            (tablo eki; üretici buraya yazar)
    │   ├── ARASTIRMA_HATTI.md                (hattın yöntemi ve modülleri)
    │   ├── ARASTIRMA_RAPORU_DUZMETIN.txt     (düz metin dışa aktarım)
    │   └── arastirma_ms_hatali_seriler.txt   (MS motoru hata listesi — AÇIK BULGU)
    ├── tasarim/                    ← YÜRÜRLÜKTEKİ SÖZLEŞMELER (karar belgeleri)
    │   ├── GRAFIK_TASARIM.md
    │   ├── GRAFIK_GUVEN_ODAK_AYRINTI.md
    │   ├── TELEGRAM_KART_FORMAT.md
    │   ├── BILDIRIM_TESLIM_POLITIKASI.md
    │   ├── FORMASYON_MANTIGI.md
    │   ├── PINE_FARK_ANALIZI.md
    │   ├── FAZ3_BACKTEST_VERI_ANALIZI.md
    │   └── PHASE2_TASARIM_NOTLARI.md
    ├── kurulum/                    ← KUR → ÇALIŞTIR
    │   ├── LOCAL_SETUP.md
    │   ├── RENDER_DEPLOY.md
    │   └── TERMUX_BACKFILL.md
    ├── operasyon/                  ← CANLIYA ALMA VE İŞLETİM
    │   ├── CANLI_DOGRLAMA_PLANI_VE_RUNBOOK.md
    │   ├── KANAL_ACILIS_PAKETI.md
    │   └── PUBLIC_GRUP_HAZIRLIK.md
    ├── denetim/                    ← TARİHLİ DENETİM/İNCELEME (kayıt değeri)
    │   ├── GENEL_INCELEME_VE_YOL_HARITASI_2026-10-16.md
    │   ├── SORUN_RAPORU.md
    │   ├── ZONE_SCORING_AUDIT.md
    │   ├── TELEGRAM_SYSTEM_AUDIT.md
    │   ├── TELEGRAM_PRODUCT_AND_LIVE_READINESS_AUDIT.md
    │   ├── TELEGRAM_FORMAT_COMPARISON_EXAMPLES.md
    │   ├── GRAFIK_YEREL_DOGRULAMA_RAPORU.md
    │   └── GRAFIK_BILDIRIM_DENETIMI_2026-10-15.md
    ├── rehber/                     ← DEVİR TESLİM / AI BAĞLAMI
    │   ├── MASTER_PROMPT.md
    │   └── AI_PROJE_TANITIMI.md
    ├── gorseller/                  ← TÜM GÖRSELLER (belge kanıtları + demo galeri)
    │   ├── AKBNK_ODAK_MOBIL.png
    │   ├── ornek_*.png
    │   └── ornek_galeri/           ← üretici script'in varsayılan çıktısı
    └── arsiv/                      ← YÜRÜRLÜKTEN KALKMIŞ PLAN/NOT (silinmez, arşivlenir)
        ├── README.md
        ├── YAPILACAKLAR.md
        ├── KODLAMA_PLANI.md
        ├── ASAMA4_CANLIYA_HAZIRLIK_PLANI.md
        ├── BILDIRIM_INCELEME_NOTLARI_2026-10-16.md
        ├── MERGE_MAIN_CELISKI_RAPORU.md
        ├── DOGRULAMA_RAPORU.md
        ├── FAZ2_FINAL_AUDIT_RAPORU.md
        ├── P26_MIMARI_ONERI.md
        └── TESHIS_RAPORU.md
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
| `docs/gorseller/` | Belge kanıtı PNG'ler + demo galeri | Üretim/runtime çıktıları (`bot_data/` dışında tutulmaz) |
| `docs/arsiv/` | Yürürlükten kalkmış plan/not; başında "arşiv" bandı taşır | Hâlâ geçerli bir kural |

**Adlandırma:** dosya adları Türkçe ve `BÜYÜK_HARF` (mevcut gelenek korunur); tarihli
belgeler adında `YYYY-MM-DD` taşır. Klasör adları küçük harf Türkçe (`gorseller`,
`arastirma` — ASCII, Türkçe karakter yok).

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

## 5. Doğrulama sonuçları

| Kontrol | Komut | Sonuç |
|---|---|---|
| Tam test paketi | `.venv/bin/python -m pytest -q` | **1494 passed, 43 skipped** (taşıma öncesiyle aynı) |
| Belge bağlantıları | tek seferlik Python denetimi (göreli markdown linkleri + kod/CI `.md` yolları) | **0 kırık bağlantı** (42 belge) |
| Yol referansı | `grep` eski konumlar | Kodda eski yol kalmadı |
| Git geçmişi | `git log --follow` | Taşımalar `R` (rename) olarak izlenir |
| Görsel üretici | `scripts/ornek_gorsel_uret.py` (test) | Yeni varsayılan dizin `docs/gorseller/ornek_galeri` |

## 6. Bilerek yapılmayanlar (sonraki faz)

Aşağıdakiler **planlandı ama bu turda uygulanmadı**; gerekçe: her biri import yolu / test
toplaması gibi çalışma zamanı sözleşmelerine dokunur ve ayrı bir doğrulama turu ister.

| Faz | İş | Neden ertelendi | Ön koşul |
|---|---|---|---|
| F2 | `test_*.py` (83 dosya) → `tests/` | Testler `Path(__file__).parent` ile repo köküne ve `bot_data/`'ya göreli erişiyor; 7 script tarzı test doğrudan `python test_x.py` ile koşuyor | Yol varsayımlarının tek yardımcıya (`tests/_yol.py`) çekilmesi, CI komutlarının güncellenmesi |
| F3 | Kök modüller → `formation_bot/` paketi | 40+ test dosyası ve `scripts/` düz import kullanıyor; `main.py` giriş noktası, Render start command ve service dosyası değişir | Önce F2, sonra tek dalda import + entrypoint göçü |
| F4 | `canli_tarama.py`, `gun_simulasyonu.py`, `deploy_check.py` gibi tek amaçlı araçlar → `tools/` | Testler bunları modül adıyla import ediyor; paket olmadan `tools/` import edilemez | `tools/__init__.py` + test import güncellemesi |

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
├── counters.py · heartbeat.py · lifecycle_events.py · summary.py · security.py
data/                   # fetch, replay, seed_cache, backfill, quality
patterns/               # formasyon adayları, lifecycle ve seçim/politika
domain_engines/         # market-structure, volume, FVG, OB, Stabil motorları
grafik/                 # grafik geometry, indicator, panel, render modülleri
notifier/               # Telegram API/kuyruk adapter'ı ve kart/özet biçimleri
telegram_commands.py    # gelen Telegram updates, rol/yetki ve komut dağıtımı
telegram_menu.py        # yan menü tanımı ve callback çözümü
ai_prompt/              # ApiWrapper /v1/ask, Gemini fallback, chat/model state
market_commentary/      # Exa Search + taze kaynak filtresi + günlük/haftalık rapor/store
kap/                    # alarm öncesi resmi KAP bağlamı ve yerel SQLite arşivi
health_server.py        # /health, /ready, korumalı /test ve /webhook
reporting/ state/ transport/ analytics/ research/ scripts/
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
