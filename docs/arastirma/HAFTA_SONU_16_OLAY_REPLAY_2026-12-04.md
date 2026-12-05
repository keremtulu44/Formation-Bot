# Hafta sonu: 16 olay fikri — beş seans geçmiş / beş seans sonrası

**Keşif replay’i; canlı yayın, AI değerlendirmesi veya al-sat stratejisi değildir.** Soru: Hafta sonunda son 5 tamamlanmış işlem seansında ne oldu, bot o an ne diyebilirdi ve sonraki 5 işlem seansında ne gözlendi? Bu ölçüm olayın fiyatı **etkilediğini kanıtlamaz**; yalnız geçmişte birlikte görülmelerini inceler.

## Veri, zaman ve karar kuralları

- Yerel `backfill_data` Yahoo günlük arşivindeki bugünkü aktif listeden **48 hisse**, 14 Şubat 2025–6 Kasım 2026 arasında **91 hafta sonu**. Bu, geçmişte bilinen evren değildir; sağkalım yanlılığı ve daha önce incelenmiş veri sorunu var. [Girdi dosya hashleri](hafta_sonu_seti_2026_12_04/veri_sha256.txt).
- Tetik zamanı: haftanın takvimce son BIST seansı kapanışı. Son 5 **işlem seansı**, tatil haftalarında önceki takvim haftasına uzanabilir; sonuç, sonraki 5 işlem seansıdır ve tatillerde birden fazla takvim haftasına taşabilir.
- 61 seanslık geçmiş ve geçerli OHLCV şart. Son 5 seans öncesi 20 seans tepe/dip ve hacim referansıdır. Son 5 seans aralık oranının referansı önceki 52 adet beş seanslık (birbiriyle örtüşen) aralık medyanı. Olay son kapanışta değerlendirilir; gerçekleşmeyene mesaj üretilmez, zorla ilk üç seçilmez.
- 16 yöntem her uygun sembole uygulanır; eşikler keşif amaçlı olarak bu koşudan önce sabitlendi, **optimize edilmiş veya üretim onaylı değildir**. Bir olay birden fazla kategoriye girebilir; tekrarlar bağımsız sinyal değildir. Eşikler ve kaynakların geçerliliği ileride sınanmalı.
- Sonraki veriye bakılmadan olay kaydedilir. Sonraki beş seans eksik, geçersiz veya %30 üzeri ardışık kapanış ölçek kırılması varsa sonuç sansürlenir, olay yok sayılmaz. Tarihsel geçersiz geçmiş **88 sembol/hafta**; tabanda **3 sansürlü** sembol/hafta, sonuçları ölçülemeyen **11 olay satırı**. Son dosya günü ve kümenin kalan son günü ihtiyaten dışlanır.
- Referans: karar kapanışı. 1 ATR = son 14 seansın gerçek aralıklarının basit ortalaması; başlangıçta dondurulur. +1 / −1 ATR ilk temas günlük barla ölçülür: aynı mumda iki bariyer varsa **belirsiz**, ikisi de yoksa **hiçbiri**. İlk temasın sırası ve fiyattan işlem gerçekleşmesi günlük OHLC ile her zaman bilinmez; açılış boşluğu, maliyet ve vergi hesaba katılmaz.
- Fiyat bölünmesi ve sağlayıcı düzeltmeleri %30 filtresiyle tamamen yakalanamaz. Özellikle büyük hareketli örnekler ayrıca kurumsal işlem doğrulaması ister. Mevcut yerel arşiv canlı verinin doğruluğunu garanti etmez.

## 16 olay — o hafta sonu ne derdi?

Aşağıdaki tanımların tamamı geçmişe bakar; bir metodun adı “kırılım” olsa da gerçek formasyon/Stabil motoru veya canlı alarm sonucu değildir. 5 günlük getiri, beş seans önceki kapanışa göre hesaplanır.

