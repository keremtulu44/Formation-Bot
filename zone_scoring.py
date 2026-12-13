"""Compatibility module; implementation: research.zone_scoring."""
import sys
from research import zone_scoring as _implementation

sys.modules[__name__] = _implementation
