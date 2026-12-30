# -*- coding: utf-8 -*-
"""Eğitim (test) modu premium grafik çizicisi — İngilizce, mum odaklı, video'ya hazır.

NEDEN AYRI BİR ÇİZİCİ
---------------------
Test akışının karesi normal alarm kartı DEĞİLDİR: amacı, geçmiş bir kesitte
kullanıcının yön tahminini bozmadan ölçmek ve sonucu aynı kadrajda göstermektir.
Paylaşılan `grafik/` çizim zinciri (Türkçe künyeler, güven şeridi, stabil
destek/direnç, formasyon etiketleri, sağ panel) burada KULLANILMAZ; normal
alarm/`/grafik`/Telegram yolu bu modülden HİÇ etkilenmez. Test akışı yalnızca
`research.replay_egitim._draw` üzerinden bu modüle çağırır.

TASARIM SÖZLEŞMESİ (kullanıcı brief'i, 2026-12-20)
----------------------------------------------------
* TradingView hissiyatı: koyu antrasit zemin, çok düşük kontrastlı grid, ince
  tipografi, sağda fiyat ekseni, altta zaman ekseni; neon/parlama/gradient yok.
* Yükseliş mumu teal (`#26a69a`), düşüş mumu coral (`#ef5350`); gövde dolu,
  fitil aynı renk.
* Soru karesi YALNIZ mumlar. Domain karesi aynı kadraj + nesnel OB/FVG bölge
  kutuları ve BOS/CHoCH kırılım işaretleri. Stabil destek/direnç, PH/PL
  seviyeleri, formasyon, indikatör, panel, lejant ÇİZİLMEZ — bu modül
  `goruntu["stabil"]` / `["formasyon"]` / `["serit"]` anahtarlarını OKUMAZ.
* İKİ KATMAN (video sözleşmesi): PNG = nötr içerik grafiği — mumlar, grid,
  sade fiyat/zaman ekseni, köşede `ASTOR · 4H` kimliği ve (sonuçta) tahmin
  işaretçisi. Soru/sonuç/CTA metinleri (`PRICE ACTION`, `BUY OR SELL?`,
  `MARKET PREDICTION`, `PREDICTION RESULT`, `CORRECT`/`INCORRECT` rozeti,
  `YOUR CALL: UP · ACTUAL: DOWN`) PNG'ye GÖMÜLMEZ; `meta["uzer_katman"]`
  içinde normalize (0-1) koordinatlarla,1080p referans punto ile çıkar —
  video tarafı gerçek fiyat hareketini tarafsız gösterir, metinleri sonradan
  ayrı katman olarak ekleyebilir. Tüm katman metinleri İngilizce.
* Kadraj/mum sayısı örneğe göre değişir (`EGITIM_GRAFIK_MUM`); yerleşim mum
  sayısına bağlanmaz — eksen etiketleri, mum gövde/fitil kalınlığı ve zaman
  tıklamaları aralığa göre uyarlanır, sıkışır hâle gelmez.
* Zaman ekseni gün+ay (İngilizce) — YIL ve SAAT YAZILMAZ; sembol+tf ile dönem
  geri bulunamasın (mevcut "tarihler gizli" korumasının ruhu korunur).
* Tahmin noktası dikey çizgiyle DEĞİL, altta küçük üçgen işaretçiyle belirlenir
  (kullanıcı isteği: tahmin noktasında dikey çizgi olmayacak).
* Sabit 16:9 (varsayılan 1920×1080, dpi 160) — video prodüksiyonuna uygun.
* İki kadraj sürekliliği: sonuç karesi soru karesinin TÜM mumlarını aynen
  korur, yalnız gelecek mumları sağa ekler; aynı renk/typography/eksen dili.

ÇEVRE DEĞİŞKENLERİ (çağrı anında okunur)
----------------------------------------
EGITIM_GRAFIK_MUM    Kadraj mum sayısı (varsayılan 48; 30/40/50/60 kıyası için)
EGITIM_GRAFIK_EN     Kare genişliği px (varsayılan 1920)
EGITIM_GRAFIK_BOY    Kare yüksekliği px (varsayılan 1080)
EGITIM_GRAFIK_HACIM  "1" → sade hacim paneli (varsayılan "0" = kapalı)
EGITIM_GRAFIK_TARIH  "0" → zaman ekseni etiketleri gizli (varsayılan "1")
EGITIM_GRAFIK_OLAY   "0" → BOS/CHoCH işaretleri gizli (varsayılan "1")
"""
from __future__ import annotations

import logging
import math
import os
import threading
import time
from typing import Any, Mapping, Optional, Sequence

