#!/usr/bin/env bash
# Tek kaynak: Render Blueprint, CI ve desteklenen yerel kurulum.
# Tarihsel requirements.txt araştırma manifestinin hash'ini korur; CANLI için
# requirements-deploy.txt kullanılır. Python 3.12/3.10+ gerektirir.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Yerel kurulumlar (ör. Python 3.11) bu varsayılan politikadan etkilenmez.
# CI/Render, .python-version ile çalışan major.minor sürümünün aynı olmasını
# ister; böylece dosya varlığı tek başına canlı sürüm kanıtı sayılmaz.
strict_python="${FORMATION_BOT_STRICT_PYTHON:-0}"
if [[ "$strict_python" != "1" ]]; then
  if [[ -n "${RENDER_SERVICE_ID:-}" || "${RENDER:-}" == "1" || "${RENDER:-}" == "true" \
        || "${CI:-}" == "1" || "${CI:-}" == "true" ]]; then
    strict_python=1
  fi
fi
if [[ "$strict_python" == "1" ]]; then
  python - <<'PY'
from pathlib import Path
import re
import sys

raw = Path(".python-version").read_text(encoding="utf-8").strip()
match = re.match(r"^(\d+)\.(\d+)(?:\.|$)", raw)
if not match:
    raise SystemExit(f"Geçersiz .python-version: {raw!r}")
expected = ".".join(match.groups())
actual = f"{sys.version_info.major}.{sys.version_info.minor}"
if actual != expected:
    raise SystemExit(
        f"Python sürümü uyumsuz: çalışan={actual}, .python-version={raw}. "
        "Render/CI build ortamını .python-version ile aynı major.minor sürümüne alın."
    )
print(f"Python sürümü .python-version ile uyumlu: {actual}")
PY
fi

# Build araçlarının bilinen güvenlik düzeltmeleri. Sürümler CI'da da aynıdır;
# değiştirirken PyPI duyurularını ve build/pytest regresyonlarını gözden geçirin.
python -m pip install 'pip==26.2' 'setuptools==84.1.0'
python -m pip install -r requirements-deploy.txt
python -m pip check

# MCP iç sunucusu uygulama açılışında uvicorn'u tembel olarak import eder.
# pip check'in ötesinde gerçek import sözleşmesini build aşamasında doğrula:
# böylece Render'da bot çalışıyor görünüp her saniye MCP uyarısı üretmez.
python - <<'PY'
import importlib

for name in ("mcp", "uvicorn"):
    try:
        module = importlib.import_module(name)
    except Exception as exc:  # noqa: BLE001 - build'i açık hata ile durdur
        raise SystemExit(
            f"Canlı bağımlılık import edilemedi: {name} "
            f"({type(exc).__name__}: {exc}). requirements-deploy.txt'yi kontrol edin."
        ) from exc
    print(f"{name} import edildi: {getattr(module, '__version__', 'sürüm bilgisi yok')}")
PY
