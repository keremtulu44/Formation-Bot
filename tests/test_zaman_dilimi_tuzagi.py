# -*- coding: utf-8 -*-
"""pytz tuzağı: `datetime(..., tzinfo=ISTANBUL_TZ)` LMT (+01:56) ofseti verir.

`config.ISTANBUL_TZ` pytz'dir; doğru kullanım `ISTANBUL_TZ.localize(naive)` ya da
`astimezone`/`tz_convert`. Bu test, üretim modüllerinde yanlış kullanımı yakalar:
hatırlatma saati 18:45 yerine 19:49'a kayar, simülasyon kesiti 1 saat 4 dakika
ileri bakar. İzinli satırlar: `localize` denendikten sonraki zoneinfo yedeği ve
`datetime.min` sıralama anahtarı.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pytest

from config import ISTANBUL_TZ

KOK = Path(__file__).resolve().parent.parent
DESEN = re.compile(r"tzinfo=ISTANBUL_TZ")
PYTZ_KAYNAK = re.compile(r"from config import[^\n]*\bISTANBUL_TZ\b|config\.ISTANBUL_TZ")
# Kendi ISTANBUL_TZ'sini tanımlayan modüller (ZoneInfo / sabit ofset) pytz değildir.
YEREL_TANIM = re.compile(r"^ISTANBUL_TZ\s*=\s*(?!pytz|config)", re.M)


def _uretim_dosyalari():
    for yol in sorted(KOK.rglob("*.py")):
        parcalar = yol.relative_to(KOK).parts
        if parcalar[0] in (".venv", "tests") or yol.name.startswith("test_"):
            continue
        if any(p.startswith(".") for p in parcalar):
            continue
        yield yol


def test_uretimde_izinsiz_tzinfo_kullanimi_yok():
    ihlaller = []
    for yol in _uretim_dosyalari():
        metin = yol.read_text(encoding="utf-8")
        if "tzinfo=ISTANBUL_TZ" not in metin or YEREL_TANIM.search(metin):
            continue                      # kendi ISTANBUL_TZ'si (ZoneInfo / sabit ofset)
        if not PYTZ_KAYNAK.search(metin):
            continue
        satirlar = metin.splitlines()
        for i, satir in enumerate(satirlar):
            if not DESEN.search(satir):
                continue
            baglam = "\n".join(satirlar[max(0, i - 3): i + 1])
            if "localize" in baglam or "datetime.min" in satir:
                continue                  # izinli: yedek yol / sıralama alt sınırı
            ihlaller.append(f"{yol.relative_to(KOK)}:{i + 1}: {satir.strip()}")
    assert ihlaller == [], "pytz LMT tuzağı: " + " | ".join(ihlaller)


def test_pytz_ile_localize_dogru_ofset_verir():
    naive = datetime(2026, 12, 3, 18, 45)
    assert ISTANBUL_TZ.localize(naive).isoformat() == "2026-12-03T18:45:00+03:00"
    # Tuzağın kendisi (neden test var):
    assert datetime(2026, 12, 3, 18, 45, tzinfo=ISTANBUL_TZ).utcoffset().total_seconds() != 10800


def test_yeni_moduller_localize_kullaniyor():
    for ad in ("bot/notes_service.py", "reporting/sicil.py", "state/notes.py"):
        metin = (KOK / ad).read_text(encoding="utf-8")
        assert "ISTANBUL_TZ.localize(" in metin or "datetime.now(ISTANBUL_TZ)" in metin


@pytest.mark.parametrize("ad", ["bot/notes_service.py", "reporting/sicil.py"])
def test_naive_zaman_istanbul_duvar_saati_olarak_okunur(ad):
    import importlib

    modul = importlib.import_module(ad.replace("/", ".").removesuffix(".py"))
    assert modul._zaman("2026-12-03T18:45:00").isoformat() == "2026-12-03T18:45:00+03:00"
    assert modul._zaman("2026-12-03T18:45:00+00:00").isoformat() == "2026-12-03T21:45:00+03:00"
    assert modul._zaman("bozuk") is None
    assert modul._zaman(None) is None
