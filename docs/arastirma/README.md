# Araştırma merkezi

**12 Aralık 2026 · Yerleşim: konu → anlatım/yöntem → deney paketi.**
Bu düzenlemede mevcut 245 araştırma dosyası korunmuş, 244'ü konu klasörlerine
taşınmıştır. Yeni ölçüm veya içerik silme yapılmadı. Eski al-sat paketleri önceki
çalışmada ayıklanmıştı; bu taşıma onları geri getirmez.

<a id="konu-merkezleri"></a>

## Konu merkezleri

| Konu / klasör | Önce okuyun | Ayrıntı / kanıt |
|---|---|---|
| [Ortak yöntem](ortak/) | [Araştırma hattı](ortak/ARASTIRMA_HATTI.md), [kolon sözlüğü](ortak/KOLON_SOZLUGU.md) | [Replay derlemesi](ortak/REPLAY_ANA_DERLEMESI.md), kova fazı ve baseline |
| [Domain](domain/) | [Soru cevapları](domain/ARASTIRMA_SONUCLARI.md), [sayısal bulgular](domain/ARASTIRMA_BULGULARI.md) | `sonuclar/`: OB/FVG temas/koridor; [gölgeden kalan dersler](domain/GOLGE_DOMAIN_DERSLERI.md) ve özellik tablosu |
| [Stabil](stabil/) | [Rehber](stabil/STABIL_REHBERI.md), [davranış modeli](stabil/STABIL_DAVRANIS_MODELI.md) | Ok kuralları, 48-soru/100-sembol, direnç/50-model ve destek–direnç deney paketleri |
| [Formasyon](formasyon/) | [Cevap kartları](formasyon/FORMASYON_SONUCLARI.md) | `sonuclar/`: kırılım, aday–teyit, teyit nedenleri ve sonrası |
| [Alarm](alarm/) | [Karar defteri](alarm/ALARM_KARAR_DEFTERI.md), [ampirik katman](alarm/AMPIRIK_REFERANS.md) | Tarihli politika/puanlama, filtre/recall/OB alarm/formasyon tetik ve pilot ölçümleri |
| [Çapraz piyasa](capraz_piyasa/) | [Uygulama ve STRICT_UNKNOWN](capraz_piyasa/CAPRAZ_PIYASA_UYGULAMA.md) | Deploy piyasa tabloları, XU100–Brent, katı ve keşif paketleri |
| [Hafta sonu](hafta_sonu/) | [Araştırma dersleri](hafta_sonu/HAFTA_SONU_ARASTIRMA.md), [ürün/açık kapılar](hafta_sonu/HAFTA_SONU_UYGULAMA_PLANI.md) | 47-soru, fiyat/domain/yapı/bölge, 16-olay ve kanıt örnekleri |
| [AI](ai/) | [Prompt sözleşmesi](ai/AI_PROMPT_DERLEYICI.md) | İki prompt test girdisi ve tarihsel sample paketleri; güncel AI cevabı/teslim değildir |
| [Hareket ve risk](hareket_risk/) | İlgili `sonuclar/<deney>/` raporu | Hareket kapsamı, kaçırılan olaylar, dip/hacim, stop-sermaye ve kör çalışma; işlem deneyi ile domain replay ayrıdır |

## Dosyayı nasıl bulurum?

[YERLESIM.csv](YERLESIM.csv), taşınma öncesindeki **her dosya** için eski/yeni
konum, konu, rol ve özgün SHA256 kaydını verir. README'ler/raporlar okunacak
katmandır; CSV/JSON/gzip/TXT/örnekler otomatik olarak günlük okuma listesine girmez.
Bir deneyin raporu, tablosu ve manifesti aynı paket içinde tutuldu; sırf uzantıya
göre birbirinden koparılmadı. Farklı evren, tarih ve TF'ler birleştirilmedi.

## Yeniden üretim ve kaynak izi

- Kod/test/CLI içindeki bilinen depo yolları ve Markdown göreli bağlantıları
  yeni yerleşime taşındı. Runtime/araştırma algoritmaları bu işte değiştirilmedi.
- Tarihsel CSV/JSON/gzip/TXT ve arşivlerin **byte içerikleri korunur**. Manifest
  içindeki eski mutlak yollar, dosya adları ve hashler özgün koşunun kaydıdır;
  yeni koşu yapılmış gibi değiştirilmez. Yol çözümü için yerleşim CSV'sini kullanın.
- Markdown ve beş tarihsel Python dosyasında gerekli bağlantı/yol düzeltmeleri
  yapıldı. Kaynak sürüm Git `cecd534`; tam yerel kopya/manifest Git dışı
  `var/refactor-backups/research-layout-01/` içindedir. Bu uzak backup değildir.
- Tarihsel betiklerin harici `/tmp` girdileri veya Git dışı büyük defterleri
  bu taşıma ile geri gelmez. Statik yol düzeltmesi bütün eski deneylerin yeniden
  çalıştırıldığı anlamına gelmez; yeni çıktıları önce Git dışı `var/`'a yazın.

## Okuma sınırı

Bu, dosya bazında yerleşim/bağlantı düzenlemesidir; her araştırma sonucunun
bilimsel yeniden doğrulaması değildir. Tarihli “canlı” politikalar bugünkü env
kanıtı; replay de gerçek Telegram teslimi sayılmaz. Eksik/sansürlü veri, native/
türetilmiş kaynak ve kontrol grubu farkları konu belgelerinde korunur.
