# orbisSafe: automatic PS4 save backups

## Mission

Build a local-first save backup and verification utility for PS4 homebrew. Its
first usable workflow runs on a host and copies opaque save files into verified,
no-clobber archives. It should make generations easy to find and provide a safe
way to rehearse recovery without writing to a live save. A native PS4 acquisition
adapter is a later milestone, not an assumed capability.

The prior secret/config hygiene scanner brief is superseded. Do not implement
credential scanning, config auditing, token-pattern matching, or scanner verdicts
as part of orbisSafe. See [plan.md](plan.md) for the canonical product plan and
[roadmap.md](roadmap.md) for milestone gates.

## Safety and trust constraints

- Treat save data as opaque bytes. Never print, log, or transmit file contents.
- Stream files with bounded memory; constrain paths, file counts, and total size.
- Verify every archived file against a manifest before publication or recovery.
- Publish backups without replacing an existing path. Preserve old generations;
  do not prune, repair, or delete them automatically.
- Detect source mutation during a backup and fail without publishing a partial
  generation. Pause the game or other writer before collecting a real save.
- Console/user/title values are labels for mismatch checks, not authentication.
- Hashes detect accidental corruption but do not authenticate an archive.
- A restore plan must not write. Host staging may extract only into a new private
  child of a user-created empty directory. There is no live-save apply command.
- No cloud upload, save resigning, cross-console restore, or registry writes.
- Do not claim PS4, USB, filesystem durability, or firmware support without
  hardware evidence. The host prototype is not a console payload or PKG.

## Product interface

The host CLI should support:

1. A one-off backup and archive verification command.
2. Automatic generation backups for a source, with one-shot and bounded-interval
   watch modes. Unchanged content reuses a verified generation; changed content
   creates a new generation.
3. Multi-title collection backup from an explicit profile. A failed source must
   not prevent other valid titles from being attempted. Skips must be explicit.
4. Read-only inventory of prior generations and binding checks.
5. Read-only restore planning and optional verified staging for disposable host
   recovery rehearsals.

Keep output machine-readable and limited to operation status, identity labels,
counts, and generation identifiers. Do not expose local source paths or save
bytes in normal output.

## Host acceptance criteria

- Synthetic fixtures verify backup round trips, archive hashes, and the declared
  identity binding.
- Unsafe paths, links, duplicate/case-colliding paths, malformed manifests,
  truncated archives, hash mismatches, and source mutation fail closed.
- Existing archives remain byte-for-byte unchanged after conflicts or failures.
- Collection tests prove isolation between per-title failures and correct skip
  behavior. Inventory is read-only, bounded, and detects invalid generations.
- Restore planning creates nothing. Staging requires a private empty host parent,
  re-verifies bytes, and never opens a live save path for writing.
- Host packaging is reproducible and works offline on a supported Python runtime.
- Run and report the exact host test and native probe commands for each milestone;
  distinguish host evidence from any console evidence.

## Definition of done

A milestone is done only when its acceptance checks have exact command output and
its remaining hardware limits are stated. Compilation alone does not establish a
usable backup or a safe recovery path. Never imply that a host fixture proves a
real-console restore.
