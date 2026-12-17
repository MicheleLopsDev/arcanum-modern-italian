#!/usr/bin/env bash
# Apple Silicon remains the default. Intel mode is an opt-in native proof.
set -euo pipefail
arcanum_project=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
[[ $(uname -s) == Darwin ]] || { echo 'Ce build nécessite macOS et les outils Xcode (xcode-select --install).' >&2; exit 1; }
arcanum_arch=${ARCANUM_MACOS_ARCH:-arm64}
case "$arcanum_arch" in
    arm64) arcanum_deployment=11.0 ;;
    x86_64)
        [[ $(uname -m) == x86_64 && $(sysctl -in sysctl.proc_translated 2>/dev/null || true) != 1 ]] || { echo 'Intel proof requires a native Intel macOS runner.' >&2; exit 1; }
        arcanum_deployment=13.0  # Pinned Go toolchain floor, not a tested OS.
        ;;
    *) echo "Unsupported macOS architecture: $arcanum_arch" >&2; exit 1 ;;
esac
arcanum_build=${ARCANUM_MACOS_BUILD_DIR:-"$arcanum_project/build/macos-$arcanum_arch"}
arcanum_output=${1:-"$arcanum_project/dist/ArcanumModern-macos-$arcanum_arch.zip"}
arcanum_cmake=${CMAKE:-cmake}
arcanum_python=${PYTHON:-python3}
command -v "$arcanum_cmake" >/dev/null
command -v "$arcanum_python" >/dev/null
xcrun --sdk macosx --show-sdk-path >/dev/null
args=(-DCMAKE_BUILD_TYPE=Release "-DCMAKE_OSX_ARCHITECTURES=$arcanum_arch"
    "-DCMAKE_OSX_DEPLOYMENT_TARGET=$arcanum_deployment" -DBUILD_SHARED_LIBS=OFF)
# Bash 3.2 (shipped by macOS) has no ${variable^^} expansion.
if [[ -n ${ARCANUM_DEPENDENCY_CACHE:-} ]]; then
    for dep in fpattern sdl3 sdl3_mixer zlib; do
        arcanum_upper=$(printf '%s' "$dep" | tr '[:lower:]' '[:upper:]')
        [[ ! -d "$ARCANUM_DEPENDENCY_CACHE/$dep-src" ]] || args+=("-DFETCHCONTENT_SOURCE_DIR_$arcanum_upper=$ARCANUM_DEPENDENCY_CACHE/$dep-src")
    done
fi
"$arcanum_cmake" -S "$arcanum_project/source" -B "$arcanum_build" "${args[@]}"
"$arcanum_cmake" --build "$arcanum_build" --config Release --parallel "${ARCANUM_BUILD_JOBS:-8}"
arcanum_app="$arcanum_build/Arcanum Community Edition.app"
[[ ! -d "$arcanum_build/Release/Arcanum Community Edition.app" ]] || arcanum_app="$arcanum_build/Release/Arcanum Community Edition.app"
"$arcanum_python" "$arcanum_project/tools/package-macos.py" --app "$arcanum_app" --build-dir "$arcanum_build" --output "$arcanum_output" --arch "$arcanum_arch"
