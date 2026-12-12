# AI istemci parçalama kaydı — 12 Aralık 2026

## Başlangıç ve güvenlik

Bu çalışma Doctor kontrol noktası `bb973b5` üzerine uygulanmıştır. İşlem öncesi kaynak, SHA256 ve baz commit Git dışı `var/refactor-backups/ai-01/` dizinindedir. Önceki KAP/Doctor ve envanter çalışmaları korunmuştur. Yerel yedek uzak yedek değildir; commit/push durumu kapanış kaydında ayrıca belirtilir.

Kapsam `ai_prompt/client.py` içindeki sorumlulukların ayrılmasıdır. Sağlayıcı seçimi, model doğrulaması, sistem/kullanıcı bütçesi, fallback veya ücret politikası değiştirilmez. Gerçek API anahtarıyla test ya da canlı sağlayıcı isteği yapılmaz; istemci testleri MockTransport/sahte sağlayıcı/clock kullanır.

## Yeni sahiplik

| Modül | Sorumluluk | Bağımlılık |
|---|---|---|
| `providers/types.py` | AIAttemptRecord, AIAskResult, AIClientResult alias'ı, AIProviderClient, ModelCatalogError | Standart kütüphane |
| `providers/support.py` | Eski sabitler, env temizleme, timeout yardımcıları, ortak logger | Standart kütüphane + httpx |
| `messages.py` | Chat içeriği, kırpma, UTF-16 girdi denetimi, mesaj yerleştirme ve prompt dönüşümü | support + mevcut budget |
| `providers/wrapper.py` | ApiWrapper URL/model doğrulaması, JSON/SSE ask istemcisi | types/support/messages + chat_state |
| `providers/chat.py` | Chat Completions istemcisi, katalog, OpenAI delta metni | types/support/messages + chat_state |
| `providers/gemini.py` | Gemini istemcisi ve metin çıkarma | types/support/messages |
| `router.py` | from_env, sağlayıcı zinciri, cooldown/fallback, sonuç doğrulama | sağlayıcılar + messages/commentary/budget |
| `client.py` | Eski public/özel isimlere uyum cephesi | Yukarıdaki sahip modüller |

Sağlayıcılar birbirini veya router/client facade'ını import etmez. Sahiplik grafiği çevrimsizdir. `messages.py` mevcut `budget.py` yerine yeni bir ölçüm standardı üretmez; utf16_len/estimate_tokens çağrılarını aynen kullanır. Ortak logger kategorisi özellikle `ai_prompt.client` olarak sabit tutulur; log filtreleri gereksiz yere değişmez.

## Korunan sözleşmeler

- `AIClientResult is AIAskResult`; facade bütün eski tanım/sabit/yardımcı isimlerini aynı nesnelere bağlar. `ai_prompt.__init__` ve service eski import yollarını kullanmaya devam eder.
- Fonksiyon/sınıf gövdeleri AST olarak aynı tutulur. Sağlayıcılar alt pakete taşındığından gövde içi `.chat_state` importları `..chat_state` olur; hedef modül değişmez. Logger'ın __name__ yerine eski kategori string'i kullanması da aynı log hedefini korur.
- 9.000 UTF-16 ortak girdi sınırı, çıktı kotası, chat token/mesaj bütçeleri ve default argüman değerleri aynı sahip modüldeki eski sabitlere bağlanır.
- Kilitler istemci/router örneğinde kalır; cooldown sözlüğü, paylaşılan istemci sahipliği veya model cache'i çoğaltılmaz. Provider client/transport ve clock enjeksiyonları korunur.
- Mevcut sır redaksiyonu, URL denetimleri, auth başlıkları, stream bekleme/duvar saati sınırları ve stream callback hata davranışı değiştirilmez.

### Uyumluluk sınırı

Bu ayrım KAP'taki gibi **alias tabanlı** uyumdur, Doctor'daki context wrapper yaklaşımı değildir. Mevcut test/tüketicilerde provider factory veya helper'a facade üzerinden yeniden atama zorunluluğu bulunmadı. `client.ApiWrapperClient = ...` gibi keyfi atamalar router globaline otomatik yayılmaz; doğrudan `providers`, transport ve clock enjeksiyonu kullanılmalıdır. Class/metot yamaları nesne kimliği korunduğundan aynı sınıfta görünür. Sahip modüllerde sınıf/fonksiyon `__module__` değerleri değişir; dış pickle tüketicileri ayrıca doğrulanmış değildir.

## Doğrulama yöntemi

1. Özgün üst düzey AST sembolleri sorumluluklarına göre gruplandı. Yeni modül başlığı importları ayrı üretilip gövdeler orijinal satırlardan alındı; sadece iç göreli import derinliği düzeltildi.
2. İlk hedefli koşu 30 hata yakaladı: gövde içindeki chat_state importu sağlayıcı alt paketinde yanlış konuma bakıyordu. Bu hata giderildi; koruyucu test veya bütçe kuralları gevşetilmedi.
3. Mevcut istemci/bütçe/APIWrapper/deploy budget seti **95 geçti (92,44 sn)**.
4. `tests/fixtures/ai_client_ast_baseline.json` ve 9 yeni test: yedi grubun AST/ad kimlikleri, sonuç alias'ı, logger kategorisi, facade'a ters import yasağı ve çevrim kontrolü. Alt paketteki iç import derinliği testte eski biçime normalize edilir; diğer gövdeler değiştirilmişse hash tutmaz. Yeni testler **9 geçti**.
5. Tam proje paketi **6.523 geçti / 43 atlandı (1.227,67 sn), exit 0**. Bu koşu Doctor ve AI uygulamasını birlikte kapsar. Ruff, whitespace ve harita/envanter freshness kontrolleri geçti; format taraması 0 hata verdi. Sonuçlar NITELENDIRME.md içinde de kaydedilmiştir. Yerel Python 3.11.2 sonucu Python 3.12 CI, canlı sağlayıcı veya dağıtım kanıtı sayılmaz.

## Geri dönüş

Kapanış commit'i yalnız AI çıkarımını ve onun test/belge/envanter güncellemelerini içerir. Geri dönüş bu commit'i hedeflemeli; KAP veya Doctor kontrol noktalarına toplu reset yapılmamalı. İşlem öncesi yerel client yedeği yalnız ek güvenlik kopyasıdır; yeni modüllerle karışık yarım dönüş yapılmamalıdır.