log = logging.getLogger("egitim_grafik")

# --- palet (TradingView hissiyatı, koyu antrasit) ----------------------------
ARKA = "#131722"
IZGARA = "#1e222d"
EKSEN_CIZGI = "#2a2e39"
EKSEN_YAZI = "#787b86"
METIN = "#d1d4dc"
METIN_PARLAK = "#f0f3f8"
METIN_SONUK = "#8b93a7"
MUM_YUKSELIS = "#26a69a"
MUM_DUSUS = "#ef5350"
ISARET = "#2962ff"
DOGRU_RENK = "#26a69a"
YANLIS_RENK = "#ef5350"

BOLGE_GID = "egitim-bolge"
ISARET_GID = "tahmin-isareti"

TF_EN = {"1h": "1H", "2h": "2H", "4h": "4H", "1d": "1D"}
YON_EN = {"yukarı": "UP", "yukari": "UP", "aşağı": "DOWN", "asagi": "DOWN",
          "yatay": "SIDEWAYS"}

_VARSAYILAN_MUM = 48
_VARSAYILAN_EN = 1920
_VARSAYILAN_BOY = 1080
_DPI = 160


# --- ortam okumaları (çağrı anında) -----------------------------------------

def _ortam(ad: str, varsayilan: str) -> str:
    return str(os.environ.get(ad, varsayilan) or varsayilan).strip()


def _sayi_oku(ad: str, varsayilan: int, alt: int, ust: int) -> int:
    try:
        deger = int(float(_ortam(ad, str(varsayilan)).replace(",", ".")))
    except ValueError:
        deger = varsayilan
    return max(alt, min(ust, deger))


def mum_sayisi() -> int:
    """Kadraj mum sayısı (soru ve sonuç aynı pencereyi kullanır)."""
    return _sayi_oku("EGITIM_GRAFIK_MUM", _VARSAYILAN_MUM, 10, 400)


def _boyut() -> tuple[int, int]:
    en = _sayi_oku("EGITIM_GRAFIK_EN", _VARSAYILAN_EN, 640, 7680)
    bo = _sayi_oku("EGITIM_GRAFIK_BOY", _VARSAYILAN_BOY, 480, 4320)
    return en, bo


def _bayrak(ad: str, varsayilan: bool) -> bool:
    deger = _ortam(ad, "1" if varsayilan else "0").lower()
    return deger not in {"0", "false", "kapali", "kapalı", "no", "off"}


# --- küçük hesap yardımcıları ----------------------------------------------

def _gecerli(deger: Any) -> bool:
    try:
        return math.isfinite(float(deger))
    except (TypeError, ValueError):
        return False


def _fiyat_adimlari(dusuk: float, yuksek: float, hedef: int = 7) -> tuple[list[float], int]:
    """Eksen fiyat adımı (1/2/2.5/5/10 ailesi) ve etiket ondalık sayısı."""
    aralik = yuksek - dusuk
    if not (aralik > 0) or not math.isfinite(aralik):
        return [dusuk], 2
    ham = aralik / max(2, hedef)
    mag = 10.0 ** math.floor(math.log10(ham))
    norm = ham / mag
    carpan = next((c for c in (1.0, 2.0, 2.5, 5.0, 10.0) if norm <= c + 1e-12), 10.0)
    adim = mag * carpan
    ilk = math.ceil(dusuk / adim - 1e-9)
    son = math.floor(yuksek / adim + 1e-9)
    ticks = [(ilk + k) * adim for k in range(max(0, son - ilk + 1))]
    if not ticks:
        ticks = [dusuk]
    # Adımın kendi ondalık sayısı = etiketlerin ondalık sayısı (2.5 → 1, 0.25 → 2).
    metin = f"{adim:.10f}".rstrip("0").rstrip(".")
    ondalik = min(8, len(metin.split(".")[1]) if "." in metin else 0)
    return ticks, ondalik


def _zaman_etiketleri(zamanlar: Sequence[Any], n: int, hedef: int = 7) -> list[tuple[int, str]]:
    """Gün başına tek etiket (gün+ay, İngilizce, yıl/saat yok)."""
    gunler: list[tuple[int, Any, Any]] = []
    for i, z in enumerate(zamanlar[:n]):
        anahtar = getattr(z, "year", None), getattr(z, "month", None), getattr(z, "day", None)
        if None in anahtar:
            continue
        if not gunler or gunler[-1][1] != anahtar:
            gunler.append((i, anahtar, z))
    if not gunler:
        return []
    if len(gunler) > hedef:
        adim = math.ceil(len(gunler) / hedef)
        secilen = gunler[::adim]
        if secilen[-1][0] != gunler[-1][0] and len(gunler) - secilen[-1][0] > adim // 2:
            secilen.append(gunler[-1])
    else:
        secilen = gunler
    return [(i, z.strftime("%d %b")) for i, _anahtar, z in secilen]


