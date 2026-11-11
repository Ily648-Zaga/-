#!/usr/bin/env bash
# Builds a designed .docx from a config, fixes it, and optionally exports PDF.
# Usage: tools/build.sh tools/configs/<name>.json [--pdf]   (run from the repository root)
set -euo pipefail
cfg="$1"; out=$(node -p "require('./$cfg').out")
NODE_PATH="${NODE_PATH:-/opt/node-tools/node_modules}" node tools/build_docx.js "$cfg" "$out.raw.docx"
python3 tools/fix_docx.py "$out.raw.docx" "$out" && rm -f "$out.raw.docx"
if [ "${2:-}" = "--pdf" ]; then soffice --headless --convert-to pdf --outdir "$(dirname "$out")" "$out" >/dev/null; fi
echo "built: $out"
