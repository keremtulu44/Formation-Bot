"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence


def _stabil_katman_gorunmuyor(_context, cizgiler: Mapping[str, Any], eksik: Sequence[str]) -> str | None:
    """Hazır ama görünür fiyat aralığında hiç çizilemeyen Stabil katmanı.

    `hazir=False` (veri/kaynak yok) ile `hazir=True` fakat `gorunur_bar=0`
    (seviye kadrajın dışında) farklı durumlardır; kullanıcı ikisini aynı boşluk
    gibi görmemeli. Dönen metin yalnız bilgi amaçlıdır, çizim/ok kararını
    değiştirmez. Sorunlu (`eksik`) katman bu mesaja dahil edilmez.
    """
    adlar = [etiket for ad, etiket in (("stabil", "destek"), ("stabil_direnc", "direnç"))
             if (cizgiler.get(ad) or {}).get("hazir")
             and int((cizgiler.get(ad) or {}).get("gorunur_bar") or 0) <= 0
             and ad not in set(eksik or ())]
    return f"Stabil {'/'.join(adlar)} hazır ancak kadraj dışında" if adlar else None


def _stabil_ciz(_context, ax: Any, goruntu: Mapping[str, Any], katman_n: int, aralik: tuple[float, float], *, kadrajda: bool, dusuk: Sequence[Optional[float]], yuksek: Sequence[Optional[float]], sag_adaylar: Optional[list[dict[str, Any]]]) -> dict[str, Any]:
    """Destek stepline + geri alım/güçlü yukarı momentum `▲` + sağ `Destek` çipi."""
    from matplotlib.collections import LineCollection

    stabil = goruntu.get("stabil") or {}
    seviyeler = list(stabil.get("seviyeler") or [])[:katman_n]
    renkler = list(stabil.get("renkler") or [])[:katman_n]
    reclaim_barlar = [
        int(idx) for idx in (stabil.get("reclaim_barlar") or [])
        if isinstance(idx, (int, float)) and 0 <= int(idx) < katman_n
    ]
    momentum_barlar = [
        int(idx) for idx in (stabil.get("momentum_barlar") or [])
        if isinstance(idx, (int, float)) and 0 <= int(idx) < katman_n
        and int(idx) not in set(reclaim_barlar)
    ]
    dikey = {int(i) for i in (stabil.get("dikey_barlar") or [])
             if isinstance(i, (int, float)) and 0 <= int(i) < katman_n}
    # Eski/elle hazırlanan snapshot'ta da çizgisi o barda seviye değiştiriyorsa
    # dikey bağlantı üzerinden ▲ sızmaz. Sonraki statik barlar bu yolla tahmin edilmez.
    for i in range(1, len(seviyeler)):
        onceki, simdiki = _context._gercek(seviyeler[i - 1]), _context._gercek(seviyeler[i])
        if onceki is not None and simdiki is not None and abs(simdiki - onceki) > max(1e-8, abs(simdiki) * 1e-9):
            dikey.add(i)
    asagi_barlar = {int(i) for i in (stabil.get("dikey_deneme_barlar") or [])
                     if isinstance(i, (int, float)) and 0 <= int(i) < katman_n}
    asagi_barlar.update((set(reclaim_barlar) | set(momentum_barlar)) & dikey)
    reclaim_barlar = [i for i in reclaim_barlar if i not in dikey and i not in asagi_barlar]
    momentum_barlar = [i for i in momentum_barlar if i not in dikey and i not in asagi_barlar]
    ozet = {
        "hazir": bool(stabil.get("hazir")),
        "cizildi": False,
        "son_seviye": _context._gercek(stabil.get("son_seviye")),
        "son_renk": stabil.get("son_renk"),
        "gorunur_bar": 0,
        "reclaim_isaret": 0,
        "reclaim_supurme_isaret": 0,
        "momentum_isaret": 0,
        "momentum_taban_isaret": 0,
        "baglam_cok_guclu_isaret": 0,
        "baglam_guclu_isaret": 0,
        "baglam_zayif_isaret": 0,
        "iptal_isaret": 0,
        "dikey_deneme_isaret": 0,
        "kadrajda": bool(kadrajda),
    }
    if not seviyeler or not ozet["hazir"]:
        return ozet

    y_lo, y_hi = float(aralik[0]), float(aralik[1])
    y_span = max(y_hi - y_lo, 1e-9)

    yatay_parcalar: list[list[tuple[float, float]]] = []
    yatay_renkler: list[str] = []
    dikey_parcalar: list[list[tuple[float, float]]] = []
    dikey_renkler: list[str] = []

    aktif_parca: list[tuple[float, float]] = []
    aktif_renk: Optional[str] = None
    onceki_y: Optional[float] = None
    son_gorunur_y: Optional[float] = None
    son_gorunur_rol: Optional[str] = None
    gorunur_bar = 0

    for i, sv in enumerate(seviyeler):
        y = _context._gercek(sv)
        rol = renkler[i] if i < len(renkler) else None
        if y is None or rol not in {"ust", "alt"}:
            if len(aktif_parca) >= 2 and aktif_renk is not None:
                yatay_parcalar.append(aktif_parca)
                yatay_renkleri_ek = aktif_renk
                yatay_renkler.append(yatay_renkleri_ek)
            aktif_parca = []
            aktif_renk = None
            onceki_y = None
            continue

        if y_lo <= y <= y_hi:
            gorunur_bar += 1
            son_gorunur_y = y
            son_gorunur_rol = rol

        renk_hex = _context.PALET["stabil_destek"] if rol == "ust" else _context.PALET["stabil_destek_kirik"]
        x_sol = float(i) - 0.5
        x_sag = float(i) + 0.5

        step_degisti = onceki_y is not None and abs(y - onceki_y) > 1e-12
        if step_degisti and onceki_y is not None:
            # Basamak yönü kendi gerçek rengini alır: yukarı basamak zümrüt, aşağı basamak mercan.
            dikey_renk = _context.PALET["stabil_destek"] if y > onceki_y else _context.PALET["stabil_destek_kirik"]
            dikey_parcalar.append([(x_sol, onceki_y), (x_sol, y)])
            dikey_renkler.append(dikey_renk)

        if onceki_y is not None and not step_degisti and aktif_renk == renk_hex and aktif_parca:
            aktif_parca.append((x_sag, y))
        else:
            if len(aktif_parca) >= 2 and aktif_renk is not None:
                yatay_parcalar.append(aktif_parca)
                yatay_renkler.append(aktif_renk)
            aktif_parca = [(x_sol, y), (x_sag, y)]
            aktif_renk = renk_hex
        onceki_y = y

    if len(aktif_parca) >= 2 and aktif_renk is not None:
        yatay_parcalar.append(aktif_parca)
        yatay_renkler.append(aktif_renk)

    ozet["gorunur_bar"] = int(gorunur_bar)
    if not yatay_parcalar:
        return ozet

    kalinlik = float(_context.SABITLER.get("stabil_kalinlik", 1.9))
    if dikey_parcalar:
        dikey_kol = LineCollection(
            dikey_parcalar,
            colors=dikey_renkler,
            linewidths=max(1.0, kalinlik * 0.72),
            linestyles="solid",
            alpha=0.76,
            capstyle="butt",
            zorder=3.55,
            clip_on=True,
        )
        dikey_kol.set_gid("grafik-stabil-step")
        ax.add_collection(dikey_kol)

    koleksiyon = LineCollection(
        yatay_parcalar,
        colors=yatay_renkler,
        linewidths=kalinlik,
        linestyles="solid",
        capstyle="butt",
        joinstyle="miter",
        zorder=3.65,
        clip_on=True,
    )
    koleksiyon.set_gid("grafik-stabil-stepline")
    ax.add_collection(koleksiyon)
    ozet["cizildi"] = True

    # `▲` işaretlerini mumun DİBİNİN altına yerleştir; kadraj dışına taşmasın.
    #
    # 2026-11-16 (ok incelemesi): eskiden referans `min(destek, dip)` ve ofset
    # `0,018 × aralık` idi. Destek fiyattan uzakken ok desteğe kayıp mumdan
    # kopuyordu (ölçüm: 12–57 px arası değişken mesafe, `ULKER`/`AKBNK` 1G) ve
    # ofset volatiliteden bağımsızdı. Yeni kural: ref = mumun DİBİ (yoksa destek),
    # ofset = en az 0,018×aralık, en çok 0,032×aralık VEYA 0,25×tipik gövde
    # (bar başına ortalama yüksek-düşük): sakin pencerede sabit, oynak pencerede
    # bir tık daha nefes payı. Ok artık her zaman kendi mumunun dibinde durur.
    _aralik_boy = [abs(float(h) - float(l)) for h, l in zip(yuksek, dusuk)
                   if _context._gercek(h) is not None and _context._gercek(l) is not None]
    _tipik_govde = (sum(_aralik_boy) / len(_aralik_boy)) if _aralik_boy else 0.0
    _ok_ofset = max(0.018 * y_span, min(0.032 * y_span, 0.25 * _tipik_govde))

    def _ok_koordinatlari(barlar: Sequence[int]) -> tuple[list[float], list[float]]:
        rx: list[float] = []
        ry: list[float] = []
        for idx in barlar:
            sv_i = _context._gercek(seviyeler[idx]) if idx < len(seviyeler) else None
            lo_i = _context._gercek(dusuk[idx]) if idx < len(dusuk) else None
            # Önce mumun dibi; mum verisi yoksa destek seviyesi (uydurma yok).
            ref_y = lo_i if lo_i is not None else sv_i
            if ref_y is None:
                continue
            # Destek çizgisi mumun dibine ÇOK yakınsa (çizgi oku kesiyordu; ölçüm:
            # 1G karede stepline ▲'nın içinden geçiyor) işaret ikisinin ALTINA iner.
            if sv_i is not None and lo_i is not None and abs(sv_i - lo_i) <= 2.2 * _ok_ofset:
                ref_y = min(sv_i, lo_i)
            if not (y_lo <= ref_y <= y_hi):
                # Mum kadraj dışındaysa desteğe düş: işaret görünür bölgede kalsın.
                if sv_i is None or not (y_lo <= sv_i <= y_hi):
                    continue
                ref_y = sv_i
            y_pos = ref_y - _ok_ofset
            if y_pos < y_lo + 0.012 * y_span:
                y_pos = y_lo + 0.012 * y_span
            rx.append(float(idx))
            ry.append(float(y_pos))
        return rx, ry

    def _ok_grubu(barlar: Sequence[int], gid: str, *, boyut: float, dolu: bool,
                  zorder: float, alfa: float = 1.0, kenar: float = 0.7,
                  kalinlik: float = 1.35) -> int:
        """Tek bir ok kademesini çizer ve GÖRÜNEN işaret sayısını döndürür."""
        if not barlar:
            return 0
        x, y = _ok_koordinatlari(barlar)
        if not x:
            return 0
        ortak = dict(marker="^", s=boyut, zorder=zorder, clip_on=True, alpha=alfa)
        if dolu:
            sc = ax.scatter(x, y, c=_context.PALET["stabil_destek"], edgecolors=_context.PALET["zemin"],
                            linewidths=kenar, **ortak)
        else:
            sc = ax.scatter(x, y, facecolors="none", edgecolors=_context.PALET["stabil_destek"],
                            linewidths=kalinlik, **ortak)
        sc.set_gid(gid)
        return len(x)

    # Ok kademeleri — replay destekli (stabil_ok_replay_2026_11_05, 555 geçerli
    # ▲, 8 bar MFE<0,5 ATR = "zayıf tepki"): çok mumlu/kapanış geri alımı %23,1
    # zayıf → dolu tam; fitil süpürmesi (`intrabar_sweep_reclaim`) %29,6 zayıf
    # (en zayıf tür) → küçük+soluk; `upward_rebase_momentum` %17,3 zayıf ve
    # +1 ATR önce %58,7 (en güçlü) → içi boş büyük; `long_base_breakout` %28,6
    # → içi boş küçük+soluk. Tür bilgisi YOKSA (eski snapshot) nötr kademe
    # kullanılır — en güçlü görünüm varsayılan DEĞİLDİR (aşırı iddia olurdu).
    # Bu yalnız GÖRSEL kademedir; ok üretimi/bastırma değişmez (replay
    # gözlemsel, filtre kanıtı değildir).
    reclaim_turleri = stabil.get("reclaim_turleri") or {}
    momentum_turleri = stabil.get("momentum_turleri") or {}
    _momentum_bilinmiyor = not momentum_turleri

    def _tur(bar, sozluk):
        return str(sozluk.get(str(bar)) or sozluk.get(bar) or "")

    supurme = [b for b in reclaim_barlar if _tur(b, reclaim_turleri) == "intrabar_sweep_reclaim"]
    dolu = [b for b in reclaim_barlar if b not in set(supurme)]
    if _momentum_bilinmiyor:
        # Nötr: bilinmeyen tür ne "en güçlü" ne "en zayıf" sayılır.
        rebase = list(momentum_barlar)
        taban: list[int] = []
    else:
        rebase = [b for b in momentum_barlar if _tur(b, momentum_turleri) == "upward_rebase_momentum"]
        taban = [b for b in momentum_barlar if b not in set(rebase)]

    # Bağlam sınıfı (2026-11-15, doğrulanmış profil; tarama katmanı hesaplar):
    # guclu -> beyaz halka (rebase veya kırık-sonrası-sabit zeminde geri alım;
    # replay %57,5 yönde / %16,1 zayıf), zayif -> SOLUK ok
    # (düşüş-sonrası yatay zeminde geri alım/süpürme; %44,8 / %30,7).
    # Ok üretimi değişmez; yalnız vurgu değişir (filtre değildir).
    # 2026-11-16: zemin rengiyle üstünü boyama KALDIRILDI — ok kayboluyordu
    # (doküman "ok silinmez" diyordu). Zayıf ok artık kendi alfasıyla çizilir.
    _baglam = stabil.get("baglam") or {}

    def _baglam_barlar(sinif):
        return [int(b) for b in (reclaim_barlar + momentum_barlar)
                if str(_baglam.get(str(b)) or _baglam.get(b) or "") == sinif]

    _zayif = set(_baglam_barlar("zayif"))
    zayif_dolu_normal = [b for b in dolu if b in _zayif]
    zayif_dolu_supurme = [b for b in supurme if b in _zayif]
    zayif_bos = [b for b in rebase + taban if b in _zayif]
    dolu = [b for b in dolu if b not in _zayif]
    supurme = [b for b in supurme if b not in _zayif]
    rebase = [b for b in rebase if b not in _zayif]
    taban = [b for b in taban if b not in _zayif]

    # Dolu ▲ (destek rengi): güçlü geri alım (altına sarkıp geri çıkma).
    ozet["reclaim_isaret"] = (
        _ok_grubu(dolu, "grafik-stabil-reclaim", boyut=48, dolu=True, zorder=4.8)
        + _ok_grubu(zayif_dolu_normal, "grafik-stabil-reclaim-zayif", boyut=44,
                    dolu=True, zorder=4.8, alfa=0.35)
    )
    ozet["reclaim_supurme_isaret"] = (
        _ok_grubu(supurme, "grafik-stabil-reclaim-supurme", boyut=34, dolu=True,
                  zorder=4.75, alfa=0.55, kenar=0.6)
        + _ok_grubu(zayif_dolu_supurme, "grafik-stabil-reclaim-supurme-zayif", boyut=34,
                    dolu=True, zorder=4.75, alfa=0.22, kenar=0.6)
    )

    # İçi boş ▲ (destek rengi): destek altına inmeden gelen güçlü YUKARI mum.
    # Tür bilinmiyorsa nötr boyut (50) kullanılır: 62 yalnız kanıtlı rebase'in.
    ozet["momentum_isaret"] = (
        _ok_grubu(rebase, "grafik-stabil-momentum",
                  boyut=50.0 if _momentum_bilinmiyor else 62.0, dolu=False, zorder=4.85)
        + _ok_grubu(zayif_bos, "grafik-stabil-momentum-zayif", boyut=46, dolu=False,
                    zorder=4.85, alfa=0.30)
    )
    ozet["momentum_taban_isaret"] = _ok_grubu(
        taban, "grafik-stabil-momentum-taban", boyut=44, dolu=False,
        zorder=4.85, alfa=0.6, kalinlik=1.1)

    # A later opposing BOS changes the historical arrow's current state; it
    # does not erase the original event or introduce a new symbol.
    cancelled = sorted({int(i) for i in (stabil.get("iptal_barlar") or ())
                        if isinstance(i, (int, float)) and 0 <= int(i) < katman_n
                        and int(i) not in dikey and int(i) not in asagi_barlar})
    cx, cy = _ok_koordinatlari(cancelled)
    if cx:
        sc = ax.scatter(cx, cy, marker="^", s=48, c="#9CA3AF", alpha=0.55,
                        edgecolors=_context.PALET["zemin"], linewidths=0.7, zorder=4.8, clip_on=True)
        sc.set_gid("grafik-stabil-iptal")
        ozet["iptal_isaret"] = len(cx)

    _cgx, _cgy = _ok_koordinatlari(_baglam_barlar("cok_guclu"))
    if _cgx:
        # Ekstra güçlü: çift beyaz halka (dış + iç).
        sc = ax.scatter(_cgx, _cgy, marker="o", s=300, facecolors="none",
                        edgecolors="#ffffff", linewidths=1.4, zorder=4.92, clip_on=True)
        sc.set_gid("grafik-stabil-baglam-cok-guclu-dis")
        sc = ax.scatter(_cgx, _cgy, marker="o", s=170, facecolors="none",
                        edgecolors="#e5e7eb", linewidths=1.0, zorder=4.93, clip_on=True)
        sc.set_gid("grafik-stabil-baglam-cok-guclu")
        ozet["baglam_cok_guclu_isaret"] = len(_cgx)
    _gx, _gy = _ok_koordinatlari(_baglam_barlar("guclu"))
    if _gx:
        sc = ax.scatter(_gx, _gy, marker="o", s=150, facecolors="none",
                        edgecolors="#e5e7eb", linewidths=1.1, zorder=4.9, clip_on=True)
        sc.set_gid("grafik-stabil-baglam-guclu")
        ozet["baglam_guclu_isaret"] = len(_gx)
    # Zayıf bağlam SAYACI: ok zaten soluk çizildi; ayrı bir örtü/işaret yok.
    _zx, _zy = _ok_koordinatlari(sorted(_zayif))
    ozet["baglam_zayif_isaret"] = len(_zx)

    # Dikey adaylar teşhis olarak kalır; bastırılmış oka yeni işaret çizilmez.

    # Sağ eksende net `Destek <fiyat>` çipi (yalnız son mumda aktif destek kadraj içindeyse)
    son_sv = _context._gercek(seviyeler[-1]) if seviyeler else None
    son_rol = renkler[-1] if renkler else None
    if (
        sag_adaylar is not None
        and kadrajda
        and son_sv is not None
        and (y_lo <= son_sv <= y_hi)
    ):
        sag_adaylar.append({
            "kaynak": "stabil",
            "x": float(katman_n) - 0.5,
            "y": float(son_sv),
            "metin": f"Destek {_context.sayi(son_sv)}",
            "renk": _context.PALET["stabil_ust"] if son_rol == "ust" else _context.PALET["stabil_alt"],
            "bg": _context.PALET["chip_zemin"],
            "oncelik": 6,
            "yeni": float(katman_n),
        })

    return ozet


