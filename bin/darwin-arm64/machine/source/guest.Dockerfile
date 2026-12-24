# The machine's Linux: Alpine's kernel for virtual machines, an initramfs that
# holds aurora-guest and the modules it loads, and the commands' read-only
# image. build.sh builds it and copies the three files out.
FROM alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f AS image
# e2fsprogs and squashfs-tools make new images from it.
RUN apk add --no-cache bash coreutils curl diffutils e2fsprogs fd findutils fzf git grep jq python3 ripgrep sed squashfs-tools yq-go \
    && for tool in sh sleep bash git python3 rg jq yq fd fzf mkfs.ext4 mksquashfs; do command -v "$tool" || exit 1; done \
    && mkdir -p /workspace /memory /work && rm -rf /var/cache/apk/*

FROM alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f AS build
RUN apk add --no-cache linux-virt linux-virt-dev build-base squashfs-tools cpio zstd kmod
# Our own module, against this very kernel.
COPY 9pnet_port.c /port/
RUN set -eu; echo 'obj-m := 9pnet_port.o' > /port/Kbuild; make -C "/lib/modules/$(ls /lib/modules)/build" M=/port modules; strip -g /port/9pnet_port.ko
COPY --from=image / /image
COPY aurora-guest /initrd/init
# localhost is one address, or a client that tries only the first of two misses
# a server on the other.
# No set-user-ID program: nothing in the image runs as somebody else.
RUN set -eu; echo '127.0.0.1 localhost aurora.local' > /image/etc/hosts; find /image -xdev -type f -perm /6000 -exec chmod ug-s {} +; \
    mksquashfs /image /image.sqfs -comp zstd -Xcompression-level 15 -noappend -quiet -no-progress -all-time 0 -mkfs-time 0; \
    chmod 0755 /initrd/init; mkdir -p /initrd/proc /initrd/sys /initrd/dev; \
    version="$(ls /lib/modules)"; \
    pack() { \
      dir="$1"; shift; mkdir -p "/initrd/$dir"; \
      for module in "$@"; do modprobe -S "$version" --show-depends "$module"; done \
        | awk '$1 == "insmod" && !seen[$2]++ { print $2 }' > /modules; \
      n=100; while read -r file; do n=$((n+1)); name="$(basename "$file")"; \
        case "$name" in \
          *.gz) gzip -dc "$file" > "/initrd/$dir/$n-${name%.gz}" ;; \
          *.zst) zstd -dcq "$file" > "/initrd/$dir/$n-${name%.zst}" ;; \
          *) cp "$file" "/initrd/$dir/$n-$name" ;; \
        esac; done < /modules; \
    }; \
    pack modules virtio_pci virtio_blk virtio_console virtio_rng squashfs 9p; \
    pack modules-images loop overlay ext4; \
    cp /port/9pnet_port.ko /initrd/; \
    find /initrd -exec touch -d @0 {} +; \
    cd /initrd; find . | LC_ALL=C sort | cpio -o -H newc --reproducible | gzip -9n > /initrd.gz; \
    cp /boot/vmlinuz-virt /vmlinuz; apk info -v linux-virt > /versions; \
    apk --root /image info -v | LC_ALL=C sort >> /versions

FROM scratch
COPY --from=build /vmlinuz /initrd.gz /image.sqfs /versions /
