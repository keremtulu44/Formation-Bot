# Formation-Bot — Dokümantasyon Dizini

> **Güncelleme:** 2026-12-10 — Depo ağacı/import grafiği ve AI alarm yorum zinciri gözden geçirildi; olay odaklı AI yorum planı eklendi. Render Dashboard ayarları ve canlı Telegram teslimi doğrulanmadı.

## Dosya özeti ve okuma düzeni — 12 Aralık 2026

Sayım: Git'te izlenen ve diskte mevcut `docs/` dosyaları; depo geneli veya
canlı/uzak depolar değil. **606 dosya: 133 Markdown, 473 diğer dosya.**
Diğer dosyaların tamamı gereksiz veya yalnız kanıt değildir: veri, görsel,
manifest, üretilmiş envanter ve küçük araştırma kodları da bu sayıya dahildir.

| Konu/dizin | Toplam dosya | Markdown | İçerik |
|---|---:|---:|---|
| `arastirma/` | 355 | 71 | Replay, Stabil, kırılım/teyit, çapraz piyasa, ampirik bulgular, AI prompt, hafta sonu; ham çıktılar dahil |
| `gorseller/` | 186 | 7 | 167 PNG, 12 JSON ve 7 açıklama belgesi |
| `mimari/` | 19 | 9 | Yapı, parçalama kayıtları, veri güvenliği, nitelendirme ve üretilmiş envanter |
| `tasarim/` | 20 | 20 | Formasyon/domain, veri, grafik, alarm/teslim, not, AI ve ürün sözleşmeleri |
| `denetim/` | 13 | 13 | Tarihli deploy, native veri ve alarm/replay denetimleri |
| `kurulum/` | 7 | 7 | Yerel/Render/Termux kurulumu, ortam ve ayna kuyruğu |
| `operasyon/` | 2 | 2 | Kanal açılışı ve public grup hazırlığı |
| `rehber/` | 2 | 2 | Proje tanıtımı ve çalışma kuralları |
| Kök (`README.md`, `YAPI.md`) | 2 | 2 | Giriş ve depo yapısı |
| **Toplam** | **606** | **133** | |

**Son düzenlemede ne değişti?** Hafta sonu konusunun 16-olay ve 47-soru
raporları [HAFTA_SONU_ARASTIRMA.md](arastirma/HAFTA_SONU_ARASTIRMA.md)
içinde birleştirildi. Başta soru/cevap, dersler ve açıklar; sonra özgün yöntem
ve sonuçların kayıpsız ekleri var. İki eski rapor kaldırıldı, bir belge eklendi:
bu grupta ve docs toplamında **net 1 dosya azalma** (687 → 686).
Ham sonuç dosyaları değişmedi. Açık iş ve ürün sözleşmesi taşıyan hafta sonu
uygulama planı korundu. Bütün docs için birleştirme/ayıklama tamamlanmış değildir.

**Nasıl okunur?** Projeye giriş için bu dizin → ilgili konu rehberi → kısa
bulgu/karar → gerekirse yöntem/kanıt eki → yeniden üretim için ham veri/manifest.
Tarihli planlar tamamlanmış uygulama, tarihli denetimler bugünkü canlı durum
olarak kabul edilmez. Araştırma üst düzeyinde 22 Markdown giriş/referans belgesi
var; diğer 49 Markdown alt klasörlerdeki rapor ve açıklamalardır.

## Hızlı Erişim

- **Repo yapısı ve modül haritası:** [YAPI.md](YAPI.md) · [Mimari merkez](mimari/README.md) · [Etkileşimli import haritası](mimari/DOSYA_HARITASI.html)
- **Kurulum ve canlıya alma:** [LOCAL_SETUP.md](kurulum/LOCAL_SETUP.md) · [RENDER_DEPLOY.md](kurulum/RENDER_DEPLOY.md) · [AI_API_ENV_REHBERI.md](kurulum/AI_API_ENV_REHBERI.md)
- **Canlı sistemin son durumu (Aralık 2026):** [DEPLOY_KONTROL_2026-12-04.md](denetim/DEPLOY_KONTROL_2026-12-04.md) · [RENDER_LOG_2026-12-04.md](denetim/RENDER_LOG_2026-12-04.md)
- **Deployment zinciri son denetimi (10 Aralık 2026):** [DEPLOY_DENETIMI_2026-12-10.md](denetim/DEPLOY_DENETIMI_2026-12-10.md) — yerel CI/doctor doğrulandı; Render/GitHub canlı durumu teyit edilmedi.
- **Deploy ve kaynak bağlantı denetimi (7 Aralık 2026):** [DEPLOY_IMPORT_UCTAN_UCA_2026-12-07.md](denetim/DEPLOY_IMPORT_UCTAN_UCA_2026-12-07.md)
- **Tüm geçmiş replay ölçümleri tek dosyada:** [REPLAY_ANA_DERLEMESI.md](arastirma/REPLAY_ANA_DERLEMESI.md)

