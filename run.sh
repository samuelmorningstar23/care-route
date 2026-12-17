#!/usr/bin/env bash
# Sets up CareRoute and starts it on http://localhost:8010
# Works from any folder, including paths with spaces.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
PORT="${PORT:-8010}"
VENV="$HERE/.venv"
PY="$VENV/bin/python"

say() { printf '%s\n' "$*"; }

# 1. Python environment
if [ ! -x "$PY" ]; then
  PYTHON_BIN=""
  for cand in python3.12 python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then PYTHON_BIN="$cand"; break; fi
  done
  if [ -z "$PYTHON_BIN" ]; then
    say "Python 3 is not installed. Install Python 3.12 from https://www.python.org and run ./run.sh again."
    exit 1
  fi
  say "Creating the Python environment in .venv ..."
  "$PYTHON_BIN" -m venv "$VENV"
fi

say "Installing Python packages ..."
if command -v uv >/dev/null 2>&1; then
  uv pip install --quiet --python "$PY" -r "$HERE/requirements.txt"
else
  "$PY" -m pip --version >/dev/null 2>&1 || "$PY" -m ensurepip --upgrade >/dev/null
  "$PY" -m pip install --quiet -r "$HERE/requirements.txt"
fi
if grep -qs '^PARAM2_MODE=local' "$HERE/.env" 2>/dev/null || [ "${PARAM2_MODE:-}" = "local" ]; then
  say "Local model mode: installing torch and transformers ..."
  if command -v uv >/dev/null 2>&1; then
    uv pip install --quiet --python "$PY" -r "$HERE/requirements-local.txt"
  else
    "$PY" -m pip --version >/dev/null 2>&1 || "$PY" -m ensurepip --upgrade >/dev/null
    "$PY" -m pip install --quiet -r "$HERE/requirements-local.txt"
  fi
fi

# 2. Web pages
DIST="$HERE/src/frontend/dist"
if [ ! -f "$DIST/index.html" ] && [ "${SKIP_FRONTEND_BUILD:-0}" != "1" ]; then
  if command -v npm >/dev/null 2>&1 && [ -f "$HERE/src/frontend/package.json" ]; then
    say "Building the web pages ..."
    (cd "$HERE/src/frontend" && npm install --no-audit --no-fund && npm run build)
  else
    say "The web pages are not built and npm is not installed. The API will run, but the site will not show."
    say "Install Node.js 20 or newer from https://nodejs.org and run ./run.sh again."
  fi
fi

# 3. Data
PROBLEM=0
if [ ! -f "$HERE/data/records.json" ]; then
  say "The record list is missing (data/records.json). Make it with:"
  say "  .venv/bin/python scripts/build_records.py"
  PROBLEM=1
fi
if [ ! -f "$HERE/data/vectors.npz" ]; then
  say "The search index is missing (data/vectors.npz). Make it with:"
  say "  .venv/bin/python scripts/build_vectors.py"
  say "This needs the Param 2 model. Add the API address and key with scripts/set_key.sh first."
  PROBLEM=1
fi
if [ ! -f "$HERE/.env" ]; then
  say "There is no .env file, so the Param 2 model is not set up. Run scripts/set_key.sh to add it."
  say "Without it, searches can only show saved example answers."
fi
if [ "$PROBLEM" = 1 ]; then
  say "CareRoute will start, but searches will say what is missing until the steps above are done."
fi

# 4. Start
say "Starting CareRoute on http://localhost:$PORT  (press Ctrl+C to stop)"
exec "$PY" -m uvicorn careroute.api:app --app-dir "$HERE/src/backend" --host 127.0.0.1 --port "$PORT" --no-access-log
