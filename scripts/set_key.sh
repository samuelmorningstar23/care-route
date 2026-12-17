#!/bin/bash
# Saves your Param 2 event key to .env without showing it on screen.
set -euo pipefail
cd "$(dirname "$0")/.."
echo
echo "Paste your Param 2 API key and press Enter. Nothing will show while you paste."
read -rs -p "API key: " KEY; echo
KEY="$(printf '%s' "$KEY" | tr -d '[:space:]')"
KEY="${KEY#PARAM_API_KEY=}"; KEY="${KEY#BHARATGEN_API_KEY=}"
if [ -z "$KEY" ]; then echo "No key was pasted. Run this again when you have it."; exit 1; fi
echo
echo "API address from the BharatGen email, for example https://host/v1"
read -r -p "Address: " BASE
BASE="$(printf '%s' "$BASE" | tr -d '[:space:]')"
BASE="${BASE%/}"; BASE="${BASE%/embeddings}"; BASE="${BASE%/v1}"
umask 077
{
  echo "PARAM2_MODE=api"
  printf 'BHARATGEN_API_KEY=%s\n' "$KEY"
  printf 'BHARATGEN_API_BASE=%s\n' "$BASE"
  echo "PARAM2_MODEL=param2-embedding"
  echo "BHARATGEN_AUTH_HEADER=Authorization"
  echo "BHARATGEN_AUTH_PREFIX=Bearer"
} > .env
echo
echo "Saved ${#KEY} characters to .env on this Mac. Start the app with ./run.sh"
