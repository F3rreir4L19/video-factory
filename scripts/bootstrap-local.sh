#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

python3 -m venv .venv
.venv/bin/pip install --disable-pip-version-check -e '.[dev]'
npm ci --no-audit --no-fund

if ! command -v espeak-ng >/dev/null 2>&1 && [ ! -x .local-tools/usr/bin/espeak-ng ]; then
  mkdir -p .local-tools/downloads
  (
    cd .local-tools/downloads
    apt download espeak-ng
    dpkg-deb -x espeak-ng_*.deb "$project_dir/.local-tools"
  )
fi

.venv/bin/video-factory export-schema
echo "Bootstrap local concluído. Execute: .venv/bin/video-factory run-mvp1"

