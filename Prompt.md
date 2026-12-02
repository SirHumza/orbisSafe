# orbisSafe — build brief

## Mission
A local-first security and privacy hygiene tool for jailbroken PS4 homebrew. It
answers one question for a user: *did any credential-shaped material, unsafe
config, or unknown-user state leak into what my console runs or publishes?*

Every answer is produced on-console, as booleans and reason codes. No scanned
value is ever printed, transmitted, or logged in recoverable form.

## Non-goals
- Not a password manager and not a vault. It never stores secrets, only verdicts.
- Not an antivirus and not a memory dumper. No process injection.
- Not a credential validator. It never attempts to authenticate anything it finds.
- Not a network scanner. No probing, no looking up hashes online.

## Why this exists
orbisRPC 2.0's incident evidence records a Discord-token-shaped blob that lived
in git history for a day and may have reached release binaries. The lesson is
transferable: homebrew authors routinely ship config files containing tokens,
webhook URLs and pairing material. orbisSafe is the reusable check.

## Constraints (non-negotiable)
- Payload links daemon-world `.sprx` only: `libkernel_web`, `libSceLibcInternal`,
  `libSceNet`, `libSceSystemService`. Never `libkernel.so` or any app-world `.so`.
- SDK built from git (`OpenOrbis`, CRT firmware gate), never the release ZIP.
- Single-owner reactor. No worker threads: there is no demonstrated safe thread
  cancellation for blocked PS4 services, and the errno shim uses a static slot.
- Whole-config validation before activation. Privacy tightening applies
  immediately; a malformed unrelated field keeps the previous valid revision.
- Unknown console user defaults to a strict guest profile that records nothing.
- Diagnostics are numeric reason codes plus build/stage/duration. No strings,
  paths, URLs or user IDs.

## Deliverables
1. `scan` stage: bounded byte scan of a file set, matching a fixed pattern
   vocabulary (Discord token shape, webhook URL shape, bearer header, private-key
   header). Emits `{path_index, pattern_id, byte_offset}` only — never the bytes.
2. `audit` stage: config revision audit for orbisRPC-style JSON — unknown keys,
   permissive defaults, absent privacy fields, stale pairing material.
3. `verdict` output: one JSON document on stdout / `orbissafe.json` on disk with
   `findings[]`, `reason_codes[]`, `scanned_bytes`, `elapsed_ms`.
4. Host test suite that runs without hardware, with synthetic canaries.

## Acceptance criteria
- A tree containing 10 planted synthetic canaries yields exactly 10 findings at
  the correct offsets, and zero canary bytes appear in any output artifact.
- Scanning a 500 MB fixture completes with bounded RSS (cap measured, not assumed).
- Corrupt/oversized/truncated input produces a reason code, never a crash.
- `make -C tests test`, `make -C tests asan`, and the secret-leak self-check pass.
- No network syscall is reachable from the scan path (proved by link map, not by
  code review).

## Definition of done
Commands run, output pasted, findings reproducible on a second machine. A feature
is not done because it compiles; it is done when the test output is in the log.
