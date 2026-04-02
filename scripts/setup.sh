#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

VENV_DIR="${VENV_DIR:-.venv}"
WITH_ANDROID="${WITH_ANDROID:-0}"
WITH_WEB="${WITH_WEB:-1}"
WITH_DEV="${WITH_DEV:-1}"

python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/python" -m pip install --upgrade pip
EXTRAS=()
if [[ "$WITH_DEV" == "1" ]]; then
  EXTRAS+=("dev")
fi
if [[ "$WITH_ANDROID" == "1" ]]; then
  EXTRAS+=("android")
fi
if [[ "$WITH_WEB" == "1" ]]; then
  EXTRAS+=("web")
fi

if [[ "${#EXTRAS[@]}" -gt 0 ]]; then
  EXTRA_SPEC="[$(IFS=,; echo "${EXTRAS[*]}")]"
  "$VENV_DIR/bin/pip" install -e ".${EXTRA_SPEC}"
else
  "$VENV_DIR/bin/pip" install -e .
fi

if [[ "$WITH_WEB" == "1" ]]; then
  "$VENV_DIR/bin/python" -m playwright install
fi

cat <<EOF
FlowScope setup complete.

Repo root: $ROOT_DIR
Virtualenv: $ROOT_DIR/$VENV_DIR

Activate with:
  source "$VENV_DIR/bin/activate"

Run examples with:
  "$VENV_DIR/bin/flowscope" examples/targets/web_demo.json --workspace .
EOF
