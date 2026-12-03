# orbisSafe backup roadmap

Rule: a milestone is done when its exit criteria have reproducible evidence, not
when code exists. Keep backup and recovery operations non-destructive.

## M0 — Verified host archives

- Stream opaque save files into an archive with a bounded manifest and per-file
  SHA-256 digests.
- Reject unsafe paths, links, unsupported file types, excessive inputs, and source
  changes during collection.
- Verify archives without extraction. Bind console/user/title labels for mismatch
  checks, while documenting that labels are not authentication.
- Publish with no-clobber semantics and preserve the original if any step fails.
- Exit: synthetic round trip and negative cases pass; corrupted and truncated
  archives fail closed; restore planning proves it creates no filesystem output.

## M1 — Automatic host backups

- Add scan-once and bounded watch modes with a destination lock.
- Reuse an unchanged generation only after verifying it; create a new generation
  when content changes. Isolate per-title collection failures.
- Never delete old generations or replace a corrupt generation automatically.
- Exit: concurrency, source mutation, partial failure, skip, and preservation tests
  pass on disposable fixtures.

## M2 — Collection inventory and offline host package

- Accept an explicit, validated profile for multiple user/title source folders.
- Provide bounded read-only inventory so a user can locate and verify historical
  generations after scan output is gone.
- Produce a reproducible offline CLI package for supported host runtimes.
- Exit: package runs without the checkout or network; paged inventory verifies
  candidates, flags invalid archives, and writes nothing.

## M3 — Native adapter and storage evidence

- Investigate supported PS4 acquisition APIs and target filesystem semantics before
  implementing a native adapter. Keep the host format and verification rules shared.
- Probe publication, locking, flush, and bounded copy behavior only in a clearly
  disposable location.
- Exit: target build/import evidence plus physical-device validation for every
  claimed firmware and storage medium. If a capability is unavailable, document
  the blocker and keep host support clearly labeled.

## M4 — Recovery hardening and release

- Keep recovery rehearsal separate from applying data. Verify archives before any
  staging and re-hash bytes while staging. Only write to a new private host stage.
- Add crash/failure injection and a documented host recovery rehearsal. Do not add
  live-save overwrite, automatic pruning, cross-console restore, resigning, or
  registry mutation.
- Exit: release docs define supported host platforms, format compatibility, backup
  limitations, and the exact boundary of tested recovery.

## Out of scope

- Credential or config scanning from the superseded design.
- Cloud backup, remote verification, save resigning, and cross-console restore.
- Automatic discovery of the active game or reading a live save while it may be
  written.
- Applying an archive to a live save, deleting old backups, or repairing archives.
- Claims of PS4, USB, filesystem durability, or firmware compatibility without
  target evidence.
