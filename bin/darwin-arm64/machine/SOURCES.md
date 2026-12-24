# The kit's sources

The kit's programs are separate from Aurora, which only starts them, and keep
their own licenses:

| File | What | License | Source |
| --- | --- | --- | --- |
| `qemu-system-aarch64` | QEMU 11.2.0, unmodified, with only the devices in `aurora.mak`; GLib, PCRE2, libfdt, zlib and, on Android, musl are linked in | GPL-2.0, with parts under compatible licenses (GLib: LGPL-2.1) | <https://download.qemu.org/qemu-11.2.0.tar.xz>, SHA-256 in `build.sh` |
| `vmlinuz`, and the modules in `initrd.gz` | Alpine Linux 3.22's `linux-virt`, unmodified; the kit's `versions` file has the exact version | GPL-2.0 | <https://gitlab.alpinelinux.org/alpine/aports>, `main/linux-lts`, branch `3.22-stable` |
| `image.sqfs` | Alpine Linux 3.22 packages, unmodified; listed with versions in `versions` | each package's own | the same repository |
| `9pnet_port.ko` in `initrd.gz` | Aurora's own module, built against that kernel | GPL-2.0 | `9pnet_port.c`, beside `build.sh` |
| `pipe2` in a Mac's `qemu-system-aarch64` | Aurora's own function, for a macOS before 27 | Apache-2.0 | `pipe2.c`, beside `build.sh` |
| `init` in `initrd.gz` | Aurora's own program, `cmd/aurora-guest` in aurora-dist | Apache-2.0 | aurora-dist |

`build.sh`, `aurora.mak` and the Dockerfiles are the complete build of the GPL
parts: aurora-dist's `machine/`, and `source/` in a kit that aurora-harness
ships. Whoever distributes a kit has to offer these sources with it: ask through
the issues of the repository you got it from for a copy of the exact ones used.
