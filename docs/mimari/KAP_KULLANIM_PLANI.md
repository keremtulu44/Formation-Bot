# KAP kullanım planı — alarm AI sonrası (25 Aralık 2026)

**Durum: Yürürlükte.** Alarm kartları artık AI ile üretilmiyor (düz B kartı);
KAP bu düzende "bağlam"dır, sinyal değildir. Bu belge KAP'ın bugün nerede,
hangi sınırlarla kullanıldığını ve sıradaki iyileştirme sırasını tek yerden
söyler. Kod davranışı bu belgeyle çelişirse kod esastır; çelişki bulunursa
bu belge güncellenir.

## İlkeler

1. **KAP tek başına alarm üretmez.** Kart yalnız ne olduğunu anlatır
   (OLAY / ÖNÜNDE / YAPI / KATILIM / SINIR / CTA); KAP ipucu bu anlatıya
   eklenen tek satırlık bir bağlamdır.
2. **Nedensellik duvar saatiyle değil olay zamanıyla ölçülür.** Bir bildirim
   ancak yayın zamanı **ve** arşive giriş zamanı (`known_at`) tetik
   zamanından eskiyse görünür. Tetik zamanı: formasyon kartında bar
   kapanışı (`bar_kapanis`), Stabil'de `bar_close_ts`, domain'de
   `bar_close`, `/ai`'de paket `as_of`'u. Gelecek bildirimi hiçbir yüzeye
   sızmaz; kuyrukta beklemiş kartta bar kapanışından sonraki KAP da
   ipucu olamaz.
3. **Haber yokluğu uydurulmaz.** Arşiv yoksa, okunamazsa veya doğrulanmış
   bildirim yoksa yüzeyler sessiz kalır; "haber yok" bilgisi üretilmez.
   KAP hatası alarmı asla durdurmaz (salt-okunur okuma, hatada log).
4. **Public karta KAP girmez.** İpucu yalnız sahip DM'ine eklenir; grup
   kartı düz kartın aynısıdır.
5. **Okuma ağsızdır.** Bütün yüzeyler yerel SQLite WAL arşivini okur;
   ağa yalnız arka plan toplayıcısı çıkar.

## Veri hattı

| Parça | Nerede | Davranış |
|---|---|---|
| Toplayıcı | `kap/runtime.py::KapBackgroundRunner`, `bot/app.py` açılışı | Açılışta başlar (warmup: `KAP_WARMUP_ACILISTA`, varsayılan 1), kapanışta `stop()`. Evren yalnız BIST hisseleri (`ACTIVE_STOCKS`; endeks/makro KAP evreninde yok). Aralık `KAP_TARAMA_ARALIK_SN` (varsayılan 180 sn, en az 30). |
| Arşiv | `state/paths.py::kap_arsiv_yolu` → `kap_arsiv.sqlite` | `KAP_ARSIV_YOLU` tanımlıysa o yol, yoksa `DATA_DIR`. SQLite WAL; her kayıt yayın zamanı + gerçek gözlem saati (`known_at`) ile saklanır. Düzeltme (`revizyon`) ve bekleyen (detayı henüz gelmemiş) bildirimler ayrıca işaretlenir. |
| Okuma | `kap/runtime.py::alarm_kap_baglami_oku` | Sözlüğü değiştirmeden, tetik zamanına ve `max_age` penceresine göre doğrulanmış bağlamı döner. Kapalıyken (`KAP_BAGLAM_AKTIF=0`) arşive dokunmadan boş döner. |

## Kullanım yüzeyleri

