# Aurora's workspace machine

A small Linux under QEMU, for `core.workspace`'s commands: the `compute`,
`workspace` and `images` skills run in it. It is these parts:

| Part | What | Where |
| --- | --- | --- |
| The server's side | starts QEMU, serves files, sends commands | `drivers/workspace/machine` |
| The guest's program | the machine's first process: mounts, shuts commands in, runs them | `cmd/aurora-guest` |
| The kit | QEMU, a Linux kernel, an initramfs, the image `base` | built here, by `build.sh` |
| The files' module | connects the guest kernel's 9P client to its serial port | `9pnet_port.c`, built into the kit |

```sh
machine/build.sh guest DIR         # needs Docker
machine/build.sh qemu-mac DIR      # needs Xcode's tools, uv, brew's glib and pcre2
machine/build.sh qemu-android DIR  # needs Docker
```

Only a release needs these. `aurora-harness` ships a Mac's kit and
`aurora-android` packs a phone's.

## What holds a command in

From the inside out:

1. **A container in the guest.** Commands run as user 1000 with no
   capability, `no_new_privs`, their own process, mount, network, IPC and host
   name spaces, 512 processes, a read-only image without set-user-ID
   programs, and no user namespaces, io_uring, BPF or kernel log.
2. **The machine.** Its own kernel, with no network card: a
   read-only disk, random numbers, and two serial devices with a port each.
   Nothing else is compiled into QEMU.
3. **The file server.** QEMU has no access to a project's files. The guest
   asks this server for them, over one port, in 9P. The server resolves every
   name itself, from the approved directory's open handle, and never follows a
   symbolic link. It refuses writes to read-only binds and to what a nested
   bind hides, however the name is spelled.
4. **The host's sandbox around QEMU.** On a Mac, `sandbox-exec` with a profile
   that allows reading the kit and nothing of the person's, no network, and
   no other program. On Android, an isolated process: a throwaway user with no
   permissions, no network and no view of the app's files. The machine does
   not start without it.

A process beside QEMU ends it when Aurora goes away or its day is over. The
guest has no say in that.

## The network

A machine has none unless its environment names servers. Then programs in it
find an HTTP proxy at `127.0.0.1:3128`. Each connection goes over the control
port to aurora-dist, which reads the requests and passes on or refuses each
(`drivers/workspace/proxy.go`). The guest only carries bytes: it decides
nothing and holds no secret, and there is still no network card, so breaking
out of the guest's container gains it nothing more to talk to. A guest without
a network that speaks to the server anyway is ended.

There is no DNS. The guest answers every lookup that no such name exists, at
once: without an answer, a program that asks for the name of its own address,
as many servers do when they start, waits for seconds.

## Commands

Commands run side by side, each in a session of its own. The guest writes
their output, keeps the start and the end of it for the result, and all of it
in `/tmp/calls/<call>.log`, which commands can read and not change (32 MiB
each; the oldest go past 128 MiB together). To stop one it asks every process
of the session to end, and kills what is left after five seconds.

## Images

`base` is a device of the machine. A built image is a file that the file server
shows to the guest alone, which mounts it as the commands' root. To build one,
the guest puts a disk over the image, a file of the host's in the same way, and
runs the script as root in the same container, with the few capabilities that
installing software takes: not mounts, devices or modules. The kernel modules
for this (loop, overlay, ext4) load only in a machine that needs them.

A standard container image is downloaded by the server and unpacked by the
guest, on that disk: the host never opens the archives. The process that
unpacks has moved into the image's own directory, so no path or link in a
layer leads out of it. Devices, set-user-ID bits and extended attributes are
left out. What a machine mounts over (`/proc`, `/dev`, `/workspace` and so on)
is made a real directory. Packing uses `base`'s tools, shown to a build at
`/run/aurora/kit`, so the image need not have any.

## What to expect

A Mac's machine has 2 processors and 1 GB, a phone's 1 and 768 MB; commands get
512 processes. New sockets and pipes in a live project show as empty files.

On a phone the machine's processor is emulated: Android gives apps no
hypervisor. QEMU's authors promise isolation only with a hypervisor, so there
the isolated process is the wall to rely on, and the machine is one more in
front of it. Emulation is also slow: tens of times a Mac's time for pure
computation, so a phone suits searches and small scripts. A phone's machine
has one processor, on the phone's fast cores: more of them stop each other at
every change of a page table, and Android would give this load its slow cores.
On a moto g86 it starts in about 4 s, runs `true` in 0.1 s and reads a small
file in 13 ms.

Each open, read or lookup of a file is a message to the server. On a Mac
many small writes, such as adding hundreds of files to Git, are the slow case.

A machine that does not start says what QEMU said. Before macOS 15 the
hypervisor has no interrupt controller, so there QEMU emulates one, which is
slower. For more, set `AURORA_MACHINE_LOG` to
a file: it gets the guest's console.

## Tests

`go test ./drivers/workspace/machine` attacks the file server as a hostile
guest would. With `AURORA_TEST_MACHINE=<kit>` the tests also boot machines and
try to get out. On a Mac they also run a program in QEMU's place, in its sandbox,
that tries what a guest would after breaking out of QEMU: files, sockets, the
network, other programs. The
workspace's own tests also use a Git server on this computer from inside, look
for its token there, ask for other servers, and try to leave something that the
person's Git would run. They build images and run them, and unpack layers that
try to write elsewhere. `AURORA_TEST_REGISTRIES=1` adds real images of Docker
Hub and Microsoft's registry, about 2 GB.
