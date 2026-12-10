from __future__ import annotations

import re

import pytest

from ai_prompt import build_api_prompt, build_from_local_cache
from ai_prompt.api_messages import _build_system_prompt
from ai_prompt.budget import API_STANDARD_BUDGET, utf16_len
from ai_prompt.service import format_ai_alarm_message

AS_OF = "2026-12-07T12:30:00+03:00"


@pytest.mark.parametrize(
    ("direction", "expected"),
    [("aşağı", "↓"), ("yukarı", "↑"), (None, "")],
)
def test_alarm_header_shows_only_explicit_break_direction(direction, expected):
    alert = {
        "stock_name": "ALARK",
        "timeframe": "1h",
        "pattern_name": "Yükselen Üçgen",
        "state": "KIRILIM_TEYITLI",
        "break_dir": direction,
    }
    message = format_ai_alarm_message(alert, "🧭 KARAR\nÖrnek yorum.\n\n📌 Eşikler\n• 415,00 altı bozulma.")
    assert "Yükselen Üçgen (Kırılım Teyitli" in message
    if expected:
        assert f"(Kırılım Teyitli {expected})" in message
    else:
        assert "(Kırılım Teyitli)" in message


def test_api_system_prompt_sets_clear_priority_and_ob_reaction_rules():
    system = _build_system_prompt("text_only", include_kap_rules=True)
    # v3: hüküm ilk cümlede; TF oylaması yasak; klasik beklenti ile temas
    # ayrımı korunur.
    assert "Birinci cümle hüküm" in system
    assert "TF oylaması" in system
    assert "klasik beklenti" in system
    assert "temas ile sonraki kapanışı ayır" in system
    assert "seyrek" in system and "seans öncesi" in system and "ciro" in system


@pytest.mark.parametrize(
    ("symbol", "main_tf", "pattern"),
    [("ALARK", "1h", "Yükselen Üçgen"), ("TAVHL", "2h", "Yükselen Üçgen")],
)
def test_live_alarm_examples_render_explicit_trigger_and_compact_context(symbol, main_tf, pattern):
    packet = build_from_local_cache(symbol, as_of=AS_OF, main_tf=main_tf, research_mode="retrospective")
    trigger = {
        "kind": "formasyon_alarm",
        "timeframe": main_tf,
        "state": "KIRILIM_TEYITLI",
        "pattern_name": pattern,
        "direction": "aşağı",
        "level": 108.455 if symbol == "ALARK" else 288.74,
    }
    bundle = build_api_prompt(packet, trigger=trigger, compact_context=True, modality="text_only")
    user = bundle["user"]
    # v3: tetikleyici bilgisi karar bloğunda okunur biçimde.
    assert f"Tetik: {'1s' if main_tf == '1h' else '2s'} Yükselen Üçgen" in user
    assert "yön ↓" in user
    assert "Yükselen Üçgen" in user
    assert "son_rvol=" not in user and "son mum RVOL=" not in user
    assert len(re.findall(r"Son kapanmış mum RVOL:", user)) <= 1

    # API packets render no more than two historical volume badges per TF.
    badge_lines = re.findall(r"Grafik hacim rozetleri[^\n]*", user)
    assert all(len(re.findall(r"×[0-9]+(?:[.,][0-9]+)?", line)) <= 2 for line in badge_lines)
    if symbol == "ALARK":
        assert "kırılım ↓; klasik beklenti ↑" in user
        assert "beklenti ↑" in user


def test_all_system_variants_fit_standard_hard_budget():
    for modality in ("text_only", "multimodal"):
        for kap in (False, True):
            text = _build_system_prompt(modality, include_kap_rules=kap)
            assert utf16_len(text) <= API_STANDARD_BUDGET.system_target
            assert utf16_len(text) <= API_STANDARD_BUDGET.system_hard_max
