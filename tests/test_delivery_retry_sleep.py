"""Seans dışı bekleyiş teslim tekrarlarını gereksiz geciktirmemeli."""
from types import SimpleNamespace

from bot.app import _teslim_beklerken_uyku


def test_pending_delivery_limits_closed_market_sleep():
    notifier = SimpleNamespace(enabled=True, _delivery=SimpleNamespace(status=lambda: {"pending": 1}))
    assert _teslim_beklerken_uyku(notifier, 300) == 60
    assert _teslim_beklerken_uyku(notifier, 45) == 45


def test_no_pending_or_disabled_keeps_normal_sleep():
    notifier = SimpleNamespace(enabled=True, _delivery=SimpleNamespace(status=lambda: {"pending": 0}))
    assert _teslim_beklerken_uyku(notifier, 300) == 300
    notifier.enabled = False
    notifier._delivery = SimpleNamespace(status=lambda: {"pending": 1})
    assert _teslim_beklerken_uyku(notifier, 300) == 300