---

**Tarihsel geniş düzenleme önerisi (kısmen uygulandı):** [Hedef ağaç ve aşamalı refactor/temizlik planı](mimari/DUZENLEME_PLANI.md). İlk uygulama sonuçları ve kalan sınırlar nitelendirme/bakım belgelerinde; hedef ağacın bütünü uygulanmadı.

**Dosya/veri nitelendirmesi:** [Merkez ve çalışma kuralları](mimari/NITELENDIRME.md) · [Runtime sicili](mimari/RUNTIME_VERI_SICILI.md) · [Araştırma kümeleri](mimari/ARASTIRMA_KUME_SICILI.md). Otomatik kapsam ve semantik onay ayrı tutulur.

## 1. Mimari (`docs/mimari/`)

| Belge | İçerik |
|---|---|
| [mimari/README.md](mimari/README.md) | Domain → alarm → Telegram akışı, ana modül sınırları |
| [mimari/BAKIM.md](mimari/BAKIM.md) | Değişiklik yapmadan önce kontrol listesi ve regresyon testleri |
| [mimari/DOSYA_HARITASI.html](mimari/DOSYA_HARITASI.html) | `scripts/dosya_haritasi.py` ile üretilen etkileşimli import grafiği (CI zorunlu) |
| [mimari/ALARM_CAGRILARI.csv](mimari/ALARM_CAGRILARI.csv) | Alarm çağrı noktaları envanteri |
| [YAPI.md](YAPI.md) | Dizin ağacı, paket sorumlulukları ve tamamlanan temizlik fazları |

---

## 2. Kurulum ve Operasyon (`docs/kurulum/`, `docs/operasyon/`)

| Belge | İçerik |
|---|---|
| [kurulum/LOCAL_SETUP.md](kurulum/LOCAL_SETUP.md) | Yerel kurulum, `python -m data`, TV/datafeed üretim hattı |
| [kurulum/RENDER_DEPLOY.md](kurulum/RENDER_DEPLOY.md) | Render Web Service deploy, webhook, grup komutları, sorun giderme |
| [kurulum/DEPLOYMENT_PATH.md](kurulum/DEPLOYMENT_PATH.md) | Deploy akışı ve `requirements-deploy.txt` pin politikası |
| [kurulum/AI_API_ENV_REHBERI.md](kurulum/AI_API_ENV_REHBERI.md) | ApiWrapper web modeli ve Gemini yedekleri için ortam değişkenleri |
| [kurulum/MIRROR_KUYRUGU.md](kurulum/MIRROR_KUYRUGU.md) | Supabase `bot_store` / F2 ayna kuyruğu davranışı |
| [kurulum/TERMUX_BACKFILL.md](kurulum/TERMUX_BACKFILL.md) | Android/Termux üzerinde native 1h/2h/4h/1d arşiv çekimi |
| [kurulum/TERMUX_CAPRAZ_PIYASA.md](kurulum/TERMUX_CAPRAZ_PIYASA.md) | Termux çapraz piyasa (XU100, altın, gümüş, Brent) veri çekimi |
| [operasyon/KANAL_ACILIS_PAKETI.md](operasyon/KANAL_ACILIS_PAKETI.md) | Kanal/grup açılış ve sabitleme metinleri |
| [operasyon/PUBLIC_GRUP_HAZIRLIK.md](operasyon/PUBLIC_GRUP_HAZIRLIK.md) | Public Telegram grubu hazırlık ve yetki kontrol listesi |

---

## 3. Rehberler (`docs/rehber/`)

| Belge | İçerik |
|---|---|
| [rehber/AI_PROJE_TANITIMI.md](rehber/AI_PROJE_TANITIMI.md) | Yeni geliştirici veya AI oturumu için kapsamlı proje özeti |
| [rehber/MASTER_PROMPT.md](rehber/MASTER_PROMPT.md) | Sistemin çalışma kuralları, dil ve güvenlik sözleşmesi |

---

## 4. Yaşayan Tasarım Sözleşmeleri (`docs/tasarim/`)

