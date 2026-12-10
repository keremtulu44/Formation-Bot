# AI prompt karakter bütçesi denetimi — 10 Aralık 2026

## Karar

Uygulamadaki genel AI girdi tavanı **9.000 UTF-16 kod birimi** olarak sabitlendi. Bu, istenen 10.000 karakter mutlak üst sınırının altında 1.000 birim emniyet payı bırakır. Sayı Python `len()` karakteri veya model tokenı değildir: emoji ve diğer astral Unicode karakterleri iki UTF-16 birimi olarak ölçülür. Sistem talimatı ile kullanıcı içeriği aynı toplama dahildir.

| Yol / bütçe profili | Üst sınır | Taşma davranışı |
|---|---:|---|
| API standardı ve extended prompt paketi | 9.000 UTF-16 | Yapılandırılmış bölümler aşamalı sıkıştırılır; opsiyonel bağlam raporlanarak çıkarılır; zorunlu veri sığmazsa hata |
| Router `ask` ve tüm router sağlayıcı/fallback zinciri | 9.000 UTF-16 toplam | İlk sağlayıcıya gitmeden reddedilir; Gemini fallback'iyle tekrar gönderilmez |
| ApiWrapper `/v1/ask` son savunma hattı | 9.000 UTF-16 toplam | Kırpma yok; taşma istisnası |
| Chat mesajları | 9.000 UTF-16; router düzleştirmesi için ön fit 8.744 | Eski geçmiş önce elenir, gerekirse büyük gövdeler head/tail biçiminde kısaltılır; düzleştirilmiş toplam ayrıca doğrulanır |
| Canlı alarm API profili | 7.500 UTF-16 toplam | Genel sınıra göre daha sıkı; yapılandırılmış prompt derleyicisi sığdırır, sığmazsa güvenli alarm yedeği |
| Kompakt prompt / yapıştırma profili | 4.500 UTF-16 | Sığmazsa sessiz kesme olmadan hata |
| Yerel/offline `render_prompt` çıktısı | 9.000 UTF-16 | Sessiz kesme olmadan hata |

`market_commentary` günlük/haftalık ve `/haber`, not yorumu, hafta sonu analizi gibi ek `router.ask` çağrıları da aynı router giriş kontrolünden geçer. Promptun JSON/XML etiketleri ve system talimatı hesaplamaya dahildir; sağlayıcıya göre farklı limit veya sayım birimi kullanılmaz. Yanıt/output token kotası bu girdi karakter bütçesinden ayrı kalır.

## Güvenli davranış ve sınırlar

- Genel router, sağlayıcı denemelerine başlamadan önce system + user toplamını doğrular. Dolayısıyla limit hatası başka bir sağlayıcıya fallback olarak tekrar gönderilmez.
- ApiWrapper'ın önceki son-katman kırpması kaldırıldı; sistem yönergesi ya da kullanıcı içeriği ortadan sessizce kesilemez.
- Sohbet geçmişi en eski bağlamdan başlayarak sıkıştırılır; güncel tur korunur ve son birleşik metin ayrıca UTF-16 tavanına göre doğrulanır.
- API prompt derleyicisi zorunlu blokları kesmek yerine aşamalı sıkıştırma ve opsiyonel bölümü düşürme uygular. Temel içerik hâlâ sığmıyorsa çağrı yapılmaz.
- Arama istemcisi, KAP/web sorgusu ya da dış kaynaktan gelen çok büyük içerik router kontrolünü aşamaz; geçersiz girdi kullanıcıya gönderilmeden reddedilir.

## Değiştirilen uygulama / regresyon kapsamı

- `ai_prompt/budget.py`: extended toplam tavanı 13.500'den 9.000'e çekildi; özel user allowance toplam tavanı artıramaz.
- `ai_prompt/client.py`: global sabit, router ve wrapper fail-closed doğrulaması, UTF-16 tabanlı chat limiti.
- `ai_prompt/builder.py`: yerel tam prompt tavanı 120.000'den 9.000 UTF-16 birime indirildi.
- `tests/test_ai_prompt_budget.py`, `tests/test_ai_chat.py`, `tests/test_ai_client.py`, `tests/test_deploy_prompt_budget_guard.py`: toplam sınır, emoji sayımı, güncel tur korunması, aşımda sağlayıcı çağrısının engellenmesi ve sessiz kırpmanın olmaması.

## Doğrulama durumu

- İlgili prompt/chat/bütçe/fallback regresyonları ve güncellenen compaction testi: **78 geçti**.
- Haber, piyasa yorumu ve not yolları: **62 geçti**; hafta sonu/prompt builder: **65 geçti**.
- Ruff, `compileall` ve `git diff --check`: başarılı.
- Tam test taramasında **6.373 geçti, 43 atlandı, 1 başarısız** oldu. Tek başarısızlık, daha sıkı yeni bütçede iki prompt sürümünün aynı sıkıştırma aşamasına gelmesini hesaba katmayan compact-label regresyonuydu. Test girdisi gerçek kullanımda farklılaştırıcı kompakt bağlamı sınayacak biçimde güncellendi ve ilgili test hedefli tekrarında geçti; tam test taraması güncellemeden sonra baştan çalıştırılmadı.

Bu denetim uygulama kodu ve test kapsamıdır; üretim sağlayıcısı çağrısı, deploy veya gerçek Telegram mesajı gönderimi yapılmamıştır.
