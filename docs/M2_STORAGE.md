# M2 storage acceptance probe (host only)

The current archive publisher depends on exclusive file creation, same-directory
hard links, advisory exclusion, and successful directory flushes. Not all backup
destinations provide those properties. This C11/POSIX probe measures those
primitives on the actual **host mount** selected by the tester. It is not a
console payload, firmware compatibility gate, or crash-durability test.

## Run on a disposable directory

Build with `make storage-probe`. Create a new, empty, **owner-only** directory
on the selected host filesystem, inside a private and disposable test area.
Never point the probe at live saves, an existing backup folder, a shared
directory, or a mount root. For example, on an ordinary local host filesystem:

```sh
parent=$(mktemp -d)
build/storage_probe "$parent"
rmdir "$parent"
```

Only `ok:true` with `reason:"PASS"` passes this gate. Exit 2 means stop using
this publication design on that destination. A mount which cannot provide
an owner-only private test directory fails the precondition; that is not
evidence that it failed any subsequent primitive. Don't relax permissions
or fall back to overwriting an existing archive to obtain a pass.

The probe owns only its new child directory and four bounded synthetic
entries. It writes one byte to each of two fixtures, flushes those files,
checks a successful link refers to the same inode, and requires a link to
an existing name to fail with the original byte still intact. It tests
exclusion using two independently opened descriptors, then flushes the child
and parent directories. It removes only the entries it created; `cleanup:false`
reports an incomplete cleanup. A terminated process can leave its test
child behind. No production data is used anywhere in this check.

## Recorded host evidence

Linux x86_64; GCC-compatible `cc`; integration fixture on tmpfs and ext4:

```text
$ make storage-test
PASS: file and directory sync, no-clobber, same inode and exclusion
PASS: absent hard links fail closed and leave no probe files
PASS: absent directory sync fails closed and leaves no probe files
PASS: occupied, non-private and symlink targets refused
```

The two unsupported-primitives cases use separately compiled fault-injection
binaries, not filesystem-specific claims. The same integration checks passed
with AddressSanitizer and UndefinedBehaviorSanitizer enabled on Linux. Exact
reproduction with GCC-compatible `cc`:

```sh
mkdir -p build
flags="-std=c11 -g -O1 -Wall -Wextra -Wpedantic -Werror -fno-omit-frame-pointer -fsanitize=address,undefined -no-pie"
cc $flags tools/storage_probe.c -o build/storage_probe_asan_normal
cc $flags -DORBISSAFE_TEST_NO_LINK tools/storage_probe.c -o build/storage_probe_asan_nolink
cc $flags -DORBISSAFE_TEST_NO_DIRSYNC tools/storage_probe.c -o build/storage_probe_asan_nodirsync
ASAN_OPTIONS=detect_leaks=0:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 \
  python3 tests/check_storage_probe.py build/storage_probe_asan_normal \
  build/storage_probe_asan_nolink build/storage_probe_asan_nodirsync
```

LeakSanitizer cannot attach in the recorded sandbox and was disabled for that
run; do not treat it as a tested gate. The host backup suite also passed all
22 tests.

## Remaining console acceptance

1. Verify permitted target SDK APIs, linkage and artifact behavior without
   inferring anything from host libc. Record SDK revision, target firmware,
   filesystem, mount behavior and artifact checksum. Use disposable storage
   only with owner approval; never use live saves as test fixtures.
2. Run equivalent storage checks on the intended target destination. Passing
   a host mount is not evidence that the PS4 driver exposes the same
   operations. Missing or unverified semantics keep the destination
   unsupported. In particular do not assume exFAT or removable-media support.
3. Separately test injected process interruption on disposable files at each
   creation/verification/publication boundary. Before and after reopening,
   each complete generation must verify, previous ones stay byte-identical,
   and unfinished generations are never treated as restore candidates.
   Successful `fsync` alone doesn't prove sudden-power-loss durability.
4. Only after target storage acceptance, exercise the read-only save
   acquisition and active-title exclusion checks with a disposable title.
   M2 is still open; no PS4, macOS, USB or actual recovery was tested here.
