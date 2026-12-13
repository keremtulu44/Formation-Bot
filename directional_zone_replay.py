"""Compatibility module; implementation: research.directional_zone_replay."""
import sys
from research import directional_zone_replay as _implementation

sys.modules[__name__] = _implementation
