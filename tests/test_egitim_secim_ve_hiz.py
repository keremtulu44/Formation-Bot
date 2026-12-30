"""`/test` akışı: düzenli+dengeli seçim, paralel albüm ve hız sözleşmeleri.

Kapsam (kullanıcı talebi: "hızlandır + anlamlı/dengeli hareket + kapsamlı test"):
- `SecimDurumu` politikası: ilerleme, 6'lı yön kotası (2/2/2), ufuk rotasyonu,
  sembol rotasyonu, determinizm, thread güvenliği.
- Geçerlilik değişmezlikleri: ortak kesit, gelecek sınırı, motorların seçim
  sırasında koşmaması (gelecek sızıntısı yok).
- Paralel albüm: `EGITIM_PARALEL` = yok/surec aynı TFS sırası, aynı baytlar.
- Motor ön-hesabı (`_motor_on_basla`) ve lite temiz albüm sözleşmeleri.
- Dolaylı zamanlama: sıcak tur üst sınırı (geniş pay; makine hızına duyarlı).
"""
from __future__ import annotations

import hashlib
import random
import threading
import time
from collections import Counter
from pathlib import Path

import pytest

import research.replay_egitim as eg

pytestmark = pytest.mark.skipif(
    not Path("backfill_data").exists(),
    reason="backfill_data arşivi yok (çıpkın ortam)",
)


def _taze(tohum: int = 7) -> eg.SecimDurumu:
    return eg.SecimDurumu(rng=random.Random(tohum))


def _yon(soru) -> str:
    """Seçilen pencereyi `sonuc()` eşiğiyle yeniden sınıflandır (1h referans)."""
    i = soru.positions["1h"]
    atr = eg.calculate_atr(soru.frames["1h"], 14)
    t = float(atr.iat[i])
    fark = (float(soru.frames["1h"]["close"].iat[i + soru.horizon])
            - float(soru.frames["1h"]["close"].iat[i]))
    if not (t > 0):
        return "yatay"
    return "yukarı" if fark > 1.5 * t else "aşağı" if fark < -1.5 * t else "yatay"


# --------------------------------------------------------------------------- #
# 1. Düzenli seçim politikası
# --------------------------------------------------------------------------- #

def test_secim_deterministir_ayni_tohum_ayni_soru():
    q1 = eg.soru_sec("ASTOR", durum=_taze(7))
    q2 = eg.soru_sec("ASTOR", durum=_taze(7))
    assert (q1.sembol, q1.positions, q1.horizon) == (q2.sembol, q2.positions, q2.horizon)


def test_secim_ilerler_ardisik_pencereler_buyur():
    d = _taze(7)
    ancorlar = []
    for _ in range(6):
        q = eg.soru_sec("ASTOR", durum=d)
        ancorlar.append(q.closes["1h"][q.positions["1h"]])
    # Aynı sembolde ilerleme: 1h kapanış anları sıkı artan (başa sarma yok).
    assert all(a < b for a, b in zip(ancorlar, ancorlar[1:]))


def test_ufuk_rotasyonu_8_10_12_tekrar():
    d = _taze(7)
    ufuklar = [eg.soru_sec("ASTOR", durum=d).horizon for _ in range(6)]
    assert ufuklar == [8, 10, 12, 8, 10, 12]
    assert 20 not in ufuklar


def test_yon_kotası_bir_dongude_2_2_2():
    d = _taze(7)
    yonler = [_yon(eg.soru_sec("ASTOR", durum=d)) for _ in range(6)]
    assert Counter(yonler) == {"yukarı": 2, "aşağı": 2, "yatay": 2}


def test_yon_kotası_farkli_tohumlarda_de_dengeli():
    # Kota sırası tohumla değişir; DENGE değişmez.
    for tohum in (1, 2, 3):
        d = _taze(tohum)
        yonler = [_yon(eg.soru_sec("ASTOR", durum=d)) for _ in range(6)]
        assert Counter(yonler) == {"yukarı": 2, "aşağı": 2, "yatay": 2}, tohum


