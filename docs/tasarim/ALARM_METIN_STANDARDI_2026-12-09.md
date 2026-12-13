# Alarm metni standardı v3 — tarihsel karar/kanıt biçimi (2026-12-09)

> **Durum (2026-12-10):** Bu dört bölümlü v3 sözleşmesi sohbet/manuel AI
> analizlerinde yaşamaya devam eder; canlı alarm üretiminde artık kullanılmaz.
> Canlı alarmlar için yürürlükteki kısa olay-bağlamı sözleşmesi:
> [`AI_ALARM_YORUM_PLANI_2026-12-10.md`](AI_ALARM_YORUM_PLANI_2026-12-10.md)
> ve `alarm_focus_v1` uygulamasıdır.

Bu belge, önceki AI alarm kartının (formasyon, Stabil ve domain tetiklemeleri) metin
sözleşmesini tanımlar. Eski iki/üç başlıklı akış ("🧭 Genel Tablo / 📍 Kritik
Denge ve Seviyeler / ⚖️ En Güçlü İtiraz") tek bir serbest paragraf üretiyordu:
hangi rakamın neden önemli olduğu okunmuyor, aynı TF'ler ve RVOL değerleri tekrar
tekrar dökülüyor, "klasik beklenti ↑ ile çelişiyor" gibi ifadeler sonucu
gizliyordu. Yeni standart **karar önce, kanıt sonra** sırasını zorunlu kılar.

## 1. Kart iskeleti (değişmez)

```
🤖 SEMBOL · <TF> · <Formasyon> (<Durum> ↑/↓)
Kapanış: 24,30 TL · 🕒 4 saatlik mum 09.12 09:30 → 13:30 kapandı

🧭 KARAR
<Kırılım yönü> <seviye>. <Tek cümlelik hüküm: tutarlı / çelişkili / teyitsiz>.

📊 KANIT
• Yapı: <n> TF uyumlu, <n> TF çelişkili — <hangi TF, neden>
• Hacim: <RVOL + yorum> (yalnız anormal değerler; gürültü yazılmaz)
• Bölge: <fiyatın bölgeye göre yeri, temas sayısı varsa kısa>
• KAP: <tek cümle> (kayıt yoksa "kayıt yok" / doğrulanamadıysa "doğrulanamadı")

⚖️ İTİRAZ
<Kurulumu bozan tek en güçlü neden, en fazla 2 cümle>

📌 Eşikler
• Bozulma: <yön> kapanış <seviye> — <ne olur>
• Diğer yön: <yön> kapanış <seviye>

📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir
📡 Veri durumu (otomatik): ... (yalnız veri eksik/gecikmeli ise)
```

Bölüm adları kullanıcı kararıyla sabittir: **🧭 KARAR**, **📊 KANIT**,
**⚖️ İTİRAZ** (isteğe bağlı, yalnız gerçek itiraz varsa), **📌 Eşikler**.
Kart 2. bölümden sonra sayısal iddia üretmez; eşikler **veriden** seçilir,
model seviye uydurmaz.

## 2. Hedeflenen 3–5 örnek (canlı örneklerin yeniden yazımı)

Aşağıdaki örnekler bugün canlıda gelen kartların **hedeflenen** hâlidir. Fiyatlar
örneklerdeki canlı kartlardan alınmıştır; cümleler yeni talimatla üretilecek
biçimi gösterir. Bunlar AI çıktısı değil, biçim sözleşmesidir.

### Örnek 1 — ISMEN 4s, Alçalan Üçgen, retest başarılı (aşağı kırılım)

```
🤖 ISMEN · 4 saat · Alçalan Üçgen (Retest Başarılı ↓)
Kapanış: 24,30 TL · 🕒 4 saatlik mum 09.12 09:30 → 13:30 kapandı

🧭 KARAR
Kırılım ↓ 24,34; kapanış 24,30 ile seviyenin altında. Yön aşağı, ancak teyit zayıf.

📊 KANIT
• Yapı: 1s, 2s ve 4s aşağı — kırılımla uyumlu; 1g de aşağı.
• Hacim: son 4s mum RVOL 2,44×; 1s ve 2s'te de ~3× — satış tarafı kalabalık.
• Bölge: kapanış −OB 24,86–25,28 altında; fiyat bölge içine dönmedi.
• KAP: kayıt yok.

⚖️ İTİRAZ
Hacim teyidi yalnız 4s'te var; 1s/2s'te düşük hacim sürüyor, kırılım tek mumluk olabilir.

📌 Eşikler
• Bozulma: 4s kapanış 24,86 üzeri — kırılım geçersiz, bölgeye dönüş.
• Aşağı devam: 4s kapanış 23,80 altı — destek kırılır.

📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir
```

### Örnek 2 — EREGL 2s, Yükselen Üçgen, retest başarılı (yukarı kırılım bekleniyor)

```
🤖 EREGL · 2 saat · Yükselen Üçgen (Kırılım ↓ teyitli değil)
Kapanış: 30,56 TL · 🕒 2 saatlik mum 09.12 13:30 → 15:30 kapandı

🧭 KARAR
Kapanış 30,56, üst bant 30,60'ın hemen altında. Kırılım yönü henüz teyitli değil.

📊 KANIT
• Yapı: 1s, 2s, 4s yukarı — formasyonun klasik beklentisi (üst bant kırılımı) ile uyumlu; 1g aşağı, çelişkili.
• Hacim: 4s RVOL 2,08× (artış); 1s 0,49× (kuruma) — kırılım için hacim henüz yetersiz.
• Bölge: kritik bant +OB 29,10–29,86; fiyat bandın belirgin üzerinde.
• KAP: kayıt yok.

⚖️ İTİRAZ
Kırılım onayı yok: kapanış üst bandın altında; 1s hacmi 0,49× ile kuruma gösteriyor.

📌 Eşikler
• Onay: 2s kapanış 30,60 üzeri — yukarı kırılım teyitli.
• Bozulma: 2s kapanış 29,86 altı — +OB desteği kırılır, formasyon zayıflar.

📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir
```

### Örnek 3 — SISE 1s, Alçalan Üçgen, kırılım teyitli (aşağı)

```
🤖 SISE · 1 saat · Alçalan Üçgen (Kırılım Teyitli ↓)
Kapanış: 29,72 TL · 🕒 1 saatlik mum 09.12 15:30 → 16:30 kapandı

🧭 KARAR
Kırılım ↓ 29,88; kapanış 29,72 ile altında. 1s kırılım teyitli, 2s aday, 4s ve 1g aşağı.

📊 KANIT
• Yapı: 1s, 2s, 4s ve 1g aşağı — kırılımla tam uyumlu.
• Hacim: 1s RVOL 2,39× — kırılım hacimle geldi.
• Bölge: kapanış −OB 30,10–30,58 altında; bölge kırılımdan sonra direnç görevi görüyor.
• KAP: kayıt yok.

⚖️ İTİRAZ
2s henüz aday: kırılım tek TF'te teyitli; 4s/1g alçalan kama sıkışması aşağıyı destekliyor ama teyit değil.

📌 Eşikler
• Bozulma: 1s kapanış 30,58 üzeri — kırılım iptal, bölge içine dönüş.
• Aşağı devam: 1s kapanış 29,10 altı — bir sonraki destek.

📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir
```

### Örnek 4 — ASELS 4s, Alçalan Üçgen, kırılım teyitli (yukarı)

```
🤖 ASELS · 4 saat · Alçalan Üçgen (Kırılım Teyitli ↑)
Kapanış: 349,25 TL · 🕒 4 saatlik mum 09.12 13:30 → 17:30 kapandı

🧭 KARAR
Kırılım ↑ 333,15; kapanış 349,25 ile belirgin üzerinde. Yapı kırılımı desteklemiyor.

📊 KANIT
• Yapı: 1s ve 2s yukarı — kırılımla uyumlu; 4s aşağı, 1g aşağı — çelişkili.
• Hacim: son 4s mum RVOL 2,51× — kırılım mumunda hacim var.
• Bölge: +OB 324,75–331,75 test edildi, fiyat üstünde kapandı.
• KAP: haber yokluğu doğrulanamadı (tarama geride).

⚖️ İTİRAZ
Klasik beklenti aşağı: alçalan üçgenin üst bandı kırıldı ama 4s ve 1g dış yapı hâlâ aşağı.

📌 Eşikler
• Bozulma: 4s kapanış 333,15 altı — kırılım geçersiz, banda dönüş.
• Yukarı devam: 4s kapanış 355,00 üzeri — sonraki direnç.

📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir
```

### Örnek 5 — hiçbir bölgenin/yapı çelişkisinin olmadığı temiz kart

```
🤖 THYAO · 4 saat · Simetrik Üçgen (Kırılım Teyitli ↑)
Kapanış: 318,40 TL · 🕒 4 saatlik mum 09.12 13:30 → 17:30 kapandı

🧭 KARAR
Kırılım ↑ 314,20; kapanış 318,40 ile üzerinde. Yön yukarı ve kanıtlar tutarlı.

📊 KANIT
• Yapı: 1s, 2s ve 4s yukarı — kırılımla uyumlu; 1g yatay.
• Hacim: son 4s mum RVOL 1,72× — kırılımda hacim artışı var.
• Bölge: +OB 306,00–313,00 destek olarak çalışıyor; fiyat bandın üstünde.
• KAP: kayıt yok.

📌 Eşikler
• Bozulma: 4s kapanış 314,20 altı — kırılım geçersiz.
• Yukarı devam: 4s kapanış 325,60 üzeri — sonraki direnç.

📌 Yapay zekâ teknik özeti · yatırım tavsiyesi değildir
```

## 3. Yazım kuralları (talimat bloğuna giren maddeler)

1. **İlk satır karar.** Kırılım yönü ve seviyesi ilk cümlede; akıl yürütme
   ikinci cümlede. "Klasik beklenti ile çelişiyor" gibi ifadeler tek başına
   yasak — her zaman "ne, hangi seviyede, hangi TF'te" ile birlikte yazılır.
2. **Yapı satırı sayıyla başlar.** "3 TF uyumlu, 1 TF çelişkili — 4s aşağı"
   biçimi; "tümü aşağı yönlü, tetikleyiciyle uyumlu" gibi tamlayıcı yığını yok.
3. **Hacim yalnız anormalde yazılır.** RVOL ≥ 1,5× ya da ≤ 0,5×; ara değerler
   "normal" tek kelimesiyle geçilir veya satır tamamen düşer. "anormal RVOL
   2,39×" gibi hem etiket hem sayı tekrarı yasak — sayı + kısa yorum.
4. **Bölge cümlesi fiyatın bölgeye göre yerini söyler** (altında / içinde /
   üstünde) ve bölge işlevini (destek/direnç) belirtir; tema sayısı 1'den
   büyükse "2 temas" gibi kısa eklenir, epizot ayrıntısı yazılmaz.
5. **KAP tek cümle.** "KAP: kayıt yok" / "KAP: 3 gün önce sözleşme (seans
   sonrası)" / "KAP: haber yokluğu doğrulanamadı (tarama geride)". "arşiv
   taraması kesit saatine göre geride, haber yokluğu teyit" gibi dolgu yok.
