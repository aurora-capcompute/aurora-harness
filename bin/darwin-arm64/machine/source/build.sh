#!/usr/bin/env bash
# Build Aurora's workspace machine: QEMU, a Linux kernel, its initramfs and
# the commands' image (drivers/workspace/machine runs them).
#
#   machine/build.sh guest DIR         vmlinuz, initrd.gz, image.sqfs, versions  (needs Docker)
#   machine/build.sh qemu-mac DIR      qemu-system-aarch64 for this Mac          (needs Xcode's tools, uv, brew's glib and pcre2)
#   machine/build.sh qemu-android DIR  qemu-system-aarch64 for Android, static   (needs Docker)
#
# Only whoever builds Aurora needs these tools: the results are shipped.
# QEMU and Linux are under the GPL version 2: see SOURCES.md.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
CACHE="${AURORA_MACHINE_CACHE:-$HOME/.cache/aurora-machine}"
QEMU_VERSION=11.2.0
QEMU_SHA256=baae6eac4a6dbeffaff194e23f0fe7f72514480071bb2d0f0e9b70c3b4aaded5

die() { printf '✗ %s\n' "$*" >&2; exit 1; }

what="${1:-}"; out="${2:-}"
[[ -n $what && -n $out ]] || die "usage: machine/build.sh guest|qemu-mac|qemu-android DIR"
mkdir -p "$CACHE" "$out"; out="$(cd "$out" && pwd)"
work="$(mktemp -d "$CACHE/build.XXXXXX")"
trap 'rm -rf "$work"' EXIT

source_archive() {
  local file="$CACHE/qemu-$QEMU_VERSION.tar.xz"
  if [[ ! -f $file ]]; then
    curl -fL --retry 3 -o "$work/download" "https://download.qemu.org/qemu-$QEMU_VERSION.tar.xz"
    mv "$work/download" "$file"
  fi
  echo "$QEMU_SHA256  $file" | shasum -a 256 -c --quiet - || die "QEMU's source is not the one expected: remove $file"
  echo "$file"
}

docker_out() { # docker_out DOCKERFILE: builds it over $work and copies its files to $out
  docker build --platform linux/arm64 --file "$HERE/$1" --output "type=local,dest=$work/out" "$work"
  cp "$work"/out/* "$out/"
}

case "$what" in
  guest)
    (cd "$HERE/.." && CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath -ldflags="-s -w" -o "$work/aurora-guest" ./cmd/aurora-guest)
    cp "$HERE/9pnet_port.c" "$work/"
    docker_out guest.Dockerfile ;;
  qemu-android)
    archive="$(source_archive)"
    cp "$archive" "$work/qemu.tar.xz"; cp "$HERE/aurora.mak" "$work/"
    docker_out qemu-android.Dockerfile ;;
  qemu-mac)
    [[ "$(uname -sm)" == "Darwin arm64" ]] || die "qemu-mac builds on an Apple silicon Mac"
    archive="$(source_archive)"
    mkdir "$work/qemu"; tar -xJf "$archive" -C "$work/qemu" --strip-components=1
    cp "$HERE/aurora.mak" "$work/qemu/configs/devices/aarch64-softmmu/"
    uv venv -q --python 3.13 "$work/venv"
    uv pip install -q --python "$work/venv/bin/python" ninja==1.13.2 meson==1.13.1 pkgconf==3.0.7.post0 distlib==0.4.5 pip setuptools wheel
    export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-14.0}"
    # The oldest SDK here: what a later macOS added then fails to link, and not
    # on the Mac of someone who does not have it.
    tools="$(xcode-select -p)"
    sdk="$(find "$tools/SDKs" "$tools/Platforms/MacOSX.platform/Developer/SDKs" -maxdepth 1 -name 'MacOSX[0-9]*.sdk' 2>/dev/null | sort -V | head -1)" || true
    [[ -z $sdk ]] || export SDKROOT="$sdk"
    # Link brew's libraries in: the shipped program needs nothing installed.
    mkdir "$work/lib"
    for lib in glib/lib/libglib-2.0.a glib/lib/libgthread-2.0.a glib/lib/libgmodule-2.0.a pcre2/lib/libpcre2-8.a gettext/lib/libintl.a; do
      ln -s "/opt/homebrew/opt/$lib" "$work/lib/"
    done
    cc -O2 -Wall -Werror -c "$HERE/pipe2.c" -o "$work/lib/pipe2.o"
    for file in glib/lib/pkgconfig/{glib-2.0,gthread-2.0,gmodule-no-export-2.0,gmodule-2.0}.pc pcre2/lib/pkgconfig/libpcre2-8.pc; do
      sed -E -e "s#-L[^ ]+#-L$work/lib#g" -e "s#-lintl#-lintl $work/lib/pipe2.o -liconv -framework Foundation -framework CoreFoundation -framework AppKit -framework Carbon#" \
        "/opt/homebrew/opt/$file" > "$work/lib/$(basename "$file")"
    done
    mkdir "$work/qemu/build"
    (cd "$work/qemu/build"
      export PATH="$work/venv/bin:/usr/bin:/bin:/usr/sbin:/sbin" PKG_CONFIG_LIBDIR="$work/lib"
      # The hypervisor only: an emulator would be one more way to run the guest.
      ../configure --python="$work/venv/bin/python" --target-list=aarch64-softmmu --without-default-features --without-default-devices \
        --with-devices-aarch64=aurora --enable-hvf --disable-tcg --enable-fdt=internal --disable-werror --extra-cflags="-ffile-prefix-map=$work=."
      ninja qemu-system-aarch64)
    cp "$work/qemu/build/qemu-system-aarch64" "$out/qemu-system-aarch64"
    strip -x "$out/qemu-system-aarch64" 2>/dev/null
    # Apple's hypervisor wants its entitlement on the program that uses it.
    codesign --force --sign - --entitlements "$work/qemu/accel/hvf/entitlements.plist" "$out/qemu-system-aarch64" 2>/dev/null
    ! otool -L "$out/qemu-system-aarch64" | grep -E '/opt/|/usr/local/' || die "QEMU still needs a library of brew's"
    ! nm -u "$out/qemu-system-aarch64" | grep -x _pipe2 || die "QEMU needs macOS 27's pipe2" ;;
  *) die "usage: machine/build.sh guest|qemu-mac|qemu-android DIR" ;;
esac
ls -l "$out" | awk 'NR > 1 { printf "› %6.1f MiB  %s\n", $5/1048576, $NF }'
