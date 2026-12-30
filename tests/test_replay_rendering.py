# -*- coding: utf-8 -*-
"""Test modu render sözleşmesi — premium İngilizce mum karesi, gelecek sızmaz.

2026-12-20 brief'i ile test karesi artık `egitim_grafik` ile çizilir: nötr
içerik PNG'si (mumlar; domain karesinde nesnel OB/FVG + BOS/CHoCH), video
metinleri (soru/CTA/sonuç) ayrı `uzer_katman` katmanında, sabit 16:9, tahmin
işareti dikey çizgisiz. Normal alarm hattının `grafik.ciz`
eşitlik/koruma testleri bu dosyadan KALDIRILMADI — ilk iki test orijinal
sözleşmeyi (normal hattla birebirlik + nedensel kesim) korur.
"""
from __future__ import annotations

import datetime
import random
import re
from copy import deepcopy

import pytest

from research import replay_egitim as eg


@pytest.fixture
def question():
    return eg.soru_sec("ASTOR", rng=random.Random(7))


def _prod(**ek):
    """Test modunun `_draw` için kullandığı sabit bayraklar."""
    import egitim_grafik

    bayrak = {"kare_mum": egitim_grafik.mum_sayisi(),
              "formasyon_tara": False, "stabil": False}
    bayrak.update(ek)
    return bayrak