| # | Yöntem / örnek mesaj fikri | Son 5 seans için olay şartı |
|---:|---|---|
| 1 | `yukari_kapanis_kirilimi` | Son 5 seansta önceki 20 seansın tepesinin üstünde kapanış; son kapanış hâlâ üstünde |
| 2 | `asagi_kapanis_kirilimi` | Son 5 seansta önceki 20 seansın dibinin altında kapanış; son kapanış hâlâ altında |
| 3 | `tepe_testi_tutunamama` | Son 5 seansta önceki 20 seans tepesi görüldü, son kapanış tepenin altında |
| 4 | `dip_testi_toparlanma` | Son 5 seansta önceki 20 seans dibi görüldü, son kapanış dibin üzerinde |
| 5 | `yuksek_hacim_yukselen` | 5 seans ortalama hacmi önceki 20 seansın ≥1,5 katı; 5 seans getirisi ≥%3 |
| 6 | `yuksek_hacim_dusen` | 5 seans ortalama hacmi önceki 20 seansın ≥1,5 katı; 5 seans getirisi ≤−%3 |
| 7 | `hacim_kuruma` | 5 seans ortalama hacmi önceki 20 seansın ≤0,65 katı |
| 8 | `dar_aralik` | 5 seans aralığı, önceki 52 adet 5-seans aralık medyanının ≤0,75 katı |
| 9 | `genis_aralik` | 5 seans aralığı, önceki 52 adet 5-seans aralık medyanının ≥1,5 katı |
| 10 | `bes_gun_guclu` | Son 5 seans kapanış getirisi ≥%7 |
| 11 | `bes_gun_zayif` | Son 5 seans kapanış getirisi ≤−%7 |
| 12 | `toparlanma` | 5 seans içi düşük önceki kapanıştan ≥%5 aşağıda ve son kapanış önceki kapanışın üstünde |
| 13 | `zirveden_geri` | 5 seans içi yüksek önceki kapanıştan ≥%5 yukarıda ve son kapanış önceki kapanışın altında |
| 14 | `uc_artis` | Son 5 seansta art arda en az üç günlük kapanış artışı ve haftalık getiri pozitif |
| 15 | `uc_dusus` | Son 5 seansta art arda en az üç günlük kapanış düşüşü ve haftalık getiri negatif |
| 16 | `hacimli_esik_ustu` | Son 5 seansta önceki 20 seans tepesinin üstünde kapanış, son kapanış üstünde ve ortalama hacim ≥1,5 kat |

## Toplu sonuç: sonraki beş işlem seansı

**n** ölçülebilen olay satırı; **hafta** en az bir ölçülebilir olay bulunan hafta sayısıdır. İlk yukarı/aşağı oranlarının paydasına aynı mum ve hiçbiri de dahildir. **Δ**: her olaylı haftada olayların ortalama beşinci seans kapanış getirisi eksi aynı haftanın tüm uygun hisselerinin ortalaması; bu haftaların eşit ağırlıklı ortalaması, yüzde puan. Taban olaylı hisseleri içerir. Δ medyan getiriden farklıdır; seçimin değerini veya işlem kârını kanıtlamaz.

| Yöntem | n / sansür | Hafta / 91 | Medyan kapanış | İlk yukarı | İlk aşağı | Δ tabana karşı |
|---|---:|---:|---:|---:|---:|---:|
| `yukari_kapanis_kirilimi` | 628 / 1 | 81 / 91 | %-0.17 | %46.5 | %43.2 | -0.40 pp |
| `asagi_kapanis_kirilimi` | 641 / 1 | 72 / 91 | %+1.45 | %52.1 | %34.9 | -0.24 pp |
| `tepe_testi_tutunamama` | 579 / 1 | 86 / 91 | %-0.82 | %40.9 | %46.6 | -0.51 pp |
| `dip_testi_toparlanma` | 556 / 0 | 73 / 91 | %+0.31 | %49.1 | %36.3 | -0.52 pp |
| `yuksek_hacim_yukselen` | 263 / 1 | 69 / 91 | %-0.31 | %44.9 | %42.2 | -0.51 pp |
| `yuksek_hacim_dusen` | 113 / 0 | 63 / 91 | %-0.73 | %46.0 | %32.7 | -1.38 pp |
| `hacim_kuruma` | 534 / 1 | 85 / 91 | %-0.26 | %41.2 | %44.0 | -0.26 pp |
| `dar_aralik` | 1061 / 0 | 82 / 91 | %-0.11 | %44.8 | %41.2 | +0.02 pp |
| `genis_aralik` | 890 / 1 | 89 / 91 | %+0.03 | %47.2 | %38.9 | -0.10 pp |
| `bes_gun_guclu` | 508 / 2 | 74 / 91 | %+0.11 | %46.1 | %43.7 | +0.49 pp |
| `bes_gun_zayif` | 417 / 1 | 64 / 91 | %+0.75 | %48.0 | %35.5 | -0.67 pp |
| `toparlanma` | 114 / 0 | 46 / 91 | %-0.24 | %44.7 | %39.5 | -1.02 pp |
| `zirveden_geri` | 158 / 0 | 56 / 91 | %-0.36 | %41.8 | %39.2 | -0.71 pp |
| `uc_artis` | 812 / 1 | 79 / 91 | %+0.14 | %48.3 | %42.1 | -0.26 pp |
| `uc_dusus` | 970 / 1 | 84 / 91 | %+0.00 | %42.7 | %40.7 | -0.26 pp |
| `hacimli_esik_ustu` | 167 / 0 | 60 / 91 | %+0.00 | %49.1 | %40.1 | -0.01 pp |

