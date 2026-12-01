#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DESTINATION="$ROOT/.local-tools/kokoro"
MODEL="$DESTINATION/kokoro-v1.0.onnx"
VOICES="$DESTINATION/voices-v1.0.bin"
MODEL_SHA="beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a"
VOICES_SHA="bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"
RELEASE="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"

mkdir -p "$DESTINATION"

download() {
  local url="$1"
  local output="$2"
  local expected_sha="$3"
  local partial="${output}.part"

  if [[ -f "$output" ]] && printf '%s  %s\n' "$expected_sha" "$output" | sha256sum --check --status; then
    printf 'verified %s\n' "$output"
    return
  fi

  curl --fail --location --retry 3 --output "$partial" "$url"
  printf '%s  %s\n' "$expected_sha" "$partial" | sha256sum --check
  mv "$partial" "$output"
}

download "$RELEASE/kokoro-v1.0.onnx" "$MODEL" "$MODEL_SHA"
download "$RELEASE/voices-v1.0.bin" "$VOICES" "$VOICES_SHA"
