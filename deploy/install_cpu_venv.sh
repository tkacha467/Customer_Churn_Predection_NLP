#!/usr/bin/env bash
set -euo pipefail

# Build an isolated CPU-only Python virtual environment without NVIDIA/CUDA/Triton bloat.
VENV_DIR="${1:-.venv_cpu}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

"$PYTHON_BIN" -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --no-cache-dir --upgrade pip
"$VENV_DIR/bin/pip" install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch
"$VENV_DIR/bin/pip" install --no-cache-dir -r requirements.txt
"$VENV_DIR/bin/pip" check
