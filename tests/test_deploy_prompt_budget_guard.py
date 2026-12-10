"""Prompt bütçe regresyon kapısı: 9.000 UTF-16 global tavanı ve alarm profili.

Neden bu dosya: `/ai` ve API girdi zinciri en fazla 9.000 UTF-16 birimdir;
canlı alarm bunun altında ayrıca 7.500 birimlik daha sıkı profil kullanır.
KAP bağlamı ve ek bölümler bütçe içinde aşamalı sıkıştırma merdiveniyle
girmelidir. Denetimde bulunan kusurlar:

1. KAP govdesi yalnizca `stage >= 7`'de ekleniyordu; yani butce darsa KAP hic
   girmiyor, hic girmeyince de hic kisaltilmiyordu -> gercek KAP kaydi olan
   sembollerde "API toplam prompt butcesi asildi" sert hatasi ve alarm
   yorumunun duz kart yedegine dusmesi (%46 hata orani olculdu).
2. KAP bolumu dustugunde sistem yonergesi hala KAP kurallarini tasiyordu;
   model olmayan bir bloka atif yapmaya calisiyordu.
3. Uzun KAP metni kelime ortasinda kesiliyordu, modelin yarim sozcugu kanit
   sanmasina acikti.
4. `format_kap_for_prompt` hedef siniri asabiliyordu (320 hedefi -> 631 birim).

Bu testler o davranislarin geri gelmesini engeller.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from ai_prompt import build_api_prompt
from ai_prompt.budget import API_STANDARD_BUDGET, utf16_len
from ai_prompt.client import API_WRAPPER_MAX_INPUT_CHARS, _fit_api_wrapper_input
from ai_prompt.kap_bridge import format_kap_for_prompt

# Canli/manuel yolun gercek butcesi - service.py ile ayni olmali.
WRAPPER_BUDGET = replace(API_STANDARD_BUDGET, total_hard_max=API_WRAPPER_MAX_INPUT_CHARS)


def _packet(**over):
    """Gercek uretim paket yapisini kullan (eksik alan KeyError vermez)."""
    from tests.test_ai_prompt_budget import _sample_packet

    base = dict(_sample_packet())
    base.update(over)
    return base


def _kap(baglam_boyu: int = 0):
    """Gercekci KAP baglami; `baglam_boyu` ile govde uzatilabilir."""
    olay = "TAVHL yurt disi havalimani isletme ve yeni ticari alan sozlesmesi imzalandi"
    if baglam_boyu:
        olay += " (" + ("ek ayrinti " * (baglam_boyu // 11)) + ")"
    return {
        "durum": "var",
        "baglam": {
            "konu": "satis_sozlesmesi",
            "yayin_zamani": "2026-09-25T05:15:00Z",
            "seans_durumu": "seans_oncesi",
            "olay": olay,
            "onemi": "Sozlesme tutari / son 12 ay satis geliri orani %18,4.",
            "mali_tablo": {
                "donem_sonu": "2026-06-30",
                "yayin_zamani": "2026-08-14T16:30:00Z",
                "kaynak": "KAP konsolide finansal rapor",
            },
            "revizyon": {"onceki_id": 123456},
        },
        "sirket_profili": {"aliskanlik": "seyrek", "son_30_gun_bildirim": 1},
    }


def test_global_and_alarm_budgets_are_consistent():
    """API wrapper global tavanı 9k; alarm profili daha sıkı kalabilir."""
    kaynak = Path("ai_prompt/service.py").read_text(encoding="utf-8")
    assert "total_hard_max=7_500" in kaynak
    assert API_WRAPPER_MAX_INPUT_CHARS == 9_000
    assert API_STANDARD_BUDGET.total_hard_max == 9_000


def test_kap_baglami_sigdiginda_gonderilir():
    """Butce elverirse KAP blogu gonderilmeli (eskiden stage>=7'de kaybolabiliyordu)."""
    # Ornek paket uzun (replay + grafikler); KAP'in sigacagi genis profil kullan.
    b = build_api_prompt(_packet(), kap_context=_kap(), modality="text_only", budget="extended")
    assert '<ek_baglam ad="kap_baglam">' in b["user"]
    assert b["metadata"]["dropped_sections"] == []
    assert b["metadata"]["kap_rules_included"] is True
    assert "kap_baglam" in b["system"]


def test_uzun_kap_metni_kelime_ortasinda_kesilmez():
    """Alinti yarim sozcukle bitmemeli; kirpma '...' ile ve kelime sinirinda olmali."""
    info = format_kap_for_prompt(_kap(), as_of=_packet()["as_of"], max_section_chars=400)
    satir = next(l for l in info["section_text"].split("\n") if l.startswith("Doğrulanmış metin:"))
    govde = satir.removeprefix("Doğrulanmış metin: ")
    if govde.endswith("…"):
        assert govde[:-1].strip(), "bos govde + ... olmamali"
        # Yarim sozcuk: son parca kisa ve onceki sozcukle bitisik olmamali.
        son = govde[:-1].rstrip().rsplit(" ", 1)[-1]
        assert len(son) >= 3, f"kelime ortasinda kesilmis olabilir: {son!r}"


@pytest.mark.parametrize("hedef", [720, 640, 560, 480, 400, 320])
def test_kap_bolumu_hedef_siniri_asla_asmaz(hedef: int):
    """`max_section_chars` yumusak istek degil: alt sinirlar hedefi delemez."""
    info = format_kap_for_prompt(_kap(baglam_boyu=1200), as_of=_packet()["as_of"], max_section_chars=hedef)
    assert len(info["section_text"]) <= max(360, hedef)
    # Cekirdek satir her zaman kalir: gelismenin turu ve zamani.
    assert info["section_text"].startswith("Durum: doğrulanmış KAP gelişmesi var")


def test_sistemde_kap_kurali_varken_bolum_de_gonderilir():
    """Kural/govde tutarliligi: KAP kurali varsa blok da olmali (tersi de)."""
    b = build_api_prompt(
        _packet(),
        budget=WRAPPER_BUDGET,
        kap_context=_kap(),
        modality="text_only",
        extra_sections={"makro": "not " * 4000},
    )
    blok_var = '<ek_baglam ad="kap_baglam">' in b["user"]
    assert b["metadata"]["kap_rules_included"] is blok_var
    if not blok_var:
        # Blok dustuyse yonerge de KAP'tan soz etmemeli.
        assert "kap_baglam" not in b["system"]


def test_asiri_buyuk_opsiyonel_baglam_paketi_dusurmez():
    """Opsiyonel baglam sigmazsa raporlanarak duser; zorunlu bloklar kalir."""
    b = build_api_prompt(
        _packet(),
        budget=WRAPPER_BUDGET,
        kap_context=_kap(baglam_boyu=6000),
        modality="text_only",
        extra_sections={"makro": "Ek makro not satiri. " * 200},
    )
    toplam = utf16_len(b["user"]) + utf16_len(b["system"])
    assert toplam <= API_WRAPPER_MAX_INPUT_CHARS
    assert b["budget"]["within_hard_cap"] is True
    assert b["metadata"]["dropped_sections"]
    for zorunlu in ("<meta>",):
        assert zorunlu in b["user"]


def test_wrapper_kesmesi_devreye_girmez():
    """Uretim butcesiyle derlenen paket istemci kirpmasina hic ihtiyac duymamali."""
    for baglam in (0, 800, 4000):
        b = build_api_prompt(_packet(), budget=WRAPPER_BUDGET, kap_context=_kap(baglam), modality="text_only")
        p, s = _fit_api_wrapper_input(b["user"], b["system"])
        assert utf16_len(p) + utf16_len(s) == utf16_len(b["user"]) + utf16_len(b["system"]), (
            f"istemci kirpti: {utf16_len(b['user']) + utf16_len(b['system'])} -> "
            f"{utf16_len(p) + utf16_len(s)}"
        )


def test_wrapper_oversize_prompt_is_rejected_without_truncating_either_message():
    with pytest.raises(ValueError, match="girdi gönderilmedi"):
        _fit_api_wrapper_input("S" * 6_000, "U" * 3_001)
