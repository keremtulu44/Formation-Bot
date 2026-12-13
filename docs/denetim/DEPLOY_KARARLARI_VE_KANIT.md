# Deploy: kararlar, dersler ve tarihli kanıtlar

**Birleştirme: 12 Aralık 2026.** Bu belge güncel canlı servis sağlığı raporu değildir.
Önce aşağıdaki kararları okuyun. Eski koşu sayıları, dal/PR/CI bilgileri ve o gün
uygulanan yamalar gerektiğinde Git geçmişinden sorgulanır. Dokuz ayrı
raporun yerine tek giriş vardır; yeni dış servis sorgusu veya deploy yapılmadı.

## Kalıcı kararlar ve öğrenilen dersler

| Konu | Sonuç / dikkat noktası | Kanıt bölümü |
|---|---|---|
| Deploy kimliği | CI yeşil, hook kabulü ve keep-alive başarısı birbirinden farklıdır. Render başarılı deploy SHA + health commit + readiness ayrı eşlenmeli. Exact-SHA kontrolüyle hook arasında main ilerleyebilir; hook exact sürüm kilidi değildir. | 6/7/10 Aralık deploy kayıtları |
| Tek servis | Blueprint Dashboard ayarını kendiliğinden değiştirmez. Aynı botla ikinci servis açmak çift çalışma riski taşır. | 4–10 Aralık kayıtları |
| Liveness | `/health` 200; tarama, taze veri, provider, teslim ve kalıcılık sağlıklı demek değildir. `/ready`, heartbeat ve gerçek hedef sonucu ayrıca gerekir. | Import/deploy ve Render logu |
| Kalıcılık | DATA_DIR veya SQLite yolu seçmek persistent mount kanıtı değildir. Kuyruk kabulü teslim değildir; restart/host kaybında bekleyen işler kaybolabilir. Yerel kayıt ≠ uzak yedek ≠ doğrulanmış restore. | 6/7/10 Aralık ve hafta sonu kayıtları |
| Belirsiz teslim | Telegram isteği işlenip ACK kaybolursa retry çift mesaj yaratabilir. Main ve yardımcı outbox'ın farklı uncertain politikalarını generic dedup'a birleştirme. | 6 Aralık denetimi |
| Yetki | Dar uygulama yazıcısı DB rolünü daraltmaz. İncelenen projede service_role geniş ACL/RLS bypass yetkiliydi; bu bugünkü üretim bağlantısının kanıtı değildir. | 3/6/7 Aralık kayıtları |
| Sağlayıcı verisi | Spot/vadeli seri eşdeğer değildir. 401/429/crumb hatası “veri yok” diye gizlenmemeli. Eksik turda önceki tam snapshot korunmalı; bütün sembollerin kimliği tek logdan doğrulanamaz. | Render logu |
| AI girdi bütçesi | System + user dahil 9.000 UTF-16; alarm profili 7.500, kompakt 4.500. Emoji Python len ile sayılmaz. Output token kotası ayrıdır; limit hatası fallback ile dolaşılmaz. | Bütçe ve 9 Aralık kayıtları |
| Prompt kaybı | KAP'ın düşmesi yalnız bütçe sorunu değildi: stage kapısı da etkiliydi. Zorunlu veri sessiz kesilmez; opsiyonel veri kaybı raporlanır. Kelime ortasında kesme sayısal anlamı bozabilir. | 9 Aralık denetimi |
| Ölçüm hatası | Eski commit karşılaştırması yapılmadan kusuru son değişikliğe bağlama. Pip --python-version marker simülasyonu gerçek yorumlayıcıyla aynı değildir. Config anahtarı başka modülde okunabilir. | 9 Aralık yanlış alarm kaydı |
| Bağımlılıklar | Üst seviye pinler tam transitif lock değildir. Yerel Python 3.11 doktor uyarısı canlı Python 3.12 ortamının raporu değildir. | 9/10 Aralık kayıtları |
| Hafta sonu ürünü | Modülün deploy edilmesi scheduler/Telegram'a bağlı olduğu anlamına gelmez. İnsan onayı, canlı/replay paritesi, kalıcılık ve teslim kapıları ayrı. Web adayları bağımsız tarihsel kaynak doğrulaması değildir. | Hafta sonu ve 6 Aralık kayıtları |

## Canlıya çıkmadan açık kanıt kapıları

