"""Compatibility module; implementation: reporting.chart_report."""
import sys
from reporting import chart_report as _implementation

sys.modules[__name__] = _implementation