# --- katmanlar ---------------------------------------------------------------

def _bolgeleri_ciz(ax, zone: Any, n: int, aralik: float, olcek: float) -> int:
    """OB/FVG kutuları — yalnız nesnel domain verisi; stabil/seviye OKUNMAZ."""
    from matplotlib.patches import Rectangle
    from matplotlib.colors import to_rgba

    sayac = 0
    for b in ((zone or {}).get("cizilen") or []):
        try:
            x0 = int(b.get("x0") or 0)
            x1 = int(b.get("x1") if b.get("x1") is not None else n - 1)
            alt_f, ust_f = float(b.get("alt")), float(b.get("ust"))
        except (TypeError, ValueError):
            continue
        if not (_gecerli(alt_f) and _gecerli(ust_f)) or ust_f <= alt_f:
            continue
        if x1 < 0 or x0 > n - 1 or x1 < x0:
            continue
        x0c, x1c = max(-0.45, x0 - 0.45), min(n - 1 + 0.45, x1 + 0.45)
        if x1c - x0c < 0.2:
            continue
        tip = str(b.get("tip") or "ob")
        yon = 1 if int(b.get("yon") or 1) >= 0 else -1
        temel = MUM_YUKSELIS if yon >= 0 else MUM_DUSUS
        dol = b.get("doluluk")
        try:
            dol = max(0.0, min(1.0, float(dol))) if _gecerli(dol) else 0.0
        except (TypeError, ValueError):
            dol = 0.0
        tamam = bool(b.get("tamamlandi")) or dol >= 0.95
        dolgu_a = 0.045 if tamam else 0.13 * (1.0 - 0.5 * dol)
        kontur_a = 0.22 if tamam else 0.55 * (1.0 - 0.4 * dol)
        ax.add_patch(Rectangle(
            (x0c, alt_f), x1c - x0c, ust_f - alt_f,
            facecolor=to_rgba(temel, dolgu_a),
            edgecolor=to_rgba(temel, kontur_a),
            linewidth=(0.8 if tamam else 1.0) * olcek,
            linestyle="--" if tip == "fvg" else "-",
            zorder=1, gid=BOLGE_GID))
        # Kutu yeterince yüksek/dar değilse etiket yazılmaz (kalabalık yok).
        if (ust_f - alt_f) >= aralik * 0.05 and (x1c - x0c) >= 4.5:
            ax.text(x0c + 0.35, ust_f, "FVG" if tip == "fvg" else "OB",
                    color=to_rgba(temel, 0.9), fontsize=8.5 * olcek,
                    ha="left", va="top", zorder=5)
        sayac += 1
    return sayac


def _olaylari_ciz(ax, olay: Any, n: int, aralik: float, olcek: float) -> int:
    """BOS/CHoCH kırılım işaretleri (nesnel, tarihsel olay; kalıcı seviye değil)."""
    sayac = 0
    for e in ((olay or {}).get("olaylar") or []):
        bar = e.get("bar")
        seviye = e.get("seviye")
        if bar is None or not _gecerli(seviye):
            continue
        try:
            bar = int(bar)
            seviye = float(seviye)
        except (TypeError, ValueError):
            continue
        if bar < 0 or bar > n - 1:
            continue
        pivot = e.get("pivot_bar")
        try:
            x_bas = float(pivot) if pivot is not None else float(bar)
        except (TypeError, ValueError):
            x_bas = float(bar)
        x_bas = max(0.0, min(x_bas, float(bar)))
        yon = str(e.get("yon") or "ust")
        renk = MUM_YUKSELIS if yon == "ust" else MUM_DUSUS
        tur = "CHoCH" if str(e.get("tur") or "").upper().startswith("CHOCH") else "BOS"
        ax.plot([x_bas, float(bar)], [seviye, seviye], color=renk, alpha=0.7,
                linewidth=0.9 * olcek, linestyle=(0, (4, 3)), zorder=2, gid="egitim-olay")
        etiket_x = float(bar)
        hizalama = "right" if etiket_x >= n - 2 else "left"
        kayis = -0.3 if hizalama == "right" else 0.3
        ax.text(etiket_x + kayis, seviye + aralik * 0.012, tur,
                color=renk, alpha=0.95, fontsize=8.5 * olcek,
                ha=hizalama, va="bottom", zorder=5)
        sayac += 1
    return sayac


