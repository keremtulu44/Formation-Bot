# Formation-Bot — Dokümantasyon Dizini

> **Güncelleme:** 2027-01-02 — Sayım 12 Aralık'tan beri kaymıştı (334 → 370 dosya); düzeltildi. Aynı turda CI hızlandırma (xdist), bağımlılık kilidi/pip-audit, Dependabot, lisans ve `tests/regresyon/` yerleşimi uygulandı. Render Dashboard ayarları ve canlı Telegram teslimi doğrulanmadı.

## Son sayım — 2 Ocak 2027

**370 dosya: 118 Markdown, 25 PNG ve 227 diğer dosya.** Sayım Git'te izlenen,
diskte mevcut `docs/` kapsamıdır; depo geneli veya canlı/uzak depolar değildir.
Diğer dosyalar ölçüm, manifest, CSV/JSON, üretilmiş envanter ve küçük araştırma
kodlarını da içerir; hepsi günlük okunacak belge veya gereksiz çıktı değildir.

> 12 Aralık 2026 sayımı (334 dosya / 114 md / 10 PNG) tarihsel kayıttır; bu
> tablo onun yerine geçer. Farkın büyük kısmı `docs/arastirma/` altına eklenen
> ölçüm/fixture dosyaları ve `docs/gorseller/` PNG'leridir.

| Konu/dizin | Toplam dosya | Markdown | PNG | Rol |
|---|---:|---:|---:|---|
| `arastirma/` | 246 | 60 | 0 | Dokuz konu rotası, ortak yöntemler ve ayrıntılı araştırma/fixture kanıtları |
| `gorseller/` | 60 | 8 | 25 | Galeri ve ölçüm görselleri; tek ana galeri |
| `tasarim/` | 20 | 20 | 0 | Domain, veri, grafik, alarm, AI ve ürün sözleşmeleri |
| `mimari/` | 22 | 10 | 0 | Yapı, bakım, nitelendirme, veri güvenliği ve üretilmiş envanter |
| `denetim/` | 6 | 6 | 0 | Tek deploy karar/kanıt merkezi; native veri, alarm/replay, açık temiz-alarm çalışması ve CI/araç turu kaydı |
| `kurulum/` | 7 | 7 | 0 | Kurulum ve ortam sözleşmeleri |
| `operasyon/` | 2 | 2 | 0 | Kanal/grup hazırlığı |
| `rehber/` | 2 | 2 | 0 | Proje tanıtımı ve çalışma kuralları |
| `video/` | 3 | 1 | 0 | Video şeması ve açıklaması |
| Kök | 2 | 2 | 0 | Bu giriş ve YAPI.md |
| **Toplam** | **370** | **118** | **25** | |

**Son yerel doğrulama (2 Ocak 2027, `pytest -q -n auto --maxfail=1 -rs --durations=15`):** 6.785 geçti / 44 atlandı / **0 başarısız**, 7 dk 51 sn. (İlk koşudaki 3 test + 2 setup hatası `mcp`/`uvicorn` kurulu olmadığı içindi; `scripts/install_deploy_dependencies.sh` koşulduktan sonra `tests/test_mcp_server.py` 22/22 ve `tests/test_python_environment_policy.py` 5/5 geçti.) Ruff, harita, envanter ve konu dizini check temiz; `scripts/dosya_dogrulama.py` 1.877 dosyada 0 hata. Atlamalar ve format uyarıları canlı hazır olma kanıtı değildir.

### Okuma sırası

**Sistemin ürettiği grafikler nasıl görünüyor?** Önce [10 örneklik galeriyi](gorseller/README.md) açın.