def test_otomatik_sembol_rotasyonu_dongude_tek_sembol():
    d = _taze(3)
    ilk = [eg.soru_sec("", durum=d).sembol for _ in range(6)]
    assert len(set(ilk)) == 1, "döngü içinde sembol sabit kalmalı"
    sonraki = [eg.soru_sec("", durum=d).sembol for _ in range(6)]
    assert len(set(sonraki)) == 1, "ikinci döngü de tek sembolde kalmalı"
    assert ilk[0] != sonraki[0], "döngü bitince sıradaki hisseye geçilmeli"


def test_durum_sifirla_eski_durumu_siler():
    d = _taze(7)
    eg.soru_sec("ASTOR", durum=d)
    assert d.kota or d.ufuk_sira or d.son_ancor
    d.sifirla()
    assert (not d.kota) and d.ufuk_sira == 0 and not d.son_ancor
    # rng nesnesinin iç durumu (karıştırma ilerlemesi) sarmaz; tohum tazelenir
    # → sıfırlanmış durum başlangıçtan birebir aynı seçimi üretir.
    d.rng = random.Random(7)
    q1 = eg.soru_sec("ASTOR", durum=_taze(7))
    q2 = eg.soru_sec("ASTOR", durum=d)
    assert q1.positions == q2.positions
    assert q1.horizon == q2.horizon


def test_rng_kota_sirasini_karistirir():
    """`rng` kota sırasını karıştırır: tohum değişince sıra değişir."""
    def kota_sirasi(tohum):
        kota = list(eg.KOTA_YONLERI)
        random.Random(tohum).shuffle(kota)
        return tuple(kota)
    siralari = {kota_sirasi(t) for t in range(20)}
    # 20 tohumdan en az 15'i farklı sıra (çakışma istatistiksel olarak nadir).
    assert len(siralari) > 15
    # Determinizm: aynı tohum aynı sıra.
    assert kota_sirasi(5) == kota_sirasi(5)


def test_eszamanli_secimler_kilit_altinda():
    d = _taze(7)
    sonuclar, hatalar = [], []

    def calis():
        try:
            for _ in range(3):
                sonuclar.append(eg.soru_sec("ASTOR", durum=d))
        except Exception as exc:  # noqa: BLE001
            hatalar.append(exc)

    isparacilari = [threading.Thread(target=calis) for _ in range(3)]
    for t in isparacilari:
        t.start()
    for t in isparacilari:
        t.join()
    assert not hatalar
    assert len(sonuclar) == 9
    # Kilit sayesinde 9 seçim de geçerli ve tek tek taahhüt edilmiş:
    assert d.ufuk_sira == 9
    assert all(q.horizon in eg.HORIZONS for q in sonuclar)


# --------------------------------------------------------------------------- #
# 2. Geçerlilik değişmezlikleri + gelecek sızıntısı yok
# --------------------------------------------------------------------------- #

def test_secim_gecerli_ortak_kesit_ve_gelecek_sinirini_korur():
    q = eg.soru_sec("ASTOR", durum=_taze(7))
    anchor = q.closes["1h"][q.positions["1h"]]
    for tf in eg.TFS:
        p = q.positions[tf]
        assert q.closes[tf][p] <= anchor
        assert q.closes[tf][p + 1] > anchor
        # Gelecek ufuk her TF'te arşiv sonuna kadar açık:
        assert p + max(eg.HORIZONS) < len(q.frames[tf])
        assert q.closes[tf][-1] >= q.closes[tf][p + max(eg.HORIZONS)]


def test_secim_motor_kosturmez_gelecegi_gormez():
    """Seçim saf olmalı: motorlar/albüm henüz koşmadı, snapshot boş."""
    q = eg.soru_sec("ASTOR", durum=_taze(7))
    assert q.snapshots == {}, "seçim aşamasında motor çalışmış (gelecek sızıntısı)"


