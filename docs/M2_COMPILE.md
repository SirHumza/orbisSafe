# M2 compile-only evidence: bounded copy and storage

## Linked PS4 storage probe

With the PS4 Payload SDK installed and its supported LLVM tools on PATH, run
`make ps4-storage-probe PS4_PAYLOAD_SDK=/path/to/ps4-payload-sdk`.
On macOS with MacPorts LLVM 17, prepend
`/opt/local/libexec/llvm-17/bin` to PATH. The result is
`build/storage_probe.elf`. The probe requires a private, empty scratch
directory as its argument. Its directory-relative filesystem calls link
against `libkernel_sys.sprx`. Availability in the intended console process
and the durability of its storage operations still require a hardware test.

The earlier relocatable object checks below remain available independently.

## Copy core

`src/copy_pump.c` is a POSIX-independent C11 state machine for copying bytes
into external staging. The caller supplies one buffer (1 to 65,536 bytes),
the expected length (up to 16 GiB), nonblocking-capable read/write callbacks,
and an observer for acknowledged bytes. Steps issue at most one read or one
write, plus one bounded observer call after a successful write. Short I/O
advances only by the returned length, a would-block result yields to the
caller, and unexpected EOF, excess data, untrustworthy callback counts or
observer failure are terminal. A one-byte EOF check cannot write any excess
input. No runtime, filesystem, network or platform interfaces are referenced
by the compiled copy core.

The caller, not the pump, still owns source-mutation checks, incremental
SHA-256 and final comparison against expected content, staging cleanup,
durable flush, archive format/manifest validation and no-clobber publication.
A pump `DONE` is not a verified archive or a publication permit. This core is
not integrated with the host Python archive tool or a console storage adapter.

## Conventional target compile

The ordinary OpenOrbis git checkout at
`0a1aaf9dd4a92695538bdeb09fb056d06dd11725` was not itself a complete
sysroot: it had no target `dirent.h` or startup/link libraries in `lib/`.
The full C storage probe initially failed to compile for that reason.
Using public FreeBSD headers already supplied by the pinned PS4 SDK checkout
(`908baf5b1ac3b48bac0bebf213753d65e25e3c77`), compilation then
succeeded. No CRT, external module implementation or packaging was built
or used. The C probe uses system header declarations, not copied SDK code.

Run with Clang 19.1.7 and the matching LLVM tools; point
`FREEBSD_HEADERS` to an external directory containing the pinned
`include/freebsd-9.3/dirent.h` (the value itself ends in `freebsd-9.3`):

```sh
make copy-test
make copy-cross-check CLANG=clang LLVM_NM=llvm-nm
make storage-cross-check CLANG=clang LLVM_NM=llvm-nm \
  FREEBSD_HEADERS="$FREEBSD_HEADERS"
llvm-readelf -h build/copy_pump_orbis_abi.o
llvm-readelf -h build/storage_probe_orbis.o
cat build/storage_probe_orbis.imports
```

With the workspace-local tooling on Linux both objects were reported as
ELF64, UNIX-FreeBSD, x86-64, relocatable (`REL`). The copy core had no
undefined symbols. The storage probe still requires ordinary libc/POSIX
symbols, including `__error`, `fdopendir`, `flock`, `fstat`, `fsync`,
`linkat`, `mkdirat`, `openat`, `readdir` and `unlinkat`. The available
headers only establish declarations; none of those symbols was resolved
against a PS4 runtime. That earlier check supplied no linked probe, console execution,
native USB/exFAT or durability result.

## Host regression evidence

```text
$ make copy-test
PASS: bounded slices, short transfer, observer parity and nonblocking retry
PASS: EOF verification detects both truncation and extra input
PASS: invalid callback counts and observer failures fail closed
PASS: invalid buffer and byte limits rejected before I/O
```

The same copy tests passed with ASan and UBSan using the Linux sandbox
configuration documented in [storage evidence](M2_STORAGE.md)
(LeakSanitizer disabled because it cannot attach). Tests use only in-memory
synthetic bytes. The conventional POSIX probe also re-passed host
`make storage-test` after the header-visibility adjustment.
