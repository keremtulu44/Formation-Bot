# MCP kullanım kılavuzu — dışarıdan HTTP ile veri ve işlem erişimi

**Durum: Yürürlükte (25 Aralık 2026).** Buluttaki bir yapay zeka ajanı
(bash/curl veya MCP istemci kütüphanesiyle) botun canlı verisini sorgulayabilir:
kayıtlı formasyonlar, sade kartlar, mumlar, KAP bağlamı, `/ai` veri paketi,
karne/backtest ve piyasa genişliği. Ayrıca operatör `MCP_ACTIONS_ENABLED=1`
yaptığında gerçek tarama isteği, AI analizi, PNG üretimi ve beklenti notu
CRUD işlemleri asenkron job'lar üzerinden kullanılabilir.

**Güvenlik sınırı:** Varsayılan mod hâlâ **salt-okumadır**. `MCP_TOKEN` tek
başına yazma yetkisi vermez; işlemler ayrı `MCP_ACTIONS_ENABLED=1` opt-in'ine
ihtiyaç duyar. MCP'den üretilen AI metni, grafikler ve tarama sonuçları
Telegram'a gönderilmez; base64/metin/job sonucu olarak MCP yanıtında döner.

## Mantık: istek nasıl gider?

MCP (Model Context Protocol), istemcinin JSON-RPC 2.0 mesajlarıyla
sunucunun **araçlarını** çağırmasını sağlar. Bot tarafında akış şudur:

```
Bulut ajan (bash / curl / MCP istemcisi)
   │  HTTPS POST https://<servis>/mcp   (Authorization: Bearer <token>)
   ▼
health_server proxy ── token doğrulanır ──► 127.0.0.1:<MCP_IC_PORT> iç sunucu
   │                                            (yalnız localhost'ta dinler)
   ▼
bot/mcp_tools.py  ──► LiveState · deque mum önbelleği · KAP/karne/not defterleri
bot/mcp_actions.py ──► sınırlı daemon job'lar · ana-döngü tarama FIFO'su
                     · capture notifier (Telegram'a gerçek istek yok)
```

- Taşıma **streamable HTTP**, sunucu **stateless + JSON yanıt** modunda:
  her `tools/call` isteği bağımsız bir POST'tur; oturum kimliği tutmaya
  gerek yoktur. Bu yüzden tek başına `curl` yeterlidir.
- Zaman dilimi yazımları esnektir: `1s=1h`, `2s=2h`, `4s=4h`, `1g=1d`
  kabul edilir. Sembol `THYAO` veya `THYAO.IS` olabilir (büyük harfe
  çevrilir, `.IS` eki atılır).
- Token yoksa kapı tamamen kapalıdır: `MCP_TOKEN` tanımlı değilken
  `/mcp` **404** döner (varlığı belli edilmez). Token yanlışsa **401**.
- Uzun AI/grafik/tarama işleri MCP ve uvicorn thread'ini bloke etmez. İş
  kabul edildiğinde `job_id` döner; sonucu `get_action_status` ile okursunuz.

## Kurulum (bir kez)

```bash
openssl rand -hex 32   # güçlü rastgele token üretin
```