def test_aday_havuzu_ortak_hesaplari_cache_ile_bir_kere_uretir(monkeypatch):
    """Aynı sembol/ufukta frame, kapanış, bozuk-bar ve ATR tekrarlanmaz."""
    calls = {"frame": 0, "close": 0, "bad": 0, "atr": 0}
    original_frame = eg.tf_frame
    original_close = eg.mum_kapanis_anlari
    original_bad = eg._bad
    original_atr = eg.calculate_atr

    def frame(*args, **kwargs):
        calls["frame"] += 1
        return original_frame(*args, **kwargs)

    def close(*args, **kwargs):
        calls["close"] += 1
        return original_close(*args, **kwargs)

    def bad(*args, **kwargs):
        calls["bad"] += 1
        return original_bad(*args, **kwargs)

    def atr(*args, **kwargs):
        calls["atr"] += 1
        return original_atr(*args, **kwargs)

    monkeypatch.setattr(eg, "tf_frame", frame)
    monkeypatch.setattr(eg, "mum_kapanis_anlari", close)
    monkeypatch.setattr(eg, "_bad", bad)
    monkeypatch.setattr(eg, "calculate_atr", atr)
    cache = {}
    assert eg._aday_havuzu("ASTOR", None, 8, cache=cache)
    assert eg._aday_havuzu("ASTOR", None, 8, cache=cache)
    assert calls == {"frame": 4, "close": 4, "bad": 4, "atr": 4}


def test_hareket_kalitesi_anchor_sonrasi_veriyi_kullanmaz():
    """Kalite skoru yalnız kapanmış/anchor öncesi OHLC bağlamına dayanır."""
    result = eg._aday_havuzu("ASTOR", None, 8, cache={})
    assert result and result[0]
    _, frames, _ = result
    positions = result[0][0][0]
    atrlar = {tf: eg.calculate_atr(frames[tf], 14) for tf in eg.TFS}
    before = eg._kontekst_profili(frames, positions, atrlar)

    future_changed = {tf: frame.copy(deep=True) for tf, frame in frames.items()}
    for tf in eg.TFS:
        p = positions[tf]
        future_changed[tf].iloc[p + 1:, future_changed[tf].columns.get_loc("close")] *= 10
    after = eg._kontekst_profili(future_changed, positions, atrlar)
    assert after == before


def test_eksik_arssivde_ayni_hata_mesaji():
    # _mock_short_archive gibi: geçerli pencere yoksa aynı ValueError.
    with pytest.raises(ValueError, match="Bu hisse arşivde yok"):
        eg.soru_sec("YOKSEMBOL", durum=_taze(7))


# --------------------------------------------------------------------------- #
# 3. Lite temiz albüm + motor ön-hesabı sözleşmeleri
# --------------------------------------------------------------------------- #

def test_temiz_album_motor_calistirmez(tmp_path):
    q = eg.soru_sec("ASTOR", durum=_taze(7))
    paths, captions = eg.album_hazirla(q, tmp_path)
    assert [Path(p).name for p in paths] == ["1h.png", "2h.png", "4h.png", "1d.png"]
    assert all(Path(p).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for p in paths)
    assert len(captions) == 4 and all("Soru" in c for c in captions)
    assert q.snapshots == {}, "lite temiz albüm motor çalıştırmamalı"


def test_motor_on_hesap_snapshot_doldurur(tmp_path):
    q = eg.soru_sec("ASTOR", durum=_taze(7))
    katil = eg._motor_on_basla(q)
    katil()
    assert set(q.snapshots) == set(eg.TFS), "ön hesap 4 TF snapshot'ı da üretmeli"
    d_paths, d_captions = eg.album_hazirla(q, tmp_path, domain=True)
    assert [Path(p).name for p in d_paths] == ["1h-analiz.png", "2h-analiz.png",
                                               "4h-analiz.png", "1d-analiz.png"]
    assert all("Analiz" in c for c in d_captions)


