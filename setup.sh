#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v uv >/dev/null; then
    if [[ ! -x .venv/bin/python ]]; then uv venv --python 3.14 .venv; fi
    uv pip install --python .venv/bin/python -r requirements.txt
else
    "${PYTHON:-python3}" -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
fi
if [[ ${1:-} == --unity ]]; then
    git submodule update --init unity/Packages/fun.jibbers.map-tools
fi
for tool in blender unity-editor opencode qgis; do
    command -v "$tool" || echo "Opcional, fuera del PATH: $tool"
done
.venv/bin/python tools/build.py example/resort.json build/demo
.venv/bin/python tools/check.py build/demo/cerro-luz.jbrmap example/resort.json
