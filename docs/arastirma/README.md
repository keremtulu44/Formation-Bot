# Araştırma Dizini (`docs/arastirma/`)

> **Okuma ilkesi (12 Aralık 2026):** Eski planlar sırf eski oldukları için tutulmaz. Özgün karar, sonuç, ders veya açık iş taşıyan içerik korunur; yerine geçen belgeye eksiksiz aktarılmış tekrarlar kaldırılır. Ham replay kanıtı ve test girdisi, özet belgeden ayrı tutulur. Bu ilke bütün dizinin tek tek denetlendiği anlamına gelmez.

## Nasıl okunmalı?

1. **Bir konuyu anlamak için:** konu rehberi veya kısa bulgu/karar özeti. Hafta sonu konusu için [tek okuma noktası](HAFTA_SONU_ARASTIRMA.md).
2. **Sayıyı sorgulamak için:** aynı belgenin yöntem/kanıt ekleri; kapsam ve kontrol grubunu atlama.
3. **Yeniden üretmek için:** bağlantılı manifest, ham çıktı ve üretici kod. Bunları günlük okuma listesine yükleme.
4. **Plan okumak için:** yalnız açık iş veya özgün tasarım kararı varsa. Tamamlanmış talimatları yeni iş gibi takip etme.

Diğer konuların aynı düzene geçirilmesi henüz tamamlanmadı.

## Temel Referans Belgeleri

| Belge | İçerik |
|---|---|
| [REPLAY_ANA_DERLEMESI.md](REPLAY_ANA_DERLEMESI.md) | Bütün geçmiş replay ölçümleri tek dosyada (ana derleme) |
| [SON_REPLAY_SONUCLARI.md](SON_REPLAY_SONUCLARI.md) | Replay koşu ve çıktı dosyaları dizini |
| [ARASTIRMA_HATTI.md](ARASTIRMA_HATTI.md) | Ölçüm hattı, anti-lookahead ve metodoloji |
| [ARASTIRMA_SONUCLARI.md](ARASTIRMA_SONUCLARI.md) | Temel araştırma sorularının özet cevapları |
| [ARASTIRMA_BULGULARI.md](ARASTIRMA_BULGULARI.md) | Kapsamlı arşiv araştırma raporu (`ampirik_referans.py` kaynağı) |
| [FORMASYON_SONUCLARI.md](FORMASYON_SONUCLARI.md) | FRM-01…20 formasyon cevap kartları |
| [AMPIRIK_REFERANS.md](AMPIRIK_REFERANS.md) | Canlı karta yansıyan ampirik beklenti katmanı |
| [KOLON_SOZLUGU.md](KOLON_SOZLUGU.md) | Ölçüm hattı ortak kolon sözlüğü (v1) |
| [PUANLAMA_MIMARISI_2026-10-25.md](PUANLAMA_MIMARISI_2026-10-25.md) | Devamlılık puanı ve `ileri_test.py` §11.4 önceden kayıtlı karar kuralı |
| [KOVA_FAZI_OLCUMU_2026-10-23.md](KOVA_FAZI_OLCUMU_2026-10-23.md) | 2s/4s kova fazı hizalama ölçümü (`v_f2_faz_kontrol` kaynağı) |

## Canlı Alarm Politikası ve AI Prompt

| Belge | İçerik |
|---|---|
| [ALARM_POLITIKA_CANLI_2026-11-21.md](ALARM_POLITIKA_CANLI_2026-11-21.md) | Canlıda çalışan P6 alarm politikası (takip: [27 Kasım denetimi](../denetim/ALARM_DENGESI_VE_REPLAY_DENETIMI_2026-11-27.md)) |
| [ALARM_KARAR_DEFTERI.md](ALARM_KARAR_DEFTERI.md) | Kısa alarm karar tablosu |
| [GRAFIK_ORNEKLERI.md](GRAFIK_ORNEKLERI.md) | "Alarm tetiklendi — ne okumalıyım?" hızlı rehberi |
| [AI_PROMPT_DERLEYICI.md](AI_PROMPT_DERLEYICI.md) | Yerel grafik → AI prompt derleyicisi sözleşmesi (`ai_prompt/`) |
| [CAPRAZ_PIYASA_UYGULAMA.md](CAPRAZ_PIYASA_UYGULAMA.md) | Çapraz piyasa uygulama ve `STRICT_UNKNOWN` kılavuzu (test korumalı) |

## Stabil Çizgisi ve Ok Sistemi

| Belge | İçerik |
|---|---|
| [STABIL_REHBERI.md](STABIL_REHBERI.md) | Stabil kaynak, entegrasyon ve replay ana rehberi |
| [OK_SISTEMI_2026-11-08.md](OK_SISTEMI_2026-11-08.md) | `▲` / `▼` ok sistemi kural kataloğu ve sembol denetimi |
| [STABIL_DAVRANIS_MODELI.md](STABIL_DAVRANIS_MODELI.md) | Kullanıcının fiyat/çizgi davranış modeli |
| [STABIL_DAVRANIS_SORULARI.md](STABIL_DAVRANIS_SORULARI.md) | 48 davranış sorusu sicili |

## Hafta Sonu Analizi (Aralık 2026)

| Belge | İçerik |
|---|---|
| [HAFTA_SONU_UYGULAMA_PLANI.md](HAFTA_SONU_UYGULAMA_PLANI.md) | Ürün sözleşmesi, tarihsel uygulama kaydı ve açık üretim kapıları; tamamlandı sayılmaz |
| [HAFTA_SONU_ARASTIRMA.md](HAFTA_SONU_ARASTIRMA.md) | Önce kısa sonuç ve dersler; sonra 16 olay + 47 sorunun kayıpsız kanıt ekleri |

## Veri ve Koşu Çıktı Klasörleri

- `ai_prompt_ornekleri/` — Prompt builder regresyon örnekleri (testlerde kullanılır)
- `hafta_sonu_domain_ornekleri/` — `thy_pgs/kanit.json` (hafta sonu test fixture'ı)
- `hafta_sonu_*_2026_12_04/` — 4 Aralık 2026 hafta sonu koşu verileri
- `sonuclar/` — Geçmiş replay CSV.gz / JSON / RAPOR.md çıktıları
- `stabil_*_2026_11_05/`, `stabil_*_2026_11_06/`, `stabil_100_sonuclar/`, `stabil_soru_seti_v2/` — Stabil replay manifest, hash ve çıktı paketleri
