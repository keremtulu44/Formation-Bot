# Hafta sonu araştırması — replay çalıştırma hazırlığı

## Durum: altyapı ve veri ön kontrolü yapıldı; 47 soruluk tam koşu henüz hazır değil

Bu hazırlık mevcut replay sistemi ve arşivini kullanır. Çalıştırılan küçük
kontrollerle 47 sorunun sonuçlandığı veya canlı tarama/teslimin birebir simüle
edildiği iddia edilmez. Araştırma soruları:
[HAFTA_SONU_TAM_ARASTIRMA_SORU_SETI.md](HAFTA_SONU_TAM_ARASTIRMA_SORU_SETI.md).

### 1. Arşiv ve güvenlik ön kontrolü

- Bugünkü aktif listedeki **48 hisse × 4 native TF = 192 seri**. Mevcut native
  manifesti 192/192 için kayıt, yakalama zamanı, kaynak ve dosya adı sağladı;
  192/192 seri dosyası okundu, 100'den fazla kapanmış mum içeriyor. Ham zaman
  tekrarı, zaman sırasızlığı ve geçersiz OHLCV kontrolünde **0 seri hatası**.
- Bu ön kontrol bütün seans boşluklarını, bölünme/temettü doğruluğunu, sağlayıcı
  sembol eşlemelerini veya yerel veri dosyasının geçmişte bilinen halini
  doğrulamaz. Veriyi güncellemez; bugünkü evrenle geçmişe bakmak evren/sağkalım
  yanlılığıdır. Geçmiş veriler daha önce araştırılmıştır; kör holdout değildir.
- Sıfır hacim uyarısı: toplam **16.812 ham mum**; 1h'de 48 seride 16.658,
  1d'de KONTR'da 1 ve SASA'da 153. 2h/4h'de yok. Ham sayılar kapanmamış veya
  koşu dışında kalmış barları içerebilir. Sıfır hacim tek başına fiyat hatası
  değildir ama özellikle hacim sorularında sınıflandırma/uygunluk kararı
  yapılmadan “hacim kurudu” denmemeli; anomali nedeni bu ön kontrolde kanıtlanmadı.
- 1d serilerinde son **kapanmış** mumun İstanbul işlem günü 18 Kasım 2026;
  arşivin 19 Kasım'daki çekim saatinde o günün günlük mumu kapanmamıştı. 1h/2h/4h
  başlangıç ve bitişleri farklı; bütün 47 soru için ortak tarih aralığı bu
  envanterden otomatik doğrulanmış değildir. Beş sonraki işlem seansı olmayan
  hafta sonları sansürlenecek; 2026 Aralık için taze veri burada yok.
- Makine tarafından tekrar üretilebilir kod/veri SHA-256 ve seri bazlı kapsam:
  [veri_kod_envanteri.json](hafta_sonu_replay_hazirlik/veri_kod_envanteri.json).
  `research.hafta_sonu_hazirlik` kodunda çıktı yolu zaten varsa üzerine yazılmaz.
  `native_preflight=true`, sadece burada belirtilen asgari ön kontroldür; tam
  kapsamlı veri doğruluğu veya 47 sorunun koşulabilirliği demek değildir.

### 2. Mevcut motor ve kayıtlar

| Varlık | Kullanımı | Önemli sınırlama |
|---|---|---|
| `research.hafta_sonu_olay_replay` | Daha önce çalışmış 16 günlük OHLCV olay fikri | 47 sorunun tamamı değil; yayın sistemi değil |
| `research.alarm_recall_study` + `causal_alarm_replay` | Native domain adayları, tek geçmiş öneği kontrolü, kayıt ve SHA | `causal-alarm-channels-v2`, son 480 bar ve **12 bar** sonuç; sabit eski OB koşulu; beş işlem seansı değil; canlı teslim paritesi değil |
| `research.ob_alarm_event_study` | Olay öncesi OB bandıyla güncel temas/geri kapanış çalışması | Aynı arşiv hash'li ve uyumlu v2 ham taban gerektirir; çıktı yine 47 soruluk hafta sonu raporu değildir |
| Kayıtlı `alarm_recall_v2_2026_11_27/summary.json` | Önceki 50 sembol/200 seri araştırmasının özeti ve hash'leri | Büyük `events.jsonl`/`decisions.jsonl` bu çalışma alanında **yok**; sadece özetlerle yeni hafta sonu olayları yeniden üretilemez |
| Stabil ve diğer kayıtlı raporlar | Mevcut araştırmalar ve yöntemler | Her sonuç ham nedensel olay snapshot'ı değildir; eski 4h türetim ve çalışma sürümü sınırları göz önünde tutulmalı |

Eski kayıtlı v2 koşusunun kod hash'leriyle çalışma kopyası karşılaştırılınca
`research/causal_alarm_replay.py`, `bot/domain_alarm_service.py` ve `config.py`
farklı; `research/alarm_recall_study.py` aynı. Bu yalnız **fark var** demektir;
neden veya sonuçları burada kanıtlanmadı. Yeni koşu eskisinin birebir yeniden
üretimi gibi sunulamaz. Mevcut çalışmaların yön ve sürüm uyarıları korunmalı.

### 3. Yapılan küçük motor denemesi

- **AKBNK, 1h/2h/4h/1d, her seride en fazla 480 kapanmış native bar** ile
  `alarm_recall_study`: dört seri başarıyla bitti, **4/4 önek eşitliği**,
  **0 domain hatası**; ortak tarih 19 Ekim–18 Kasım 2026, 22 seans. Aday sayıları
  1h 145, 2h 148, 4h 229, 1d 227. Bunlar alarm teslimi veya hafta sonu olay
  sayısı değildir.
