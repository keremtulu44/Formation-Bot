"""Compatibility module; implementation: alarms.alarm_lifecycle."""
import sys
from alarms import alarm_lifecycle as _implementation

sys.modules[__name__] = _implementation
