"""Compatibility module; implementation: telegram_ui.telegram_menu."""
import sys
from telegram_ui import telegram_menu as _implementation

sys.modules[__name__] = _implementation
