# -*- coding: utf-8 -*-
"""Eğitim/test modu örnek kareleri — gerçek arşiv verisiyle soru/analiz/sonuç.

Neden var: `/test` akışının üç görsel aşamasını (1) temiz tahmin karesi,
(2) OB/FVG analizli aynı kadraj, (3) sonuç karesi) botu çalıştırmadan,
Telegram'a göndermeden üretip görmek için. Betik projenin KENDİ çizim
zincirini kullanır (`replay_egitim.soru_sec` → `_draw` → `egitim_grafik`),
üretilen kareler akışın gönderdiği karelerle aynıdır.

Kural: veri gerçek arşivdendir (sentetik DEĞİL); sonuç karesi aynı sorunun
gerçek gelecek mumlarıyla üretilir. Çıktı `bot_data/` içine YAZILMAZ
(canlı önbellek zehirlenmesin).

Kullanım:
    python scripts/egitim_grafik_ornek.py                      # ASTOR · 4h
    python scripts/egitim_grafik_ornek.py --sembol THYAO --tf 1d
    python scripts/egitim_grafik_ornek.py --sonuc yanlis       # INCORRECT rozeti
    python scripts/egitim_grafik_ornek.py --mum 40             # kadraj kıyası
    python scripts/egitim_grafik_ornek.py --tf hepsi           # 4 TF × 3 kare

Çıktı: docs/gorseller/egitim_modu/<SEMBOL>_<tf>_{soru,analiz,sonuc}.png
       + her PNG yanında aynı adlı .json — video katmanı (`uzer_katman`:
       soru/sonuç/CTA metinleri + normalize koordinatlar, tahmin çapası);
       PNG nötr fiyat katmanıdır, metinler sonradan ayrı katmanda eklenir.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

from research import replay_egitim as eg  # noqa: E402

TF_DOSYA = {"1h": "1s", "2h": "2s", "4h": "4s", "1d": "1g"}
VARSAYILAN_DIZIN = KOK / "docs" / "gorseller" / "egitim_modu"
ZIT = {"yukarı": "aşağı", "yukari": "aşağı", "aşağı": "yukarı",
       "asagi": "yukarı", "yatay": "yukarı"}


def _yan_yaz(meta: dict, yol: Path) -> Path:
    """PNG yanında video katmanı JSON'u (`uzer_katman` + kadraj + çapa)."""
    yan = yol.with_suffix(".json")
    veri = {
        "dosya": yol.name,
        "boyut": [meta.get("genislik"), meta.get("yukseklik")],
        "asama": meta.get("asama"),
        "domain": meta.get("domain"),
        "mum_sayisi": meta.get("mum_sayisi"),
        "uzer_katman": meta.get("uzer_katman") or [],
        "tahmin_anki": meta.get("tahmin_anki"),
        "bolge_sayisi": meta.get("bolge_sayisi"),
        "olay_sayisi": meta.get("olay_sayisi"),
        "uyarilar": meta.get("uyarilar") or [],
    }
    yan.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    return yan


def tek_tf(sec, tf: str, dizin: Path) -> list[dict]:
    """Tek zaman dilimi için soru + analiz + sonuç karelerini üretir."""
    import egitim_grafik

    # Taze durum + aynı tohum: --tf hepsi dört kare de AYNI soruyu alır.
    soru = eg.soru_sec(sec.sembol, rng=random.Random(sec.tohum),
                       durum=eg.SecimDurumu(rng=random.Random(sec.tohum)))
    p = soru.positions[tf]
    soru.tf = tf
    uretilen = []

    yol_soru = dizin / f"{soru.sembol}_{TF_DOSYA[tf]}_soru.png"
    meta = eg._draw(soru, tf, p, str(yol_soru))
    uretilen.append({"asama": "soru (temiz)", "yol": str(yol_soru), "meta": meta,
                     "yan": str(_yan_yaz(meta, yol_soru))})

    yol_analiz = dizin / f"{soru.sembol}_{TF_DOSYA[tf]}_analiz.png"
    meta = eg._draw(soru, tf, p, str(yol_analiz), domain=True)
    uretilen.append({"asama": "analiz (OB/FVG)", "yol": str(yol_analiz), "meta": meta,
                     "yan": str(_yan_yaz(meta, yol_analiz))})

    # Gerçek yönü arşivden oku; "yanlis" modu bilerek ters tahminle INCORRECT üretir.
    gercek = eg.sonuc(soru, "yatay")["direction"]
    tahmin = gercek if sec.sonuc == "dogru" else ZIT.get(gercek, "yukarı")
    cevap = eg.sonuc(soru, tahmin)
    end = int(soru.closes[tf].searchsorted(cevap["finish"], side="right") - 1)
    yol_sonuc = dizin / f"{soru.sembol}_{TF_DOSYA[tf]}_sonuc.png"
    meta = eg._draw(soru, tf, end, str(yol_sonuc), result=True, answer=cevap)
    uretilen.append({
        "asama": f"sonuç ({'CORRECT' if cevap['tahmin'] == cevap['direction'] else 'INCORRECT'})",
        "yol": str(yol_sonuc), "meta": meta,
        "yan": str(_yan_yaz(meta, yol_sonuc)),
        "ayrinti": f"{cevap['tahmin']} → {cevap['direction']} · "
                   f"{cevap['horizon']} mum · {soru.code}",
    })
    return uretilen


