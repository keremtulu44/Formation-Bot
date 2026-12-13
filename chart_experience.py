"""Compatibility module; implementation: reporting.chart_experience."""
import sys
from reporting import chart_experience as _implementation

sys.modules[__name__] = _implementation
