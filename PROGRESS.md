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

## Verification

On macOS Darwin 21.6.0 with CPython 3.14.7:

```text
$ make test
Ran 35 tests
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

## Open

No console was accessed. The PS4 storage probe was not run on hardware. Native
source acquisition, target filesystem behavior, firmware support, and actual
console recovery remain unverified. USB/exFAT support is not claimed.
