# -*- coding: utf-8 -*-
"""Bölge haritası — sektör bazında piyasa genişliği (20 günlük ortalamanın üstü).

Saf hesap: günlük kapanışlardan sektör payı ve ortalama günlük değişim. Ağ ve
dosya yok. "Hangi sektörde para var?" sorusuna tek ekran yanıt: hisse sayısı az
olan sektörlerde pay yanıltıcıdır, bu yüzden `n` her satırda görünür.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

VARSAYILAN_PERIYOT = 20
DIGER = "Diğer"

# BIST 50 hisseleri için sabit sınıflandırma (2026-12-03). Evren değişirse
# bilinmeyen sembol "Diğer" kovasına düşer; sayımlar yine doğru kalır.
SEKTOR_HARITASI: Dict[str, str] = {
    # Bankacılık
    "GARAN": "Bankacılık", "AKBNK": "Bankacılık", "ISCTR": "Bankacılık", "YKBNK": "Bankacılık",
    "HALKB": "Bankacılık", "VAKBN": "Bankacılık", "SKBNK": "Bankacılık", "TSKB": "Bankacılık",
    # Holding ve aracı kurum
    "KCHOL": "Holding", "SAHOL": "Holding", "DOHOL": "Holding", "ALARK": "Holding",
    "ISMEN": "Holding",
    # Havacılık ve ulaştırma
    "THYAO": "Havacılık", "PGSUS": "Havacılık", "TAVHL": "Havacılık",
    # Otomotiv
    "FROTO": "Otomotiv", "TOASO": "Otomotiv", "TTRAK": "Otomotiv", "DOAS": "Otomotiv",
    # Demir-çelik
    "EREGL": "Demir-Çelik", "KRDMD": "Demir-Çelik", "BRSAN": "Demir-Çelik",
    # Kimya, petrokimya, gübre
    "TUPRS": "Kimya", "PETKM": "Kimya", "SASA": "Kimya", "AKSA": "Kimya", "GUBRF": "Kimya",
    "HEKTS": "Kimya",
    # Savunma, teknoloji, elektrik ekipman
    "ASELS": "Teknoloji", "KONTR": "Teknoloji", "SMRTG": "Teknoloji", "ASTOR": "Teknoloji",
    "CWENE": "Teknoloji",
    # Enerji ve inşaat
    "ENKAI": "Enerji-İnşaat", "ODAS": "Enerji-İnşaat", "AKSEN": "Enerji-İnşaat",
    "AYDEM": "Enerji-İnşaat",
    # Gayrimenkul
    "EKGYO": "GYO", "SNGYO": "GYO",
    # Telekom
    "TCELL": "Telekom", "TTKOM": "Telekom",
    # Perakende
    "BIMAS": "Perakende",
    # Cam ve çimento
    "SISE": "Cam-Çimento", "CIMSA": "Cam-Çimento",
    # Dayanıklı tüketim
    "ARCLK": "Dayanıklı Tüketim",
    # Makine ve savunma araçları
    "OTKAR": "Makine", "EGEEN": "Makine",
}


def bolge_hesapla(cerceveler: Mapping[str, Any] | Iterable[Any], *,
                  periyot: int = VARSAYILAN_PERIYOT) -> List[Dict[str, Any]]:
    """Sektör listesi (güçlüden zayıfa): `sektor`, `n`, `ustunde`, `pay`, `gunluk_ort`.

    `cerceveler`: `{sembol: günlük DataFrame}` ya da DataFrame iterable'ı (ikincisinde
    sektör bilgisi olmadığı için yalnız `Diğer` kovası oluşur). Periyot kadar barı
    olmayan sembol sayılmaz.
    """
    from reporting.genislik import _kapanislar

    periyot = max(2, int(periyot or VARSAYILAN_PERIYOT))
    if not isinstance(cerceveler, Mapping):
        cerceveler = {str(i): c for i, c in enumerate(cerceveler or [])}
    kovalar: Dict[str, Dict[str, Any]] = {}
    for sembol, cerceve in cerceveler.items():
        kapanis = _kapanislar(cerceve)
        if kapanis is None or len(kapanis) < periyot:
            continue
        son = float(kapanis.iloc[-1])
        ort = float(kapanis.iloc[-periyot:].mean())
        onceki = float(kapanis.iloc[-2])
        gunluk = (son - onceki) / onceki * 100 if onceki > 0 else 0.0
        sektor = SEKTOR_HARITASI.get(str(sembol).strip().upper(), DIGER)
        kova = kovalar.setdefault(sektor, {"sektor": sektor, "n": 0, "ustunde": 0, "toplam": 0.0})
        kova["n"] += 1
        kova["ustunde"] += int(son > ort)
        kova["toplam"] += gunluk
    for kova in kovalar.values():
        kova["gunluk_ort"] = kova.pop("toplam") / kova["n"]
        kova["pay"] = kova["ustunde"] / kova["n"]
    return sorted(kovalar.values(), key=lambda k: (-k["pay"], -k["gunluk_ort"], k["sektor"]))


def bolge_metni(istatistik: Any, *, periyot: int = VARSAYILAN_PERIYOT) -> str:
    """`/bolgeler` çıktısı: başlık + sektör satırları (yoksa boş)."""
    if not isinstance(istatistik, list) or not istatistik:
        return ""
    satirlar = [f"🗺️ Bölge haritası · {int(periyot)} günlük ortalamanın üstündeki hisse"]
    for kova in istatistik:
        n = int(kova.get("n") or 0)
        if n <= 0:
            continue
        yuzde = f"{float(kova.get('gunluk_ort') or 0):+.1f}".replace(".", ",")
        satirlar.append(f"{kova.get('sektor', DIGER)} {int(kova.get('ustunde') or 0)}/{n} · gün {yuzde}%")
    return "\n".join(satirlar) if len(satirlar) > 1 else ""


def bolge_satiri(deque_manager: Any, semboller: Iterable[str], *,
                 periyot: int = VARSAYILAN_PERIYOT) -> str:
    """`deque_manager` günlük serilerinden bölge haritası metni (veri yoksa '')."""
    if deque_manager is None:
        return ""
    cerceveler = {}
    for sembol in semboller or []:
        try:
            cerceveler[sembol] = deque_manager.to_gunluk_dataframe(sembol)
        except Exception:  # noqa: BLE001 - tek sembol hatası haritayı bozmaz
            continue
    return bolge_metni(bolge_hesapla(cerceveler, periyot=periyot), periyot=periyot)


def sektor_yogunluk_satiri(
    formations: Iterable[Any] | None,
    *,
    min_adet: int = 2,
    durum_onekleri: tuple[str, ...] = ("KIRILIM", "RETEST"),
    maks_sektor: int = 3,
) -> str:
    """Aynı sektörde `min_adet`+ tekil hisse kırılım/retestteyse tek özet satır döner.

    Geçersiz/başarısız durumlar sayılmaz; aynı hisse birden fazla TF'de varsa 1 sayılır.
    Yoğunlaşma yoksa `""` döner (mesajlara fazladan gürültü eklemez).
    """
    esik = max(2, int(min_adet or 2))
    sektor_hisseleri: Dict[str, set[str]] = {}
    for kayit in formations or ():
        if not isinstance(kayit, Mapping):
            continue
        durum = str(kayit.get("state") or "").upper()
        if not durum or durum.startswith("BASARISIZ") or "GECERSIZ" in durum:
            continue
        if not any(durum.startswith(onek) for onek in durum_onekleri):
            continue
        sembol = str(kayit.get("stock") or kayit.get("stock_name") or "").strip().upper()
        if not sembol:
            continue
        sektor = SEKTOR_HARITASI.get(sembol)
        if not sektor:
            continue
        sektor_hisseleri.setdefault(sektor, set()).add(sembol)

    yogun = sorted(
        ((sek, len(hs)) for sek, hs in sektor_hisseleri.items() if len(hs) >= esik),
        key=lambda x: (-x[1], x[0]),
    )
    if not yogun:
        return ""
    parcalar = [f"{sek} {n}" for sek, n in yogun[: max(1, int(maks_sektor or 1))]]
    return "🏭 Sektör yoğunluğu: " + " · ".join(parcalar)

