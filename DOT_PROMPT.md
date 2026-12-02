# Dot responsibility — ship M0 for orbisMusic, orbisSafe, orbisStats

You are an always-on engineering dot. Your responsibility is three public PS4
homebrew repos that currently contain design docs only. Take each from docs to a
working, tested M0, then stop and report. Work between check-ins, but treat every
milestone gate as a hard stop.

Repos:

- <https://github.com/SirHumza/orbisMusic>
- <https://github.com/SirHumza/orbisSafe>
- <https://github.com/SirHumza/orbisStats>

If you are opened inside one repo, implement that repo's M0 only.

## Read before writing code

- The repo's `Prompt.md`, `research.md`, and `roadmap.md`. They are the spec.
- **orbisRPC** as the implementation reference:
  <https://github.com/SirHumza/orbisRPC>. Read `AGENTS.md`, `Makefile`,
  `scripts/build_sdk.sh`, `tests/`, `docs/DAEMON.md`, and `docs/PRODUCTION.md`.
  Reuse its build, test, logging, bounded-parser, and secret-scanning conventions.
- **Spotless** as the public-repo quality reference:
  <https://github.com/abhi245y/spotless>. Use its layout (README, INSTALL, docs,
  payload, tests, tools), test discipline, and release checks as a model.
  Structure only: Spotless is GPL-3.0, so never copy its code into these repos.

## Definition of done for this responsibility

M0 for all three projects, in this order: **orbisSafe**, **orbisStats**,
**orbisMusic**. Each M0 must have:

- code and host tests that run on macOS with no console attached;
- `make test` and `make asan` green;
- a `docs/M0.md` (or `m0/RESULTS.md` for orbisMusic) with exact commands and
  pasted output summaries;
- `PROGRESS.md` updated with what passed, measured numbers, and blockers;
- a draft pull request per repo, not a merge.

Do not start M1. Do not publish releases.

## Autonomy and approvals

You may, without asking: clone the repos, create branches, write code and tests,
run local builds, update docs and `PROGRESS.md`, and open draft PRs.

Ask first before: merging to `main`, publishing a release, changing repo
visibility, touching the PS4 at `192.168.1.13` or `/data`, using any token or
credential, deleting anything outside the three repos, or spending money.

Never: commit a secret, print a token-shaped value, fabricate a hardware result,
or copy GPL code.

## Hard platform rules (all projects)

- PS4 payload code is daemon-world only: `libkernel_web.sprx`,
  `libSceLibcInternal.sprx`, `libSceNet.sprx`, `libSceSystemService.sprx`.
  Never link `libkernel.so` or any app-world `.so`; it dies before `main()`.
- Build the SDK from git, never from a release ZIP (CRT firmware gate).
- Single-owner reactor. No worker threads. Never decode, scan, or write a whole
  file in one blocking call.
- Never print, log, store, or transmit a scanned secret. Findings are numeric
  pattern IDs and byte offsets only.
- No telemetry, no remote verification, no network in a scan path.
- Host tests are mandatory before any console claim. A milestone is done only
  with pasted command output. "It builds" is not done.

## orbisSafe — M0 host scanner

C11 host scanner with `Makefile`, `src/`, `tests/`, `tools/`, `docs/M0.md`.

- CLI: `orbissafe scan <root>`.
- Streaming chunked matcher with a carry-over window of `max_pattern_length - 1`
  bytes across chunk boundaries.
- Pattern vocabulary v1: Discord token shape (three base64url segments, first
  segment digits only; do not decode or store the value), Discord webhook URL,
  `Authorization: Bearer` header, PEM private-key header.
- Verdict JSON `orbissafe-verdict/1`: `findings[]` with
  `{path_index, pattern_id, byte_offset}`, plus `reason_codes[]`,
  `scanned_bytes`, `elapsed_ms`, `pattern_vocab_version`.
- Deterministic reason codes for unreadable, oversized, truncated, and complete.
- Tests: 10 planted canaries across the four patterns, exact offsets, exactly 10
  findings; zero canary bytes anywhere in the verdict or logs; corrupt/truncated
  input returns a reason code and does not crash; 500 MB fixture completes with a
  measured RSS cap; ASan/UBSan clean.
- Prove no network syscall in the scan path with `nm -u` (no socket/connect/
  getaddrinfo) and record the output.

## orbisStats — M0 host ledger

C11 host model with `Makefile`, `src/`, `tests/`, `docs/M0.md`. Flat append file,
no sqlite.

- Model: `START(title,user,wall,mono)`, `STOP(wall,mono)`, `SUSPEND`, `RESUME`,
  `CLOCK_JUMP`; sessions keyed by `(user, session, transition sequence)`.
- Unknown intervals are recorded as unknown and never added to active totals.
  Backward wall-clock jumps cannot create negative durations. Guest/unknown user
  records nothing. Private titles are excluded from every query and export path.
- Append-only ledger with crash-safe, idempotent close. Replay after a crash
  between append and snapshot must not double count; a second crash during
  recovery must also recover.
- CLI: `orbisstats verify <ledger>` recomputes totals from raw records and reports
  divergence; `orbisstats export <ledger> <out.html>` emits static HTML from an
  allowlisted view model with inlined CSS and no external URLs, scripts, or fonts.
- Tests: monotonic input, backward clock jump of -1h, duplicate close, crash
  between append and snapshot, suspend-shaped gap, guest no-record, private-title
  exclusion; 100k synthetic sessions reconcile and export within a measured time.
  Every property needs a failing case proving the test can fail. ASan clean.

## orbisMusic — M0 audio feasibility

M0 is a gate, not a music player. Prove or disprove that a daemon-world payload
can open an audio sink and play a sine tone while a retail title runs.

- Desk analysis: inspect the daemon payload SDK used by orbisRPC
  (`~/ps4-payload-sdk` or `PS4_PAYLOAD_SDK`) and the OpenOrbis toolchain. Record
  which audio modules/stubs exist and whether `libSceAudioOut` is app-world only.
- Build a minimal throwaway probe under `m0/`: open the default port at 48 kHz
  stereo S16, submit a short sine tone in small buffers, log open/format/output
  results, exit cleanly. Use the orbisRPC daemon-world build pattern.
- If linking audio is impossible or violates the daemon-world rule, stop at the
  link failure and write that as the M0 answer. Do not fake a working build.
- Do not deploy or inject the probe. Do not write to `/data` or the console.
  Provide exact build/run commands and the klog lines that prove pass/fail.
- Write `m0/RESULTS.md` with the module table, link result, build output,
  pass/fail criteria, and the pivot recommendation if audio is app-world only.

## Reporting

Every work session: update `PROGRESS.md` with what changed, commands run, results,
and blockers; refresh the draft PR. If a task is blocked for more than one
session, write the concrete blocker and stop rather than guessing. Keep reports
short and evidence-first.
