# Depo Yapısı (`Formation-Bot`)

> **Güncelleme:** 2027-01-02 — Dizin ağacı güncel kaynak dosyalarına göre gözden geçirildi. Git tarafından izlenen kök dosya sayısı **63**; statik import haritasında **709 Python dosyası / 2.533 yerel import bağı** var (`python scripts/dosya_haritasi.py --check`). Harita import ilişkilerini gösterir; dinamik çağrı veya çalışma zamanı teslim kanıtı değildir. Sayılar üretilmiş haritadan okunur; elle yazılmış kopyalar (eski denetim kayıtları) güncel sayım sayılmaz.

**Dosya/veri nitelendirmesi (12 Aralık 2026):** [Envanter, kritik veri akışları ve kayıp riskleri](mimari/NITELENDIRME.md). Otomatik etiketler ön sınıflandırmadır; silme/taşıma kararı değildir.

**12 Aralık yerleşim notu:** 11 kök uygulama gövdesi `reporting/`, `telegram_ui/`,
`alarms/`, `research/` içine bütün modül olarak alındı. Ağaçta görünen eski kök
adlar uyumluluk katmanıdır; yeni uygulama kopyası değildir. [Güncel eşleme ve sınırlar](mimari/NITELENDIRME.md#bütün-modül-yerleşimi--12-aralık-2026).
Üstteki 10 Aralık sayıları tarihsel kesittir; güncel import sayısı üretilmiş haritadadır.

## Üst Düzey Dizin Ağacı

```text
Formation-Bot/
├── main.py                           ← Canlı bot giriş noktası (Render / systemd)
├── canli_tarama.py                   ← Tek seferlik canlı / --cache tarama CLI
├── deploy_check.py                   ← Kurulum & grafik doktoru (CI'da ağsız koşar)
├── config.py                         ← Ortam değişkenleri, profiller, aktif evren (48 hisse + 9 endeks/makro)
├── live_state.py                     ← Thread-safe canlı tarama durumu (Europe/Istanbul aware)
├── health_server.py                  ← HTTP /health, /ready, /test, /webhook sunucusu
├── notification_delivery.py          ← Ana formasyon Telegram outbox'ı & dedup
├── private_aux_outbox.py /           ← Stabil/domain özel DM ve public teslim outbox'ları
│   public_aux_outbox.py
├── notification_context.py           ← Ortak alarm kartı bağlamı ve biçim kuralları
├── alarm_context_packet.py /         ← Alarm AI bağlam paketi, event sözleşmesi ve lifecycle teşhisi
│   alarm_event_contract.py /
│   alarm_lifecycle.py
├── secrets_redaction.py              ← URL / query / auth header sır maskeleme
├── supabase_store.py                 ← Supabase REST istemcisi (salt-okunur / yazılabilir mod)
├── supabase_schema.sql               ← Aktif Supabase şeması (bot_store, f2_*, weekend_decisions)
├── supabase_backfill_schema.sql      ← Çevrimdışı backfill şeması
├── karne.py / ileri_test.py /        ← Canlı performans karnesi, 24-bar gölge defter,
│   tutarlilik.py / oneri.py          │  gece replay tutarlılık denetimi ve /evet-/hayır önerisi
├── ampirik_referans.py /             ← Ampirik beklenti ("1·2·3"), devamlılık puanı,
│   devamlilik.py / zone_scoring.py   │  OB/FVG bölge puanlaması
├── bist_calendar.py / scan_pacer.py  ← BIST seans takvimi ve istek temposu
├── chart_experience.py /             ← Grafik deneyimi ve rapor üretimi
│   chart_report.py / grafik_uret.py
├── telegram_commands.py /            ← Komut ayrıştırıcı, menü, butonlar, açılış metinleri
│   telegram_menu.py / ...
│
├── bot/                              ← Ana döngü, tarama, komutlar, özet, AI alarm köprüsü, /not servisi
├── patterns/                         ← ARGENT v0.4.6 formasyon motorları & yaşam döngüsü
├── domain_engines/                   ← Sertifikalı motorlar: OB, FVG, MS, Hacim, Stabil (01..05_*.txt)
├── data/                             ← Yahoo/TradingView çekim, replay, kalite, seed cache
├── grafik/                           ← Matplotlib kart çizimi, paneller, işaretçiler, sağ şerit
├── notifier/                         ← TelegramNotifier, alarm kartı & özet biçimlendirme
├── reporting/                        ← Panel/özet, grafik deneyimi/HTML rapor, metin ölçümü ve grafik şalteri
├── telegram_ui/                      ← Açılış metinleri ve menüler (listener protokolü değil)
├── alarms/                           ← Salt-okunur event/lifecycle sözleşmeleri (outbox değil)
├── state/                            ← Çoklu formasyon geçmişi, kimlik, mirror kuyruğu, /not deposu
├── ai_prompt/                        ← Prompt derleyici, ApiWrapper/Gemini router, SQLite alarm kuyruğu
├── kap/                              ← KAP bildirim arşivi & canlı bağlam
├── market_commentary/                ← ApiWrapper web modeliyle günlük/haftalık makro/emtia yorumu
├── weekend_analysis/                 ← Hafta sonu gölge analiz ve değişmez karar takibi (opt-in)
├── analytics/                        ← Backtest / tarihsel analiz motoru
├── transport/                        ← Telegram HTTP/webhook/polling taşıma katmanı
│
├── tests/                            ← 273 test_*.py + conftest.py (275 Python dosyası); `tests/regresyon/` 7 bağımsız regresyon scripti (pytest toplamaz)
├── scripts/                          ← Operasyonel, backfill, teşhis (diagnostics/) ve analiz scriptleri
├── research/                         ← Çevrimdışı replay ve ölçüm modülleri
├── docs/                             ← Yaşayan dokümantasyon (mimari, kurulum, operasyon, rehber, tasarim, denetim, arastirma, gorseller)
├── bot_data/                         ← Çevrimdışı / seed JSON önbellekleri (28 dosya)
├── backfill_data/                    ← Native tarihsel bar arşivi (CSV.gz)
├── capraz_piyasa_data/               ← Çapraz piyasa makro serileri
│
├── pytest.ini / ruff.toml            ← Test (`testpaths = tests`, `pythonpath = . tests`) & statik kapı (TID251: `main` import'u yeni kodda yasak)
├── render.yaml / .env.example        ← Render Blueprint ve örnek ortam değişkenleri
├── requirements-deploy.txt           ← Canlı kurulum pinleri (`scripts/install_deploy_dependencies.sh`)
├── requirements-deploy.lock          ← Bu pinlerin Python 3.12 hash'li çözümlemesi (`uv pip compile`; CI güncelliği doğrular)
├── requirements-dev.txt              ← ruff, pytest-xdist, pytest-cov, pip-audit, uv (CI/yerel geliştirme araçları)
├── requirements-dev.txt              ← Geliştirme/CI araçları (`pytest`, `ruff`)
├── requirements-termux.txt           ← Android/Termux native backfill pinleri
├── requirements-optional.txt         ← Opsiyonel yerel araçlar
├── requirements.txt                  ← Eski araştırma replay hash'li kayıt
├── setup.sh / setup-termux.sh        ← Oracle ARM & Termux kurulum betikleri
├── scripts/install_dev_env.sh        ← Yerel .venv (Python 3.12, uv) + canlı/geliştirme bağımlılıkları
├── .github/dependabot.yml            ← GitHub Actions SHA pinlerini haftalık güncelleyen Dependabot
├── LICENSE                           ← MIT
└── bist-bot.service                  ← systemd servis tanımı (`TimeoutStopSec=120`)
```

## Çalıştırma ve Test Konvansiyonları

| İşlem | Komut |
|---|---|
| Tüm birim testleri (`pytest`) | `python -m pytest -q` · xdist kuruluysa `-n auto` (seri ~21 dk, paralel ~7 dk) |
| Tek test dosyası | `python -m pytest -q tests/test_tutarlilik.py` |
| Bağımsız regresyon scriptleri | `python tests/regresyon/tarama_zamani.py` · `triangle.py` · `breakout.py` · `flag.py` · `pennant.py` (pytest toplamaz; bkz. `tests/regresyon/README.md`) |
| Statik kapı (`ruff`) | `ruff check .` |
| Yerel ortam (`.venv`, Python 3.12) | `bash scripts/install_dev_env.sh` · `--check` |
| Import haritası yenileme / kontrol | `python scripts/dosya_haritasi.py` · `--check` |
| Envanter yenileme / kontrol | `python scripts/nitelendirme_envanteri.py` · `--check` (**haritadan sonra**; HTML de envantere girer) |
| Çevrimdışı kurulum doktoru + grafik | `python deploy_check.py --skip-network --grafik-test` |
| Public grup komut teşhisi | `python scripts/diagnostics/public_komut_teshis.py` |

## Tamamlanan Temizlik Fazları

| Faz | Kapsam | Durum |
|---|---|---|
| F1 | Mega dosyaların paketlere bölünmesi (`bot/`, `notifier/`, `grafik/`, `data/`, `state/`, `patterns/`) | Tamamlandı (2026-10-26) |
| F2 | Kök `test_*.py` (255) + `conftest.py` → `tests/` | Tamamlandı (2026-12-06) |
| F3 | `scripts/diagnostics/`, `scripts/backfill/`, `scripts/operational/` gruplaması + `public_komut_teshis.py` taşınması | Tamamlandı (2026-12-06) |
| F4 | `docs/arsiv/` ve eski/geçersiz tarihli `.md` denetim-taslak dosyalarının temizlenmesi | Tamamlandı (2026-12-06) |
| F5 | Kök `ornek_gorseller/` (4 PNG) → `docs/gorseller/ornek_kartlar/` (tracked-but-gitignored sıfırlandı) | Tamamlandı (2026-12-06) |

## İleriye Dönük Not (İsteğe Bağlı)

- `docs/arastirma/` altında geçmiş replay koşularına ait büyük `.csv.gz` / `.json` / `.png` çıktı arşivleri (~133 MB) ve `docs/gorseller/` altında (~20 MB) inceleme kareleri bulunmaktadır. Bunların bir bölümü test fixture'ları (`kanit.json`, `ai_prompt_ornekleri/`) veya `research/` yeniden doğrulama scriptleri tarafından kullanılır; harici depolamaya / GitHub Release'e taşınması bilinçli ayrı bir arşiv kararı gerektirir.
- `kap_baglam.py` (4 satır) geriye dönük uyumluluk shim'i olarak kökte korunur (`kap.baglam` paketini yeniden dışa aktarır).
- `domain_engines/01..05_*.txt` sertifikalı spesifikasyon dosyalarıdır (`05_stabil.txt` SHA256'sı `deploy_check.py` tarafından doğrulanır — taşınmamalıdır).
