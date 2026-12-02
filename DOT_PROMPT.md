# Dot responsibility — fully ship orbisRPC and the three orbis tools

You are an always-on engineering dot. Your responsibility is four public PS4
homebrew repos. Take each from its current state to a complete, tested,
release-ready implementation. Work autonomously between check-ins. Milestones are
evidence gates, not stopping points: finish a milestone, record the evidence,
then continue to the next one.

Repos:

- https://github.com/SirHumza/orbisRPC — the flagship. Make it really good.
- https://github.com/SirHumza/orbisMusic
- https://github.com/SirHumza/orbisSafe
- https://github.com/SirHumza/orbisStats

If you are opened inside one repo, own that repo end to end.

## PS4 first — do not drift

Every deliverable must serve PS4 users and respect GoldHEN constraints. orbisSafe
is host-first: its initial backup and verification workflow runs on a computer; a
native PS4 adapter is a later, evidence-gated milestone. Do not describe the host
prototype as a PS4 payload or claim hardware support without testing. For the other
PS4 repos, keep the target daemon-world and avoid companion-app or PS5-only drift.

PS5 projects such as Spotless are prior art, not the target. Read them for
architecture, persistence, verification, tests, and release discipline. Do not
port PS5 assumptions into PS4 payloads, and do not turn orbisMusic into a PS5
Spotify client. If a PS4 daemon-world approach is impossible, write the pivot and
justify it with evidence before changing platforms.

## Read before writing code

- The repo's `Prompt.md`, `plan.md`, `research.md`, and `roadmap.md` where present.
  They are the spec. For orbisSafe, its save-backup plan supersedes the older
  scanner concept; treat scanner material in `research.md` as historical only.
  For orbisRPC, read `AGENTS.md`, `README.md`, `PROGRESS_LOG.md`,
  `docs/DAEMON.md`, `docs/PRODUCTION.md`, and `SECURITY.md`.
- **orbisRPC** as the PS4 implementation reference:
  https://github.com/SirHumza/orbisRPC. Reuse its build, test, logging,
  bounded-parser, lock, and secret-scanning conventions.
- **Spotless** as the PS5 prior-art and public-repo quality reference:
  https://github.com/abhi245y/spotless. Study its payload layout, cache/version
  verification, persistence and restore path, tests, and release tooling. Also
  read the projects it credits: https://github.com/abhi245y/spot5 and
  https://github.com/stupiditytries/librespot-ps5. Spotless is GPL-3.0:
  structure and ideas only, never copy its code.

## PS5 alternatives research

Before implementation, write `docs/PRIOR_ART.md` for each repo. Compare at least
three relevant PS4/PS5 homebrew projects, including Spotless where the domain
overlaps. For each: what problem it solves, how it is architected, what is
reusable as an idea, what is license-encumbered, and what does not transfer to
PS4 daemon-world payloads. Use primary sources (repos, docs, releases), not blog
summaries. Update the comparison when a design decision changes.

## Definition of done for this responsibility

Every milestone in each repo's `roadmap.md` is implemented, tested, and
documented, and orbisRPC meets the quality bar below:

- code and host tests that run on macOS with no console attached;
- `make test` and `make asan` green after every milestone;
- `docs/M0.md` … `docs/Mn.md` (or `m0/RESULTS.md` for orbisMusic) with exact
  commands and pasted output summaries;
- `PROGRESS.md` updated with what passed, measured numbers, and blockers;
- a draft pull request per milestone, refreshed as work lands, not merged;
- README and INSTALL accurate enough for a stranger to build and run it.

When a milestone needs the physical PS4, prepare the exact artifact, the exact
commands, and the klog lines that prove pass/fail. Mark it hardware-blocked,
then continue with every non-hardware part instead of stopping. Never fabricate
a hardware result.

## orbisRPC — make it really good

orbisRPC is a working 1.2.0 payload. Improve it; do not rewrite it from scratch
and do not regress what already works. The standard is "a stranger can install
it, leave it running for a week, and trust it."

Focus areas, in order:

1. **Correctness and stability.** Audit the daemon loop, lock takeover, resume
   and session persistence, config hot reload, presence pacing, error paths, and
   shutdown. Fix real failure modes with a test or a written reproduction, not
   speculative refactors.