def _iz_yakala(monkeypatch, cagri):
    """Çizim sırasında görünür metin + katman izlerini toplar (tek kare)."""
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    from matplotlib.patches import Polygon, Rectangle
    from matplotlib.text import Text

    import egitim_grafik

    iz = {"metinler": [], "bolge": 0, "olay": 0, "isaret": 0, "dikey": []}
    savefig = Figure.savefig

    def capture(fig, *args, **kwargs):
        fig.canvas.draw()
        iz["metinler"] = [t.get_text() for t in fig.findobj(match=Text)
                          if t.get_visible() and t.get_text()]
        iz["bolge"] = sum(1 for p in fig.findobj(match=Rectangle)
                          if p.get_gid() == egitim_grafik.BOLGE_GID)
        iz["isaret"] = sum(1 for p in fig.findobj(match=Polygon)
                           if p.get_gid() == egitim_grafik.ISARET_GID)
        iz["olay"] = sum(1 for a in fig.findobj()
                         if getattr(a, "get_gid", lambda: None)() == "egitim-olay")
        # Tahmin NOKTASI dikey çizgiyle işaretlenmemeli (kullanıcı isteği):
        # neredeyse tam boy, sabit x'li çizgi varsa kaydedilir. Eksen omurgaları
        # (Spine) ve görünmez sanatçılar hariç — onlar her karededir.
        from matplotlib.spines import Spine

        for eksen in fig.axes:
            alt, ust = eksen.get_ylim()
            for cizgi in eksen.findobj(match=Line2D):
                if isinstance(cizgi, Spine) or not cizgi.get_visible():
                    continue
                xs = list(cizgi.get_xdata())
                ys = list(cizgi.get_ydata())
                if len(xs) >= 2 and len(set(xs)) == 1 and ys and \
                        (max(ys) - min(ys)) > 0.9 * (ust - alt):
                    iz["dikey"].append(xs[0])
        return savefig(fig, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", capture)
    sonuc = cagri()
    if isinstance(sonuc, tuple) and len(sonuc) == 2 and isinstance(sonuc[1], dict):
        sonuc = sonuc[1]          # kare_ciz (yol, meta) → yalnız meta
    return sonuc, iz


def _harfli(metinler):
    """Yalnız harf içeren etiketler (fiyat sayıları yıl kontrolüne girmez)."""
    return [t for t in metinler if re.search(r"[A-Za-z]", t)]


def _ingilizce_ve_gizli(metinler):
    """Ortak metin denetimi: İngilizce, yıl/saat/ATR/analiz sızıntısı yok."""
    katilmis = "\n".join(metinler)
    assert not re.search(r"[çğıöşüÇĞİÖŞÜ]", katilmis), katilmis
    for yasak in ("TAHMİN", "tarihler gizli", "Destek", "Direnç",
                  "formasyon", "Alçalan", "EĞİTİM", "Kesikli çizgi"):
        assert yasak not in katilmis, yasak
    harfli = "\n".join(_harfli(metinler))
    assert not re.search(r"20\d{2}", harfli), harfli      # yıl gizli
    assert not re.search(r"\b\d{1,2}:\d{2}\b", harfli), harfli  # saat gizli
    assert "±" not in katilmis                            # ATR eşiği soruda sızmasın


# ---------------------------------------------------------------- normal hatt


def test_default_snapshot_still_matches_normal_analysis_and_view(
        question, monkeypatch, tmp_path):
    """Varsayılan bayraklarla replay görüntüsü normal `/grafik` hattıyla eşit.

    Araştırma betikleri (`stabil_arrow_examples` vb.) bu yola bağlıdır; test
    modunun bayrak değişikliği varsayılan davranışı BOZMAZ.
    """
    from copy import deepcopy as kopya

    import chart_experience
    import domain_engines.runner as runner
    import grafik
    import grafik_uret

    monkeypatch.setattr(runner, "_latest_by_series", {})
    monkeypatch.setattr(runner, "_incremental_states_by_series", {})
    monkeypatch.setattr(runner, "_series_state_locks", {})
    monkeypatch.setenv("GRAFIK_GORUNUM", "odak")
    q = question
    tf = "4h"
    p = q.positions[tf]
    history = q.frames[tf].iloc[max(0, p + 1 - 900):p + 1].copy(deep=True)
    replay = eg._soru_goruntusu(q, tf)
    assert runner.get_latest_domain_results(q.sembol, tf) is None
    captured = {}
    monkeypatch.setattr(grafik_uret, "cerceve_getir", lambda *a, **kw: (history, "arşiv"))

    def capture(snapshot, timeframe, secenekler):
        captured["snapshot"] = kopya(snapshot)
        return str(tmp_path / "normal.png"), {"uyarilar": []}

    monkeypatch.setattr(grafik, "ciz", capture)
    normal = grafik_uret.kare_uret(
        q.sembol, tf, zone=True, formasyon_tara=True, tarihsel=True,
        stabil_frames=q.frames,
        simdi=q.closes[tf][p].to_pydatetime(), cikti=str(tmp_path / "normal.png"),
    )
    assert normal["hata"] is None
    expected = chart_experience.prepare_view(captured["snapshot"], "odak")
    for name in ("zamanlar", "acilis", "yuksek", "dusuk", "kapanis", "formasyon",
                 "alarm", "temas", "isaretler", "olay", "serit", "stabil", "gorunum"):
        assert replay[name] == expected[name], name
    for key in ("tum", "cizilen"):
        for zone in expected["zone"].get(key) or []:
            zone.pop("zaman", None)
    assert replay["zone"] == expected["zone"]
    assert replay["replay"]["kesit"] == len(replay["zamanlar"]) - 1
    assert replay["guven"]["durum"] == "HISTORICAL"


@pytest.mark.parametrize("tf", eg.TFS)
def test_future_candles_cannot_change_any_question_analysis(question, tf):
    """Varsayılan bayraklarla nedensel kesim: gelecek soru analizini bozmaz."""
    original = eg._soru_goruntusu(question, tf)
    altered = deepcopy(question)
    altered.snapshots.clear()
    p = altered.positions[tf]
    for col in ("open", "high", "low", "close", "volume"):
        altered.frames[tf].iloc[p + 1:, altered.frames[tf].columns.get_loc(col)] *= 4
    assert eg._soru_goruntusu(altered, tf) == original


# ------------------------------------------------------------ soru (temiz) kare


@pytest.mark.parametrize("tf", eg.TFS)
def test_question_view_is_clean_english_and_causal(question, tf, monkeypatch, tmp_path):
    """Soru karesi: yalnız mumlar, İngilizce, yıl/saat gizli, gelecek yok."""
    import egitim_grafik

    q = question
    p = q.positions[tf]
    meta, iz = _iz_yakala(
        monkeypatch, lambda: eg._draw(q, tf, p, str(tmp_path / f"q-{tf}.png")))
    metin = "\n".join(iz["metinler"])
    assert meta["mum_sayisi"] == egitim_grafik.mum_sayisi()
    assert meta["asama"] == "soru" and not meta["domain"]

    # Katman sözleşmesi: soru/CTA metinleri PNG'de DEĞİL, ayrı uzer_katmanda
    yasak = ("PRICE ACTION", "BUY OR SELL?", "MARKET PREDICTION",
             "PREDICTION RESULT", "CORRECT", "INCORRECT", "YOUR CALL")
    for ifade in yasak:
        assert ifade not in metin, ifade
    uzer = "\n".join(t["metin"] for t in meta["uzer_katman"])
    assert "BUY OR SELL?" in uzer and "PRICE ACTION" in uzer
    assert "MARKET PREDICTION" in uzer
    assert all(t["katman"] == "soru" for t in meta["uzer_katman"])
    _ingilizce_ve_gizli([t["metin"] for t in meta["uzer_katman"]])
    assert all(0.0 <= t["x"] <= 1.0 and 0.0 <= t["y"] <= 1.0
               for t in meta["uzer_katman"])
    # Tahmin çapası: soruda tahmin anı son mum
    assert meta["tahmin_anki"]["bar"] == meta["mum_sayisi"] - 1

    # Gerekli İngilizce içerik kimliği (grafik katmanında kalır)
    assert q.sembol.upper() in metin
    assert egitim_grafik.TF_EN[tf] in metin
    _ingilizce_ve_gizli(iz["metinler"])

    # Katmanlar: soru karesi domainsiz ve işaretsiz
    assert iz["bolge"] == 0 and iz["olay"] == 0 and iz["isaret"] == 0
    assert iz["dikey"] == [], iz["dikey"]

    # Nedensel pencere: stabil/formasyon yok, kadraj sabit, kesit son mum
    snap = eg._soru_goruntusu(q, tf, **_prod())
    assert snap["stabil"] is None and snap["stabil_direnc"] is None
    assert not snap["formasyon"]
    assert len(snap["zamanlar"]) == egitim_grafik.mum_sayisi()
    assert snap["replay"]["kesit"] == len(snap["zamanlar"]) - 1

    # Gelecek mumlar soru görüntüsünü değiştirmez (test modu bayraklarıyla)
    altered = deepcopy(question)
    altered.snapshots.clear()
    for col in ("open", "high", "low", "close", "volume"):
        altered.frames[tf].iloc[p + 1:, altered.frames[tf].columns.get_loc(col)] *= 4
    assert eg._soru_goruntusu(altered, tf, **_prod()) == snap


# ----------------------------------------------------------- sonuç (temiz) kare


def test_result_view_keeps_history_adds_every_future_candle_and_badge(
        question, monkeypatch, tmp_path):
    """Sonuç karesi: soru mumları aynen korunur + gelecek eklenir + rozet."""
    import egitim_grafik

    q = question
    q.tf, q.horizon = "4h", 8
    answer = eg.sonuc(q, "yukarı")
    p = q.positions["4h"]
    end = int(q.closes["4h"].searchsorted(answer["finish"], side="right") - 1)

    before = eg._soru_goruntusu(q, "4h", **_prod())
    result = eg._sonuc_goruntusu(q, "4h", end, **_prod())
    n = len(before["zamanlar"])
    assert result["replay"]["kesit"] == n - 1
    assert result["kapanis"][:n] == before["kapanis"]
    assert result["kapanis"][n:] == q.frames["4h"]["close"].iloc[p + 1:end + 1].tolist()
    assert len(result["zamanlar"]) == n + end - p

    meta, iz = _iz_yakala(
        monkeypatch,
        lambda: eg._draw(q, "4h", end, str(tmp_path / "r-4h.png"),
                         result=True, answer=answer))
    assert meta["mum_sayisi"] == n + end - p
    assert meta["asama"] == "sonuc" and not meta["domain"]

    metin = "\n".join(iz["metinler"])
    # Katman sözleşmesi: sonuç metinleri PNG'de DEĞİL, ayrı uzer_katmanda
    for ifade in ("PREDICTION RESULT", "CORRECT", "INCORRECT", "YOUR CALL"):
        assert ifade not in metin, ifade
    uzer = "\n".join(t["metin"] for t in meta["uzer_katman"])
    assert "PREDICTION RESULT" in uzer
    beklendi = "CORRECT" if answer["tahmin"] == answer["direction"] else "INCORRECT"
    assert beklendi in uzer
    assert "YOUR CALL: UP" in uzer
    _ingilizce_ve_gizli([t["metin"] for t in meta["uzer_katman"]])
    # Tahmin çapası sonuçta kesit mumuna bağlı (aynı pencere/ölçek sözleşmesi)
    assert meta["tahmin_anki"]["bar"] == result["replay"]["kesit"]

    # Tahmin noktası: küçük işaretçi VAR, dikey çizgi YOK
    assert iz["isaret"] == 1
    assert iz["dikey"] == [], iz["dikey"]
    assert iz["bolge"] == 0 and iz["olay"] == 0   # sonuç karesi domainsiz


def test_g01_bundle_maps_global_result_range_to_local_result_window(question, tmp_path):
    """Gerçek arşiv bundle'ında global cutoff  local PNG mumlarına bağlanır."""
    import json
    import zipfile

    import egitim_annotations as annotations

    q = question
    q.tf, q.horizon = "4h", 8
    answer = eg.sonuc(q, "yukarı")
    p = q.positions["4h"]
    end = int(q.closes["4h"].searchsorted(answer["finish"], side="right") - 1)

    bundle = eg.g01_bundle_hazirla(q, "4h", answer, tmp_path)
    annotation_document = json.loads((tmp_path / "annotations.json").read_text(encoding="utf-8"))
    chart_document = json.loads((tmp_path / "chart.json").read_text(encoding="utf-8"))
    result_range = [
        item for item in annotation_document["result"]["annotations"]
        if item["type"] == "result_range"
    ]
    assert len(result_range) == 1
    result_range = result_range[0]

    base = eg._soru_goruntusu(q, "4h", **_prod())
    result = eg._sonuc_goruntusu(q, "4h", end, **_prod())
    window_start = int(base["replay"]["global_window_start"])
    assert p > len(base["zamanlar"])  # regression uses a non-zero global offset
    assert p - window_start == len(base["zamanlar"]) - 1
    assert end - window_start == len(result["zamanlar"]) - 1

    # The result range must point to the causal cutoff and the final candle in
    # the exact candle sequence rendered by result.png.
    assert result_range["start_candle"] == len(base["zamanlar"]) - 1
    assert result_range["end_candle"] == len(result["zamanlar"]) - 1
    assert result_range["start_candle"] == chart_document["states"]["prediction"]["candle_count"] - 1
    assert result_range["end_candle"] == chart_document["states"]["result"]["candle_count"] - 1
    assert annotation_document["result"]["info"]["start_candle"] == result_range["start_candle"]
    assert annotation_document["result"]["info"]["end_candle"] == result_range["end_candle"]

    transform = annotations.ChartTransform.from_mapping(chart_document["transform"])
    assert result_range["geometry"]["data"]["start_candle"] == result_range["start_candle"]
    assert result_range["geometry"]["data"]["end_candle"] == result_range["end_candle"]
    assert result_range["geometry"]["normalized"]["start"] == transform.data_to_normalized(
        result_range["start_candle"], result_range["upper_price"]
    )
    assert result_range["geometry"]["normalized"]["end"] == transform.data_to_normalized(
        result_range["end_candle"], result_range["lower_price"]
    )

    assert (tmp_path / "result.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    expected_files = {"clean.png", "prediction.png", "result.png", "chart.json",
                      "annotations.json"}
    assert bundle["files"] == ["clean.png", "prediction.png", "result.png",
                                "chart.json", "annotations.json"]
    assert not (tmp_path / "manifest.json").exists()
    with zipfile.ZipFile(bundle["zip"]) as archive:
        assert set(archive.namelist()) == expected_files
        assert "manifest.json" not in archive.namelist()


def test_result_with_wrong_call_shows_incorrect_badge(tmp_path, monkeypatch):
    """Yanlış tahminde rozet INCORRECT olur (sentetik kare, arşiv bağımsız)."""
    import egitim_grafik

    goruntu = _sentetik_goruntu(sonuc=True)
    answer = {"tahmin": "yukarı", "direction": "aşağı"}  # yanlış
    meta, iz = _iz_yakala(
        monkeypatch,
        lambda: egitim_grafik.kare_ciz(
            goruntu, "4h", cikti=str(tmp_path / "incorrect.png"),
            asama="sonuc", answer=answer))
    metin = "\n".join(iz["metinler"])
    uzer = "\n".join(t["metin"] for t in meta["uzer_katman"])
    assert meta["yol"] and "INCORRECT" in uzer and "CORRECT" not in uzer.replace("INCORRECT", "")
    assert "YOUR CALL: UP" in uzer and "ACTUAL: DOWN" in uzer
    # Nötr içerik: PNG'ye gömülü test etiketi yok
    assert "INCORRECT" not in metin and "YOUR CALL" not in metin
    assert iz["isaret"] == 1 and iz["dikey"] == []


def test_video_layer_separates_texts_and_chart_stays_neutral(
        question, monkeypatch, tmp_path):
    """Video sözleşmesi: PNG nötr fiyat katmanı; soru/sonuç metinleri yalnız
    `uzer_katman`dadır (normalize koordinat), tahmin çapası iki aşamada da var."""
    import egitim_grafik

    q = question
    q.tf, q.horizon = "4h", 8
    answer = eg.sonuc(q, "yukarı")
    p = q.positions["4h"]
    end = int(q.closes["4h"].searchsorted(answer["finish"], side="right") - 1)

    soru_meta, soru_iz = _iz_yakala(
        monkeypatch, lambda: eg._draw(q, "4h", p, str(tmp_path / "layer-q.png")))
    sonuc_meta, sonuc_iz = _iz_yakala(
        monkeypatch,
        lambda: eg._draw(q, "4h", end, str(tmp_path / "layer-r.png"),
                         result=True, answer=answer))

    soru_metin = "\n".join(soru_iz["metinler"])
    sonuc_metin = "\n".join(sonuc_iz["metinler"])
    for ifade in ("BUY OR SELL?", "PRICE ACTION", "MARKET PREDICTION",
                  "PREDICTION RESULT", "CORRECT", "INCORRECT", "YOUR CALL"):
        assert ifade not in soru_metin, ifade
        assert ifade not in sonuc_metin, ifade
    assert q.sembol.upper() in soru_metin     # içerik kimliği PNG'de kalır

    soru_uzer = soru_meta["uzer_katman"]
    assert {t["metin"] for t in soru_uzer} == {
        "PRICE ACTION", "BUY OR SELL?", "MARKET PREDICTION"}
    sonuc_uzer = sonuc_meta["uzer_katman"]
    assert {t["metin"].split("  ·  ")[0] for t in sonuc_uzer if t["stil"] != "rozet"} \
        == {"PREDICTION RESULT", "YOUR CALL: UP"}
    rozet = [t for t in sonuc_uzer if t["stil"] == "rozet"]
    assert len(rozet) == 1 and rozet[0]["metin"] in {"CORRECT", "INCORRECT"}
    assert rozet[0]["renk"] in {egitim_grafik.DOGRU_RENK, egitim_grafik.YANLIS_RENK}

    for meta in (soru_meta, sonuc_meta):
        assert all(0.0 <= t["x"] <= 1.0 and 0.0 <= t["y"] <= 1.0
                   for t in meta["uzer_katman"])
        assert meta["tahmin_anki"]["bar"] in range(meta["mum_sayisi"])
    assert soru_meta["tahmin_anki"]["bar"] == soru_meta["mum_sayisi"] - 1
    # Aynı pencere/ölçek: soru mumları sonuçta aynen korunur
    assert sonuc_meta["mum_sayisi"] > soru_meta["mum_sayisi"]


# ------------------------------------------------------------- domain karesi


def _sentetik_goruntu(*, sonuc=False):
    """Arşiv bağımsız, deterministik test karesi (48 mum + isteğe bağlı gelecek)."""
    r = random.Random(3)
    n = 48
    zamanlar = [datetime.datetime(2026, 5, 4, 9, 30) + datetime.timedelta(days=i)
                for i in range(n + (10 if sonuc else 0))]
    acilis, yuksek, dusuk, kapanis, hacim = [], [], [], [], []
    fiyat = 100.0
    for i in range(n + (10 if sonuc else 0)):
        a = fiyat
        k = a * (1 + r.gauss(0.002 if sonuc and i >= n else 0, 0.012))
        y = max(a, k) * (1 + abs(r.gauss(0, 0.006)))
        d = min(a, k) * (1 - abs(r.gauss(0, 0.006)))
        acilis.append(round(a, 2)); kapanis.append(round(k, 2))
        yuksek.append(round(y, 2)); dusuk.append(round(d, 2))
        hacim.append(float(r.randint(800_000, 3_000_000)))
        fiyat = k
    return {
        "sembol": "SENT", "zamanlar": zamanlar, "acilis": acilis,
        "yuksek": yuksek, "dusuk": dusuk, "kapanis": kapanis, "hacim": hacim,
        "replay": {"kesit": n - 1, "asama": "sonuc" if sonuc else "soru"},
        "zone": {"cizilen": [
            {"x0": 8, "x1": n - 1, "alt": 96.5, "ust": 98.2, "tip": "ob",
             "yon": 1, "doluluk": 0.0},
            {"x0": 20, "x1": 40, "alt": 104.0, "ust": 105.1, "tip": "fvg",
             "yon": -1, "doluluk": 0.3}]},
        "olay": {"olaylar": [
            {"bar": 30, "pivot_bar": 14, "seviye": 103.2, "tur": "BOS", "yon": "ust"},
            {"bar": 40, "pivot_bar": 33, "seviye": 101.0, "tur": "CHOCH", "yon": "alt"}]},
        # Zehir: bu anahtarlar OKUNMAMALI ve karede görünmemeli.
        "stabil": {"seviyeler": [(99.9, "Destek")], "neden": "Direnç koridoru"},
        "stabil_direnc": {"seviyeler": [(110.0, "Direnç")]},
        "formasyon": {"ad": "Alçalan Üçgen", "state": "KIRILIM_ADAYI"},
        "serit": {"degerler": [1.0]},
    }


def test_domain_view_draws_objective_layers_but_never_stabil(tmp_path, monkeypatch):
    """Domain karesi: OB/FVG + BOS/CHoCH çizilir; stabil/formasyon asla okunmaz."""
    import egitim_grafik

    goruntu = _sentetik_goruntu()
    meta, iz = _iz_yakala(
        monkeypatch,
        lambda: egitim_grafik.kare_ciz(
            goruntu, "4h", cikti=str(tmp_path / "domain.png"),
            asama="soru", domain=True))
    metin = "\n".join(iz["metinler"])
    assert meta["bolge_sayisi"] == 2 and iz["bolge"] == 2
    assert meta["olay_sayisi"] == 2 and iz["olay"] == 2
    assert "OB" in metin and "FVG" in metin
    assert "BOS" in metin and "CHoCH" in metin
    _ingilizce_ve_gizli(iz["metinler"])
    # Zehir metinleri kareye sızmaz
    assert "Destek" not in metin and "Direnç" not in metin
    assert "Alçalan" not in metin
    # Domain karesi de nötr: soru metinleri yalnız ayrı katmanda
    uzer = "\n".join(t["metin"] for t in meta["uzer_katman"])
    assert "BUY OR SELL?" in uzer and "BUY OR SELL?" not in metin

    # Aynı kare domain=False iken katmansızdır
    _, iz2 = _iz_yakala(
        monkeypatch,
        lambda: egitim_grafik.kare_ciz(
            goruntu, "4h", cikti=str(tmp_path / "clean.png"), asama="soru"))
    assert iz2["bolge"] == 0 and iz2["olay"] == 0
    assert "BOS" not in "\n".join(iz2["metinler"])


def test_archive_domain_view_renders_english_only(question, monkeypatch, tmp_path):
    """Arşiv domain karesi: İngilizce kalır, stabil katmanı snapshot'ta yok."""
    import egitim_grafik

    q = question
    tf = "4h"
    p = q.positions[tf]
    meta, iz = _iz_yakala(
        monkeypatch,
        lambda: eg._draw(q, tf, p, str(tmp_path / "a-4h.png"), domain=True))
    assert meta["domain"] and meta["mum_sayisi"] == egitim_grafik.mum_sayisi()
    _ingilizce_ve_gizli(iz["metinler"])
    uzer = "\n".join(t["metin"] for t in meta["uzer_katman"])
    assert "BUY OR SELL?" in uzer and "BUY OR SELL?" not in "\n".join(iz["metinler"])
    snap = eg._soru_goruntusu(q, tf, **_prod())
    assert snap["stabil"] is None and snap["stabil_direnc"] is None
    # Arşiv kadrajında zona karşılık gelirse karede kutu vardır (koşulsuz değil)
    if (snap.get("zone") or {}).get("cizilen"):
        assert iz["bolge"] >= 1


# ------------------------------------------------------------------ kadraj


def test_candle_count_is_configurable(question, monkeypatch, tmp_path):
    """EGITIM_GRAFIK_MUM kadrajı belirler; soru ve sonuç aynı pencereyi kullanır."""
    import egitim_grafik

    monkeypatch.setenv("EGITIM_GRAFIK_MUM", "30")
    monkeypatch.delenv("EGITIM_GRAFIK_EN", raising=False)
    monkeypatch.delenv("EGITIM_GRAFIK_BOY", raising=False)
    assert egitim_grafik.mum_sayisi() == 30

    q = question
    q.tf, q.horizon = "4h", 8
    answer = eg.sonuc(q, "yatay")
    p = q.positions["4h"]
    end = int(q.closes["4h"].searchsorted(answer["finish"], side="right") - 1)

    soru_meta = eg._draw(q, "4h", p, str(tmp_path / "m30-q.png"))
    sonuc_meta = eg._draw(q, "4h", end, str(tmp_path / "m30-r.png"),
                          result=True, answer=answer)
    assert soru_meta["mum_sayisi"] == 30
    assert sonuc_meta["mum_sayisi"] == 30 + (end - p)
    assert (sonuc_meta["genislik"], sonuc_meta["yukseklik"]) == (1920, 1080)

    monkeypatch.delenv("EGITIM_GRAFIK_MUM", raising=False)
    assert egitim_grafik.mum_sayisi() == 48


def test_long_cross_timeframe_result_draws_every_future_candle(
        question, monkeypatch, tmp_path):
    """Günlük ufuk saatlik kareye taşınca TÜM gelecek mumları çizilir."""
    import egitim_grafik

    monkeypatch.delenv("EGITIM_GRAFIK_EN", raising=False)
    monkeypatch.delenv("EGITIM_GRAFIK_BOY", raising=False)
    q = question
    q.tf, q.horizon = "1d", 12
    answer = eg.sonuc(q, "yatay")
    p = q.positions["1h"]
    end = int(q.closes["1h"].searchsorted(answer["finish"], side="right") - 1)
    meta, iz = _iz_yakala(
        monkeypatch,
        lambda: eg._draw(q, "1h", end, str(tmp_path / "long.png"),
                         result=True, answer=answer))
    assert meta["mum_sayisi"] == egitim_grafik.mum_sayisi() + (end - p)
    assert (meta["genislik"], meta["yukseklik"]) == (1920, 1080)
    assert iz["isaret"] == 1 and iz["dikey"] == []
    _ingilizce_ve_gizli(iz["metinler"])


# ------------------------------------------------------- koruma (eski sözleşmeler)


def test_result_volume_warning_includes_new_candles(question):
    """Sonuç karesindeki hacimsiz yeni mumlar dipnot sayısına dahil edilir."""
    import numpy as np

    tf = "1h"
    p = question.positions[tf]
    before = eg._soru_goruntusu(question, tf)
    volume_column = question.frames[tf].columns.get_loc("volume")
    question.frames[tf].iloc[p + 1:p + 4, volume_column] = [0, np.nan, 1]
    result = eg._sonuc_goruntusu(question, tf, p + 3)
    assert result["hacimsiz_bar"] == before["hacimsiz_bar"] + 2
    assert eg._soru_goruntusu(question, tf)["hacimsiz_bar"] == before["hacimsiz_bar"]


def test_result_labels_pin_formation_and_structure_to_question_time():
    """Normal hattın kart etiketleri soru anına bağlı kalır (test modundan bağımsız)."""
    from grafik.panels import _metinler

    snapshot = {
        "sembol": "ASTOR", "tf": "1d", "tf_kisa": "1g", "son_kapanis": 146.7,
        "replay": {"asama": "sonuc"},
        "formasyon": {"ad": "Alçalan Üçgen", "quality": 77, "state": "SIKISMA"},
        "yapı_satırı": "1g yön karışık (dış aşağı, iç yukarı)",
    }
    labels = _metinler(snapshot, {"mum_sayisi": 100}, 1080, [], False)
    assert any(p["metin"].startswith("Soru anı: Alçalan Üçgen") for p in labels["pill_listesi"])
    assert any(line.startswith("Soru anı: 1g yön") for line in labels["satirlar"])
    assert labels["sag"].startswith("sonuç kapanışı")
