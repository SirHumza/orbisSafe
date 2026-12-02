# Progress

- **M0 host archive contract:** implemented. Verified create/verify and
  non-writing restore plan using synthetic files, including all M0 negative
  cases. [Evidence](docs/M0.md).
- **Next:** M1 automatic host baseline. No PS4 tested or touched; no shipping payload
  or claimed supported firmware. Real-console restore and registry writes
  are not part of this change.

Linux: `make test` ran 12 tests successfully.