def _hacim_paneli(fig, rect, hacim, acilis, kapanis, olcek: float) -> None:
    """Sade hacim paneli (varsayılan kapalı) — fiyat alanını fazla küçültmez."""
    ax = fig.add_axes(rect)
    ax.set_facecolor(ARKA)
    n = len(hacim)
    for i in range(n):
        v = hacim[i]
        if not _gecerli(v) or float(v) <= 0:
            continue
        a = acilis[i] if i < len(acilis) else None
        k = kapanis[i] if i < len(kapanis) else None
        renk = MUM_YUKSELIS if (_gecerli(a) and _gecerli(k) and float(k) >= float(a)) else MUM_DUSUS
        ax.bar([i], [float(v)], width=0.62, color=renk, alpha=0.4, linewidth=0,
               zorder=3)
    degerler = [float(v) for v in hacim if _gecerli(v) and float(v) > 0]
    ax.set_ylim(0, (max(degerler) * 1.15) if degerler else 1.0)
    ax.set_xlim(-0.75, n - 0.25)
    ax.grid(False)
    for kenar in ("top", "right", "left"):
        ax.spines[kenar].set_visible(False)
    ax.spines["bottom"].set_color(EKSEN_CIZGI)
    ax.spines["bottom"].set_linewidth(0.8 * olcek)
    ax.tick_params(axis="y", left=False, labelleft=False)
    ax.tick_params(axis="x", colors=EKSEN_YAZI, labelsize=10 * olcek,
                   length=2.5 * olcek, pad=3 * olcek)
    return ax


# --- G01 annotation katmanı --------------------------------------------------

def _annotationlari_ciz(ax, records: Sequence[Mapping[str, Any]], transform: Any,
                        aralik: float, olcek: float, *, result_layer: bool = False) -> int:
    """Draw already validated vector records; never inspect an existing PNG."""
    from matplotlib.patches import Polygon, Rectangle
    from matplotlib.colors import to_rgba

    drawn = 0
    for record in records or ():
        try:
            annotation_type = str(record.get("type") or "")
            start = int(record["start_candle"])
            end = int(record["end_candle"])
            upper = float(record["upper_price"])
            lower = float(record["lower_price"])
        except (KeyError, TypeError, ValueError):
            continue
        if not all(_gecerli(v) for v in (start, end, upper, lower)):
            continue
        if end < start:
            start, end = end, start
        upper, lower = max(upper, lower), min(upper, lower)
        color = str(record.get("color") or METIN)
        is_result = result_layer or annotation_type == "result_range"
        alpha = 0.20 if is_result else 0.12
        gid = f"g01-annotation-{annotation_type}"
        x0 = max(-0.45, start - 0.45)
        x1 = min(float(getattr(transform, "candle_count", end + 1)) - 0.25, end + 0.45)
        if annotation_type in {"trendline", "break_of_structure", "change_of_character"} \
                or upper == lower:
            ax.plot([start, end], [upper, lower], color=color, alpha=0.82,
                    linewidth=1.05 * olcek, linestyle=(0, (4, 3))
                    if annotation_type in {"break_of_structure", "change_of_character"}
                    else "-", zorder=5, gid=gid)
        elif annotation_type in {"triangle", "wedge"}:
            # A custom triangle/wedge may provide exact points. If it does not,
            # its validated bounds are drawn as a fixed range, never guessed.
            points = ((record.get("geometry") or {}).get("data") or {}).get("points") or []
            if len(points) >= 3:
                xy = []
                for point in points:
                    try:
                        xy.append((float(point["candle"]), float(point["price"])))
                    except (KeyError, TypeError, ValueError):
                        xy = []
                        break
                if len(xy) >= 3:
                    ax.add_patch(Polygon(xy, closed=False, fill=False, edgecolor=color,
                                         linewidth=1.05 * olcek, zorder=5, gid=gid))
                else:
                    ax.add_patch(Rectangle((x0, lower), max(0.2, x1 - x0),
                                           max(1e-12, upper - lower), fill=False,
                                           edgecolor=color, linewidth=1.0 * olcek,
                                           zorder=5, gid=gid))
            else:
                ax.add_patch(Rectangle((x0, lower), max(0.2, x1 - x0),
                                       max(1e-12, upper - lower), fill=False,
                                       edgecolor=color, linewidth=1.0 * olcek,
                                       zorder=5, gid=gid))
        else:
            ax.add_patch(Rectangle(
                (x0, lower), max(0.2, x1 - x0), max(1e-12, upper - lower),
                facecolor=to_rgba(color, alpha), edgecolor=to_rgba(color, 0.82),
                linewidth=(1.15 if is_result else 0.95) * olcek,
                linestyle="--" if annotation_type == "fair_value_gap" else "-",
                zorder=2 if not is_result else 6, gid=gid,
            ))
        if record.get("label"):
            position = record.get("label_position") or {}
            try:
                data_point = transform.normalized_to_data(position["x"], position["y"])
                label_x, label_y = data_point["candle"], data_point["price"]
            except (KeyError, TypeError, ValueError):
                label_x, label_y = end, upper
            ax.text(label_x, label_y, str(record["label"]), color=color,
                    alpha=0.95, fontsize=8.5 * olcek, ha="right", va="bottom",
                    zorder=8, gid=f"{gid}-label")
        drawn += 1
    return drawn


