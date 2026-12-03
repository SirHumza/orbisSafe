# Host-only recovery staging and diagnostics

This host slice is not a PS4 restore. M3 native acquisition and physical console
recovery remain unverified.

## Staging only

`stage-restore ARCHIVE EMPTY_PRIVATE_PARENT` checks the console/user/title labels
and archive manifest before creating a private random child in the empty
caller-owned directory. It streams and rehashes each file from the same archive
descriptor, creates manifest-listed directories (including empty ones), and
publishes `stage-manifest.json` only after files and directories are synced. It
does not open live files or a registry for writing, apply an archive, or
authenticate a hardware identity. Use a fresh host directory, never a save root.

## Native generation import

`import-generation GENERATION_DIR NEW_ARCHIVE` accepts only a complete native
generation whose 64-character directory name matches its canonical manifest
hash. It pins the generation and `files/` directories, rejects links and extra
or missing entries, checks file hashes and metadata stability, and asks the
verified archive writer to compare the resulting manifest before publishing a
new archive without overwriting an existing path. The native generation is
read-only throughout. Verify the archive and use `stage-restore` for a host-only
recovery rehearsal; this does not apply data to a live save.

## Synthetic diagnostic

`diagnose SOURCE METADATA [--archive ARCHIVE]` reads only a bounded synthetic
registry JSON fixture. It reports whether the fixture says a title is registered,
whether files exist, and whether an optional verified archive matches the
current file and directory tree. It does not read Sony databases or predict game
compatibility.

## Evidence

On macOS Darwin 21.6.0 with CPython 3.14.7:

```text
$ make test
Ran 35 tests
OK
```

The suite includes staged byte-for-byte round trips, empty directory preservation,
wrong identity, symlink/public/nonempty targets, corrupt archives, and cleanup after
injected I/O failure. No PS4, removable-media durability, actual registry, or
console recovery was tested.
