# Progress

- **M0 host archives:** create and verify bounded archives, reject unsafe paths
  and source mutation, preserve no-clobber behavior, and bind console/user/title
  labels. Format v2 records explicit directories; the reader still accepts v1.
- **M1 automatic backups:** scan-once/watch use content-addressed generations,
  retain prior generations, and fail closed on corrupt existing archives.
- **M2 collection and inventory:** explicit multi-title profiles, per-title error
  isolation, skip controls, bounded read-only inventory, and reproducible offline
  Python package are implemented.
- **Host recovery rehearsal:** restore-plan writes nothing; stage-restore verifies
  content and preserves empty directories while writing only to a new private
  host stage. No live save is modified.
- **M2 native acquisition:** an explicit-source PS4 ELF now scans, hashes, copies,
  and readback-verifies a save directory into immutable generations. It can list
  account/title directories in an exported tree, capture one selected title, and
  repeat a listed backup with a clean signal stop. Host tests exercise the same
  native store and acquisition code. No PS4 runtime test has been completed.

## Verification

On macOS Darwin 21.6.0 with CPython 3.14.7:

```text
$ make test
Ran 43 tests
OK

$ make storage-test
PASS: file and directory sync, no-clobber, same inode and exclusion
PASS: absent hard links fail closed and leave no probe files
PASS: absent directory sync fails closed and leaves no probe files
PASS: occupied, non-private and symlink targets refused

$ make copy-test
PASS: bounded slices, short transfer, observer parity and nonblocking retry
PASS: EOF verification detects both truncation and extra input
PASS: invalid callback counts and observer failures fail closed
PASS: invalid buffer and byte limits rejected before I/O
```

A separate synthetic CLI exercise verified a 262,144-byte payload, an empty file,
empty nested directories, no-write restore planning, byte-for-byte staged recovery,
source preservation, directory-only generation changes, inventory, and packaged
CLI verification. `make -B ps4-storage-probe` linked an ELF requiring
`libkernel_sys.sprx`, `libSceLibcInternal.sprx`, and `libSceNet.sprx`. This is a
target build check only.

`make native-test` passed the native store tests and four acquisition CLI
roundtrips, including exact manifest generation IDs, file readback hashes,
empty directories, idempotent repeats, distinct generations, symlink refusal,
source/destination overlap refusal, export-tree discovery, selected-title
capture, and a signal-clean watch loop. The OpenOrbis build of
`build/orbissafe_native.elf` also linked against the same three shared libraries.
Neither ELF has been run on a console.

## Open

No console was accessed. The PS4 storage probe and native acquisition ELF were
not run on hardware. Target save path discovery, target filesystem behavior,
firmware support, and actual console recovery remain unverified. Discovery is
limited to a caller-selected export tree; the live save database is never
scanned. USB/exFAT support is not claimed.
