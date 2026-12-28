#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${DIR}"

PYTHON_BIN="python3"
if command -v python3.13 >/dev/null 2>&1; then
  PYTHON_BIN="python3.13"
fi

if [[ ! -d ".venv" ]]; then
  echo "==> Python virtuális környezet létrehozása (${PYTHON_BIN})..."
  "${PYTHON_BIN}" -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

PORT="${PORT:-8080}"
echo ""
echo "PureStream Demo indul!"
echo "  Mac böngésző:  http://localhost:${PORT}"
echo "  Telefon Wi-Fi: http://$(ipconfig getifaddr en0 2>/dev/null || echo 'MAC-IP-CIMED'):${PORT}"
echo ""

exec .venv/bin/python run.py --demo --host 0.0.0.0 --port "${PORT}" "$@"