Üretilen değeri Render servisinde `MCP_TOKEN` olarak tanımlayın
(`render.yaml`'da `sync: false` hazırdır). İsteğe bağlı `MCP_IC_PORT`
varsayılanı 18765'tir; değiştirmeniz gerekmez. Doğrulama:

```bash
python deploy_check.py --skip-network | grep -i mcp
curl -s https://<servis>/health | jq '.mcp'
# {"aktif": true, "yol": "/mcp", "mod": "salt_okuma"}
# İşlemler açık olduğunda mod "okuma_islem" ve islemler_aktif=true olur.
```

İşlemleri bilinçli açmak için Render Environment'a `MCP_ACTIONS_ENABLED=1`
ekleyin ve servisi yeniden başlatın. `MCP_ACTION_WORKERS` (varsayılan 3) eşzamanlı
uzun işi, `MCP_ACTION_QUEUE_LIMIT` (varsayılan 20) kuyrukta, çalışan ve ana
döngüde bekleyen canlı iş sayısını sınırlar. Tanınmayan `MCP_ACTIONS_ENABLED`
değerleri kapalı kalır; yalnız `1`, `true`, `on` veya `yes` açık opt-in sayılır.

## Bağlanma: ilk görüşme (initialize)

MCP istemcisi önce sürprizini bildirir; stateless modda sonrasında
oturum açmaya gerek kalmadan doğrudan araç çağrılabilir:

```bash
BASE="https://<servis>/mcp"
TOKEN="<MCP_TOKEN değeriniz>"

curl -s -X POST "$BASE" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize",
       "params":{"protocolVersion":"2025-03-26","capabilities":{},
                 "clientInfo":{"name":"bulut-ajan","version":"1"}}}'
```

## Her hisse için ayrıntılar — tipik akış

```bash
# 1) Evren ve tarama durumu
call() { curl -s -X POST "$BASE" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -H 'Accept: application/json' \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"tools/call\",\"params\":{\"name\":\"$1\",\"arguments\":$2}}"; }

call get_universe '{}'
call scan_status '{}'

# 2) THYAO için formasyonlar (4s öncelikli), kart ve mumlar
call list_formations '{"symbol":"THYAO","timeframe":"4h"}'
call get_formation   '{"symbol":"THYAO","timeframe":"4h"}'
call get_card        '{"symbol":"THYAO","timeframe":"4h"}'
call get_candles     '{"symbol":"THYAO","timeframe":"4h","limit":120}'

# 3) KAP bağlamı ("o an" tarihine göre nedensel okuma)
call get_kap_context '{"symbol":"THYAO"}'
call get_kap_context '{"symbol":"THYAO","as_of":"2026-12-06T15:00:00+03:00"}'

# 4) AI paketi: bot LLM çağırmaz, paketi verir; ajan kendi yorumlar
call build_ai_packet '{"symbol":"THYAO","timeframe":"4h"}' > /tmp/thyao_paket.json

# 5) Domainler: hepsi tek çağrıda ya da teker teker
call get_domain       '{"symbol":"THYAO","timeframe":"4h"}'
call get_domain       '{"symbol":"THYAO","timeframe":"4h","domain":"order_block"}'
call get_order_blocks '{"symbol":"THYAO","timeframe":"4h"}'
call get_stabil       '{"symbol":"THYAO","timeframe":"4h"}'

# 6) Tek çağrıda her şey: formasyon + kart + mumlar + tüm domainler + KAP
call get_symbol_detail '{"symbol":"THYAO","timeframe":"4h","include_candles":60}'

# 7) Hangi hisselerde hangi domain hazır? (canlı kayıt listesi)
call list_domain_results '{"domain":"order_block","timeframe":"4h"}'
call list_domains        '{}' 

# 8) 50 hissenin durum + sıkışma + simetri özeti (kalite sırası)
call list_formations '{"limit":50,"ozet":true}'
# filtreyle daralt: 4h + kalite 80 üstü
call list_formations '{"timeframe":"4h","min_quality":80,"ozet":true}'
```

## İşlem job'ları (yalnız `MCP_ACTIONS_ENABLED=1`)

Aşağıdaki örnekler yukarıdaki `call` fonksiyonuyla aynı Bearer kapısından geçer.
Önce `job_id` dönen yanıtı alın, sonra sonuç için sorgulayın:

```bash
# Tam evren yerine yalnız iki hisse; null verirseniz tam evren istenir.
call request_scan '{"symbols":["THYAO","GARAN"]}'
# {"job_id":"...","islem_durumu":"kuyrukta",...}

call get_action_status '{"job_id":"<job_id>"}'
# ana_dongude_bekliyor -> tamamlandi veya hata

# Gerçek AI analizi; Telegram'a mesaj gitmez, metin MCP sonucunda döner.
call run_ai_analysis '{"symbol":"THYAO","timeframe":"4h"}'

# Tek TF PNG; base64 alanını kendi istemcinizde decode edin.
call generate_chart '{"symbol":"THYAO","timeframe":"4h","detail":true}'

# Beklenti notu CRUD. horizon Telegram /not ile aynı ufuk yazımıdır.
call create_note '{"symbol":"THYAO","horizon":"3 gün","expectation":"312,40 üstü kapanış"}'
call set_note_result '{"note_id":1,"result":"oldu"}'
call get_note '{"note_id":1}'
call delete_note '{"note_id":1}'
```

`islem_durumu` değerleri: `kuyrukta`, `calisiyor`, `ana_dongude_bekliyor`,
`tamamlandi`, `hata`. `durum` alanı okuma araçlarındaki `var/yok/hazir_degil/hata`
sözleşmesini korur; job'ın nerede olduğunu `islem_durumu` söyler. Tarama
sonucu ana döngünün gerçek `scan` istatistiklerini taşır; boş/başarısız sonuç
başarı olarak kaydedilmez. Job geçmişi proses belleğinde tutulur (tamamlanmış
kayıt en çok 25); canlı iş sayısı ayrıca kuyruk sınırına tabidir ve restart'ta
canlı iş iddia edilmez. `list_action_jobs` ile geçmişi, `include_completed=false`
ile yalnız canlı işleri listeleyebilirsiniz.

Bütün hisseleri toplu gezmek için evrendeki kodlarla döngü kurulabilir;
`list_formations` filtresi olmadan **kalite sırasıyla** tüm kayıtlı
adayları getirir (varsayılan sınır 50, en çok 500). 50 hissenin tek
tahtaya dökümü için `ozet: true` kullanılır: yanıt yalnız durum, kalite,
sıkışma (`contraction`), simetri/geometri alt puanları
(`slope_shape_score`, `geometry_score`), temas sayıları, kırılım gücü ve
kritik fiyat taşır; tam kayıt yükü istenirse `ozet` kapatılır
(varsayılan) ve `kayitlar` dizisi döner. Özette olmayan alt puanlar
eski tarama kayıtlarında `null` gelir — uydurma yapılmaz.

## Araç kataloğu

| Araç | Parametreler | Döner |
|---|---|---|
| `bot_status` | — | `/health` özeti + MCP durumu |
| `scan_status` | — | LiveState tarama durumu |
| `get_universe` | — | Taranan hisse evreni |
| `list_formations` | `symbol`, `timeframe`, `state`, `min_quality`, `limit` (1–500), `ozet` | Kayıtlı formasyonlar, kalite sırasıyla (JSON); `ozet=true` kompakt özet |
| `get_formation` | `symbol`, `timeframe?` | Tek kayıt veya sembolün tüm TF kayıtları |
| `get_card` | `symbol`, `timeframe`, `include_kap_hint` | Sade B kartı metni (+ isterse KAP ipucu) |
| `get_panel` | `argument` (TF/hisse filtresi) | `/panel` metni |
| `get_candles` | `symbol`, `timeframe`, `limit` (1–500), `as_of` | OHLCV barları + tazelik bilgisi |
| `get_domain_outputs` | `symbol`, `timeframe` | Kayıttaki domain bölümleri (MS/OB/FVG/hacim...) |
| `get_kap_context` | `symbol`, `as_of?`, `max_age_days?` | Nedensel KAP bağlamı |
| `get_kap_recent` | `symbol?` | `/kap` metin özeti |
| `build_ai_packet` | `symbol`, `timeframe`, `as_of?` | `/ai` v3 veri paketi (JSON) |
| `get_karne` | `days?` | `/karne` metni |
| `get_backtest` | `argument?` (`30`, `90 detay`...) | `/backtest` rapor metni |
| `get_breadth` | — | `/genislik` metni |
| `list_notes` | — | `/notlar` metni |
| `get_forward_summary` | `symbol?`, `limit` | İleri-test defteri kayıtları |
| `list_domains` | — | Domain kataloğu (5 domain + TF notları) |
| `list_domain_results` | `domain?`, `symbol?`, `timeframe?`, `limit` | Canlı domain kayıtları listesi (hangi hisse/TF hazır) |
| `get_domain` | `symbol`, `timeframe`, `domain?`, `compute` | Tek domain veya TÜM domainler. `compute=true` eksikleri izole hesaplar |
| `get_order_blocks` | `symbol`, `timeframe` | Order Block: aktif bölgeler + en yakın bull/bear export |
| `get_stabil` | `symbol`, `timeframe` | Stabil: destek lifecycle, rol durumu, son bar davranışı, trend |
| `get_market_structure` | `symbol`, `timeframe` | Market Structure sonucu |
| `get_fvg` | `symbol`, `timeframe` | FVG sonucu (1h/2h'de atlanmış dönebilir) |
| `get_volume_participation` | `symbol`, `timeframe` | Hacim katılımı (RVOL) sonucu |
| `get_symbol_detail` | `symbol`, `timeframe?`, `include_candles` | Her şey tek yanıtta: formasyon + kart + mumlar + tüm domainler + KAP |
| `get_note` | `note_id` | Tek beklenti notunun structured JSON kaydı (salt okuma) |
| `get_action_status` | `job_id` | Asenkron işlemin güncel job durumu ve sonucu (salt okuma) |
| `list_action_jobs` | `action?`, `limit`, `include_completed?` | Proses içi job geçmişi / canlı iş listesi (salt okuma) |
| `request_scan` | `symbols?` (`null` = tam evren) | Ana-döngü tarama FIFO'suna job; sonuç job tamamlama kancasıyla gelir |
| `run_ai_analysis` | `symbol`, `timeframe?` | Gerçek AI analizi metni; Telegram teslimatı yok |
| `generate_chart` | `symbol`, `timeframe?`, `detail?`, `mobile?`, `zone_view?` | Tek TF PNG base64 + caption; Telegram teslimatı yok |
| `create_note` | `symbol`, `expectation`, `horizon?` | Beklenti notu oluşturur ve kaydı doğrular |
| `set_note_result` | `note_id`, `result` (`oldu`/`olmadı`) | Not sonucunu işaretler |
| `delete_note` | `note_id` | Notu kalıcı defterden siler |

İşlem satırlarının tamamı `MCP_ACTIONS_ENABLED=1` ve ilgili servis kapısı
(NOT_AKTIF, AI sağlayıcısı, grafik/veri hazırlığı) açıkken çalışır. Aksi hâlde
fail-closed `hata_tipi=mcp_islemleri_kapali` döner.

Kaynaklar (resources): `bot://status`, `formation://{sembol}/{tf}`,
`kap://{sembol}`, `panel://current`.

## Sistemin ayrıntıları — bu botun kendi tanımları

Dışarıdan bakınca "OB" ve "Stabil" herkesin bildiği textbook
tanımlardan **farklı** çalışır. Ajan yorum yaparken bu tanımları
kullanmalıdır; aksi halde botun ürettiği seviyeler yanlış okunur.

### Order Block (OB) — bu botun tespiti

Klasik "son zıt renkli mum" kısayolu değildir; iki aşamalı işler:

1. **A/B çifti + wick koruması (aday):** Zıt renkli ardışık iki mum
   (önceki kırmızı → sonraki yeşil = bullish aday; tersi bearish).
   Güncel mum önceki bloğun fitil ucunu aşmıyorsa (bullish'te
   `low >= önceki low`) kaynak mum **önceki** mumdur; aşıyorsa kaynak
   **güncel** mumdur. Bölge = kaynak mumun `[low, high]` aralığı.
2. **Imbalance onayı (aktifleşme):** Kaynak sonrası 2. bardan
   `kaynak + imbalance_max − 1`'e kadar (varsayılan **`imbalance_max=5`**;
   yani 3.–5. bar penceresi) içinde, anchor'dan en az
   `minimum_tick=0.01` boşluk aranır (bullish: `bar.low − anchor_high
   ≥ tick`). Onay yoksa aday pencere sonunda silinir
   (`CANDIDATE_ONLY`); onay varsa bölge `ACTIVE_OB` olur ve skora +1 yazar.
3. **Dolum/iptal:** Fiyat bölgeye girerse `fill_boundary` penetrasyon
   kadar daralır (kalan bölge küçülür); **`fill_ratio ≥ 0.70` ise bölge
   iptal** edilir. Bullish bölgede barın tamamı bölgenin altına
   sarkarsa (gap-through) bölge anında silinir.
4. **Export:** Kapanışa **en yakın aktif kalan** bull ve bear bölge
   ayrı ayrı seçilir (mesafe kalan bölgeye ölçülür; eşitlikte yeni
   kaynak kazanır). Açık/tamamlanmamış barda son export donar.

Yani yanıttaki `top/bottom` dolmamış **kalan** aralıktır; `fill` alanı
dolum oranını gösterir. `state` değerleri: `ACTIVE_OB`,
`CANDIDATE_ONLY`, `NO_OB`.

### Stabil — bu botun desteği ve geri alımlar

Klasik kayan trend çizgisi değildir; **günlük destek lifecycle'ı**
üzerinde çalışır:

- Destek, günlük kapanışlardan kurulan stabil bir seviyedir
  (snapshot: `support_level`, `support_floor`, origin/confirmed/
  available zamanları, `validity`). Sinyal yalnız günlük destek rolü
  **READY** ise üretilir (`WARMUP` / `UNAVAILABLE` / `DATA_ERROR` ise
  destek hesabı vardır ama sinyal kapısı kapalıdır).
- Trend bağlamı (weekly / daily-raw / h4 snapshot'ları –
  `PENDING`, `UP_STABLE`, `ADVANCE`, `PULLBACK`, `BALANCE`...) sinyal
  **üretmez**, yalnız bağlamdır.
- Her bar için davranış ölçülür: kapanışın desteğe ATR mesafesi
  (`dist_atr`), fitilin sarkması (`low_dist_atr`), gövde/ATR
  (`body_atr`), kapanış konumu (`close_pos`), hacim oranı,
  temas sayısı ve çizginin değişmeden kaldığı gün sayısı.
- **İki gerçek geri alım sinyali vardır:**
  - `intrabar_sweep_reclaim`: önceki kapanış destek üstündeydi;
    fitil destek altına sarktı (`low_dist_atr` −1.20…−0.08 arası),
    aynı mum destek üstünde kapandı, gövde ≥ 0.35 ATR ve
    kapanış konumu ≥ 0.68.
  - `multi_bar_recovery`: 3 mumda en az 2 yeşil + artan kapanışlar,
    dip destek altında ve dipten ≥ 0.5 ATR ilerleme; destek 3 mum
    boyunca sabit olmalı. Teyit, **sonraki kapanmış mum yeşilse**
    o mumda üretilir.
- Eski tek mumluk `close_reclaim` artık sinyal değildir; zayıf
  geçişler yalnız `weak_reclaim` tanısı olarak işaretlenir.
- `momentum_kind` ("güçlü yukarı mum") geri alım değildir: destek
  altına sarkmadan da gelebilir; gövde/hacim eşiklerinin yanında
  uzun baz (≥20 gün değişmeyen çizgi) veya stepping-up rejimi ister.

### Diğer domainler (kısa)

- **Market Structure:** swing kırılım/yapı durumu (profil: Dengeli).
- **FVG:** fair value gap bölgeleri + engulfing onayı; canlıda yalnız
  4h/1d (2h deneysel ve varsayılan kapalı, 1h'de atlanır — yanıtta
  `skipped=true` + `reason` görünür).
- **Volume Participation:** hacim katılımı / RVOL kademeleri.

### Formasyon kaydı ne demektir?

Her TF'de desen motoru yalnız **kapanmış barlarda** değerlendirilir.
Kalite tek bir sayı değil, alt puanların toplamıdır ve `list_formations`
özeti bunları ayrı ayrı verir: `slope_shape_score` şekil/simetri bileşeni,
`contraction_score` sıkışma bileşenidir; `geometry_score` motorun
formasyon tipine göre bu bileşenleri birleştirdiği geometri puanıdır.
`touch_score` temas kalitesi; `maturity_score` yaş/ilerleme.
`contraction` sıkışma oranıdır:
`(başlangıç genişliği − güncel genişlik) / başlangıç` (0–1). Onun puanı
`contraction_score`, profilin `min_contraction` eşiğine göre hesaplanır;
0.52+ değerler sıkışma ölçeğinde güçlü bölgeye yaklaşır. Simetri tek
başına bir alan değildir; Simetrik Üçgen'de "üst alçalan + alt yükselen"
eğim uyumunu `slope_shape_score` taşır.
`list_formations`/`get_formation` son taramanın **aday kayıtlarını**
döndürür; alarm kartı ancak kalite/cooldown tazelik kapılarından
geçen olaylarda üretilir. Terminal (ölü) durumlar — tamamlandı,
başarısız kırılım, geçersiz — canlı aday sayılmaz. Yani "kayıt var
ama kart yok" normaldir; "kart var" her zaman kayıt + kapı demektir.

## Olmayan / hazır olmayan veri davranışı

Araçlar **asla uydurmaz ve asla çökmez**; her yanıtın `durum` alanı vardır:

| `durum` | Anlamı | Ajan ne yapmalı |
|---|---|---|
| `var` | Veri mevcut | Kullan |
| `yok` | Arandı, yok (kayıtlı formasyon yok, mum önbelleği boş, KAP arşivi yok...) | Boşluğu veri sayma; gerekirse `scan_status`'a bakıp sonra tekrar dene |
| `hazir_degil` | Bot açılışı/ilk tarama sürüyor | Bir süre sonra tekrar dene |
| `hata` | Beklenmedik hata (`hata_tipi` alanında sınıf adı) | Argümanları gözden geçir; sürerse operatöre bildir |

Örnekler: `get_formation` kayıtsız TF isterse `mevcut_tf` listesini de
döner. `get_kap_context` arşiv yokken "haber yok" demez, `yok` döner.
`build_ai_packet` yetersiz mumda (`en az 5 gerekli`) ve evren dışı
sembolde dürüst hata verir.

İşlem job'larında `islem_durumu=kuyrukta|calisiyor|ana_dongude_bekliyor` iken
`durum=var` kabul edilmiş işi gösterir; `islem_durumu=tamamlandi` işin
gövdesinin bittiğini, `islem_durumu=hata` ise başarısız olduğunu belirtir. Başarısız job'da
`hata_tipi` ve kontrollü `aciklama` bulunur; ham provider exception metni
yanıtlara/loglara kopyalanmaz.

## Python istemcisiyle örnek

```python
import asyncio
from mcp.client.streamable_http import streamablehttp_client
from mcp import ClientSession

async def main():
    async with streamablehttp_client(
        "https://<servis>/mcp",
        headers={"Authorization": "Bearer <token>"},
    ) as (oku, yaz, _):
        async with ClientSession(oku, yaz) as oturum:
            await oturum.initialize()
            sonuc = await oturum.call_tool(
                "list_formations", {"timeframe": "4h", "limit": 50,
                                    "ozet": True})
            print(sonuc.content[0].text)

asyncio.run(main())
```

Asenkron bir işlem için aynı oturumda `call_tool("get_action_status", {"job_id": ...})`
çağrısını kısa aralıklarla tekrarlayın; uzun AI/grafik yanıtı için HTTP proxy
timeout'unu beklemek yerine job sorgusu kullanın.

## Güvenlik

- Token, Telegram/API sırlarından ayrıdır ve yanıtlarda/loglarda
  görünmez; sızarsa Render'dan yenileyin (eski değer anında geçersizleşir).
- Okuma araç kataloğu testle dondurulmuştur. İşlem araçları ayrı, açık bir
  katalogdadır ve `MCP_ACTIONS_ENABLED=1` olmadan her çağrı fail-closed
  `mcp_islemleri_kapali` döner; `MCP_TOKEN` tek başına yazma yetkisi vermez.
- Sembol/evren, timeframe, not ID/ufuk ve sembol listesi doğrulanır. Tarama
  ana-döngü FIFO'sunu ve mevcut AI/grafik tek-iş kilitlerini kullanır; MCP
  thread'ine uzun sağlayıcı/AI çağrısı yapılmaz.
- Job worker sayısı, canlı kuyruk ve geçmiş sınırlarındadır; PNG'ler tek dosyada
  2 MB, toplamda 4 MB/2 kare ile sınırlıdır. Nested sonuç metinleri de maskeleme
  ve boyut bütçelerinden geçer.
- Tarama tamamlanması nesne kimliği veya açık `mcp_job_id` + MCP kaynak işareti
  ile eşleşir; `requested/processed/failed` sayıları da doğrulanır. Aynı
  parametreli Telegram isteğiyle veya yalnızca `last_run_stats` ile job
  tamamlanmaz. Süresi dolan/çöken tarama job'ı başarısız işaretlenir; sunucu
  kapanışında canlı job iddia edilmez.
- AI, grafik ve MCP tarama capture/notifier yolu gerçek Telegram isteği
  göndermez. Tarama ana döngüde request-aware no-delivery proxy kullanır;
  alarm sıfırlama, heartbeat, public bülten ve grafik drain çağrıları da gerçek
  notifier'a ulaşamaz. FIFO'de Telegram↔MCP geçişi olsa bile normal Telegram
  isteği gerçek notifier'a delegate edilir. Üretilen PNG geçici dosyadan
  base64'e alındıktan sonra silinir; yanıt `teslim` alanı `mcp_metin` veya
  `mcp_base64` olur. Not oluşturma yalnız başarı metnine değil, sembol+metin
  eşleşen tek structured kayda dayanır.
- Hata yanıtları kontrollü metin kullanır; provider exception'ı ve sırlar
  yanıtlara/loglara kopyalanmaz. Job geçmişi proses belleğindedir; kalıcı bir
  denetim defteri değildir.
- Kimliksiz denemeler hız sınırına tabidir (401 + sayaç).
- İç sunucu yalnız `127.0.0.1` dinler; dış erişim tek kapıdan (proxy)
  ve tek anahtarla olur.

## Sorun giderme

| Belirti | Olası neden |
|---|---|
| 404 | `MCP_TOKEN` tanımlı değil veya yol yanlış (`/mcp` olmalı) |
| 401 | Token hatalı/eksik; başlık `Authorization: Bearer <token>` olmalı |
| 503 | İç sunucu yok (bot açılışı sürüyor olabilir; `/health`'e bakın) |
| `durum: hazir_degil` | İlk tarama bitmedi; bir süre sonra tekrar deneyin |
| `durum: yok` (mumlar) | Hisse önbelleği henüz dolmadı ya da evren dışı kod |
| `hata_tipi: mcp_islemleri_kapali` | `MCP_ACTIONS_ENABLED=1` yapılmadı; token tek başına yetki vermez |
| `islem_durumu: ana_dongude_bekliyor` | Tarama ana döngüde sırada; `get_action_status` ile izleyin |
| `hata_tipi: tarama_zaman_asimi` | 35 dk içinde sonuç alınamadı; tarama/log durumunu kontrol edin |
| `hata_tipi: tarama_istegi_yakalanamadi` | Ana döngüdeki istek kimliği doğrulanamadı; otomatik/son istatistik başarı sayılmaz |
| `hata_tipi: not_dogrulanamadi` | Not başarı metni döndü ama istenen structured kayıt doğrulanamadı |

## Faz 2 — uygulanmış işlem katmanı

Gerçek `/ai` analizi çalıştırma, ana-döngü tarama isteği, beklenti notu
oluşturma/sonuç/silme ve grafik PNG base64 araçları `bot/mcp_actions.py`
üzerinde uygulanmıştır. Bunlar varsayılan salt-okuma kurulumunu sessizce
değiştirmez; operatörün açık `MCP_ACTIONS_ENABLED=1` kararı gerekir.

İşlemlerin canlı uçtan uca doğrulaması için önce bir test token ve test
sembolüyle job akışını izleyin. Tarama gerçekten ana döngüde çalışır;
AI/grafik sonuçları Telegram'a değil MCP yanıtına döner. Not yazıları mevcut
`NOT_AKTIF` ve `NOT_UZAK_YAZMA` sözleşmelerine tabidir; uzak ayna kapalıysa
notlar yalnız yerel/geçici defterde kalabilir.
