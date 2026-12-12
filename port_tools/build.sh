#!/bin/bash
# Reproducible build for the k39tv1 4.14 port (xh-4.14 branch).
#
# This 4.14 tree predates modern clang (8.0.2).  MTK Makefiles inject a bare
# -Werror that turns harmless new-compiler warnings into hard errors.  We
# temporarily strip those bare -Werror flags, build, then restore every file
# so the working tree stays clean.  -Werror=specific (implicit-int etc.) are
# intentionally kept.

set -e
KDIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$KDIR/out}"
NDK=/tmp/android-ndk-r19c/toolchains/llvm/prebuilt/linux-x86_64/bin
CC_BIN="$NDK/clang"
JOBS=$(nproc)

cd "$KDIR"

echo "[build] backup Makefiles and strip bare -Werror ..."
find . -name Makefile -type f | while read -r f; do
    if grep -qE -- "-Werror([[:space:]]|$)" "$f"; then
        cp -p "$f" "$f.portbak"
        sed -i -E 's/-Werror([[:space:]]|$)/ /g' "$f"
    fi
done

restore() {
    echo "[build] restoring Makefiles ..."
    find . -name "*.portbak" | while read -r b; do
        mv "$b" "${b%.portbak}"
    done
}
trap restore EXIT

mkdir -p "$OUT"
cp -f arch/arm64/configs/k39tv1_64_bsp_port_defconfig "$OUT/.config"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-

make O="$OUT" olddefconfig >/dev/null 2>&1

echo "[build] compiling Image.gz with clang $( "$CC_BIN" --version | head -1 ) ..."
make -j"$JOBS" O="$OUT" LOCALVERSION= \
    CC="$CC_BIN --target=aarch64-linux-gnu" \
    KCFLAGS="-Wno-error -Wno-unknown-warning-option" \
    Image.gz

echo "[build] done: $OUT/arch/arm64/boot/Image.gz"
ls -lh "$OUT/arch/arm64/boot/Image.gz"
