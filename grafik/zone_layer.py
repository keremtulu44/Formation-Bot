"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence


def _zone_kunye(_context, b: Mapping[str, Any]) -> str:
    """Kutu künyesi: oluşum tarihi (`12 Eyl`) — bölgenin yaşı karar vericidir.

    Motor alanı `source_time` (OB) / `formation_time` (FVG). Alan yoksa boş döner
    ve kutu tek satır etiketle çizilir (uydurma tarih yazılmaz).
    """
    ham = b.get("zaman")
    if not ham:
        return ""
    try:
        dt = _context.datetime.fromisoformat(str(ham))
    except (TypeError, ValueError):
        return ""
    return f"{dt.day:02d} {_context._AY.get(dt.month, '')}".strip()


def _zone_ciz(_context, ax, zone: Mapping[str, Any], n: int, aralik: Sequence[float], sag: Optional[list], kutular: Any, *, sag_bosluk: int, engel_y: Sequence[float]) -> dict[str, int]:
    """Yalnız OB/FVG kutuları + KUTU İÇİ yazı. Dönüş: sayaç sözlüğü.

    FAZ 3 §1/§2 kuralları (kullanıcı planı 2026-10-15):
      * TAZE OB (doluluk ≈ 0): canlı dolgu (%25), belirgin DÜZ dış çizgi.
      * KISMEN DOLMUŞ OB: kalan açık alan %12 canlı renkte kalır, DOLAN bant mat
        griye (`PALET["dolan"]`, %8) döner; dış çizgi kesiklidir ve sınır çizgisi
        "ne kadarı tükendi" cetvelini verir.
      * KIRILMIŞ/GEÇERSİZ OB: kutu boşalır, yalnız çok silik bir iz kalır.
      * FVG: doluluk hesabı YAPILMAZ — aktif dengesizlik bölgesi olarak tek ton
        (boğa turkuaz / ayı mor) + ince kesikli kontur; OB ile karışmaz.
    Etiket kutunun İÇİNDE (`OB↓ %41`): "hangi kutu, ne kadarı dolu" kutunun kendinde.
    Yazı sığmazsa (kutu çok ince/dar) etiket sağ şeride yedeklenir ve `sag` listesine
    eklenir; hiçbir etiket sessizce düşmez.

    Kalın kenar boğada ALT, ayıda ÜST kenarda (§0.12r): boğa/ayı ayrımı renk
    değiştirmeden de okunur.

    `kutular` verilirse (mum piksel kutuları) ve `engel_y` yapısal yatay çizgileri
    bildirirse, yazı kutu içinde çakışmasız konuma kaydırılır; mümkün değilse
    en az çakışan konum veya sağ şerit yedeği seçilir.
    """
    from matplotlib.patches import Rectangle

    renk = {"ob": _context.PALET["ob"], "fvg": _context.PALET["fvg"], "eng": _context.PALET["engulf"]}
    gorunur = max(1e-9, float(aralik[1]) - float(aralik[0]))
    dolgu = _context.SABITLER["doldurma"]
    kalinlik = _context.SABITLER["zone_kalinlik"]
    ic, seride = 0, []
    dolgu_sayisi, orta_sayisi, kunye_sayisi = 0, 0, 0
    # Kutu yüksekliği PİKSEL cinsinden ölçülür (orta çizgi/ince kutu kararı).
    try:
        _ax_px = ax.get_window_extent()
        _px_birim = float(_ax_px.height) / max(1e-9, gorunur)
    except Exception:
        _px_birim = 0.0
    for b in (_context._grafik_zone(zone).get("cizilen") or []):
        alt, ust = float(b["alt"]), float(b["ust"])
        x0, x1 = int(b.get("x0") or 0), int(b.get("x1", n - 1))
        # Son muma kadar uzanan kutu sağ boşluğa da uzar (kutu "devam eder").
        if x1 >= n - 1:
            x1 = x1 + int(sag_bosluk)
        genislik_cizgi = max(1.0, x1 - x0 + 1.0)
        yukseklik = max(ust - alt, gorunur * 0.0015)
        durum = str(b.get("durum") or "").upper()
        tamamlandi = bool(b.get("tamamlandi")) or durum in _context._BOLGE_TAMAM
        aday = durum in _context._BOLGE_ARA
        _renk_b = _context._zone_renk(b)                  # FAZ 3 §2: tip + yön → renk grubu
        # FAZ 3 §A: doluluk artık `mitigated_percentage` ile de gelebilir.
        dol = _context._gercek(b.get("doluluk"))
        if dol is None:
            for _alan in ("mitigated_percentage", "mitigation", "fill_ratio"):
                _mp = _context._gercek(b.get(_alan))
                if _mp is None:
                    continue
                dol = max(0.0, min(1.0, (_mp / 100.0) if _mp > 1.0 else _mp))
                break
        _taze_esik = float(_context.SABITLER["ob_taze_esik"])
        _td = str(b["tip"])
        taze = bool(_td == "ob" and (dol is None or dol <= _taze_esik))
        kismen = bool(_td == "ob" and not taze and not tamamlandi)
        # KALAN (hâlâ canlı) alanın alfası — FAZ 3 §2 paleti:
        #   taze OB %25 · kısmen dolmuş OB %12 · FVG %15 (doluluk hesabı yapmaz)
        if b["tip"] == "ob":
            temel_dolgu = float(dolgu["ob_kalan"] if kismen else dolgu["ob_taze"])
        else:
            temel_dolgu = float(dolgu["fvg"])
        if yukseklik / gorunur > float(dolgu["golge_esik_orani"]):
            saydam = float(dolgu["ince"])          # çok yüksek kutu: dolgu daha da açık
        elif aday:
            saydam = temel_dolgu * 0.35
        elif tamamlandi:
            # Geçersizleşen/kırılan kutu: içi BOŞALIR, yalnız silik bir iz kalır.
            saydam = float(dolgu["kapanan"])
        elif durum and durum not in _context._BOLGE_DOLU:
            saydam = temel_dolgu * 0.5
        else:
            saydam = temel_dolgu
        if b["tip"] == "eng":
            saydam = 0.0                         # engulfing alanı: yalnız sınır çizgisi
        kenar_alfa = 0.30 if tamamlandi else (0.58 if aday else 0.92)
        if taze:
            kenar_alfa = 1.0                     # taze OB: belirgin düz dış çizgi
        if durum and durum not in _context._BOLGE_DOLU and not (aday or tamamlandi):
            kenar_alfa = 0.72                    # bilinmeyen durum: nötr kontur
        # --- GÖRSEL-8 · TON YÖNÜ -------------------------------------------
        # Kutu artık TEK parça dolgu değil: doldurulmamış (kalan) alan KOYU tonda,
        # DOLAN bant AÇIK tonda çizilir. Çerçeve dolgusuz ayrı bir dikdörtgen.
        # Uçlarda (%0 / %100) bant yoktur; kutu tek parça koyu kalır.
        # DOLAN bant: mat gri (FAZ 3 §2) — "neresi tükendi" canlı renkteki kalan
        # alandan ayrılır. FVG doluluk HESABI YAPMAZ: tek ton, kesikli ince kontur.
        yuk_span = max(ust - alt, gorunur * 0.0015)
        bolunur = (dol is not None and b["tip"] == "ob" and not tamamlandi
                   and _taze_esik < dol <= 0.98)
        parcalar: list[tuple[float, float, float, str]] = []
        sinir = None
        if bolunur:
            # Dolan bant HER ZAMAN kalan alandan soluk kalır (`dolan ≤ kalan×0,75`):
            # çok yüksek kutuda kalan alan `ince` tonuna düşse bile sıralama korunur.
            gri = min(float(dolgu["ob_dolan"]), float(saydam) * 0.75)
            if int(b.get("yon") or 1) >= 0:            # boğa: dolgu ÜSTTEN aşağı
                d_alt, d_ust = ust - yuk_span * dol, ust
                sinir = d_alt
                parcalar = [(d_alt, d_ust, gri, _context.PALET["dolan"]), (alt, d_alt, saydam, _renk_b)]
            else:                                      # ayı: dolgu ALTTAN yukarı
                d_alt, d_ust = alt, alt + yuk_span * dol
                sinir = d_ust
                parcalar = [(d_alt, d_ust, gri, _context.PALET["dolan"]), (d_ust, ust, saydam, _renk_b)]
        else:
            parcalar = [(alt, ust, saydam, _renk_b)]
        for p_alt, p_ust, p_alfa, p_renk in parcalar:
            if p_ust - p_alt <= 0:
                continue
            ax.add_patch(Rectangle((x0 - 0.5, p_alt), genislik_cizgi,
                                   max(p_ust - p_alt, gorunur * 0.0008),
                                   facecolor=p_renk, alpha=p_alfa,
                                   edgecolor="none", zorder=1))
        # Kontur stili bilgiyi renkten BAĞIMSIZ taşır (FAZ 3):
        #   taze OB  → düz (solid) belirgin sınır
        #   kısmen   → kesikli (dolmuş bölge var)
        #   FVG      → ince kesikli (aralık, kutu değil)
        #   aday     → noktalı · tamamlanan → soluk uzun kesik
        if tamamlandi:
            kenar_stili = (0, (4, 3))
        elif aday:
            kenar_stili = (0, (1, 2))
        elif b["tip"] == "fvg":
            kenar_stili = (0, (3, 3))
        elif b["tip"] == "eng":
            kenar_stili = (0, (4, 3))
        elif kismen:
            kenar_stili = (0, (4, 3))
        else:
            kenar_stili = "solid"
        ax.add_patch(Rectangle((x0 - 0.5, alt), genislik_cizgi, yukseklik,
                               facecolor="none", edgecolor=_renk_b,
                               linewidth=float(kalinlik["kenar"]), alpha=kenar_alfa,
                               linestyle=kenar_stili, zorder=1.05))
        # Dolan bandın SINIR çizgisi: "%X dolu" bilgisinin geometrisi (cetvel).
        if sinir is not None:
            ax.plot([x0 - 0.5, x0 - 0.5 + genislik_cizgi], [sinir, sinir],
                    color=_context.PALET["dolan"], linewidth=1.0, alpha=0.9,
                    solid_capstyle="butt", zorder=1.6)
        y_vurgu = alt if b.get("vurgu", "alt") == "alt" else ust   # §0.12r
        ax.plot([x0 - 0.5, x0 - 0.5 + genislik_cizgi], [y_vurgu, y_vurgu],
                color=_renk_b, linewidth=float(kalinlik["vurgu"]),
                alpha=kenar_alfa, solid_capstyle="butt", zorder=2)
        # --- DOLULUK CETVELİ (GÖRSEL-5): motorun dolgu yönüyle AYNI geometri ---
        # Boğa kutuda dolgu üstten aşağı, ayı kutuda alttan yukarı ilerler (bkz.
        # modül başlığı: OB `fill_ratio`, FVG `wick_fill_ratio` formülleri).
        # Dolan kısım daha koyu tonda + sınır ÇİZGİSİ: "%X dolu" bilgisi hem
        # sayı hem GEOMETRİ olarak görünür (kullanıcı: "hem cetvel hem %").
        # (GÖRSEL-8) Dolan bant + sınır çizgisi yukarıda çizildi; burada sayaç.
        if bolunur:
            dolgu_sayisi += 1
        # --- %50 ORTA ÇİZGİSİ (FVG): bölgenin yarısı "consequent encroachment" ---
        # Yalnız okunabilecek kadar yüksek FVG kutularında; ince kutuda gürültü olur.
        if b["tip"] == "fvg" and _px_birim and (yukseklik * _px_birim) >= 8.0:
            yorta = (alt + ust) / 2.0
            orta_alpha = 0.4 if not (aday or tamamlandi) else 0.4 * kenar_alfa
            ax.plot([x0 - 0.5, x0 - 0.5 + genislik_cizgi], [yorta, yorta],
                    color=_renk_b, linewidth=0.6, alpha=orta_alpha,
                    linestyle=(0, (1, 2)), zorder=1.5)
            orta_sayisi += 1
        if not zone.get("etiket_ic", True):
            continue
        # --- kutu İÇİ etiket (GÖRSEL-4): "hangi kutu, ne kadar dolu" kutuda yazılı ---
        metin = _context._zone_metni(b)
        kunye = _context._zone_kunye(b)
        # Künye (oluşum tarihi) ikinci satıra YALNIZ sığıyorsa girer; sığmıyorsa
        # tek satırla devam edilir — yazı hiçbir durumda kutudan taşmaz.
        iki = f"{metin}\n{kunye}" if kunye else ""
        if iki and _context._kutu_yazisi_sigar(ax, b, x0, x1, n + sag_bosluk, aralik, iki):
            kunye_sayisi += 1
        else:
            iki = metin
        if _context._kutu_yazisi_sigar(ax, b, x0, x1, n + sag_bosluk, aralik, iki) and _context._kutu_yazisi_koy(
                ax, b, x0, x1, n + sag_bosluk, aralik, iki, _renk_b, kutular,
                engel_y=engel_y):
            ic += 1
        else:
            seride.append({**b, "x1": x1})
    fiyat_kayitlari = [{**b, "x1": int(b.get("x1", n - 1)) +
                        (int(sag_bosluk) if int(b.get("x1", n - 1)) >= n - 1 else 0)}
                       for b in (_context._grafik_zone(zone).get("cizilen") or [])]
    araliklar = _context._zone_sag_adaylari(zone, n, yalniz=fiyat_kayitlari)
    if sag is not None:
        sag.extend(araliklar)
    return {"ic": ic, "serit": len(araliklar), "dolgu": dolgu_sayisi,
            "orta": orta_sayisi, "kunye": kunye_sayisi}
