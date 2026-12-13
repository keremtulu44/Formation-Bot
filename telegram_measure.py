"""Compatibility module; implementation: reporting.telegram_measure."""
import sys
from reporting import telegram_measure as _implementation

sys.modules[__name__] = _implementation
