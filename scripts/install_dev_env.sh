#!/usr/bin/env bash
# Yerel geliştirme ortamı: .python-version (3.12) ile birebir aynı yorumlayıcı
# + canlı bağımlılıklar + geliştirme araçları (ruff, pytest-xdist, pip-audit, uv).
#
# Neden uv: `.python-version` 3.12 iken yerelde 3.11 kullanmak "yeşil" verir ama
# canlı/CI ile aynı ortam değildir (ör. soupsieve 4.1.4 yalnız 3.11.5+ için
# kurulabilir; 3.11.2'de sessizce 2.x'e düşer ve pip-audit onu güvenlik açığı
# olarak görür). uv, 3.12'yi indirip `.venv`i o sürümle kurar.
#
# Kullanım:
#   bash scripts/install_dev_env.sh            # kurulum + pip check
#   bash scripts/install_dev_env.sh --check    # yalnız mevcut .venv'i doğrula
#
# uv yoksa: `curl -LsSf https://astral.sh/uv/install.sh | sh` ya da `pip install uv`.
# Bu betik canlı kurulumu (Render/CI) DEĞİŞTİRMEZ; orası
# scripts/install_deploy_dependencies.sh + requirements-deploy.txt kullanır.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VENV="$ROOT/.venv"
HEDEF="$(tr -d '[:space:]' < .python-version)"

surum_kontrolu() {  # $1 = yorumlayıcı, $2 = beklenen sürüm
  "$1" - "$2" <<'PY'
import sys
expected = sys.argv[1]
major_minor = ".".join(expected.split(".")[:2])
actual = f"{sys.version_info.major}.{sys.version_info.minor}"
if actual != major_minor:
    raise SystemExit(
        f"Python sürümü uyumsuz: çalışan={actual}, .python-version={expected} "
        f"(.venv'i {expected} ile yeniden kurun: rm -rf .venv && bash scripts/install_dev_env.sh)"
    )
print(f"Python sürümü .python-version ile uyumlu: {actual}")
PY
}

if [[ "${1:-}" == "--check" ]]; then
  [[ -x "$VENV/bin/python" ]] || { echo "HATA: $VENV/bin/python yok; önce kurulumu çalıştırın." >&2; exit 1; }
  "$VENV/bin/python" -m pip --version >/dev/null 2>&1 || {
    echo "HATA: .venv pip içermiyor (uv venv --seed ile kurun)." >&2; exit 1; }
  "$VENV/bin/python" - <<'PY'
import importlib
eksik = []
for ad in ("pytest", "xdist", "ruff", "pip_audit", "pytest_cov", "pandas", "yfinance", "matplotlib"):
    try:
        importlib.import_module(ad)
    except Exception:
        eksik.append(ad)
if eksik:
    raise SystemExit("Eksik geliştirme bağımlılığı: " + ", ".join(eksik))
print("Geliştirme bağımlılıkları kurulu.")
PY
  surum_kontrolu "$VENV/bin/python" "$HEDEF"
  echo "OK: .venv hazır. Test: source .venv/bin/activate && pytest -q -n auto"
  exit 0
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "HATA: uv bulunamadı. Kurulum seçenekleri:" >&2
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  echo "  pip install uv" >&2
  echo "(uv olmadan .python-version=$HEDEF ile birebir ortam kurulamıyor.)" >&2
  exit 1
fi

echo "==> uv ile Python $HEDEF (yoksa indirilir)"
if ! uv python find "$HEDEF" >/dev/null 2>&1; then
  uv python install "$HEDEF"
fi

echo "==> .venv yeniden kuruluyor ($VENV)"
rm -rf "$VENV"
uv venv --python "$HEDEF" --seed "$VENV"

echo "==> Bağımlılıklar kuruluyor (canlı + geliştirme)"
"$VENV/bin/python" -m pip install --upgrade 'pip==26.2' 'setuptools==84.1.0'
"$VENV/bin/python" -m pip install -r requirements-deploy.txt -r requirements-dev.txt
"$VENV/bin/python" -m pip check
surum_kontrolu "$VENV/bin/python" "$HEDEF"

cat <<'SON'
==> Tamam. Sıradaki adımlar:
  source .venv/bin/activate
  cp .env.example .env            # TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID girin
  ruff check .                    # statik kapı (CI ile aynı kural seti)
  pytest -q -n auto               # tam koşu (xdist; ~7 dk)
  pip-audit -r requirements-deploy.txt
SON