6. **Eşikler bölümü veriden seçilir.** Bozulma eşiği = kırılan seviye veya
   karşı bölge kenarı; devam eşiği = sıradaki bölge/seviye. Model yeni seviye
   uydurmaz; veride yok ise satır yazılmaz.
7. **Kelime bütçesi**: 60–110 kelime hedef, 140 kelime kesin üst sınır
   (eski 120 sınırı başlık sayısı arttığı için 140'a çekildi; hedef daraltıldı).
8. **Tekrar yasağı**: aynı TF etiketi (1s/2s/…) kart boyunca en fazla 2 kez
   geçer; aynı sayı (RVOL, seviye) en fazla 2 kez. İhlal, doğrulamada
   `tekrar_etiketi` uyarısı üretir.
9. **Yasak ifadeler**: "belirleyici", "kritik önemde", "dikkat çekici",
   "genel tablo", "görünüm", "çelişiyor" (tek başına), "teyit ediliyor"
   (kanıtsız). Sıfır-edebiyat kuralı genişletilir.
10. **Yatırım uyarısı** yalnız kart altbilgisinde; model gövdeye yazmaz.

## 4. Uygulama — tamamlandı (2026-12-09)

Plan birebir değil, veriyle sınanan biçimde uygulandı. Yol haritası ve gerçek
karşılığı:

| Plan | Gerçekleşen |
|---|---|
| `talimat_api.txt` — yeni başlık ve kurallar | Yazıldı: 4 bölüm, karar ilkeleri, `📌 Eşikler` sözleşmesi, sıfır-tekrar/edebiyat yasağı, 60–110/140 kelime. 3.655 birim (KAP/İtiraz ekleriyle 4.108–4.539). |
| `api_messages.py` — `KARAR_INSTRUCTION`, `<karar_verisi>` | `ITIRAZ_INSTRUCTION` yeniden yazıldı (İTİRAZ artık KANIT ile Eşikler arasında). `<karar_verisi>` bloğu veriden üretiliyor; `<tetikleyici>` kaldırıldı (aynı alanlar karar bloğunda, tekrar/bütçe israfı yok). Sıkıştırmada **karar + eşik satırları korunur**. |
| `commentary.py` — yeni başlıklar, sınır, denetimler | Başlık takma adları (eski `Genel Tablo`/`Kritik Denge` dahil) kanonik ada çekilir; `API_MAX_WORDS=140`, hedef 60–110; tekrar/eşik/üslup denetimleri; **eşik kaynağı doğrulaması** (`uydurulmus_seviye` ölümcül). |
| `service.py` — kart başlığı | `KIRILIM_ADAY`/`RETEST_BEKLENIYOR` başlıkları eklendi (önce "Kirilim Aday" çıkıyordu); KANIT/Eşikler maddeleri `• ` ile satır satır. |
| Sentetik senaryolar | `scripts/diagnostics/alarm_senaryolari.py` — mevcut veriden türetilmiş 5 senaryo (ISMEN 4s ↓, EREGL 2s aday, SISE 1s retest, ASELS 4s teyitli ↑, THYAO 4s temiz ↑). Rastgele fiyat yolu formasyon üretmediği için üçgen kurucuları + gerçek kırılım mumu kullanıldı. |
| Testler | `tests/test_ai_alarm_text_v3_senaryolari.py` (22 test) + güncellenen mevcut testler. |

### 4.1 Yeni dosyalar

- `ai_prompt/karar.py` — veriden karar iskeleti: yön, seviye, anormal RVOL
  (ana TF + en uç tek değer), MTF uyum/çelişki, bölge konumu, KAP üç durumu ve
  **yalnız verideki seviyelerden** seçilen eşikler. XML kaçışı içerir
  (tetikleyici özeti paket sınırını kıramaz). Ağ yok, motor state'i yok.
- `scripts/diagnostics/alarm_senaryolari.py` — 5 senaryo, sentetik OHLCV'yi
  gerçek parser'dan geçirip karar bloğunu yazdırır (`--prompt`, `--json`).
- `scripts/diagnostics/alarm_orinek_metinleri.py` — 5 kanonik örnek metin.
- `tests/test_ai_alarm_text_v3_senaryolari.py` — uçtan uca kilit.

### 4.2 Karar iskeleti kuralları (kodla birebir)

1. **Yön** — tetikleyiciden (`direction`/`break_dir`), yoksa formasyon kırılım
   yönünden; hâlâ yoksa "yön teyitli değil" (tahmin yok).
2. **Teyit eşiği** yalniz `KIRILIM_ADAY*` durumunda yazılır; aday kırılım
   teyitli sayılmaz. Aday için bozulma/devam ikilisi yazılmaz (aynı fiyat iki
   eşiğe yazılmaz).
3. **Bozulma** = kırılan seviye; yoksa karşı taraftaki en yakın bölge kenarı.
4. **Devam** = fiyatın önündeki ilk bölge kenarı; yoksa ötedeki ilk yapı
   seviyesi; yoksa satır yazılmaz (`Veri notu` ile bildirilir).
5. **Hacim** — ana TF'nin RVOL'u her zaman; diğer TF'lerden yalnız en uç tek
   değer. RVOL yalnız "artış/kuruma" der; alıcı-satıcı yorumu **veri değildir,
   yazılmaz**.
6. **KAP** — `kayıt var` / `kayıt yok` / `doğrulanamadı` (ham enum modele
   gitmez; doğrulanamadı ile yok karıştırılmaz).
7. **Veri durumu** (eksik/bayat mum notu) karar bloğunda taşınır; sıkıştırmada
   da korunur.

### 4.3 Doğrulayıcı sözleşmesi

- Yapı bozuksa çıktı düz karta düşer (alarm asla engellenmez).
- Ölümcül: `cok_uzun`, `tablo_iceriyor`, `yasak_tavsiye_veya_kesin_tahmin`,
  `ic_jargon_veya_ham_enum`, `yapilandirma_sizintisi`, **`uydurulmus_seviye`**.
- `uydurulmus_seviye`: metindeki her fiyat, karar verisinden gelen izinli
  seviyelerle (bölge kenarı, yapı seviyesi, kırılan seviye) veya kapanışla
  eşleşmeli. Yüzde, çarpan (`3,52×`) ve tek haneli tam sayılar (TF etiketi)
  fiyat sayılmaz.
- Uyarı (ölümcül değil): `cok_kisa`, `tekrar_etiketi`, `edebi_dolgu_dili`,
  `genel_yatirim_uyarisi`, `itiraz_kisaltildi`, `itiraz_atildi`, `kanit_eksik`.

### 4.4 Bilinen sınırlar

- Eski iki başlıklı biçim (`🧭 Genel Tablo` + `📍 Kritik Denge`) yapı olarak
  kabul edilir (`kanit_eksik` uyarısıyla) ki sağlayıcı eski rehberi hatırlarsa
  alarm düz karta düşmesin; ama prompt her zaman yeni biçimi ister.
- Bölge/yapı seviyesi veride yoksa devam eşiği yazılmaz — bu bir eksiklik
  değil, sözleşme gereğidir (uydurma seviyeden iyidir).
- Sentetik senaryolar gerçek üçgen kurucularına dayanır; rastgele fiyat yolu
  `_formasyon_tara_ayrintili` tarafından formasyon olarak tanınmıyor.

### 4.5 Deploy sınırı (2026-12-09 denetimi)

v3 sistem yönergesi 3.558 → 4.099–4.477 birime çıktı; kullanıcı paketine
`7.500 − 4.477 = 3.023` birim kaldı. ApiWrapper giriş tavanı 7.500 karakter
olduğu için KAP'lı bir alarm paketi bu bütçeye **sığmıyordu** ve
`build_api_prompt` sert hata veriyordu (`fallback_to_plain_card`) — yani v3
metni hiç üretilmiyordu.

Düzeltme `ai_prompt/api_messages.py` içinde: KAP gövdesi artık sıkıştırma
merdiveninin **parçası** (her aşamada üretilir, aşamayla kısalır), sığmayan
opsiyonel bağlam `metadata["dropped_sections"]` ile **raporlanarak** düşer ve
KAP bölümü düştüğünde sistem yönergesindeki KAP kuralları da düşer. Ölçüm:
56 derlemede 26 sert hata → **0**; en dar kalan pay **+35** birim.

Ayrıntı ve build/deploy hattının kalanı:
[`docs/denetim/DEPLOY_DENETIMI_2026-12-09.md`](../denetim/DEPLOY_KARARLARI_VE_KANIT.md#kanit-deploy-denetimi-2026-12-09).
Kilit test: `tests/test_deploy_prompt_budget_guard.py`.
