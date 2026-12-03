# orbisSafe — product plan

## Product

A local-first save backup utility for PS4 homebrew. The host prototype stores
opaque save files in verified archives, keeps historical generations, and helps
users find and rehearse recovery from them. Native PS4 acquisition is a future
milestone gated on API, storage, and hardware evidence.

This plan replaces the former credential/config scanner concept. The scanner
research remains in [research.md](research.md) as historical context only.

## User workflow

1. Stop the title or other process that can write the save.
2. Select a source folder, a private destination outside that source, and
   console/user/title labels. For a collection, provide an explicit profile.
3. Create a one-off archive or let scan/watch create and preserve generations.
4. Verify an archive or use read-only inventory to locate a generation.
5. For a disposable host rehearsal, stage verified files into a new private
   directory. Treat this as extracted data, not a console restore.

## Data and safety rules

- Save files are opaque payloads; the tool reports status, counts, labels, and
  generation IDs, not values or source paths.
- A manifest records relative paths, sizes, hashes, format version, and identity
  labels. Verification checks archive structure and every payload hash.
- Limits, path validation, non-following opens, source-mutation checks, and
  bounded streaming protect the host workflow from malformed input and races.
- Publication is no-clobber. Existing generations are immutable to the tool; it
  never deletes, repairs, or overwrites them.
- Identity labels only catch accidental mismatches. Hashes provide integrity, not
  authenticity or hardware identity.
- Restore planning is read-only. Staging is optional, host-only, and limited to a
  freshly created private child under a user-created empty parent. There is no
  command that applies an archive to a live save.
- No cloud transfer, save resigning, cross-console restore, registry writes, or
  active-game detection. Real saves should be collected only after the writer is
  paused.

## Delivery order

- **M0:** verified host archive format and no-write restore plan.
- **M1:** automatic generation backup, watch mode, and per-title failure isolation.
- **M2:** collection profiles, read-only paged inventory, and offline package.
- **M3:** investigate and validate a native PS4 acquisition/storage adapter.
- **M4:** harden host staging rehearsal and document release limits.

Milestone details and evidence gates live in [roadmap.md](roadmap.md). Host tests,
compile checks, and synthetic probes must be labeled as such. Console support is
claimed only after physical validation on the stated firmware and storage setup.

## Implementation evidence

The host CLI creates immutable generations and restores into a private staging
directory. A real CLI round trip preserved 512,000 bytes. Format v2 also
preserves empty directories. Changing only a directory produced one new
generation, and both generations restored independently. The current reader
also restored file content from a v1 archive created by the earlier CLI.
The host suite passed 35 tests on macOS.

The PS4 storage probe links with `make ps4-storage-probe` and
`libkernel_sys.sprx`. See [the build instructions](docs/M2_COMPILE.md).
Physical storage semantics, native acquisition, and console recovery remain
open. For the first console recovery check, use a disposable save and a
separate verified backup. Record the firmware, destination filesystem,
recovered file hashes, and whether the game can load the recovered save.
A host staging check cannot establish the last condition.
