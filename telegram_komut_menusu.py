"""Compatibility module; implementation: telegram_ui.telegram_komut_menusu."""
import sys
from telegram_ui import telegram_komut_menusu as _implementation

sys.modules[__name__] = _implementation
