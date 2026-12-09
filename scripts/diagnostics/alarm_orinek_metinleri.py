"""v3 hedef alarm örnekleri: 5 senaryo için kanonik referans metinler.

Her metin, `scripts/diagnostics/alarm_senaryolari.py` içindeki bir senaryonun
karar iskeletinden yazıldı ve `validate_ai_commentary` sözleşmesinden uyarısız
geçiyor. Amaç: hem tasarım referansı hem testte kilitli örnek.

Kural özeti (v3):
  🧭 KARAR  — ilk cümlede yön + seviye + kapanışın konumu; ikinci cümlede tek gerekçe.
  📊 KANIT  — 3–4 madde: yapı, hacim, bölge, KAP.
  ⚖️ İTİRAZ — yalnız gerçek itiraz varsa; en fazla 2 cümle.
  📌 Eşikler — yalnız verideki seviyeler; bozulma / devam / teyit.

Kotarma listesi (eski canlı çıktılardan): ham enum (`KIRILIM_TEYITLI`),
`+OB/−OB` gibi yalın jargon, yuvarlanmamış ondalık, "klasik beklenti ile
çelişiyor" gibi sonucu gizleyen cümle, aynı TF'nin tekrarı, KAP/RVOL plumbing
gürültüsü.
"""

ORNEKLER = {
"ismen_4s_asagi": """🧭 KARAR
30,59 desteği kırıldı ↓; kapanış 30,42 ile bandın altında. Düşüş yönü kısa vadede tutarlı.

📊 KANIT
• Yapı: 1s ve 2s aşağı, 1g kontrol edilemedi.
• Hacim: 4s 2,05×, 1s 3,52× — kırılım hacimle geldi.
• Bölge: kapanışın altında kayıtlı OB yok.
• KAP: doğrulanamadı — arşiv bağlamı yok.

📌 Eşikler
• Bozulma: 4s kapanış 30,59 üzeri — kırılım geçersiz, banda dönüş.""",

"eregl_2s_aday": """🧭 KARAR
32,38 üst bandı denendi ↑ ama kapanış 31,75 ile bandın içinde; kırılım teyitsiz.

📊 KANIT
• Yapı: 1s çelişkili, 4s ve 1g kontrol edilemedi.
• Hacim: 1g 1,61× artış; 4s normal.
• Bölge: kapanış +OB 27,71–29,60 üstünde, bölge destek.
• KAP: doğrulanamadı — arşiv bağlamı yok.

⚖️ İTİRAZ
Kırılım mumu hacimsiz; teyit gelmediği sürece hareketin sürmesi kanıtlı değil.

📌 Eşikler
• Teyit: 2s kapanış 32,38 üstü — kırılım teyitli olur.""",

"sise_1s_retest": """🧭 KARAR
43,29 alt bandı kırıldı ↓, geri testte tuttu; kapanış 43,00 ile seviyenin altında kaldı.

📊 KANIT
• Yapı: 2s, 4s ve 1g kontrol edilemedi.
• Hacim: 1s 3,52× — kırılım ve retest hacimli geçti.
• Bölge: kapanış +OB 41,74–41,88 üstünde; destek. 45,07–45,25 direnç.
• KAP: doğrulanamadı — arşiv bağlamı yok.

📌 Eşikler
• Bozulma: 1s kapanış 43,29 üzeri — kırılım geçersiz.
• Devam: 1s kapanış 41,88 altı — sonraki destek açılır.""",

"asels_4s_celiski": """🧭 KARAR
129,80 üst bandı kırıldı ↑, kapanış 130,58 ile üstünde; kırılım teyitli.

📊 KANIT
• Yapı: 1s ve 2s yukarı, 1g kontrol edilemedi.
• Hacim: 4s 2,05×, 1s 3,52× — kırılım hacimle geldi.
• Bölge: kapanışın üstünde kayıtlı direnç yok.
• KAP: doğrulanamadı — arşiv bağlamı yok.

⚖️ İTİRAZ
1g dış yapısı hâlâ aşağı. Günlük kapanış üst bandın üstüne geçmezse kırılım kısa vadede kalır.

📌 Eşikler
• Bozulma: 4s kapanış 129,80 altı — kırılım geçersiz, banda dönüş.""",

"thyao_4s_temiz": """🧭 KARAR
327,80 üst bandı kırıldı ↑, kapanış 329,77 ile üstünde; kırılım teyitli.

📊 KANIT
• Yapı: 1s ve 2s yukarı, 1g kontrol edilemedi.
• Hacim: 4s 2,05×, 1s 3,52× — kırılım hacimle desteklendi.
• Bölge: kapanışın üstünde kayıtlı direnç yok.
• KAP: doğrulanamadı — arşiv bağlamı yok.

📌 Eşikler
• Bozulma: 4s kapanış 327,80 altı — kırılım geçersiz, banda dönüş.""",
}
