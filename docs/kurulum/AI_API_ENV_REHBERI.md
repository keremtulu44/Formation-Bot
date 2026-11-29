# AI API ve KAP Ortam Değişkenleri Rehberi

Bu dosya, gizli anahtarları **Render Dashboard → Service → Environment** (veya yerel `.env`) bölümüne eklerken başvuru listesidir. Gerçek anahtarlar/URL'ler repoya yazılmaz.

---

## 1. Doldurmanız Gereken 4 Gizli Anahtar (Render → Environment)

- **ApiWrapper modeli otomatik** seçilir (istek gövdesinde `model` alanı gönderilmez).
- **Gemini #1 ve #2** varsayılan olarak **`gemini-2.5-flash`** modelini kullanır (`GEMINI_MODEL` ile değiştirilebilir).
- **ApiWrapper kesinti koruması:** ApiWrapper hata verdiğinde yorulmaması / sıkıştırılmaması için varsayılan `600` sn (10 dk) soğumaya alınır ve istekler doğrudan yedek Gemini API'lerine yönlendirilir.

```env
# 1) Birincil sağlayıcı: ApiWrapper (yalnızca POST {BASE_URL}/v1/ask, model otomatik)
AI_WRAPPER_BASE_URL=https://...
AI_WRAPPER_API_KEY=...

# 2) Yedek #1 & #2: Gemini API anahtarları (varsayılan model: gemini-2.5-flash)
GEMINI_API_KEY_1=...
GEMINI_API_KEY_2=...
```

---

## 2. Varsayılan AÇIK Çalışma Şalterleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `AI_YORUM_AKTIF` | `1` | Ana şalter: canlı alarmlarda düz kart yerine iki başlıklı AI kartı gönderir. Tüm sağlayıcılar düşerse otomatik düz kart gider (hiçbir alarm engellenmez). |
| `AI_YORUM_DM` | `1` | DM alarmlarında AI yorumu. |
| `AI_YORUM_PUBLIC` | `1` | Public grup/kanal alarmlarında AI yorumu. |
| `AI_WRAPPER_COOLDOWN_SN` | `600` | ApiWrapper hata verdiğinde soğumada kalacağı süre (saniye). Bu süre boyunca ApiWrapper sıkıştırılmaz, doğrudan yedek Gemini API'leri kullanılır. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Yedek Gemini sağlayıcılarının kullanacağı model adı. |
| `AI_YORUM_MAX_BEKLEME_SN` | `0` | Manuel `/ai` için isteğe bağlı sağlayıcı başına üst bekleme (sn). Canlı alarmlarda `AI_ALARM_SAGLAYICI_BUTCE_SN` (20s) ve `AI_ALARM_TOPLAM_BUTCE_SN` (45s) uygulanır. |
| `KAP_BAGLAM_AKTIF` | `1` | Arka plan KAP SQLite WAL toplayıcısını çalıştırır; yalnızca alarmdan önce yayımlanmış taze bildirimleri AI promptuna ekler. |
| `KAP_WARMUP_ACILISTA` | `1` | Açılışta boş KAP arşivini son 7 günle doldurur. |
| `KAP_TARAMA_ARALIK_SN` | `180` | KAP arka plan tarama aralığı (saniye). |
| `KAP_MAX_YAS_GUN` | `7` | Alarm bağlamına alınacak azami KAP bildirim yaşı (gün). |
| `KAP_ARSIV_YOLU` | *(boş)* | Boş = `DATA_DIR/kap_arsiv.sqlite`. |

---

## 3. Çalışma Akışı ve Bildirim Standardı

1. Alarm tetiklendiğinde (Klasik Formasyon, Stabil 4s Geri Alım veya Domain) veya özel DM'den `/ai HISSE [TF]` (kısayol: `/yorum HISSE [TF]`) istendiğinde bot 1s/2s/4s/1g kapalı mumlarını, bölgeleri (`OB`/`FVG`/`Stabil`), hacmi ve KAP arşivini tek bir sıfır-PNG veri paketinde (`<= 4000` karakter) birleştirir.
2. İki net başlık (`🧭 Genel Tablo` ve `📍 Kritik Denge ve Seviyeler`), 90–100 kelime hedef (en fazla 120 kelime) ve sıfır-edebiyat kuralıyla sentez üretilir.
3. Sağlayıcı sırası: **`ApiWrapper`** → **`Gemini #1`** → **`Gemini #2`** → **Düz teknik kart yedeği**. AI asla alarmı filtrelemez veya iptal etmez.

---

## 4. Deploy Öncesi ve Sonrası Doğrulama Komutları

```bash
# 1) Çevrimdışı repo + bağımlılık + ortam doktoru (+ örnek 4s PNG çizimi)
python deploy_check.py --skip-network --grafik-test

# 2) Canlı Render servisini dışarıdan doğrula (/health, commit, webhook, AI zinciri ve KAP durumu)
python deploy_check.py --url https://<servis-adin>.onrender.com

# 3) (İsteğe bağlı, tek seferlik) Telegram /komut menüsünü DM (/ai dahil) ve grup yöneticilerine göre güncelle
python kanal_acilis.py --komutlar-uygula

# 4) Telegram özel DM'den canlı uçtan uca kontrol
#    /durum       -> AI yorum zinciri, soğuma durumu ve KAP toplayıcısını gösterir
#    /teshis      -> Webhook, grup yetkileri ve AI/KAP hazırlığını gösterir
#    /ai THYAO 4s -> Bayat önbellek varsa tazeler, canlı AI + KAP yorumu üretir
```

