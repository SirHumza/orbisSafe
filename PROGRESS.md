# Progress

- **M0 host archive contract:** implemented. Verified create/verify and
  non-writing restore plan using synthetic files, including all M0 negative
  cases. [Evidence](docs/M0.md).
- **M1 host automation:** implemented. Scan-once and bounded watch entry
  points; generation reuse, concurrency and failure cases passed.
  [Evidence](docs/M1.md).
- **M3 host-only slice:** optional content-verified staging into a private,
  empty host destination, plus a no-write diagnostic against synthetic
  registry metadata. [Evidence](docs/M3_HOST.md). Full M3 remains open.
- **M2 host storage gate:** Linux checks passed on tmpfs and ext4 for
  no-clobber link publication, directory flush and lock exclusion.
  [Evidence and remaining acceptance checks](docs/M2_STORAGE.md).
- **M2 compile-only checks:** bounded native C copy primitive tested on host;
  the copy and storage probe compile to non-runnable x86-64 FreeBSD
  objects. [Evidence and compile commands](docs/M2_COMPILE.md).
- **Host product automation:** collection scan/watch for multiple user/title
  pairs, actionable per-title status and reproducible offline single-file CLI.
  Read-only paged inventory finds verified generations without scan logs.
  Linux integration tests cover partial failure, resume, watch and package.
  [Run it](docs/COLLECTION.md).
- **Next:** M2 console adapter and hardware validation. No PS4 tested or
  touched; no shipping payload or claimed supported firmware. Real-console
  restore and registry writes are not part of this change.

Linux: `make test` ran 31 tests successfully.