# --- ana çizim --------------------------------------------------------------

def kare_ciz(goruntu: Mapping[str, Any], tf: str, *, cikti: str,
             asama: str = "soru", domain: bool = False,
             answer: Optional[Mapping[str, Any]] = None,
             transform: Any = None,
             annotations: Optional[Sequence[Mapping[str, Any]]] = None,
             result_annotations: Optional[Sequence[Mapping[str, Any]]] = None,
             render_result_layer: bool = False) -> tuple[Optional[str], dict]:
    """Test modu karesini üretir. `(yol, meta)`; çizim reddedilirse `(None, meta)`.

    `asama`: "soru" (tahmin öncesi) | "sonuc" (gelecek mumlar açıldı).
    `domain`: yalnız soru aşamasında True — OB/FVG + BOS/CHoCH katmanı.
    `answer`: sonuç aşamasında `replay_egitim.sonuc()` çıktısı (badge metinleri).
    `transform` ve `annotations` verildiğinde G01 katman sözleşmesi kullanılır;
    eski çağrılar için bunlar boş bırakıldığında tarihsel çizim yolu aynen korunur.
    """
    bas = time.time()
    uyari: list[str] = []
    try:
        return _kare_ciz(
            goruntu, tf, cikti, asama, domain, answer, bas, uyari,
            transform=transform, annotations=annotations,
            result_annotations=result_annotations,
            render_result_layer=render_result_layer,
        )
    except Exception as hata:  # noqa: BLE001 - tek kare hatası akışı düşürmez
        log.warning("egitim_grafik: kare çizilemedi (%s)", hata, exc_info=True)
        return None, {"hata": type(hata).__name__, "uyarilar": uyari + [str(hata)]}


_HAZIRLIK_KILIT = threading.Lock()
_HAZIRLIK_BITTI = False


def _matplotlib_hazirla() -> None:
    """matplotlib'i ilk kez hazırlar (font önbelleği + Agg tuvali).

    Thread güvenliği: ilk render GIL dışındaki font/tuval kurulumunu kilit
    altında yapar; sonrası salt-okunur paylaşımdır. ``pyplot`` HİÇ
    kullanılmaz — global figür listesi paralel karelerde yarışa yol açıyordu.
    """
    global _HAZIRLIK_BITTI
    if _HAZIRLIK_BITTI:
        return
    with _HAZIRLIK_KILIT:
        if _HAZIRLIK_BITTI:
            return
        import io

        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure

        fig = Figure(figsize=(2.0, 2.0), dpi=50)
        FigureCanvasAgg(fig)
        fig.text(0.5, 0.5, "warmup")
        fig.savefig(io.BytesIO(), format="png")
        del fig
        _HAZIRLIK_BITTI = True