| Belge | İçerik |
|---|---|
| [tasarim/FORMASYON_MANTIGI.md](tasarim/FORMASYON_MANTIGI.md) | ARGENT v0.4.6 formasyon geometrisi (üçgen, kama, bayrak, flama) |
| [tasarim/PINE_FARK_ANALIZI.md](tasarim/PINE_FARK_ANALIZI.md) | Pine v0.4.6 karşılaştırma ve fark analizi |
| [tasarim/VERI_KAYNAGI_VE_TF_PLANI_2026-11-16.md](tasarim/VERI_KAYNAGI_VE_TF_PLANI_2026-11-16.md) | Yahoo + TradingView reaktif yedekleşme ve TF sözleşmesi |
| [tasarim/EVREN_GENISLETME.md](tasarim/EVREN_GENISLETME.md) | Aktif BIST hisse, endeks ve makro sembol evreni |
| [tasarim/DOMAIN_CIKTI_SOZLUGU_2026-11-09.md](tasarim/DOMAIN_CIKTI_SOZLUGU_2026-11-09.md) | OB, FVG, MS, Hacim, Stabil motor çıktı sözlüğü |
| [tasarim/GRAFIK_TASARIM.md](tasarim/GRAFIK_TASARIM.md) | Grafik tasarım sözleşmesi (G0 → G5) |
| [tasarim/GRAFIK_GUVEN_ODAK_AYRINTI.md](tasarim/GRAFIK_GUVEN_ODAK_AYRINTI.md) | Grafik odak/bağlam, bölge yaşam döngüsü ve açıklanabilirlik |
| [tasarim/TELEGRAM_KART_FORMAT.md](tasarim/TELEGRAM_KART_FORMAT.md) | Telegram alarm kartı biçim sözleşmesi |
| [tasarim/KART_ORNEK_2026-10-22.md](tasarim/KART_ORNEK_2026-10-22.md) | Önceki sade dil alarm kartı örnekleri (v3; canlı alarm yorumu 10 Aralık'ta olay odaklı sözleşmeye ayrıldı) |
| [tasarim/BILDIRIM_TESLIM_POLITIKASI.md](tasarim/BILDIRIM_TESLIM_POLITIKASI.md) | Bildirim outbox, dedup ve atomik kalıcılık politikası |
| [tasarim/BEKLENTI_NOTU.md](tasarim/BEKLENTI_NOTU.md) | `/not` beklenti notu, hatırlatma, genişlik ve bölge haritası sözleşmesi |
| [tasarim/SAKIN_OZET.md](tasarim/SAKIN_OZET.md) | Sakin özet mesajları sözleşmesi (`reporting/sakin.py`) |
| [tasarim/KARNE_MASRAF_VE_OKUNURLUK_2026-11-16.md](tasarim/KARNE_MASRAF_VE_OKUNURLUK_2026-11-16.md) | Karne masraf katmanı ve mesaj sadeleştirmesi |
| [tasarim/TAHMIN_KATMANI.md](tasarim/TAHMIN_KATMANI.md) | Ampirik beklenti ("1 · 2 · 3") şablonu |
| [tasarim/PHASE2_TASARIM_NOTLARI.md](tasarim/PHASE2_TASARIM_NOTLARI.md) | Çoklu formasyon kimlik defteri ve Supabase F2 aynası |
| [tasarim/FAZ3_BACKTEST_VERI_ANALIZI.md](tasarim/FAZ3_BACKTEST_VERI_ANALIZI.md) | Backtest / tarihsel analiz modülü (`analytics/backtest.py`) |
| [tasarim/TELEGRAM_DM_REPLAY_EGITIM_MODU.md](tasarim/TELEGRAM_DM_REPLAY_EGITIM_MODU.md) | Telegram DM `/egitim` replay eğitim modu tasarımı |
| [tasarim/AI_ALARM_YORUM_PLANI_2026-12-10.md](tasarim/AI_ALARM_YORUM_PLANI_2026-12-10.md) | Alarm AI'ını grafik tekrarı olmaktan çıkarıp olay bağlamı değerlendirmesine dönüştürme planı |
| [tasarim/API_SENARYOLARI_VE_URUN_FIKIRLERI_2026-11-03.md](tasarim/API_SENARYOLARI_VE_URUN_FIKIRLERI_2026-11-03.md) | API senaryoları ve ürün fikirleri |

---

## 5. Güncel Denetim ve Sağlık Raporları (`docs/denetim/`)

| Belge | İçerik |
|---|---|
| [denetim/DEPLOY_KONTROL_2026-12-04.md](denetim/DEPLOY_KONTROL_2026-12-04.md) | Son deploy kontrol özeti |
| [denetim/RENDER_LOG_2026-12-04.md](denetim/RENDER_LOG_2026-12-04.md) | Son canlı Render log incelemesi |
| [denetim/HAFTA_SONU_DEPLOY_IMPORT_DENETIMI.md](denetim/HAFTA_SONU_DEPLOY_IMPORT_DENETIMI.md) | Hafta sonu gölge akışı ve `weekend_decisions` import/RLS denetimi |
| [denetim/DEPLOY_VE_PROJE_TARAMASI_2026-12-03.md](denetim/DEPLOY_VE_PROJE_TARAMASI_2026-12-03.md) | 3 Aralık kapsamlı deploy ve proje taraması |
| [denetim/ALARM_DENGESI_VE_REPLAY_DENETIMI_2026-11-27.md](denetim/ALARM_DENGESI_VE_REPLAY_DENETIMI_2026-11-27.md) | Canlı P6 alarm dengesi ve replay güvenilirliği denetimi |
| [denetim/TEMIZ_ALARM_UCTAN_UCA_UYGULAMA_PLANI_2026-12-07.md](denetim/TEMIZ_ALARM_UCTAN_UCA_UYGULAMA_PLANI_2026-12-07.md) | Üç alarm yolunu, AI'ı, çapraz-yol tekilleştirmeyi, teslimatı ve kademeli doğrulamayı kapsayan temiz alarm planı |
| [denetim/NATIVE_VERI_GELISI_2026-11-19.md](denetim/NATIVE_VERI_GELISI_2026-11-19.md) | Native 1h/2h/4h/1d veri akışı doğrulaması |
| [denetim/NATIVE_TUTARLILIK.md](denetim/NATIVE_TUTARLILIK.md) | Native TF tutarlılık ölçümü |

---

## 6. Araştırma ve Görseller

- **Araştırma dizini:** [arastirma/README.md](arastirma/README.md) (ana derleme, P6 alarm politikası, Stabil rehberi, hafta sonu 47 soru sonuçları ve arşiv verileri)
- **Domain motoru kaynak notu:** [domain_engines/STABIL_KAYNAK_NOTU.md](../domain_engines/STABIL_KAYNAK_NOTU.md)
- **Örnek görsel galerileri (`docs/gorseller/`):**
  - `docs/gorseller/ornek_kartlar/` — 4 örnek kart PNG'si (eski kök `ornek_gorseller/`)
  - [ornek_galeri](gorseller/ornek_galeri/README.md) · [ok_ozet_2026_11_08](gorseller/ok_ozet_2026_11_08/README.md) · [ok_egitim_lejant_2026_11_08](gorseller/ok_egitim_lejant_2026_11_08/README.md) · [ok_cizgi_ikinci_tur_2026_11_08](gorseller/ok_cizgi_ikinci_tur_2026_11_08/README.md) · [sag_serit_2026_11_09](gorseller/sag_serit_2026_11_09/README.md) · [stabil_son_degisim](gorseller/stabil_son_degisim/README.md) · [gercek_veri_denetimi_2026_10_16](gorseller/gercek_veri_denetimi_2026_10_16/README.md)

**Görsel incelemesi:** Yedi görsel açıklaması okundu; dersler [grafik tasarımı](tasarim/GRAFIK_TASARIM.md) içinde toplandı. Birebir aynı ISCTR karşılaştırma PNG kopyası kaldırıldı (686 → 685); diğer görseller topluca ayıklanmış değildir.

**Tamamlanmış parçalama belgeleri:** Üç eski kaynak-plan/AI/Doctor belgesi okundu; kalıcı sahiplik, uyum sınırı, öğrenilen hata, test ve geri dönüş bilgisi [bakım kılavuzuna](mimari/BAKIM.md#parçalama-kararları) aktarıldı. Üç bağımsız belge kaldırıldı (685 → 682). Geniş öneri planı açık öneriler içerdiği için kaldırılmadı; tarihsel durumu işaretlendi.

**Görsel setinin hızlı ayıklaması:** Gerçek veri denetimindeki 101 kare 25 temsilî kareye indirildi; dört sembolün tüm TF/önce-sonra örnekleri ve ISCTR ortak karesi korundu. Diğer 76 PNG kaldırıldı (682 → 606). Tam koşu sonuç/hash JSON dosyaları ve dersler korundu; tarihsel dosya adları mevcut dosya sayısı sanılmamalı.
