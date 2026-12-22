#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

if [[ ! -f .env ]]; then
  echo "Arquivo .env não encontrado. Copie .env.example e configure as chaves." >&2
  exit 1
fi
if [[ ! -x .venv/bin/uvicorn ]]; then
  echo "Ambiente Python não encontrado. Crie .venv e instale requirements.txt." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

exec .venv/bin/uvicorn main:app --host 127.0.0.1 --port "${AISERVICE_PORT:-8001}"
