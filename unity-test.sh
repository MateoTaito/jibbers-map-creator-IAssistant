#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export JBR_SOURCE="$(realpath "${1:-example/map/cerro-luz.jbrmap}")"
config="${2:-example/resort.json}"
[[ -f unity/Packages/fun.jibbers.map-tools/package.json ]] || { echo 'Ejecuta bash setup.sh --unity'; exit 1; }
.venv/bin/python tools/check.py "$JBR_SOURCE" "$config"
mkdir -p build
project=$(mktemp -d "$PWD/build/unity.XXXXXXXX")
echo "Proyecto: $project"
cp -R unity/{Assets,Packages,ProjectSettings} "$project/"
export JBR_EXPORT="$project/export"
mkdir "$JBR_EXPORT"
"${UNITY:-unity-editor}" -batchmode -nographics -quit -projectPath "$project" \
  -executeMethod MapLab.EditorTools.MapLabTools.RoundTrip -logFile "$project/import.log"
.venv/bin/python tools/check.py "$JBR_EXPORT/$(basename "$JBR_SOURCE")" "$config"
