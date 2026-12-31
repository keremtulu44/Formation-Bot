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


# --------------------------------------------------------------------------- #
# 6. Süreç havuzu zaman aşımları: askıda işçi soruyu sessizce bekletmemeli
# --------------------------------------------------------------------------- #


class _AskidaFuture:
    """result(timeout=...) her zaman TimeoutError fırlatan sahte future."""

    def __init__(self, kayit):
        self._kayit = kayit
        self.iptal_edildi = False

    def result(self, timeout=None):
        self._kayit.append(timeout)
        raise TimeoutError("işçi askıda")

    def cancel(self):
        self.iptal_edildi = True
        return True

    def add_done_callback(self, islev):
        islev(self)


class _SahteHavuz:
    def __init__(self):
        self.zaman_asimlari = []

    def submit(self, _islev, *_args):
        return _AskidaFuture(self.zaman_asimlari)


def test_album_surec_zaman_asimi_kareyi_seriden_uretir(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("EGITIM_PARALEL", "surec")
    monkeypatch.setattr(eg, "ALBUM_TF_SUREC_SINIRI_SN", 7)
    havuz = _SahteHavuz()
    monkeypatch.setattr(eg, "_HAVUZ", havuz)

    cizilen = []
    monkeypatch.setattr(eg, "_draw", lambda soru, tf, end, path, **kw: cizilen.append(tf) or None)
    q = SimpleNamespace(
        sembol="ASTOR",
        positions={tf: 10 for tf in eg.TFS},
        snapshots={},
    )

    paths, captions = eg.album_hazirla(q, tmp_path)

    # Her TF havuzda zaman aşımına uğradı, kareler seriden üretildi.
    assert havuz.zaman_asimlari == [7] * len(eg.TFS)
    assert cizilen == list(eg.TFS)
    assert paths == [str(tmp_path / (tf + ".png")) for tf in eg.TFS]
    assert len(captions) == len(eg.TFS)


def test_motor_on_basla_zaman_asimi_katili_dusurmez(monkeypatch):
    monkeypatch.setenv("EGITIM_PARALEL", "surec")
    monkeypatch.setattr(eg, "MOTOR_ON_SUREC_SINIRI_SN", 9)
    havuz = _SahteHavuz()
    monkeypatch.setattr(eg, "_HAVUZ", havuz)

    katil = eg._motor_on_basla(object())
    katil()  # raise etmemeli: domain albümü seriden hesaplar

    assert havuz.zaman_asimlari == [9] * len(eg.TFS)


def test_havuz_isci_sayisi_bellege_gore_sinirlanir(monkeypatch):
    # 4 işçi yalnız ≥2 GiB boş bellekte; dar kutuda OOM riskine karşı 1-2.
    for bos, beklenen in (
        (3 * 1024 ** 3, len(eg.TFS)),
        (1024 ** 3, 2),
        (256 * 1024 ** 2, 1),
        (0, len(eg.TFS)),  # ölçüm yoksa tam kadro (yerel yol)
    ):
        monkeypatch.setattr(eg, "_bos_bellek", lambda bos=bos: bos)
        assert eg._havuz_isci_sayisi() == beklenen


def test_motor_on_basla_seri_zaman_asimi_katili_dusurmez(monkeypatch):
    # Seri modda da katil() askıda motor thread'ini sonsuza dek beklemesin.
    monkeypatch.setenv("EGITIM_PARALEL", "yok")
    monkeypatch.setattr(eg, "MOTOR_ON_SUREC_SINIRI_SN", 0.2)
    birak = threading.Event()

    def takilan(_soru):
        birak.wait(30)

    monkeypatch.setattr(eg, "_motor_on_hesap", takilan)
    katil = eg._motor_on_basla(object())
    try:
        baslangic = time.monotonic()
        katil()  # ~0.2 sn bekleyip dönmeli; raise etmemeli
        assert time.monotonic() - baslangic < 10
    finally:
        birak.set()


# --------------------------------------------------------------------------- #
# 7. Alarm çapası: geçmiş yapısal kırılımın öncesi anchorlanır
# --------------------------------------------------------------------------- #


def _sentetik_kirilim_frame(close_son: float):
    import pandas as pd

    # Swing high bar 5'te (110); kapanışlar bar 19'a kadar 110'u geçemez,
    # son barda (20) close_son ile kırılım denenir.
    kapanis = [100, 101, 102, 103, 105, 106, 104, 103, 104, 105, 106, 107, 108, 109, 109, 110, 109, 110, 110, 110, close_son]
    yuksek = [102, 103, 104, 106, 108, 110, 108, 106, 107, 108, 109, 109, 109, 110, 110, 111, 111, 112, 111, 112, 113]
    dusuk = [98, 99, 100, 101, 103, 104, 102, 101, 102, 103, 104, 105, 106, 107, 106, 108, 107, 108, 107, 108, 110]
    return pd.DataFrame(
        {"open": kapanis, "high": yuksek, "low": dusuk, "close": kapanis, "volume": [1000] * len(kapanis)},
        index=pd.date_range("2026-01-01", periods=len(kapanis), freq="h", tz="UTC"),
    )


def test_alarm_anchor_indeksleri_kirilim_oncesini_isaretler():
    """Swing high (bar 5, +2'de teyit) bar 20'de kapanışla kırılır:
    anchor kırılımın 8 bar gerisi (12), formasyon bacağı 7 bar."""
    assert eg._alarm_anchor_indeksleri(_sentetik_kirilim_frame(112)) == [12]
    # Kırılım yoksa çapa da yok.
    assert eg._alarm_anchor_indeksleri(_sentetik_kirilim_frame(105)) == []


def test_aday_havuzu_alarm_capali_adaylar_icerir():
    sonuc_havuz = eg._aday_havuzu("ASTOR", None, 8, cache={})
    assert sonuc_havuz and sonuc_havuz[0]
    havuz = sonuc_havuz[0]
    anchra = set(eg._alarm_anchor_indeksleri(eg.tf_frame("ASTOR", "1h")))
    alarm = [a for a in havuz if len(a) > 6 and a[6]]
    assert alarm, "havuzda alarm-çapalı aday kalmadı"
    assert all(a[0]["1h"] in anchra for a in alarm)
    assert [a[1] for a in havuz] == sorted(a[1] for a in havuz)


def test_secim_alarm_capaliyi_izgara_adayina_tercih_eder(monkeypatch):
    """Bağlam uygunluğu eşitken alarm-çapalı aday yüksek kaliteli ızgarayı yener."""
    import pandas as pd

    t1 = pd.Timestamp("2026-01-01 10:00", tz="UTC")
    t2 = pd.Timestamp("2026-01-01 11:00", tz="UTC")
    izgara = ({"1h": 100, "2h": 50, "4h": 25, "1d": 10}, t1, "yukarı", "yukarı", 2.0, 0.9, False)
    capa = ({"1h": 101, "2h": 51, "4h": 26, "1d": 11}, t2, "yukarı", "yukarı", 1.0, 0.3, True)
    frames = {tf: None for tf in eg.TFS}
    monkeypatch.setattr(eg, "_aday_havuzu", lambda *a, **k: ([izgara, capa], frames, frames))
    durum = eg.SecimDurumu(rng=random.Random(3))
    durum.kota = ["yukarı"]  # tek eleman: kota-yolu kontrolü atlanır

    q = eg.soru_sec("ASTOR", durum=durum)

    assert q.positions["1h"] == 101


# --- 8. Seçim durumu kalıcılığı (restart'ta rotasyon sıfırlanmasın) ----


def _secim_gecici_durum(monkeypatch, tmp_path):
    """Modül-geneli `_SECIM`'i yalıtılmış bayraklarla hazırlar."""
    monkeypatch.setenv("FB_SECIM_DURUMU", str(tmp_path))
    s = eg._SECIM
    monkeypatch.setattr(s, "_disk_yuklendi", False)
    monkeypatch.setattr(s, "_ilk_acilis_rastgele", False)
    s.kota, s.sembol_hedef = [], None
    s.sembol_sira, s.ufuk_sira = 0, 0
    s.son_ancor.clear()
    return s


def test_secim_durumu_diski_yazar_ve_yukler(monkeypatch, tmp_path):
    s = _secim_gecici_durum(monkeypatch, tmp_path)
    eg._secim_durumunu_diskten_yukle(s)
    assert s._ilk_acilis_rastgele is True  # dosya yok: ilk açılış

    s.kota = ["yukarı", "aşağı"]
    s.ufuk_sira = 5
    s.sembol_sira = 3
    s.sembol_hedef = "AKFYE"
    s.son_ancor["AEFES"] = eg.pd.Timestamp("2026-01-15 10:00", tz="UTC")
    eg._secim_durumunu_yazili_tut(s)

    assert (tmp_path / "egitim_secim_durumu.json").exists()

    # "Restart": bayraklar sıfırlanıp diskten yeniden yükle.
    s.kota, s.sembol_hedef = [], None
    s.sembol_sira, s.ufuk_sira = 0, 0
    s._disk_yuklendi = False
    s._ilk_acilis_rastgele = False
    eg._secim_durumunu_diskten_yukle(s)

    assert s.kota == ["yukarı", "aşağı"]
    assert s.ufuk_sira == 5
    assert s.sembol_sira == 3
    assert s.sembol_hedef == "AKFYE"
    assert s.son_ancor == {"AEFES": eg.pd.Timestamp("2026-01-15 10:00", tz="UTC")}
    assert s._ilk_acilis_rastgele is False


def test_secim_durumu_enjekte_duruma_dokunmaz(monkeypatch, tmp_path):
    monkeypatch.setenv("FB_SECIM_DURUMU", str(tmp_path))
    durum = eg.SecimDurumu(rng=random.Random(1))
    durum.sembol_sira = 7
    eg._secim_durumunu_diskten_yukle(durum)
    eg._secim_durumunu_yazili_tut(durum)
    assert durum._disk_yuklendi is False
    assert durum.sembol_sira == 7
    assert not (tmp_path / "egitim_secim_durumu.json").exists()


def test_ilk_acilis_rastgele_baslangic_sembolu(monkeypatch, tmp_path):
    """Kalıcı kayıt yokken otomatik seçim alfabetik ilke (AEFES)
    kilitlenmez; rastgele başlangıç sembolünden başlar."""
    s = _secim_gecici_durum(monkeypatch, tmp_path)
    eg._secim_durumunu_diskten_yukle(s)
    assert s._ilk_acilis_rastgele is True

    class _ShimRandom:
        def __init__(self, seq):
            self._seq = list(seq)

        def shuffle(self, x):
            x.reverse()

        def randrange(self, n):
            return 5

    q = eg.soru_sec("", rng=_ShimRandom([0]), durum=s)
    semboller = [x for x in eg.arsiv_sembolleri(None) if eg.sembol_turu(x) == "hisse"]
    assert q.sembol == semboller[5]
    assert s._ilk_acilis_rastgele is False
    # Başarılı seçim durumu diske yazdı; restart sonrası aynı kaynaktan sürer.
    kayit = eg.json.loads(
        (tmp_path / "egitim_secim_durumu.json").read_text(encoding="utf-8")
    )
    assert kayit["sembol_hedef"] == q.sembol
