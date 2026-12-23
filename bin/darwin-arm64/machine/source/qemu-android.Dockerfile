# QEMU for the phone: one static program with nothing of Android's in it,
# which therefore runs in an isolated process. It emulates the processor:
# Android gives apps no hypervisor.
FROM alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f AS build
RUN apk add --no-cache build-base python3 py3-pip meson ninja pkgconf glib-dev glib-static pcre2-dev pcre2-static \
    zlib-dev zlib-static gettext-static libffi-dev bash perl flex bison linux-headers util-linux-static xz diffutils git
COPY qemu.tar.xz aurora.mak /
RUN set -eu; mkdir /qemu; tar -xJf /qemu.tar.xz -C /qemu --strip-components=1; \
    cp /aurora.mak /qemu/configs/devices/aarch64-softmmu/aurora.mak; mkdir /qemu/build; cd /qemu/build; \
    ../configure --static --target-list=aarch64-softmmu --without-default-features --without-default-devices \
      --with-devices-aarch64=aurora --enable-tcg --enable-fdt=internal --disable-werror \
      --extra-ldflags=-Wl,-z,max-page-size=16384; \
    ninja qemu-system-aarch64; strip -o /qemu-system-aarch64 qemu-system-aarch64

FROM scratch
COPY --from=build /qemu-system-aarch64 /
