# -*- coding: utf-8 -*-
"""Piyasa genişliği — 20 / 100 / 200 günlük ortalamaların üstündeki hisse oranı.

Saf hesap: günlük kapanış serilerinden SMA hesaplanır; ağ ve dosya yok.
Yorum: dar ve zayıf bir günde gelen kırılım ile geniş bir günde gelen aynı değildir.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Tuple

VARSAYILAN_PERIYOTLAR: Tuple[int, ...] = (20, 100, 200)


def _kapanislar(cerceve: Any):
    """Günlük çerçeveden kapanış dizisi (bozuk/eksikse None)."""
    if cerceve is None:
        return None
    try:
        if len(cerceve) == 0:
            return None
        seri = cerceve["close"]
        seri = seri.dropna()
        return seri if len(seri) else None
    except Exception:  # noqa: BLE001 - sütun yoksa/bozuksa sembol atlanır
        return None


def genislik_hesapla(cerceveler: Iterable[Any] | Mapping[str, Any], *,
                     periyotlar: Iterable[int] = VARSAYILAN_PERIYOTLAR) -> Dict[str, Any]:
    """Her periyot için ortalamanın üstündeki hisse sayısını döner.

    `cerceveler`: günlük DataFrame iterable'ı ya da `{sembol: DataFrame}`.
    Bir sembolde periyot kadar bar yoksa o periyoda GİRMEZ (toplama da sayılmaz).
    """
    if isinstance(cerceveler, Mapping):
        cerceveler = list(cerceveler.values())
    periyotlar = tuple(sorted({int(p) for p in periyotlar if int(p) > 0}))
    sonuc: Dict[str, Any] = {"periyotlar": {}, "hisse": 0}
    for p in periyotlar:
        sonuc["periyotlar"][p] = {"ustunde": 0, "toplam": 0}
    for cerceve in cerceveler or []:
        kapanis = _kapanislar(cerceve)
        if kapanis is None:
            continue
        sonuc["hisse"] += 1
        for p in periyotlar:
            if len(kapanis) < p:
                continue
            son = float(kapanis.iloc[-1])
            ort = float(kapanis.iloc[-p:].mean())
            kova = sonuc["periyotlar"][p]
            kova["toplam"] += 1
            if son > ort:
                kova["ustunde"] += 1
    return sonuc


def genislik_metni(istatistik: Optional[dict]) -> str:
    """Tek satır: `Genişlik: 20g %40 · 100g %54 · 200g %61 (57 hisse)`."""
    if not isinstance(istatistik, dict):
        return ""
    parcalar = []
    for p, kova in sorted((istatistik.get("periyotlar") or {}).items()):
        toplam = int(kova.get("toplam") or 0)
        if toplam <= 0:
            continue
        parcalar.append(f"{p}g %{round(int(kova.get('ustunde') or 0) * 100 / toplam)}")
    if not parcalar:
        return ""
    hisse = int(istatistik.get("hisse") or 0)
    return "Genişlik: " + " · ".join(parcalar) + (f" ({hisse} hisse)" if hisse else "")


def hisse_sembolleri(semboller: Iterable[str]) -> list:
    """Endeks ve makro sembolleri ayıklar; genişlik yalnız hisselerden hesaplanır."""
    try:
        from config import sembol_turu
    except Exception:  # noqa: BLE001 - config yüklenemezse olduğu gibi geç
        return [str(s).strip().upper() for s in (semboller or [])]
    return [str(s).strip().upper() for s in (semboller or [])
            if sembol_turu(s) == "hisse"]


def genislik_satiri(deque_manager: Any, semboller: Iterable[str], *,
                    periyotlar: Iterable[int] = VARSAYILAN_PERIYOTLAR) -> str:
    """`deque_manager` günlük serilerinden genişlik satırı üretir (yoksa '')."""
    if deque_manager is None:
        return ""
    cerceveler = []
    for sembol in hisse_sembolleri(semboller):
        try:
            cerceveler.append(deque_manager.to_gunluk_dataframe(sembol))
        except Exception:  # noqa: BLE001 - tek sembol hatası satırı bozmaz
            continue
    return genislik_metni(genislik_hesapla(cerceveler, periyotlar=periyotlar))


def genislik_ozeti(istatistik: Optional[dict]) -> str:
    """`/genislik` komutu için çok satırlı kısa döküm."""
    if not isinstance(istatistik, dict):
        return ""
    satirlar = ["📐 Piyasa genişliği (günlük kapanış)"]
    for p, kova in sorted((istatistik.get("periyotlar") or {}).items()):
        toplam = int(kova.get("toplam") or 0)
        if toplam <= 0:
            satirlar.append(f"• {p} günlük ortalama: yeterli veri yok")
            continue
        ustunde = int(kova.get("ustunde") or 0)
        satirlar.append(f"• {p} günlük ortalamanın üstünde: {ustunde}/{toplam} (%{round(ustunde * 100 / toplam)})")
    hisse = int(istatistik.get("hisse") or 0)
    satirlar.append(f"Toplam {hisse} hisse")
    return "\n".join(satirlar) if hisse else ""
