# Progress

- **M0 host archive contract:** implemented. Verified create/verify and
  non-writing restore plan using synthetic files, including all M0 negative
  cases. [Evidence](docs/M0.md).
- **M1 host automation:** implemented. Scan-once and bounded watch entry
  points; generation reuse, concurrency and failure cases passed.
  [Evidence](docs/M1.md).
- **Next:** M2 console adapter. No PS4 tested or touched; no shipping payload
  or claimed supported firmware. Real-console restore and registry writes
  are not part of this change.

Linux: `make test` ran 16 tests successfully.
