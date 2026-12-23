# Aurora's workspace machine

A small offline Linux under QEMU, for `core.workspace`'s commands: the
`compute` and `workspace` skills run in it with no Docker installed. It is
three parts:

| Part | What | Where |
| --- | --- | --- |
| The server's side | starts QEMU, serves files, sends commands | `drivers/workspace/machine` |
| The guest's program | the machine's first process: mounts, shuts commands in, runs them | `cmd/aurora-guest` |
| The kit | QEMU, a Linux kernel, an initramfs, the commands' image | built here, by `build.sh` |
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
   name spaces, 256 processes, a read-only image without set-user-ID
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

A process beside QEMU ends it when Aurora goes away or its hour is over. The
guest has no say in that.

## Beside Docker

| | Docker, with this driver's flags | The machine |
| --- | --- | --- |
| Kernel | shared with every container | its own, thrown away after the run |
| Network | none | none, and no card to have one with |
| Files | binds, made by the daemon | the same binds, served by this process |
| New sockets and pipes in a live project | reachable until reopened | shown as empty files |
| After an escape | root in Docker's Linux, which on a Mac can usually read the home directory | QEMU's process, in the host's sandbox: no files, no network |
| Who can change it while it runs | anyone with the Docker socket | nobody: it has no name or address |
| Limits | 256 processes, 1 GB, 2 processors | the same on a Mac, 768 MB on a phone |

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
creating and reading small files takes as long as in Docker; many small writes
and adding hundreds of files to Git take several times as long.

To find out why a machine does not start on a Mac, set `AURORA_MACHINE_LOG` to
a file: it gets the guest's console.

## Tests

`go test ./drivers/workspace/machine` attacks the file server as a hostile
guest would. With `AURORA_TEST_MACHINE=<kit>` the tests also boot machines and
try to get out. On a Mac they also run a program in QEMU's place, in its sandbox,
that tries what a guest would after breaking out of QEMU: files, sockets, the
network, other programs. `AURORA_TEST_LOCAL_DOCKER=1` runs the workspace's own tests on
Docker as well, so both engines answer to the same ones.