def _stabil_direnc_ciz(_context, ax: Any, goruntu: Mapping[str, Any], katman_n: int, aralik: tuple[float, float], *, kadrajda: bool, dusuk: Sequence[Optional[float]], yuksek: Sequence[Optional[float]], sag_adaylar: Optional[list[dict[str, Any]]]) -> dict[str, Any]:
    """Ayrı kesik direnç stepline; ▼ dönüş/momentum ve ▲ yapı uyarısı.

    Kırmızı güvenli taraf, yeşil direnç üstüdür. Geometrik konektör yalnız
    çizgidir; destek renderer'ındaki eski snapshot sezgisini burada uygulayıp
    motorun kararını yeniden sınıflandırmayız.
    """
    from matplotlib.collections import LineCollection

    layer = goruntu.get("stabil_direnc") or {}
    levels = list(layer.get("seviyeler") or [])[:katman_n]
    roles = list(layer.get("renkler") or [])[:katman_n]
    summary = {
        "hazir": bool(layer.get("hazir")), "durum": layer.get("durum"), "neden": layer.get("neden"),
        "cizildi": False, "son_seviye": _context._gercek(layer.get("son_seviye")),
        "son_renk": layer.get("son_renk"), "gorunur_bar": 0, "kadrajda": bool(kadrajda),
        "donus_isaret": 0, "momentum_isaret": 0, "iptal_isaret": 0, "dikey_deneme_isaret": 0,
    }
    if not summary["hazir"] or not levels:
        return summary
    y_lo, y_hi = float(aralik[0]), float(aralik[1])
    span = max(y_hi - y_lo, 1e-9)
    horizontal: list[list[tuple[float, float]]] = []
    horizontal_colors: list[str] = []
    steps: list[list[tuple[float, float]]] = []
    step_colors: list[str] = []
    active: list[tuple[float, float]] = []
    active_color: Optional[str] = None
    previous: Optional[float] = None

    for i, raw in enumerate(levels):
        y = _context._gercek(raw)
        role = roles[i] if i < len(roles) else None
        if y is None or role not in {"ust", "alt"}:
            if len(active) >= 2 and active_color:
                horizontal.append(active)
                horizontal_colors.append(active_color)
            active, active_color, previous = [], None, None
            continue
        if y_lo <= y <= y_hi:
            summary["gorunur_bar"] += 1
        color = _context.PALET["stabil_direnc"] if role == "alt" else _context.PALET["stabil_direnc_kirik"]
        x_left, x_right = float(i) - 0.5, float(i) + 0.5
        changed = previous is not None and abs(y - previous) > 1e-12
        if changed and previous is not None:
            steps.append([(x_left, previous), (x_left, y)])
            # Mirror support's directional connector colors as well: a rising
            # resistance is the reflection of a falling support, and vice versa.
            # This connector is geometry only, not a new signal or regime.
            step_colors.append(_context.PALET["stabil_direnc_kirik"] if y > previous else _context.PALET["stabil_direnc"])
        if previous is not None and not changed and active_color == color and active:
            active.append((x_right, y))
        else:
            if len(active) >= 2 and active_color:
                horizontal.append(active)
                horizontal_colors.append(active_color)
            active, active_color = [(x_left, y), (x_right, y)], color
        previous = y
    if len(active) >= 2 and active_color:
        horizontal.append(active)
        horizontal_colors.append(active_color)
    if not horizontal:
        return summary

    width = float(_context.SABITLER.get("stabil_kalinlik", 1.9))
    if steps:
        step_collection = LineCollection(steps, colors=step_colors, linewidths=max(1.0, width * 0.72),
                                         linestyles="solid", alpha=0.76, zorder=3.57, clip_on=True)
        step_collection.set_gid("grafik-stabil-direnc-step")
        ax.add_collection(step_collection)
    collection = LineCollection(horizontal, colors=horizontal_colors, linewidths=width,
                                linestyles=(0, (4, 2)), capstyle="butt", joinstyle="miter",
                                zorder=3.67, clip_on=True)
    collection.set_gid("grafik-stabil-direnc-stepline")
    ax.add_collection(collection)
    step_visible = any(min(seg[0][1], seg[1][1]) <= y_hi and max(seg[0][1], seg[1][1]) >= y_lo
                       for seg in steps)
    summary["cizildi"] = bool(summary["gorunur_bar"] or step_visible)

    def indices(name: str) -> list[int]:
        return sorted({int(i) for i in (layer.get(name) or ())
                       if isinstance(i, (int, float)) and 0 <= int(i) < min(katman_n, len(levels))})

    def coordinates(bars: Sequence[int], *, above: bool) -> tuple[list[float], list[float]]:
        xs: list[float] = []
        ys: list[float] = []
        for i in bars:
            level = _context._gercek(levels[i])
            candle = _context._gercek(yuksek[i] if above and i < len(yuksek)
                             else dusuk[i] if not above and i < len(dusuk) else None)
            values = [v for v in (level, candle) if v is not None]
            if not values:
                continue
            ref = max(values) if above else min(values)
            if y_lo <= ref <= y_hi:
                position = (min(y_hi - 0.012 * span, ref + 0.018 * span) if above
                            else max(y_lo + 0.012 * span, ref - 0.018 * span))
                # Slight offset keeps opposite support and resistance marks on
                # the same candle distinguishable, without moving to another bar.
                xs.append(float(i) + 0.16)
                ys.append(float(position))
        return xs, ys

    def draw(bars: Sequence[int], *, above: bool, marker: str, hollow: bool,
             color: str, gid: str, size: int) -> int:
        xs, ys = coordinates(bars, above=above)
        if not xs:
            return 0
        kwargs = ({"facecolors": "none", "edgecolors": color, "linewidths": 1.4}
                  if hollow else {"c": color, "edgecolors": _context.PALET["zemin"], "linewidths": 0.7})
        scatter = ax.scatter(xs, ys, marker=marker, s=size, zorder=4.9, clip_on=True, **kwargs)
        scatter.set_gid(gid)
        return len(xs)

    # Draw precisely the motor's classification; no per-step inferred warning.
    return_bars = indices("donus_barlar")
    momentum_bars = [i for i in indices("momentum_barlar") if i not in set(return_bars)]
    summary["donus_isaret"] = draw(return_bars, above=True, marker="v", hollow=False,
                                    color=_context.PALET["stabil_direnc"], gid="grafik-stabil-direnc-donus", size=48)
    summary["momentum_isaret"] = draw(momentum_bars, above=True, marker="v", hollow=True,
                                       color=_context.PALET["stabil_direnc"], gid="grafik-stabil-direnc-momentum", size=62)
    summary["iptal_isaret"] = draw(indices("iptal_barlar"), above=True, marker="v", hollow=False,
                                    color="#9CA3AF", gid="grafik-stabil-direnc-iptal", size=48)
    # Bastırılmış direnç adayları grafikte ayrı işaret üretmez.
    last = _context._gercek(levels[-1]) if levels else None
    role = roles[-1] if roles else None
    if sag_adaylar is not None and last is not None and role in {"ust", "alt"} and y_lo <= last <= y_hi:
        sag_adaylar.append({
            "kaynak": "stabil_direnc", "x": float(katman_n) - 0.5, "y": float(last),
            "metin": f"Direnç {_context.sayi(last)}", "renk": _context.PALET["stabil_alt"] if role == "alt" else _context.PALET["stabil_ust"],
            "bg": _context.PALET["chip_zemin"], "oncelik": 6, "yeni": float(katman_n),
        })
    return summary
