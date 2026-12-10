"""Alarm odaklı kısa yorum örnekleri.

Örnekler yalnızca ilgili senaryoda mevcut olan yapısal rolü anlatır; fiyat
seviyesi tekrarlamaz, eksik KAP verisinden sonuç çıkarmaz ve bir TF'in hacmini
başka TF'lere genellemez. Canlı alarm şeması: BAĞLAM + İZLENECEK; doğrulanmış
KAP/mali kayıt gerçekten varsa üçüncü bölüm eklenebilir.
"""

ORNEKLER = {
    "ismen_4s_asagi": """🧠 BAĞLAM
Dört saatlik aşağı kırılım kısa zaman dilimlerinde de destek buluyor; mevcut veride bu, ana tetik yönünün yerel ölçekte tutarlı olduğunu gösteriyor. Günlük yapı belirlenemediğinden bunu daha geniş eğilimin değiştiği şeklinde okumak mümkün değil.

⚠️ İZLENECEK
Kırılımın kendi zaman dilimindeki hacmi olağan seviyenin üzerinde; bu, tetik mumunu destekler ama sonraki mumların devamını garanti etmez. Günlük doğrulama olmadığı için etkinin kapsamı ana zaman dilimiyle sınırlı tutulmalı.""",

    "eregl_2s_aday": """🧠 BAĞLAM
İki saatlik üst bant denemesi kapanışta teyit almamış; dolayısıyla bu, tamamlanmış bir kırılımdan çok izlenmesi gereken bir aday. Daha kısa yapı karışık olduğundan tek başına tetik, yönün yerleştiğini göstermiyor.

⚠️ İZLENECEK
Günlük hacim bilgisi iki saatlik tetik mumunun teyidi yerine geçmez. Daha uzun yapı belirlenemediği için olası devamı veya geniş eğilime etkisini kesinleştirecek veri yok.""",

    "sise_1s_retest": """🧠 BAĞLAM
Bir saatlik aşağı kırılımın ardından geri testte seviyenin altında kalınması, kısa vadeli olayın şimdilik korunduğunu gösteriyor. Üst zaman dilimleri belirlenemediğinden bu hareketin daha geniş yapıyı değiştirdiği sonucu çıkarılamaz.

⚠️ İZLENECEK
Yüksek görünen hacim yalnızca bir saatlik son kapanmış mumun kendi geçmişine göredir. Bu teyidi iki, dört saatlik veya günlük hacim kanıtı gibi yorumlamamak gerekir.""",

    "asels_4s_celiski": """🧠 BAĞLAM
Dört saatlik yukarı kırılım kısa TF yapılarından destek alıyor; ancak günlük dış yapının ters yönde kalması, tetik ile geniş görünüm arasında ayrışma olduğunu gösteriyor. Bu nedenle olay kısa vadeli güçlenme anlatır, tek başına günlük dönüşü değil.

⚠️ İZLENECEK
Günlük kapanışla teyit verilmediği sürece karşıt dış yapı önemini korur. Dört saatlik kırılım hacmi kendi TF verisiyle değerlendirilmelidir; alt TF hacmi günlük uyuşmazlığı ortadan kaldırmaz.""",

    "thyao_4s_temiz": """🧠 BAĞLAM
Dört saatlik yukarı kırılım, mevcut kısa zaman dilimi yapılarıyla aynı yönde ve ana TF'de teyitli. Bu, tetik çevresinde yerel uyumu güçlendiriyor; yine de günlük veri belirlenemediğinden geniş eğilim hakkında hüküm vermiyor.

⚠️ İZLENECEK
Kırılım hacmi ana zaman diliminde destekleyici görünse de bu yalnızca kapanmış tetik mumuna aittir. Sonraki hareketin sürmesi veya günlük yapının değişmesi ayrıca doğrulanmış değil.""",
}
