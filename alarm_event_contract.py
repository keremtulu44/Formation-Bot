"""Compatibility module; implementation: alarms.alarm_event_contract."""
import sys
from alarms import alarm_event_contract as _implementation

sys.modules[__name__] = _implementation
