#!/bin/bash
# Makes web/core.wasm. Needs Emscripten in ~/emsdk (on Windows, run it inside WSL).
set -e
cd "$(dirname "$0")"
source ~/emsdk/emsdk_env.sh 2>/dev/null
em++ -std=c++20 -O3 -msimd128 -ffast-math -fno-exceptions -fno-rtti -Wall \
  *.cpp -o ../web/core.wasm --no-entry -sSTANDALONE_WASM -sALLOW_MEMORY_GROWTH -sMAXIMUM_MEMORY=1GB -sSTACK_SIZE=1MB \
  -sEXPORTED_FUNCTIONS=_malloc,_free
ls -l ../web/core.wasm
