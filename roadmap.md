# orbisSafe backup roadmap

The user-facing goal is unattended PS4 save backup. Host tests establish
format and scheduling behavior; they never substitute for hardware evidence.

- **M0: Host archive contract.** Create a per-title opaque archive, verify
  paths, sizes and hashes, publish only after validation, and plan restoration
  without writes. Exit: passing round-trip, corruption, unsafe-path, wrong
  binding, mutation and no-clobber tests.
- **M1: Automatic host baseline.** Run a repeatable, bounded-interval scan,
  reuse matching verified generations, never overlap scans, and preserve
  previous generations on failure. Exit: tests of unchanged, changed, busy,
  corrupt destination and failed generation. No automatic retention yet.
- **M2: PS4 backup adapter.** Validate legal SDK availability and target
  platform linkage, identify allowed read-only acquisition APIs, design
  bounded single-owner scheduling, and test active-title skipping. Exit:
  an approved test using a disposable save on real hardware, including an
  interruption and a recovered, verified generation; record the exact
  tested firmware and install procedure.
- **M3: Staged restore and diagnostics.** First build a host-only staging
  tool, then prove a disposable same-console/account/title save can be
  restored and loaded. Read-only registry mismatch evidence is distinct
  from repair. Never automatically replace a live save or database.
- **M4: Release hardening.** Verify supported destination filesystems and
  lifecycle behavior, measure resource use across representative saves,
  exercise interruption and low storage, document recovery and retention,
  and publish a tested firmware matrix. Keep unexplored firmware explicit.
