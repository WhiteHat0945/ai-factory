#!/usr/bin/env bash
# Builds Ollama itself for Android, from its own source at one fixed version.
#   build_ollama.sh arm64-v8a|x86_64 folder-for-the-files
# Needs ANDROID_HOME with the NDK below, Go, CMake, Ninja and git.
set -euo pipefail

VERSION=0.40.26
COMMIT=e26e8ad74e547a85e3c723c7410cee2ffe87cedf
NDK="$ANDROID_HOME/ndk/${NDK_VERSION:-29.0.14206865}"
API=26 # Android 8.0, like the app

abi=$1
out=$(mkdir -p "$2" && cd "$2" && pwd)
case $abi in
  arm64-v8a) goarch=arm64 triple=aarch64-linux-android ;;
  x86_64) goarch=amd64 triple=x86_64-linux-android ;;
  *) echo "Unknown kind of processor: $abi" >&2; exit 1 ;;
esac
bin="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)

git -c advice.detachedHead=false clone -q --depth 1 --branch "v$VERSION" https://github.com/ollama/ollama "$work/ollama"
cd "$work/ollama"
[ "$(git rev-parse HEAD)" = "$COMMIT" ] || { echo "This isn't the expected Ollama source." >&2; exit 1; }
git apply "$here/ollama-android.patch"

# The program that runs the models (llama.cpp, at the version Ollama picked).
cmake -S llama/server -B "$work/build" -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI="$abi" -DANDROID_PLATFORM="android-$API" -DANDROID_STL=c++_shared \
  -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON \
  -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF
cmake --build "$work/build" --target llama-server
cmake --build "$work/build" # the processor variants, which are loaded while it runs

# Ollama's own program.
CGO_ENABLED=1 GOOS=android GOARCH=$goarch CC="$bin/$triple$API-clang" CXX="$bin/$triple$API-clang++" \
  go build -trimpath \
  -ldflags "-s -w -X github.com/ollama/ollama/version.Version=$VERSION -X github.com/ollama/ollama/server.mode=release" \
  -o "$out/libollama.so" .

# Android only unpacks and runs files called lib*.so.
find "$work/build" -type f -name 'llama-server' -exec cp {} "$out/libllama-server.so" \;
find "$work/build" -type f -name 'lib*.so' -exec cp {} "$out/" \;
cp "$NDK/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/$triple/libc++_shared.so" "$out/"
"$bin/llvm-strip" "$out"/*.so
cp LICENSE "$out/OLLAMA_LICENSE.txt"
cp "$work/build/ollama-vendor-licenses/LLAMA_CPP_VENDORS_LICENSE" "$out/LLAMA_CPP_LICENSES.txt"

ls -l "$out"
for file in "$out"/*.so; do
  # Newer phones load memory in pieces of 16 KB, and refuse files made for smaller ones.
  "$bin/llvm-readelf" -lW "$file" | awk -v f="$(basename "$file")" '$1=="LOAD" && $NF!="0x4000" && $NF!="0x10000" {print f": wrong page size " $NF; bad=1} END {exit bad}'
  "$bin/llvm-readelf" -d "$file" | sed -n 's/.*NEEDED.*\[\(.*\)\]/\1/p' | tr '\n' ' ' | sed "s/^/$(basename "$file") needs: /"; echo
done
