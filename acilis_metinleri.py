"""Compatibility entrypoint; implementation: telegram_ui.acilis_metinleri."""
import sys

if __name__ == "__main__":
    import runpy
    runpy.run_module("telegram_ui.acilis_metinleri", run_name="__main__")
else:
    from telegram_ui import acilis_metinleri as _implementation
    sys.modules[__name__] = _implementation
