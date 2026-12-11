#!/bin/bash
# Builds the two helper tools into bin/. Needs macOS on Apple silicon, git and Swift 6.2+.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
step() { printf '\n[%s/5] %s\n' "$1" "$2"; }

step 1 "Checking requirements"
[ "$(uname -m)" = "arm64" ] || { echo "Apple silicon Mac required"; exit 1; }
command -v git >/dev/null || { echo "git not found"; exit 1; }
command -v swift >/dev/null || { echo "Swift not found: install Xcode"; exit 1; }
swift --version 2>/dev/null | head -1
mkdir -p build bin

step 2 "Fetching Desert Ant Labs SDK v6.1.0"
[ -d build/core ] || git clone --progress --depth 1 --branch v6.1.0 https://github.com/Desert-Ant-Labs/desert-ant-core.git build/core

step 3 "Fetching FluidAudio at commit 21da845"
[ -d build/FluidAudio ] || git clone --progress https://github.com/FluidInference/FluidAudio.git build/FluidAudio
git -C build/FluidAudio checkout --quiet 21da845

step 4 "Building vozbench (a few minutes the first time)"
mkdir -p build/cli/Sources/vozbench
cp vozbench/Package.swift build/cli/
cp vozbench/main.swift build/cli/Sources/vozbench/
(cd build/cli && swift build -c release)
cp build/cli/.build/release/vozbench bin/
find build/cli/.build/release/ -maxdepth 1 -name '*.bundle' -exec cp -R {} bin/ \;

step 5 "Building fluidaudiocli (a few minutes the first time)"
(cd build/FluidAudio && swift build -c release --product fluidaudiocli)
cp build/FluidAudio/.build/release/fluidaudiocli bin/
find build/FluidAudio/.build/release/ -maxdepth 1 -name '*.bundle' -exec cp -R {} bin/ \;

printf '\nDone. Try: python3 "%s/diarise_transcript.py" your-recording.mp3\n' "$ROOT"
echo "The speech models download on the first run (about 800 MB)."
