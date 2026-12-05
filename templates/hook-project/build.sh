#!/bin/bash
# build.sh — compile hook.c with hooks-compiler.
#
# The .wasm lands NEXT TO THIS SCRIPT in your project directory (your
# project, your binary — the skill repo itself never carries .wasm).
# Prefer `xahau-hooks build hook.c` from the skill CLI when you only
# need the size + hashes: it builds in a temp dir and cleans up.
set -eu
cd "$(dirname "$0")"

if command -v hooks-compiler >/dev/null 2>&1; then
    CC="hooks-compiler"
elif [ -x "../../tools/node_modules/.bin/hooks-compiler" ]; then
    CC="../../tools/node_modules/.bin/hooks-compiler"
else
    CC="npx --yes hooks-compiler@0.2.0"
fi

# -I include: the canonical xahaud hook headers bundled in this template.
# -Oz: the documented optimization level (deterministic output for a
# given source + headers + compiler version).
$CC build hook.c -I include -o hook.wasm -Oz
echo "built hook.wasm"
