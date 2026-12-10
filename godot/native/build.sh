#!/bin/sh
# Builds AMELIA's music engine for Desktop Pests: AMY (shorepine, MIT) + the AmbientAMY firmware's portable code
# (amelia/, MIT) + amelia_desk.cpp, as one native library.
#
#   ./build.sh                  Linux (libamelia.so) and Windows (amelia.dll, needs mingw-w64)
#   AMY=/path/to/amy ./build.sh (otherwise AMY 1.2.210 is cloned into .amy/)
#
# The results go in godot/native/bin/ and are committed, so the project opens and runs without a C toolchain.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
AMY_TAG=1.2.210
AMY=${AMY:-$HERE/.amy}
if [ ! -f "$AMY/src/amy.c" ]; then
  git clone -q https://github.com/shorepine/amy.git "$AMY"
  git -C "$AMY" checkout -q "$AMY_TAG"
fi
SRCS="algorithms amy envelope examples parse filters oscillators pcm interp_partials custom delay log2_exp2 patches transfer sequencer instrument amy_midi api midi_mappings cv_trigger note_output"
FW="params modulation sound conductor console room"
DEFS="-DECHO_MAX_MS=1480 -DMONO_OUT=0"   # the ESP32-S3's audio echo (a real delay line), as on AMELIA; stereo out
mkdir -p "$HERE/bin"

build() {   # $1 = cc, $2 = cxx, $3 = out dir, $4 = output, $5 = extra link flags, $6 = extra compile flags
  OUT="$HERE/.build/$3"; mkdir -p "$OUT"
  for f in $SRCS; do $1 -O2 -w -fPIC -DAMY_NO_MINIAUDIO $6 -c "$AMY/src/$f.c" -I"$AMY/src" -o "$OUT/$f.o"; done
  $1 -O2 -w -fPIC $6 -c "$HERE/amy_stubs.c" -o "$OUT/stubs.o"
  for f in $FW; do $2 -O2 -w -fPIC -std=c++17 $DEFS $6 -c "$HERE/amelia/$f.cpp" -I"$AMY/src" -I"$HERE/amelia" -o "$OUT/fw_$f.o"; done
  $2 -O2 -Wall -fPIC -std=c++17 $DEFS $6 -c "$HERE/amelia_desk.cpp" -I"$AMY/src" -I"$HERE" -o "$OUT/desk.o"
  $2 -shared -o "$HERE/bin/$4" "$OUT"/*.o $5
  echo "built bin/$4"
}

build gcc g++ linux libamelia.so "-Wl,--no-undefined -lm -lpthread" ""
if command -v x86_64-w64-mingw32-g++ >/dev/null; then
  build x86_64-w64-mingw32-gcc x86_64-w64-mingw32-g++ win64 amelia.dll "-static -static-libgcc -static-libstdc++ -s" ""
else
  echo "no mingw-w64: skipped amelia.dll"
fi