- Aynı küçük tabanla `ob_alarm_event_study`: **4/4 önek eşitliği**, çalıştı.
  Bu yalnız tek sembol testidir. Eski çalışma logundaki sabit `/200` sayacı
  yanıltıcı olduğundan kodda gerçek seri sayısı kullanılacak şekilde düzeltildi.
- Bu smoke koşularının çıktıları sırasıyla `var/hafta_sonu_hazirlik_akbnk/` ve
  `var/hafta_sonu_hazirlik_ob/` altında; `var/` Git'e dahil değildir ve başka
  ortamda kalıcı olacağı garanti edilmez.
- `pytest -q test_hafta_sonu_hazirlik.py test_ob_alarm_events.py
  test_causal_alarm_replay.py test_hafta_sonu_olay_replay.py
  test_hafta_sonu_replay.py`: **65 geçti**. İlgili Ruff ve `git diff --check`
  temiz. Yerel Python 3.11; dağıtım Python 3.12'de test edilmedi.

## 4. Eksik kalan parçalar — tam 47 soruluk replay için gerekli

1. **Soru sözleşmeleri:** 47 sorunun sayısal eşiklerini, kontrol gruplarını,
   sıralama/gap tanımını ve epizot kimliklerini sonuçları görmeden sabitlemek.
   İlk günlük pilotun eşikleri, o sorularla açıkça eşleşmediği sürece otomatik
   kabul edilmez.
2. **Zaman köprüsü:** Her TF'nin mum **açılış etiketini gerçek kapanışa**
   çevirmek; son beş seansı, hafta sonu karar anını ve beş **sonraki işlem
   seansını** BIST takvimi üzerinden kurmak. `outcome_12` yerine ayrı hafta sonu
   sonuç katmanı; tatil, yarım gün, tamamlanmamış bar ve sağdan sansür testleri.
3. **Domain adapter'ları:** Stabil çizgi geçmişi, güncel OB olay öncesi bant,
   FVG, MS ve formasyon yaşam döngüsünü tek nedensel kanıt şemasına taşımak.
   `decision_snapshots` yalnız gerekçesi olan adayları kaydeder; sıfır olaylı
   sembol/haftaların kontrol grubu oradan kendiliğinden çıkarılamaz. FVG 1h yok.
4. **Kontroller / mesaj / analiz:** Olaylı/olaysız tüm uygun sembol/haftalar,
   aynı hafta ve önkoşulları benzer kontroller, tekil epizot, tekrar/çakışma,
   sansür ve insan tarafından gözden geçirilebilir kanıt paketleri. Gelecek
   sonuç ile mesaj girdisi fiziksel olarak ayrı tutulmalı.
5. **Harici tarihsel veriler:** Gerçek gönderim, KAP/haber, tarihsel sektör ve
   evren kayıtları ile AI değerlendirmesi ayrı uygunluk denetimi gerektirir.
   Yoksa soru `VERİ YETERSİZ / KOŞULMADI` olmalı, uydurulmamalı.

## 5. Tekrar çalıştırma — mevcut bileşenler

Her komut için **yeni/boş** çıktı dizini kullanılmalı. Komutlar yerel arşiv
üzerindedir ve Telegram/AI gönderimi yapmaz. İşletim ortamındaki diğer
konfigürasyonlar sonuçları etkileyebilir; kod/config hash'leri raporda kontrol
edilmeli. `.env`/üretim ortamını ve kişisel kimlik bilgilerini araştırmaya
kopyalamayın.

```bash
# Yerel ön kontrol (mevcut dosyayı ezmez)
.venv/bin/python -m research.hafta_sonu_hazirlik \
  --output var/hafta_sonu_preflight/yeni-envanter.json

# Küçük native domain aday/önek smoke koşusu
# Dizinin daha önce kullanılmamış olması gerekir.
env STOCK_UNIVERSE='' TELEGRAM_BOT_TOKEN='' TELEGRAM_CHAT_ID='' \
  TELEGRAM_GROUP_ID='' TELEGRAM_CHANNEL_ID='' SUPABASE_URL='' \
  SUPABASE_SERVICE_ROLE_KEY='' \
  .venv/bin/python -m research.alarm_recall_study --symbols AKBNK \
  --bars 480 --output var/hafta_sonu_akbnk_yeni

# Aynı tabanla OB çalışması (girdilerin hashleri kontrol edilir)
env STOCK_UNIVERSE='' TELEGRAM_BOT_TOKEN='' TELEGRAM_CHAT_ID='' \
  TELEGRAM_GROUP_ID='' TELEGRAM_CHANNEL_ID='' SUPABASE_URL='' \
  SUPABASE_SERVICE_ROLE_KEY='' \
  .venv/bin/python -m research.ob_alarm_event_study \
  --baseline var/hafta_sonu_akbnk_yeni --output var/hafta_sonu_ob_yeni
```

48 hisselik yeni domain ham tabanı için `alarm_recall_study --symbols` ile
**48 hisse adı açıkça** verilmelidir. `--symbols` atlanırsa araç mevcut aktif
listeden arşivde bulunan **endeks/makroları da** alabilir; kullanıcıya hisse
replay'i diye sunulmamalı. Bu komutlar yine yalnız mevcut 12-barlık v2 aday ve
OB araştırmasını koşar, 47 soru için gerekli yeni zaman köprüsünü sağlamaz.
