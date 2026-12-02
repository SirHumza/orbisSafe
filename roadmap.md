# orbisSafe — roadmap

Rule: a milestone is done when its exit criteria are met with pasted output, not
when the code exists. If a milestone slips, cut scope, not evidence.

## M0 — Host-side scanner core (no console)
- Streaming chunked matcher with carry-over window; pattern vocabulary v1
  (Discord token shape, webhook URL, bearer header, PEM header).
- Output schema `orbissafe-verdict/1`: `findings[]`, `reason_codes[]`,
  `scanned_bytes`, `elapsed_ms`, `pattern_vocab_version`.
- Synthetic fixtures with planted canaries and a self-check that greps the output
  for canary bytes and fails if any are present.
- Exit: canaries 10/10 at correct offsets, zero canary bytes in output, ASan clean,
  RSS bounded on a 500 MB fixture.

## M1 — Config audit
- Audit orbisRPC-style `config.json`: unknown keys, absent privacy fields,
  permissive defaults, stale pairing material, placeholder tokens
  (`SET_ME`, `PUT_TOKEN_HERE`).
- Revision comparison: report what a candidate config loosens versus current.
- Exit: audit of the shipped `installer/assets/config.json` produces a documented,
  reproducible verdict; loosening diff detected on 3 hand-built cases.

## M2 — Console payload
- Daemon-world ELF built from git SDK; reads a caller-supplied path set, runs the
  same matcher, writes `orbissafe.json`.
- No network calls in the scan path; link map inspection recorded as evidence.
- Exit: runs on the FW 9.00 test console (192.168.1.13) via GoldHEN, produces the
  same verdict as host for the same tree, no crash on truncated input, klog clean.

## M3 — Reporting and UI
- Local HTML report rendered from the verdict only (no raw files, no paths beyond
  a user-chosen root label).
- "Explain a finding" maps each pattern ID to one sentence and one action.
- Exit: report renders offline, contains zero canary bytes, works on the console
  browser and on a desktop browser.

## M4 — Hardening and release
- Fuzz the matcher (libFuzzer, 24 CPU-hours minimum) against the carry-over window.
- Cross-firmware run: 5.05, 9.00, 13.52 if hardware is reachable; otherwise state
  exactly which firmware was and was not exercised.
- Exit: no crashes in fuzz corpus, documented firmware matrix, install/uninstall
  leaves no residue, README states the root-access caveat plainly.

## Deliberately not scheduled
- Remote verification of any matched value. Never.
- Signing verdicts. Deferred until sharing exists.
- A generic high-entropy blob detector. Too many false positives at first release;
  opt-in rule only after M4.

## Dependencies on other projects
- Pattern vocabulary should stay identical to orbisRPC's `ORBISRPC_STRICT_SECRETS`
  gate so one fixture set serves both. Divergence is a maintenance cost.
