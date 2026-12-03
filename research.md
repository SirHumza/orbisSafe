# Design decisions and unknowns

**Historical archive:** the notes below were written for the former credential/config
scanner concept. That concept was superseded by the save-backup product plan on
2026-12-02. They are retained as project history and must not be used as current
requirements. Current scope is defined by [Prompt.md](Prompt.md),
[plan.md](plan.md), and [roadmap.md](roadmap.md).

Status of archived notes: desk research only. Nothing here is measured on hardware.
Claims were tagged `[fact]`, `[evidence]`, `[open]` or `[risk]` for the scanner work.

## 1. The motivating evidence
- `[evidence]` orbisRPC 2.0 master plan records a read-only scan across 337
  reachable commits and 1,211 distinct first-party text blobs that found the same
  Discord-token-shaped value in eight historical blobs. It was the value of the
  JSON key `token` and also appeared in historical setup source.
- `[evidence]` The blob entered `main` September 25 and left the tree September
  26. The two inspected paths at `main`, `v1.1` and `1.0.0` did not contain it.
- `[evidence]` Whether it was live, who owned it, whether a binary embedded it,
  and whether it caused the platform disablement remain unknown.
- `[fact]` Removing a value from a current file does not invalidate copies in git
  objects, CI artifacts, caches or downloaded releases.

Historical scanner conclusion: that scanner design assumed the value could still
exist in repository history and must not re-expose matches in its output. This is
retained only to explain the prior design and does not define current product scope.

## 2. Pattern vocabulary
| Pattern | Shape | False-positive cost | Decision |
|---|---|---|---|
| Discord bot/user token | three base64url segments, first segment decodes to digits | High (many test fixtures) | Match structurally, report only segment count and offsets |
| Discord webhook URL | `discord(app).com/api/webhooks/<id>/<token>` | Low | Match, report host index only |
| Authorization header | `Authorization: Bearer <opaque>` | High | Match prefix + length only |
| PEM private key header | `-----BEGIN .* PRIVATE KEY-----` | Very low | Match |
| Generic 32+ hex/96+ base64 blob | ambiguous | Very high | Do **not** match by default; opt-in rule |

`[open]` Whether a token-shape detector should decode segment one. Decoding gives
a numeric ID, which is identifying. Recommendation: parse length and alphabet
only; do not decode, do not compare to known IDs.

## 3. Platform constraints
- `[fact]` Daemon-world payloads may link `libkernel_web.sprx`,
  `libSceLibcInternal.sprx`, `libSceNet.sprx`, `libSceSystemService.sprx`.
  Linking an app-world `.so` (notably `libkernel.so`) dies before `main()` with no
  log line.
- `[fact]` There is no demonstrated safe cancellation of a thread blocked in a PS4
  service call. The existing errno compatibility shim uses a static slot, so
  thread-local errno semantics are unproven.
- `[fact]` The orbisRPC SDK must be built from git, not the release ZIP (CRT
  firmware gate).
- `[open]` Read throughput of `/user/appmeta`, `/data` and `/user/data` from a
  daemon-world process on FW 5.05 vs 9.00 vs 13.52. Needed before committing to a
  scan-time budget.
- `[open]` Whether `sceKernelOpen` on a directory tree can be enumerated without
  app-world-only `sceKernelGetdents` equivalents in daemon world.

## 4. Storage and memory
- `[fact]` orbisRPC vendors the sqlite amalgamation and links it in tests via a
  test-only VFS shim, because stock `xFullPathname` fails silent-CANTOPEN on some
  CI runners.
- `[open]` Whether a scan index needs sqlite at all. Default: single-pass streaming
  with a fixed window, no index. Only add persistence if a resume feature is
  proven necessary.
- `[risk]` Bounded memory on a streaming matcher requires a carry-over window of
  `max_pattern_length - 1` bytes across chunk boundaries. Off-by-one here is the
  most likely correctness bug in the whole project.

## 5. Trust boundary
- `[risk]` An attacker who can write the scanned tree can plant a canary that
  makes a clean verdict look dirty (denial of usefulness) or use the finding count
  as an oracle. Findings must never be actionable-only-remotely.
- `[risk]` A privileged FTP client can copy anything on console storage. orbisSafe
  makes no confidentiality claim against console root. State that in the UI.
- `[open]` Whether verdicts should be signed with a per-install key so a report
  can be shared without being forged. Deferred until sharing exists.

## 6. Prior art checked
- orbisRPC `tests/e2e_consumer.py` with `ORBISRPC_STRICT_SECRETS=1`: repo-level CI
  gate. Precedent for a host-side check, not a console tool.
- Generic secret scanners (gitleaks, trufflehog): right pattern vocabulary, wrong
  trust model for console use (they emit snippets and support remote verification).
  Take the alphabet of patterns, reject the output format.
