# Deploy kontrolü — 4 Aralık 2026

## Akış

- Blueprint: `scripts/install_deploy_dependencies.sh`, `python main.py`,
  `/health`; blueprint yalnızca onunla yönetilen servise uygulanır. Dashboard
  üzerinden oluşturulan mevcut servisin ayarları ayrıca kontrol edilmelidir.
- CI: Python `.python-version` (3.12), deploy bağımlılıkları, Ruff, pytest,
  çevrimdışı grafik doktoru, bağımsız regresyonlar ve gerçek entrypoint smoke.
- Deploy hook manuel ve yalnızca `main` için; HTTP 200/201/202 yalnız isteğin
  kabulüdür, dağıtımın başarıyla tamamlandığının kanıtı değildir.
- `/health` liveness, `/ready` başlangıç hazırlığı; bağımlılık sağlığı ve veri
  kalıcılığı ayrıca izlenmelidir. Salt okunur Supabase + geçici disk, teslim
  kuyruğunun ve diğer durumların deploy/restart arasında kalacağını garanti etmez.

## Düzeltilenler

- Kapanışta mum önbelleği kaydetmesi hata verirse son tarama, digest, mirror
  flush ve heartbeat adımlarının atlanması engellendi; her adım ayrı denenir.
  Hata loglanır, kayıt başarılıymış gibi gösterilmez. Bu, süreç zorla
  sonlandırılırsa veya geçici disk silinirse kalıcılık garantisi değildir.
- AI yorumundaki önceki kabul davranışı değişikliğiyle çelişen ve CI'ı
  durduran eski test güncellendi: 120 kelimeden uzun ama Telegram sınırına
  sığan yanıt korunur. Gerçek mesaj uzunluğu ve tehlikeli yönerge sınırları
  ayrıca test edilmeye devam eder.

## Yerel doğrulama

- Deploy kurulum betiği ve `pip check`: başarılı.
- Ruff: başarılı; tüm pytest: **5930 geçti, 43 atlandı**.
- Gerçek entrypoint HTTP smoke testleri ve deploy iş akışı/kapanış testleri:
  başarılı. Çevrimdışı doktor ve grafik: başarılı.
- `test_tarama_zamani.py`, `test_triangle.py`, `test_breakout.py`,
  `test_flag.py`, `test_pennant.py`: başarılı.
- Sandbox Python **3.11** kullanıyor; Render/CI Python **3.12** olduğundan bu
  koşu birebir sürüm eşliği veya gerçek Render deploy testi değildir. Canlı
  Yahoo, Gemini, wrapper, Telegram ve Supabase erişimleri denenmemiştir.

## Canlıda kontrol

1. Dashboard'da build komutunun `bash scripts/install_deploy_dependencies.sh`,
   start komutunun `python main.py` ve health yolunun `/health` olduğunu kontrol
   et. Kullanıcı logunda eski `pip install -r requirements.txt` komutu
   göründüğü için blueprint değişikliklerinin mevcut servise uygulanmış olduğu
   varsayılmamalı.
2. Onaylanan commit dağıtıldıktan sonra Render Deploys ile `/health` içindeki
   commit değerini karşılaştır; `/ready` ve başlangıç logunu da kontrol et.
3. Gemini 404, Yahoo spot/vadeli ayrımı ve Supabase yazma/kalıcılık tercihleri
   canlı yapılandırma ve sağlayıcı erişimiyle ayrıca doğrulanmalıdır.