def _kare_ciz(goruntu, tf, cikti, asama, domain, answer, bas, uyari, *,
              transform=None, annotations=None, result_annotations=None,
              render_result_layer=False):
    os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_egitim")
    _matplotlib_hazirla()
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Polygon

    zamanlar = list(goruntu.get("zamanlar") or [])
    sutun = {ad: list(goruntu.get(ad) or [])
             for ad in ("acilis", "yuksek", "dusuk", "kapanis")}
    hacim = list(goruntu.get("hacim") or [])
    n = min([len(zamanlar)] + [len(v) for v in sutun.values()])
    if n < 2:
        return None, {"hata": "yetersiz mum", "uyarilar": uyari + ["kare boş: çizim yok"]}

    acilis, yuksek = sutun["acilis"], sutun["yuksek"]
    dusuk, kapanis = sutun["dusuk"], sutun["kapanis"]

    fiyatlar = [float(v) for ad in ("yuksek", "dusuk", "acilis", "kapanis")
                for v in sutun[ad][:n] if _gecerli(v)]
    if not fiyatlar:
        return None, {"hata": "geçerli fiyat yok", "uyarilar": uyari}
    lo, hi = min(fiyatlar), max(fiyatlar)
    if hi <= lo:
        hi = lo + max(abs(lo) * 0.001, 1e-9)
    aralik = hi - lo
    pad = aralik * 0.08

    # G01 callers pass one transform built from the complete result candle set.
    # That is the invariant which keeps common candles in the same place when
    # clean/prediction/result are rendered separately. Legacy callers retain the
    # historical per-image bounds below.
    chart_transform = None
    if transform is not None:
        from egitim_annotations import ChartTransform

        chart_transform = transform if isinstance(transform, ChartTransform) \
            else ChartTransform.from_mapping(transform)
        en, bo = chart_transform.reference_width, chart_transform.reference_height
        ymin, ymax = chart_transform.price_min, chart_transform.price_max
        aralik = ymax - ymin
        pad = aralik * 0.08
        total_candles = chart_transform.candle_count
    else:
        en, bo = _boyut()
        ymin, ymax = lo - pad, hi + pad
        total_candles = n

    olcek = bo / 1080.0
    hacim_acik = chart_transform.volume_enabled if chart_transform is not None \
        else _bayrak("EGITIM_GRAFIK_HACIM", False)
    tarih_acik = _bayrak("EGITIM_GRAFIK_TARIH", True)
    olay_acik = _bayrak("EGITIM_GRAFIK_OLAY", True)

    # --- tuval/eksen yerleşimi (sabit 16:9; başlık bandı üstte) --------------
    if chart_transform is not None:
        # Keep the optional volume panel geometry compatible with the legacy
        # renderer's constants; the transform already includes its height.
        alt_bosluk, hacim_yukseklik, hacim_aralik = 0.072, 0.125, 0.010
        sol_bosluk = chart_transform.plot_left
        sag_bosluk = 1.0 - chart_transform.plot_right
        ust_bosluk = chart_transform.plot_top
        yukseklik = chart_transform.plot_height
        alt = 1.0 - ust_bosluk - yukseklik
    else:
        sol_bosluk, sag_bosluk, alt_bosluk, ust_bosluk = 0.030, 0.065, 0.072, 0.095
        hacim_yukseklik, hacim_aralik = 0.125, 0.010
        alt = alt_bosluk + (hacim_yukseklik + hacim_aralik if hacim_acik else 0.0)
        yukseklik = 1.0 - ust_bosluk - alt
    # Mum aralığı (px): toplam transform kadrajına bağlıdır; aynı transform
    # kullanıldığında temiz ve sonuç kareleri ortak mumları kaydırmaz.
    adim_px = (1.0 - sol_bosluk - sag_bosluk) * en / max(1, total_candles)
    if adim_px < 2.0:
        uyari.append(f"mum aralığı {adim_px:.1f}px: okunabilirlik için "
                     "EGITIM_GRAFIK_EN/BOY değerini büyütün")

    # pyplot yerine doğrudan Figure: global figür listesi olmadan thread-safe.
    fig = Figure(figsize=(en / _DPI, bo / _DPI), dpi=_DPI, facecolor=ARKA)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([sol_bosluk, alt, 1.0 - sol_bosluk - sag_bosluk, yukseklik])
    ax.set_facecolor(ARKA)

    # --- eksenler, ızgara ----------------------------------------------------
    fiyat_ticks, ondalik = _fiyat_adimlari(ymin, ymax)
    zaman_etiketleri = _zaman_etiketleri(zamanlar, n)
    if chart_transform is not None:
        ax.set_xlim(chart_transform.x_min, chart_transform.x_max)
        ax.set_ylim(chart_transform.price_min, chart_transform.price_max)
    else:
        ax.set_xlim(-0.75, n - 0.25)
        ax.set_ylim(ymin, ymax)
    ax.set_axisbelow(True)
    ax.grid(True, which="major", color=IZGARA, linewidth=0.75 * olcek, alpha=1.0)
    ax.yaxis.set_major_locator(matplotlib.ticker.FixedLocator(fiyat_ticks))
    ax.yaxis.set_major_formatter(
        # FuncFormatter (değer, tick pozisyonu) ile çağrılır; pozisyon
        # ondalık sayısına karışmasın diye ikinci parametre sabittir.
        matplotlib.ticker.FuncFormatter(lambda v, _poz=0: f"{v:.{ondalik}f}"))
    if zaman_etiketleri:
        ax.xaxis.set_major_locator(
            matplotlib.ticker.FixedLocator([i for i, _ in zaman_etiketleri]))
        ax.xaxis.set_major_formatter(
            matplotlib.ticker.FixedFormatter([lab for _, lab in zaman_etiketleri]))
    else:
        ax.set_xticks([])
    for kenar in ("top", "left"):
        ax.spines[kenar].set_visible(False)
    for kenar in ("right", "bottom"):
        ax.spines[kenar].set_color(EKSEN_CIZGI)
        ax.spines[kenar].set_linewidth(0.8 * olcek)
    ax.tick_params(axis="y", colors=EKSEN_YAZI, labelsize=10.5 * olcek,
                   length=2.5 * olcek, pad=4 * olcek)
    ax.tick_params(axis="x", colors=EKSEN_YAZI, labelsize=10 * olcek,
                   length=2.5 * olcek, pad=4 * olcek,
                   labelbottom=tarih_acik and not hacim_acik)
    # Fiyat ekseni TradingView'deki gibi SAĞDA; sol kenar yalnız grafik alanıdır.
    ax.yaxis.tick_right()

    # --- domain katmanı (yalnız nesnel OB/FVG + BOS/CHoCH) -------------------
    bolge_sayisi = olay_sayisi = annotation_sayisi = result_annotation_sayisi = 0
    if annotations is not None and chart_transform is not None:
        annotation_sayisi = _annotationlari_ciz(
            ax, annotations, chart_transform, aralik, olcek,
        )
        if not annotation_sayisi:
            uyari.append("G01 annotation katmanı: görünür kayıt yok")
    elif domain and asama == "soru":
        bolge_sayisi = _bolgeleri_ciz(ax, goruntu.get("zone"), n, aralik, olcek)
        if olay_acik:
            olay_sayisi = _olaylari_ciz(ax, goruntu.get("olay"), n, aralik, olcek)
        if not bolge_sayisi and not olay_sayisi:
            uyari.append("domain katmanı: görünür bölge/olay yok")

    # --- mumlar --------------------------------------------------------------
    govde = 0.62
    fitil_pt = max(0.7, min(2.4, 1.15 * olcek, adim_px * 0.35))
    govde_pt = max(0.5, min(1.6, 0.85 * olcek, adim_px * 0.22))
    min_govde = max(aralik * 0.0015, 1e-12)
    for i in range(n):
        a, k = acilis[i], kapanis[i]
        y, d = yuksek[i], dusuk[i]
        if not (_gecerli(a) and _gecerli(k) and _gecerli(y) and _gecerli(d)):
            continue
        a, k, y, d = float(a), float(k), float(y), float(d)
        yukselen = k >= a
        renk = MUM_YUKSELIS if yukselen else MUM_DUSUS
        ax.plot([i, i], [d, y], color=renk, linewidth=fitil_pt,
                solid_capstyle="butt", zorder=3)
        taban, tavan = sorted((a, k))
        ax.bar([i], [max(tavan - taban, min_govde)], bottom=taban, width=govde,
               facecolor=renk, edgecolor=renk, linewidth=govde_pt, zorder=4)

    # Result records are deliberately a separate layer. Prediction callers do
    # not pass them, so CORRECT/INCORRECT can never leak into prediction.png.
    if result_annotations is not None and chart_transform is not None and render_result_layer:
        result_annotation_sayisi = _annotationlari_ciz(
            ax, result_annotations, chart_transform, aralik, olcek, result_layer=True,
        )

    # --- tahmin noktası işareti (dikey çizgi YOK) ----------------------------
    kesit = int((goruntu.get("replay") or {}).get("kesit") or (n - 1))
    y_isaret = ymin + pad * 0.40
    if asama == "sonuc" and 0 <= kesit < n - 1:
        y_ust = y_isaret + pad * 0.55
        genislik = 0.34
        ax.add_patch(Polygon(
            [[kesit - genislik, y_isaret], [kesit + genislik, y_isaret],
             [kesit, y_ust]],
            closed=True, facecolor=ISARET, edgecolor="none",
            zorder=6, gid=ISARET_GID))

    # --- hacim paneli (varsayılan kapalı) ------------------------------------
    if hacim_acik:
        vol_ax = _hacim_paneli(
            fig, [sol_bosluk, alt_bosluk, 1.0 - sol_bosluk - sag_bosluk,
                  hacim_yukseklik],
            hacim[:n], acilis[:n], kapanis[:n], olcek)
        if zaman_etiketleri:
            vol_ax.xaxis.set_major_locator(
                matplotlib.ticker.FixedLocator([i for i, _ in zaman_etiketleri]))
            vol_ax.xaxis.set_major_formatter(
                matplotlib.ticker.FixedFormatter([lab for _, lab in zaman_etiketleri]))
        vol_ax.tick_params(labelbottom=tarih_acik)

    # --- içerik kimliği (grafik katmanı; kırpmada grafikle birlikte kalır) --
    sembol = str(goruntu.get("sembol") or "?").upper()
    tf_en = TF_EN.get(str(tf), str(tf).upper())
    ax.text(0.010, 0.962, f"{sembol} · {tf_en}", transform=ax.transAxes,
            color=METIN, fontsize=13.5 * olcek, fontweight="bold",
            ha="left", va="top", zorder=6)

    # --- AYRI KATMAN: soru/sonuç/CTA metinleri PNG'ye gömülmez ---------------
    # Video tarafı gerçek fiyat hareketini tarafsız kullanır; metinleri bu
    # normalize koordinatlardan sonradan ekler. Üst bant (ust_bosluk) bu
    # metinler için ayrılmıştır — kare alanı metni örtmez.
    uzer_katman: list[dict] = []
    if asama == "sonuc":
        uzer_katman.append(
            {"katman": "sonuc", "metin": "PREDICTION RESULT",
             "x": 0.972, "y": 0.965, "hiza": "sag", "dikey": "taban",
             "boyut": 14, "stil": "baslik"})
        if answer is not None:
            dogru = answer.get("tahmin") == answer.get("direction")
            rozet = "CORRECT" if dogru else "INCORRECT"
            uzer_katman.append(
                {"katman": "sonuc", "metin": rozet,
                 "x": 0.972, "y": 0.930, "hiza": "sag", "dikey": "ust",
                 "boyut": 10.5, "stil": "rozet",
                 "renk": DOGRU_RENK if dogru else YANLIS_RENK})
            tahmin_en = YON_EN.get(str(answer.get("tahmin") or ""), "?")
            gercek_en = YON_EN.get(str(answer.get("direction") or ""), "?")
            uzer_katman.append(
                {"katman": "sonuc",
                 "metin": f"YOUR CALL: {tahmin_en}  ·  ACTUAL: {gercek_en}",
                 "x": round(sol_bosluk + 0.012 * (1 - sol_bosluk - sag_bosluk), 4),
                 "y": round(alt + 0.030 * yukseklik, 4),
                 "hiza": "sol", "dikey": "alt",
                 "boyut": 10.5, "stil": "satir"})
    else:
        uzer_katman += [
            {"katman": "soru", "metin": "PRICE ACTION",
             "x": 0.028, "y": 0.932, "hiza": "sol", "dikey": "ust",
             "boyut": 10, "stil": "altbaslik"},
            {"katman": "soru", "metin": "BUY OR SELL?",
             "x": 0.972, "y": 0.963, "hiza": "sag", "dikey": "taban",
             "boyut": 15.5, "stil": "baslik"},
            {"katman": "soru", "metin": "MARKET PREDICTION",
             "x": 0.972, "y": 0.932, "hiza": "sag", "dikey": "ust",
             "boyut": 10, "stil": "altbaslik"},
        ]

    # Tahmin anı çapası: video katmanı işareti/CTA'yı bu noktaya sabitler.
    bar_tahmin = max(0, min(kesit if asama == "sonuc" else n - 1, n - 1))
    x_fig = sol_bosluk + ((bar_tahmin + 0.75) / (n + 0.5)) * (1 - sol_bosluk - sag_bosluk)
    y_fig = alt + (y_isaret - ymin) / (ymax - ymin) * yukseklik
    tahmin_anki = {"x": round(x_fig, 4), "y": round(y_fig, 4), "bar": bar_tahmin}

    yol_kapali = os.path.abspath(str(cikti))
    os.makedirs(os.path.dirname(yol_kapali) or ".", exist_ok=True)
    fig.savefig(yol_kapali, dpi=_DPI, facecolor=fig.get_facecolor())
    # pyplot.close yok: Figure (canvas ile) fonksiyon bitince GC'ye bırakılır.

    meta = {
        "yol": yol_kapali, "mum_sayisi": n, "asama": asama,
        "domain": bool(domain and asama == "soru"),
        "bolge_sayisi": bolge_sayisi, "olay_sayisi": olay_sayisi,
        "annotation_sayisi": annotation_sayisi,
        "result_annotation_sayisi": result_annotation_sayisi,
        "layer_names": ["base_chart"]
        + (["annotation_layer"] if annotations is not None else [])
        + (["result_layer"] if result_annotation_sayisi else []),
        "chart_transform": chart_transform.to_dict() if chart_transform is not None else None,
        "genislik": en, "yukseklik": bo,
        "sure_ms": int((time.time() - bas) * 1000),
        "png_kb": round(os.path.getsize(yol_kapali) / 1024, 1)
        if os.path.exists(yol_kapali) else 0,
        "uzer_katman": uzer_katman, "tahmin_anki": tahmin_anki,
        "uyarilar": uyari,
    }
    return yol_kapali, meta