Taban bütün uygun hisseleri içerir; olayların seçildiği haftalardaki piyasa koşulları değişebilir. Hiçbir yönteme sıfır olaylı haftalarda zorunlu sonuç yazılmadı. Günlük bar eşzamanlılığı, yinelenen hisse/hafta ve 16 farklı yöntem denemesi nedeniyle yüzdeler bağımsız gözlem veya istatistiksel üstünlük sayılmaz.

## İki gerçek tarihli mesaj taslağı ve devamı

**6 Kasım 2026 kapanışı — BRSAN / dar aralık:**
> Son 5 seansın fiyat aralığı, önceki dönemlerdeki tipik 5 seanslık aralığın yaklaşık %75’i. Bu, yakın geçmişe göre daha dar bir hareket alanı; tek başına yön belirtmez. Kapanış 682,00.

**Sonraki 5 işlem seansı:** İlk ±1 ATR temas aşağı; beşinci seans kapanışı referansa göre yaklaşık **−%6,52**. Bu bir işlem sonucu değildir.

**6 Kasım 2026 kapanışı — TUPRS / önceki dip altı kapanış:**
> Son kapanış 337,50; son beş seans öncesindeki 20 seansın en düşük fiyatı 343,25. Kapanış bu seviyenin altında. Bunun kalıcı olacağı veya dönüş yaşanacağı bilinmiyor.

**Sonraki 5 işlem seansı:** İlk ±1 ATR temas yukarı; beşinci seans kapanışı referansa göre yaklaşık **+%6,37**. Aşağı kırılım sonrası yukarı hareket de mümkün olduğuna dair tek örnektir, genelleme değildir.

Taslaklar yalnız dönemin sayısal verileriyle **elle oluşturulmuş örneklerdir**; AI çağrısı yapılmadı. Sonraki sonuçlar taslak oluşturulurken bilinemezdi ve ürün mesajına eklenmemelidir. Aynı tarihte birkaç yöntem bir hissede tetiklenebilir; bunlar tek hikâyede birleştirilmelidir.

## Birkaç yön karşılaştırması ve sınırları

- `yukari_kapanis_kirilimi`: 2025’te 329 olayda ilk yukarı %53,2; 2026’da 299 olayda %39,1. Aynı kural farklı dönemlerde farklı davranmış.
- `hacimli_esik_ustu`: 2025’te 81 olayda ilk yukarı %59,3; 2026’da 86 olayda %39,5. Yüksek hacim “yön teyidi” değildir.
- `asagi_kapanis_kirilimi`: 641 olayda sonraki beşinci seans medyan kapanış +%1,45 olsa da olaylı haftalara göre tabanla eşit hafta ağırlıklı ortalama fark **−0,24 puan**. Bu iki ölçü farklıdır; tabansız medyan, yöntemin avantajı diye sunulmamalı.
- Daha önce incelenmiş veri ve çoklu testler yüzünden bu rakamlar seçim/optimizasyon sonucu kullanılıp aynı veri üzerinde başarı ilan edilemez. Kontrol grubunun olayları içermesi ve mevcut evrenin tarihsel olarak sabit varsayılması ayrıca önemli kısıttır.

## Yeniden çalıştırma ve kayıtlar

`python -m research.hafta_sonu_olay_replay` → `var/hafta_sonu_olay_replay/`; [olay ve sonuç satırları](hafta_sonu_olay_16_2026_12_04/olaylar.csv), [taban](hafta_sonu_olay_16_2026_12_04/taban.csv). Tekil olaylar ve sonuçlar ayrıştırılabilir; hiçbir Telegram, AI veya dış servis çağrısı yoktur.

Testler: `python -m pytest -q test_hafta_sonu_olay_replay.py test_hafta_sonu_replay.py test_causal_alarm_replay.py test_bist_calendar_regressions.py`: **34 geçti, 18 atlandı**. Geleceği değiştirme, olay yokken zorlamama, geçmiş 20 seans referansı, sansür ve aynı mum belirsizliği test edildi. Gerçek geçmiş alarm teslimleri, KAP/haber, kurumsal işlem doğrulaması ve AI üslup testi bu koşuda yok.
