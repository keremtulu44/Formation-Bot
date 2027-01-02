# Bağımsız regresyon scriptleri (`tests/regresyon/`)

Bu dizindeki dosyalar **pytest testi değil, bağımsız script'tir**: pytest toplamaz
(`test_*.py` ad deseniyle uyuşmazlar), elle koşulurlar ve başarısız kontrol
non-zero çıkış koduyla döner.

Neden `tests/` kökünde `test_*.py` olarak değiller: pytest onları topladığında
modül düzeyindeki kodları koşar ve `sys.exit(1)` tüm pytest koşusunu
`INTERNALERROR` ile çökertir (2026-10-26'ya kadar CI'da hiç koşmuyorlardı).
Kök dizindeki eski `tests/test_<ad>.py` adları bu yüzden 2 Ocak 2027'de buraya
taşındı; `pytest.ini` artık `--ignore` listesi taşımıyor.

## Çalıştırma

```bash
python tests/regresyon/tarama_zamani.py   # Faz 1+2 zamanlama + ölü formasyon (102 kontrol)
python tests/regresyon/triangle.py        # üçgen
python tests/regresyon/breakout.py        # kırılım lifecycle
python tests/regresyon/flag.py            # bayrak
python tests/regresyon/pennant.py         # flama
python tests/regresyon/accuracy.py        # sentetik + random + shuffle doğruluk ölçümü
python tests/regresyon/forward.py         # ileri test (bot_data önbelleği)
```

Hepsi depo kökünden koşulmalıdır (bazıları `main.py` ve `bot/` kaynak metnine
göreli yolla bakar). CI bunları `.github/workflows/ci.yml` içinde ayrı adımlarla
koşar: `tarama_zamani.py` tek adımda, diğer dört formasyon scripti birlikte.

`breakout.py` ve `tarama_zamani.py`, `triangle.py`'deki sentetik üreticileri
modül olarak kullanır (`from triangle import ...`); bu yüzden aynı dizindedirler.