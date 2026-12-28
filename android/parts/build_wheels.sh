#!/usr/bin/env bash
# Builds the two Python packages that have compiled parts and no Android version on PyPI.
#   build_wheels.sh folder-for-the-wheels
# Needs ANDROID_HOME with the NDK below, Rust, and Python 3.13 with maturin.
set -euo pipefail
out=$(mkdir -p "$1" && cd "$1" && pwd)
work=$(mktemp -d)
bin="$ANDROID_HOME/ndk/${NDK_VERSION:-29.0.14206865}/toolchains/llvm/prebuilt/linux-x86_64/bin"
export ANDROID_API_LEVEL=26 # Android 8.0, like the app

# Python's own Android version, only to link against. The app gets its Python from Chaquopy.
python_for() { # target sha256
  curl -sSfL -o "$work/$1.tar.gz" \
    "https://repo.maven.apache.org/maven2/com/chaquo/python/python/3.13.15/python-3.13.15-$1.tar.gz"
  echo "$2  $work/$1.tar.gz" | sha256sum --check --quiet
  mkdir "$work/$1"
  tar xzf "$work/$1.tar.gz" -C "$work/$1"
}

get() { # name version sha256
  python - "$1" "$2" "$work" <<'PY'
import json, sys, urllib.request
name, version, folder = sys.argv[1:]
with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as reply:
    source = next(u for u in json.load(reply)["urls"] if u["packagetype"] == "sdist")
urllib.request.urlretrieve(source["url"], f"{folder}/{source['filename']}")
PY
  file=$(ls "$work"/"${1//-/_}"-"$2".tar.gz)
  echo "$3  $file" | sha256sum --check --quiet
  tar xzf "$file" -C "$work"
  cd "$work/${1//-/_}-$2" # maturin finds the right Cargo.toml through pyproject.toml
  for target in aarch64-linux-android x86_64-linux-android; do
    local upper=${target//-/_}
    env PYO3_CROSS_LIB_DIR="$work/$target/prefix/lib" \
      "CC_$upper=$bin/${target}26-clang" "AR_$upper=$bin/llvm-ar" \
      "CARGO_TARGET_${upper^^}_LINKER=$bin/${target}26-clang" \
      "CARGO_TARGET_${upper^^}_RUSTFLAGS=-C link-arg=-Wl,-z,max-page-size=16384" \
      maturin build --release --strip --target "$target" -i python3.13 --compatibility off \
        --out "$out"
  done
}

python_for aarch64-linux-android a51d1e153f68f1c40f612a5431e9f79870d993da795173b3d27564e42b056271
python_for x86_64-linux-android 2096ecd6e180274ad1637cf140f7d6c2a160fe5ef9bfb47fd318e3d963f2d929
rustup target add aarch64-linux-android x86_64-linux-android
get pydantic-core 2.50.5 1e740886083ff95530d694e6a3f09ed914bcf92a496d16acd307c6c3484fc36d
get jiter 0.21.0 7c16b3907517644790b72a5c1616096caf355a018ef4431273b15493ce0b1eb8
ls -l "$out"