| Yüzey | Tetik / pencere | Ne gösterilir | Hedef |
|---|---|---|---|
| DM alarm ipucu — `kap_ipucu_ekle` | Olayın bar kapanışı; pencere 2 gün (fonksiyon varsayılanı `max_age_gun=2`) | Yasal satırın üstüne tek satır: `📰 KAP ({yaş} · {konu}): {özet ≤95 kr} · /kap {HISSE}`. Kartta `📰 KAP` zaten varsa ikinci kez eklenmez. | Yalnız DM. Formasyon: `notifier/api.py::_gonder_metin`; Stabil/domain dispatch'leri kendi metinlerine. Public metin hiç değişmez. |
| `/ai` manuel analiz promptu | Paket `as_of`'u; pencere `KAP_MAX_YAS_GUN` (varsayılan 7) | KAP bağlamı v3 paketine girer; promptta aşama tavanı 720 kr (sıkıştırmada 640/560'a iner). | Yalnız sahip DM (`/ai` komutu gruptan reddedilir). |
| `/kap [SEMBOL]` komutu | Argümansız: son 48 saat özeti; tek hisse: `KAP_MAX_YAS_GUN` penceresi | Konu, yayın zamanı + seans durumu + yaş; olay metni (≤600 kr), önem notu, düzeltme satırı, 30 gün sıklığı, bekleyen bildirim satırı, kaynak linki. Arşiv henüz yoksa "henüz oluşmadı" dürüst yanıtı. | Yalnız DM (komut menüsü DM'dedir; public menüde `/kap` yoktur). |
| `/haber` | İstek anı | Tekniksiz gündem: yerel KAP özetleri + web arama, AI sentezi. Alarm kartlarıyla ilişkisizdir. | Yalnız DM. |

## Ayarlar (`config.py`)

| Anahtar | Varsayılan | Etkisi |
|---|---|---|
| `KAP_BAGLAM_AKTIF` | 1 | 0 yapılırsa ipucu, `/ai` prompt bağlamı ve `/kap` kapanır; toplayıcı da bağlam üretmez. |
| `KAP_ARSIV_YOLU` | boş → `DATA_DIR/kap_arsiv.sqlite` | Kalıcı diskte tutulmalıdır; Render ephemeral diskte arşiv süreçle ölür (bkz. Plan 2). |
| `KAP_TARAMA_ARALIK_SN` | 180 (en az 30) | Toplayıcı tarama aralığı. |
| `KAP_MAX_YAS_GUN` | 7 (en az 1) | `/ai` promptu ve tek-hisse `/kap` penceresi. **İpucu penceresi (2 gün) bundan ayrıdır** — Plan 1. |
| `KAP_WARMUP_ACILISTA` | 1 | Açılışta ilk KAP taramasını öne çeker. |

## Gözlem

- `/health` → `kap_baglam: {aktif, calisiyor, son_hata}`; runner durmuşsa
  `calisiyor: false` görünür, sağlık uç noktası yine 200 döner.
- `deploy_check.py` KAP satırı: `KAP_BAGLAM_AKTIF açık ve kap/httpx
  modülleri hazır` (modül yoksa hata, anahtar yoksa uyarı ayrımı korunur).
- Uçtan uca kanıt: `scripts/diagnostics/ai_e2e_deploy_audit.py`
  Aşama 2 (yalnız hisseler + WAL arşivi), Aşama 3 (DM'de geçmiş KAP ipucu,
  gelecek sızıntısı yok, public temiz), Aşama 5 (`/ai` promptuna geçmiş
  KAP girer, gelecek girmez).

## Plan (kalan işler, öncelik sırasıyla)

1. **İpucu penceresini ayara bağla.** DM ipucu bugün fonksiyonda sabit
   2 gün kullanır; `KAP_MAX_YAS_GUN` (7) yalnız prompt ve `/kap`'ı
   etkiler. İki pencerenin ayrı olduğu belgede açıkça yazıyor; davranış
   değişikliği istenirse `KAP_IPUCU_MAX_YAS_GUN` gibi ayrı bir anahtar
   açmak, varsayılanı 2 koruyarak yapılmalı. *(Onay bekliyor; kod
   değişikliği yapılmadı.)*
2. **Arşivi geri yükleme kapsamına al.** Restore tatbikatı
   (`operations/runtime_restore_drill.py`) 5 varlığı doğrular; KAP
   arşivi (`kap_arsiv.sqlite`) listede yok. WAL dosyası tutarlı
   snapshot alınmadan kopyalanmamalı; snapshot listesine eklenip
   tatbikat sentetik KAP kaydıyla genişletilmeli. Canlı arşiv boyutu /
   büyüme hızı bu turda ölçülmedi.
3. **Bekleyen/düzeltme bilgisini ipucuna taşı.** `/kap` özeti revizyon
   ve "detayı bekleniyor" satırlarını gösterir; DM ipucu tek satırda
   yalnız yaş + konu + özet taşır. İpucuna ` ⏳` gibi kısa bir işaret
   eklemek aynı satır bütçesinde düşünülebilir. *(Öneri; uygulanmadı.)*
4. **Saklama (retention) politikası.** Arşivde ne kadar geçmiş
   tutulacağı ve WAL büyümesinin izleneceği operatör kararına bağlı;
   bu plan ölçüm yapmadan süre önermez. Veri sicili:
   [VERI_TUKETIM_KANITI.json](VERI_TUKETIM_KANITI.json) (20 grup;
   eski AI alarm kuyruğu V05 kaldırıldı).

## Kapsam dışı (bilinçli kararlar)

- Alarm kartına AI yorumu/yardımcı metin geri dönmeyecek; kart düz B
  kalacak. KAP ipucu AI değildir, tek satır arşiv alıntısıdır.
- KAP bildirimi başlı başına alım/satım veya alarm sinyali değildir;
  ipucu yön iddiası taşımaz.
- Public grup kartına KAP eklenmeyecek (DM=grup düz kart eşitliği
  korunur; ipucu DM'e özgü tek farktır).

## Doğrulayan testler

- `tests/test_kap_dm_ve_sektor_yogunlugu.py` — ipucu davranışı,
  nedensellik (erken tetik boş, 2 günü aşan ipucu boşken 7 günde
  `/kap` görünür), public'e sızmama (Stabil + domain dispatch).
- `tests/test_kap_integration.py` — runner/arşiv bütünleşmesi, sağlık özeti.
- `tests/test_ai_live_integration.py` — `/ai` promptuna KAP bağlamı,
  alarm yolunda AI çağrısı olmaması.
- `scripts/diagnostics/ai_e2e_deploy_audit.py` — gerçek TCP sunucularla
  uçtan uca kanıt (5/5 aşama).