- Aynı commit için hedef Python 3.12 CI ve gerçek Render başarılı deploy doğrulaması.
- Tek mevcut servisin branch/build/start, health, shutdown, instance ve secret **varlığı** kontrolü; bu belgede secret değeri yok.
- Persistent mount/uzak kayıt tercihi ve gerçek restart/redeploy kurtarma deneyi.
- Üretim botu ile incelenen Supabase projesinin gerçekten eşleşmesi; ACL ve en az yetki kararı.
- Gerçek sağlayıcı/Telegram testi ancak ayrıca izinli; `/test` mesaj gönderebilir.
- Transitif lock kararı; keep-alive'ı uptime ölçümü sanmayan bağımsız gözlem.

Bu kapılar burada yeniden doğrulanmadı. Git geçmişindeki tarihli kayıtlarda geçen “bekliyor”, “push yok”,
“CI başarısız” veya “uygulanmadı” ifadeleri **o tarihe/sürüme** aittir. Sonraki
kayıt farklı olabilir; eski test sayıları toplanıp bugünkü kapsam diye sunulmaz.
Güncel yerel güvenlik/test sonucu [nitelendirme merkezindedir](../mimari/NITELENDIRME.md).

## Korunacak teknik ayrıntılar

<a id="kanit-ai-prompt-butce-2026-12-10"></a>

### Bütçe

Router system+user toplamını sağlayıcıdan önce denetler; limit hatası Gemini'ye
fallback gerekçesi olmaz. Wrapper son katmanda sessiz kırpmaz. Chat ön fit sınırı
8.744 UTF-16, son düzleştirilmiş toplam 9.000; en eski geçmiş önce elenir,
güncel tur korunur. Zorunlu blok sığmazsa hata, opsiyonel düşürme metadata ile
raporlanır. JSON/XML etiketleri de hesaba dahil; 9.000 birimi tokenla karıştırma.

<a id="kanit-deploy-denetimi-2026-12-09"></a>

### Prompt hatasından ders

KAP yalnız geç sıkıştırma aşamasında üretiliyordu; geniş bütçede bile yok
olabiliyordu. KAP gövdesi her aşamada üretilip aşamayla kısaltıldı. Bölüm düşerse
sistem yönergesindeki KAP kuralları da düşmeli (`kap_rules_included`);
`dropped_sections` kaybı görünür kılar. Tarihsel 56 derlemede 26 sert hata → 0,
en dar pay +35 birimdi; bugünkü sağlayıcı başarısı veya tüm girdiler için garanti değil.
Regresyon: `tests/test_deploy_prompt_budget_guard.py`; güncel sözleşme
[alarm metin standardında](../tasarim/ALARM_METIN_STANDARDI_2026-12-09.md).

### Operasyon uyarıları

- Kapanışta bir kayıt adımı hata verince diğer save/flush/heartbeat adımları
  atlanmamalı. Best-effort kapanış geçici diski kalıcı yapmaz.
- Genel web bağlamı ile normal AI yorumunun istemci/model yolları farklıdır;
  arama sonucu ve yayın tarihi bağımsız doğrulanmış tarihsel kanıt değildir.
- Webhook secret header geçişi, dış sağlayıcı erişimi ve restart nedeni tek
  logdan varsayılmaz. Gizli değerler logdan belgeye kopyalanmaz.
- Keep-alive cron geçmişi uptime ölçümü değildir; atlanan işler ve hedef/sürüm
  belirsizliği hesaba katılmalı. Eski heartbeat doğru deploy eşleşmeden arıza kanıtı değildir.

<a id="kanit-deploy-denetimi-2026-12-06"></a>
<a id="kanit-deploy-denetimi-2026-12-10"></a>
<a id="kanit-deploy-import-uctan-uca-2026-12-07"></a>
<a id="kanit-deploy-kontrol-2026-12-04"></a>
<a id="kanit-deploy-ve-proje-taramasi-2026-12-03"></a>
<a id="kanit-hafta-sonu-deploy-import-denetimi"></a>
<a id="kanit-render-log-2026-12-04"></a>

## Eski kayıtları bulmak

Özgün dokuz raporun birleşik tam metni Git `917510e` sürümündeki bu dosyadadır.
Daha eski ayrı dosyalar Git `f53a90d` sürümündedir. Örneğin:

```bash
git show 917510e:docs/denetim/DEPLOY_KARARLARI_VE_KANIT.md
```

Eski test sayıları, dal/PR kimlikleri, tamamlanmış talimatlar ve tekrar eden
inceleme anlatıları güncel belgeden çıkarıldı. Karar/uyarılar yukarıda korunur;
tarihsel ölçümün tamamı gerektiğinde Git'ten okunur. Yerel ek kopya
`var/refactor-backups/docs-lean-01/` uzak backup değildir.