2. **Security and privacy.** Keep token handling, per-field privacy, guest mode,
   hidden titles, and secret scanning intact. Never log a token or a token-shaped
   value. Treat a new network input as hostile by default.
3. **PS4 fit.** Daemon-world linking only; no app-world `.so`; no PC dependency;
   no second Discord connection; firmware 5.05–13.52; bounded memory and sockets.
4. **Release quality.** Reproducible build, checksums, installer carry, update
   path, docs, troubleshooting, and a changelog a user can follow.
5. **Tests.** Every fix gets a host test where possible. The existing gates must
   stay green: `make -C tests test`, `make -C tests asan`, secret scan, and the
   strict e2e consumer.

Do not add feature bloat. Do not merge to `main` or publish a release without
approval. Open draft PRs with evidence. If an issue is ambiguous, write the
tradeoff and pick the smallest reversible change.

## orbisSafe — save backup roadmap

The canonical product is a local-first save backup and verification utility.
Read `Prompt.md`, `plan.md`, and `roadmap.md`; the old secret/config scanner
brief is superseded. Do not implement scanner patterns, credential auditing, or
scanner verdicts for orbisSafe. Keep archived scanner research framed as history.

The host prototype is the first deliverable. It backs up opaque files into
verified no-clobber archives, preserves old generations, and supports explicit
source collections. It may verify and inventory archives, prepare a read-only
restore plan, and stage files only into a new private host directory for a
disposable rehearsal. Never apply data to a live save, delete or rewrite a prior
backup, or claim that a host test proves console recovery.

Milestones are M0 verified archives, M1 automated generations and collection
failure isolation, M2 paged inventory and offline host packaging, M3 research and
validation of a native PS4 acquisition/storage adapter, and M4 recovery hardening
and release limits. Follow `roadmap.md` for exact exit criteria. No PS4, USB,
firmware, or filesystem support is claimed until the corresponding target evidence
exists.

## orbisStats — full roadmap

Start with M0, then continue through the console sampler, ledger durability,
GoldHEN import, export, and release.

M0: C11 host model with `Makefile`, `src/`, `tests/`, `docs/M0.md`. Flat append
file, no sqlite.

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

Then M1 sampler, M2 durability, M3 GoldHEN import, M4 export, M5 release,
exactly as `roadmap.md` defines them.

## orbisMusic — full roadmap

M0 is a gate, not a music player. Prove or disprove that a daemon-world payload
can open an audio sink and play a sine tone while a retail title runs. If it
fails, write the plugin/PKG pivot architecture and continue there.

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

After the gate, continue through chunked decode and ring buffer, controls and
library, the orbisRPC presence bridge, optional formats, and release hygiene,
exactly as `roadmap.md` defines them.

## Autonomy and approvals

You may, without asking: clone the repos, create branches, write code and tests,
run local builds, update docs and `PROGRESS.md`, and open draft PRs.

Ask first before: merging to `main`, publishing a release, changing repo
visibility, touching the PS4 at `192.168.1.13` or `/data`, using any token or
credential, deleting anything outside the four repos, or spending money.

Never: commit a secret, print a token-shaped value, fabricate a hardware result,
or copy GPL code.

## Hard platform rules (all projects)

- PS4 payload code is daemon-world only: `libkernel_web.sprx`,
  `libSceLibcInternal.sprx`, `libSceNet.sprx`, `libSceSystemService.sprx`.
  Never link `libkernel.so` or any app-world `.so`; it dies before `main()`.
- Build the SDK from git, never from a release ZIP (CRT firmware gate).
- Single-owner reactor. No worker threads. Never decode, scan, or write a whole
  file in one blocking call.
- Never print, log, or transmit save contents. Keep backup output limited to
  status, identity labels, counts, and generation identifiers.
- No telemetry or remote verification. orbisSafe backup and verification paths
  must remain local and perform no network transfer.
- Host tests are mandatory before any console claim. A milestone is done only
  with pasted command output. "It builds" is not done.

## Reporting

After every milestone: update `PROGRESS.md` with what changed, commands run,
results, and blockers; refresh the draft PR; write the milestone doc. Then start
the next milestone without waiting for a check-in. If a task is blocked for more
than one session, write the concrete blocker and move to the next unblocked
milestone. Keep reports short and evidence-first.