1. Sisteme giriş: [yapı](YAPI.md) → [mimari akış](mimari/README.md).
2. Bir araştırmayı anlamak: [dokuz konu merkezi](arastirma/README.md#konu-merkezleri)
   → ilgili kısa bulgu/karar → yalnız gerekirse yöntem ve ham kanıt.
3. Kod değiştirmek: [bakım kuralları](mimari/BAKIM.md) ve ilgili sözleşme/test.
4. Çalıştırmak/yayımlamak: kurulum → [deploy kararları](denetim/DEPLOY_KARARLARI_VE_KANIT.md).
   Tarihsel ekleri güncel servis sağlığı sanmayın.
5. Açık işler: [tek bakım listesi](mimari/BAKIM.md#açık-işler-ve-bu-turun-sınırı),
   ilgili aktif ürün sözleşmesinin kabul kapıları ve [güncel yerel doğrulama](mimari/NITELENDIRME.md).

### Bu düzenlemede ne değişti?

- Hafta sonunun iki sonuç raporu bir kısa sonuç/ders + kayıpsız kanıt belgesine indi.
- Üç tamamlanmış parçalama belgesi ve geniş hedef-ağaç planının kalıcı bilgisi bakım kılavuzuna aktarıldı; dört ayrı belge kaldırıldı.
- Dokuz tarihli deploy denetimi tek karar merkezine alındı; özgün metinler Git geçmişinde. Güncel merkez yalnız karar, ders ve açık uyarıları taşır; 1.332 → 94 satır.
- Ayrı replay sonuç dizini ana derlemenin kanıt dizinine aktarıldı.
- 234 PNG kaldırıldı; yalnız [10 örneklik sistem galerisi](gorseller/README.md) kaldı. Tarihsel ölçüm ve kaynak kayıtları korundu.
- Başlangıç 687 dosyadan **334'e**: net **353 dosya azalma**, Markdown **137 → 114**, PNG **244 → 10**. Bu, Git geçmişindeki disk alanının silindiği anlamına gelmez.

**Bilinçli korunanlar:** aktif ürün sözleşmeleri/açık üretim kapıları, özgün veya
olumsuz araştırma sonuçları, sayısal kanıt/manifestler, fixture'lar ve üretici
araçların girdi dosyaları. Bütün sonuçların bilimsel doğruluğu veya canlı/uzak
yedeklerin çalıştığı bu belge temizliğiyle kanıtlanmış değildir.

## Hızlı erişim

- [Mimari merkez](mimari/README.md) · [import haritası](mimari/DOSYA_HARITASI.html)
- [Yerel kurulum](kurulum/LOCAL_SETUP.md) · [Render kurulumu](kurulum/RENDER_DEPLOY.md) · [AI ortamı](kurulum/AI_API_ENV_REHBERI.md)
- [Replay kararları](arastirma/ortak/REPLAY_ANA_DERLEMESI.md) · [hafta sonu dersleri](arastirma/hafta_sonu/HAFTA_SONU_ARASTIRMA.md)
- [Runtime veri sicili](mimari/RUNTIME_VERI_SICILI.md) · [araştırma kümeleri](mimari/ARASTIRMA_KUME_SICILI.md) · [nitelendirme](mimari/NITELENDIRME.md)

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

## 5. Denetim: karar ile tarihli kanıtı ayırın

- [Deploy kararları ve tarihli kanıtlar](denetim/DEPLOY_KARARLARI_VE_KANIT.md): tek giriş, dersler/açık kapılar; eski tam raporlar Git geçmişinde.
- [Alarm dengesi ve replay](denetim/ALARM_DENGESI_VE_REPLAY_DENETIMI_2026-11-27.md): ayrı araştırma/ölçüm kapsamı.
- [Native veri gelişi](denetim/NATIVE_VERI_GELISI_2026-11-19.md) ve [tutarlılık](denetim/NATIVE_TUTARLILIK.md): ayrı veri yöntemi ve bulguları.
- [Temiz alarm çalışması](denetim/TEMIZ_ALARM_UCTAN_UCA_UYGULAMA_PLANI_2026-12-07.md): açık kabul kapıları var; tamamlanmış plan sanılıp silinmedi.

---

## 6. Araştırma ve Görseller

- **Araştırma dizini:** [arastirma/README.md](arastirma/README.md) (ana derleme, P6 alarm politikası, Stabil rehberi, hafta sonu 47 soru sonuçları ve arşiv verileri)
- **Domain motoru kaynak notu:** [domain_engines/STABIL_KAYNAK_NOTU.md](../domain_engines/STABIL_KAYNAK_NOTU.md)
- **Örnek görsel galerileri (`docs/gorseller/`):**
  - `docs/gorseller/ornek_kartlar/` — 4 örnek kart PNG'si (eski kök `ornek_gorseller/`)
  - [ornek_galeri](gorseller/ornek_galeri/README.md) · [ok_ozet_2026_11_08](gorseller/ok_ozet_2026_11_08/README.md) · [ok_egitim_lejant_2026_11_08](gorseller/ok_egitim_lejant_2026_11_08/README.md) · [ok_cizgi_ikinci_tur_2026_11_08](gorseller/ok_cizgi_ikinci_tur_2026_11_08/README.md) · [sag_serit_2026_11_09](gorseller/sag_serit_2026_11_09/README.md) · [stabil_son_degisim](gorseller/stabil_son_degisim/README.md) · [gercek_veri_denetimi_2026_10_16](gorseller/gercek_veri_denetimi_2026_10_16/README.md)

**Gölge/AI ayıklaması:** AI örnekleri 35 → 2 test girdisi. Gölgenin kalan 60
strateji dosyası kaldırılıp [tek domain dersi belgesi](arastirma/domain/GOLGE_DOMAIN_DERSLERI.md)
ve bir özellik tablosuna indirildi. Doğrudan OB/FVG/MS/Stabil replay klasörleri
korundu; işlem koşullu bulgular bağımsız domain replay sayılmaz.

**Konu yerleşimi:** Mevcut 245 araştırma dosyası silinmeden dokuz konu altında düzenlendi; 244 taşıma ve bir yerleşim CSV’si var. Eski/yeni yollar ve özgün hashler [yerleşim kaydında](arastirma/YERLESIM.csv). Deney manifestleri tarihsel byte içeriğiyle korunur.