def main(argv=None) -> int:
    ay = argparse.ArgumentParser(
        description="Test modu örnek karelerini (soru/analiz/sonuç) gerçek "
                    "arşiv verisiyle üretir.")
    ay.add_argument("--sembol", default="ASTOR", help="arşiv sembolü (varsayılan: ASTOR)")
    ay.add_argument("--tf", default="4h", help="1h/2h/4h/1d veya 'hepsi'")
    ay.add_argument("--tohum", type=int, default=7, help="soru seçimi tohumu")
    ay.add_argument("--sonuc", choices=("dogru", "yanlis"), default="dogru",
                    help="dogru → CORRECT rozeti, yanlis → INCORRECT rozeti")
    ay.add_argument("--mum", type=int, default=None,
                    help="kadraj mum sayısı (EGITIM_GRAFIK_MUM)")
    ay.add_argument("--cikti-dizin", default=str(VARSAYILAN_DIZIN))
    sec = ay.parse_args(argv)

    if sec.mum:
        os.environ["EGITIM_GRAFIK_MUM"] = str(sec.mum)
    dizin = Path(sec.cikti_dizin).expanduser().resolve()
    if "bot_data" in dizin.parts:
        print("bot_data içine çıktı yazılamaz (canlı önbellek)", file=sys.stderr)
        return 2
    dizin.mkdir(parents=True, exist_ok=True)

    tfler = list(eg.TFS) if str(sec.tf).lower() == "hepsi" else [str(sec.tf).lower()]
    bilinmeyen = [t for t in tfler if t not in eg.TFS]
    if bilinmeyen:
        print(f"bilinmeyen tf: {', '.join(bilinmeyen)} (seçenekler: {', '.join(eg.TFS)})",
              file=sys.stderr)
        return 2

    import egitim_grafik
    print(f"sembol={sec.sembol} · kadraj={egitim_grafik.mum_sayisi()} mum · "
          f"tohum={sec.tohum} · sonuç={sec.sonuc}")
    hata = 0
    for tf in tfler:
        try:
            uretilen = tek_tf(sec, tf, dizin)
        except ValueError as hata_exc:
            print(f"HATA {tf}: {hata_exc}", file=sys.stderr)
            hata = 1
            continue
        for kayit in uretilen:
            meta = kayit["meta"]
            print(f"kare: {kayit['yol']}")
            print(f"  {kayit['asama']} · {meta.get('mum_sayisi')} mum · "
                  f"{meta.get('genislik')}×{meta.get('yukseklik')} · "
                  f"{meta.get('png_kb')} KB · {meta.get('sure_ms')} ms"
                  + (f" · {kayit.get('ayrinti')}" if kayit.get("ayrinti") else ""))
            katman = meta.get("uzer_katman") or []
            print(f"  video katmanı: {len(katman)} metin · çapa bar "
                  f"{(meta.get('tahmin_anki') or {}).get('bar')} · {kayit['yan']}")
            if meta.get("bolge_sayisi") or meta.get("olay_sayisi"):
                print(f"  domain: {meta.get('bolge_sayisi')} bölge · "
                      f"{meta.get('olay_sayisi')} olay")
            if meta.get("uyarilar"):
                print(f"  uyarılar: {'; '.join(str(u) for u in meta['uyarilar'])}")
    return hata


if __name__ == "__main__":
    raise SystemExit(main())