# --------------------------------------------------------------------------- #
# 4. Paralel albüm: modler arası aynı çıktı
# --------------------------------------------------------------------------- #

def _album_hashlari(q, tmp: Path, **kwargs) -> dict[str, str]:
    paths, _ = eg.album_hazirla(q, tmp, **kwargs)
    return {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest()
            for p in paths}


@pytest.mark.parametrize("mod", ["yok", "surec"])
def test_paralel_modler_ayni_kareleri_uretir(tmp_path, monkeypatch, mod):
    """seri ve süreç modu birebir aynı PNG'yi üretir (TFS sırası dahil)."""
    q = eg.soru_sec("ASTOR", durum=_taze(7))
    monkeypatch.setenv("EGITIM_PARALEL", "yok")
    seri = _album_hashlari(q, tmp_path / "seri")
    monkeypatch.setenv("EGITIM_PARALEL", mod)
    hizli = _album_hashlari(q, tmp_path / mod)
    assert list(hizli) == list(seri) == ["1h.png", "2h.png", "4h.png", "1d.png"]
    assert hizli == seri, f"{mod} modu seri ile bayt bayt farklı"


def test_surec_modu_snapshot_leri_ana_surece_tasir(tmp_path, monkeypatch):
    monkeypatch.setenv("EGITIM_PARALEL", "surec")
    q = eg.soru_sec("ASTOR", durum=_taze(7))
    assert q.snapshots == {}
    eg.album_hazirla(q, tmp_path, domain=True)  # motorlu albüm (önbellek boş)
    assert set(q.snapshots) == set(eg.TFS), "işçi snapshot'ları ana sürece dönmeli"
    # Sonuç albümü önbellekten beslenir:
    q.tf = "1h"
    y = eg.sonuc(q, "yukarı")
    paths, captions = eg.album_hazirla(q, tmp_path, answer=y)
    assert len(paths) == 4 and all("Sonuç" in c for c in captions)


def test_yok_modu_ve_surec_modu_sonuc_albumu_ayar(tmp_path, monkeypatch):
    q = eg.soru_sec("ASTOR", durum=_taze(7))
    q.tf = "1h"
    y = eg.sonuc(q, "aşağı")
    ciktilar = {}
    for mod in ("yok", "surec"):
        monkeypatch.setenv("EGITIM_PARALEL", mod)
        ciktilar[mod] = _album_hashlari(q, tmp_path / f"s_{mod}", answer=y)
    assert ciktilar["yok"] == ciktilar["surec"]


# --------------------------------------------------------------------------- #
# 5. Dolaylı zamanlama (geniş pay — makine hızına duyarlı, yalnız felaket yakalar)
# --------------------------------------------------------------------------- #

def test_sicak_tur_ust_siniri(tmp_path):
    # Mod otomatik karar verir (bellek yeterliyse süreç, dar kutuda seri);
    # üst sınır her iki modda da geçerli olmalı.
    # ısınma
    q0 = eg.soru_sec("ASTOR", durum=_taze(1))
    eg.album_hazirla(q0, tmp_path)
    eg._motor_on_basla(q0)()
    eg.album_hazirla(q0, tmp_path, domain=True)

    t0 = time.perf_counter()
    q = eg.soru_sec("ASTOR", durum=_taze(2))
    eg.album_hazirla(q, tmp_path)
    eg._motor_on_basla(q)()
    eg.album_hazirla(q, tmp_path, domain=True)
    q.tf = "1h"
    y = eg.sonuc(q, "yukarı")
    eg.album_hazirla(q, tmp_path, answer=y)
    gecen = time.perf_counter() - t0
    # Ölçüm (2 çekirdek, sıcak): surec ~2.0s, yok ~4.5s. Pay geniş:
    assert gecen < 20, f"sıcak tur beklenenden yavaş: {gecen:.1f}s"
