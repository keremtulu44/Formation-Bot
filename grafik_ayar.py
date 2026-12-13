"""Compatibility module; implementation: reporting.grafik_ayar."""
import sys
from reporting import grafik_ayar as _implementation

sys.modules[__name__] = _implementation
