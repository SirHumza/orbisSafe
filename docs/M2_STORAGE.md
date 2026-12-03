# M2 storage acceptance probe

The host publisher relies on exclusive file creation, same-directory hard links,
advisory exclusion, and successful directory flushes. Not all backup destinations
provide those properties. This C11/POSIX probe measures those primitives on the
actual host mount selected by the tester. It is not a console payload, firmware
compatibility gate, or crash-durability test.

## Run on a disposable directory

Build with `make storage-probe`. Create a new, empty, owner-only directory on the
selected host filesystem inside a private and disposable test area. Never point
the probe at live saves, an existing backup folder, a shared directory, or a mount
root. For example:

```sh
parent=$(mktemp -d)
build/storage_probe "$parent"
rmdir "$parent"
```

Only `ok:true` with `reason:"PASS"` passes this gate. Exit 2 means stop using
this publication design on that destination. A mount which cannot provide an
owner-only private test directory fails the precondition; that is not evidence
that it failed any subsequent primitive. Don't relax permissions or fall back to
overwriting an existing archive to obtain a pass.

The probe owns only its new child directory and four bounded synthetic entries.
It flushes two one-byte fixtures, checks hard-link identity and no-clobber behavior,
tests lock exclusion using two descriptors, flushes child/parent directories, and
removes only its own files. A terminated process can leave its test child behind.
No production data is used.

## Current host evidence

macOS Darwin 21.6.0; Apple Clang 14.0.0.29.6:

```text
$ make storage-test
PASS: file and directory sync, no-clobber, same inode and exclusion
PASS: absent hard links fail closed and leave no probe files
PASS: absent directory sync fails closed and leave no probe files
PASS: occupied, non-private and symlink targets refused
```

The unsupported-primitives cases use separately compiled fault-injection binaries.
This host result does not imply the PS4 filesystem provides equivalent behavior.

## Remaining console acceptance

1. Record SDK revision, target firmware, filesystem and artifact checksum.
2. Run equivalent checks on a disposable target directory. Missing or unverified
   semantics keep that destination unsupported; do not assume exFAT support.
3. Inject interruption at each creation/verification/publication boundary. Every
   complete generation must verify after reopening, prior generations remain
   byte-identical, and incomplete generations are never treated as candidates.
   Successful `fsync` alone does not prove sudden-power-loss durability.
4. Test acquisition and active-title exclusion only with an explicitly disposable
   save. No PS4 storage or recovery result exists yet.
