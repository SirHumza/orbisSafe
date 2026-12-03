# orbisSafe

Local-first save backup and verification utility for PS4 homebrew. Host tooling
archives opaque save files, and a native acquisition ELF copies an explicitly
selected save directory into immutable, content-addressed generations. The ELF
links against the OpenOrbis SDK; runtime behavior on a PS4 remains unverified.

The tool preserves backup generations, refuses to overwrite an existing archive,
and never applies data to a live save. Console, user, and title labels catch
accidental mismatches; they do not authenticate a device or account. Stop the
save writer before collecting real data.

## Host workflow

Use CPython 3.9+ on Linux or macOS. The host suite has been exercised on macOS
Darwin 21.6.0 with CPython 3.14.7; Linux is covered by the CI workflow. Run the
synthetic test suite with `make test`. No packages, credentials, or network access
are required.

For a disposable fixture, create and verify a one-off backup, then rehearse
extraction into a new private host directory:

```sh
tmp=$(mktemp -d)
mkdir "$tmp/source" "$tmp/backups"
printf 'synthetic save\n' > "$tmp/source/save.dat"
python3 src/orbissafe.py backup "$tmp/source" "$tmp/backups/demo.zip" \
  --console test-console --user test-user --title test-title
python3 src/orbissafe.py verify "$tmp/backups/demo.zip"
python3 src/orbissafe.py restore-plan "$tmp/backups/demo.zip" "$tmp/not-created" \
  --console test-console --user test-user --title test-title
mkdir -m 700 "$tmp/recovery"
python3 src/orbissafe.py stage-restore "$tmp/backups/demo.zip" "$tmp/recovery" \
  --console test-console --user test-user --title test-title
```

`restore-plan` writes nothing. `stage-restore` creates a new private child under
the supplied empty directory; it does not restore to a console or live save.
Keep the archive and stage separate from any real save path.

`scan-once SOURCE DEST --console ID --user ID --title ID` creates or reuses a
content-addressed generation. `watch` repeats scans serially with an interval of
10–3,600 seconds. Both preserve older generations and fail closed on a corrupt
existing generation. `backup` creates a one-off archive at a new path.

For multiple titles, use an explicit JSON collection profile with
`scan-collection` or `watch-collection`; see [collection setup](docs/COLLECTION.md).
`inventory` pages through hash-named generations, verifies each candidate, and
never writes or deletes. The optional `diagnose` command accepts synthetic
registry metadata only; it does not inspect a PS4 database.

`import-generation GENERATION_DIR NEW_ARCHIVE` imports a completed native
generation into the host ZIP format. It requires the directory name to match
the canonical manifest hash, rechecks every file and directory through pinned
descriptors, and preserves both the native generation and any existing archive.
The resulting archive can be checked with `verify` and rehearsed with
`stage-restore`.

## Native acquisition build

Build `build/orbissafe_native.elf` with `make ps4-native-backup
PS4_PAYLOAD_SDK=/path/to/ps4-payload-sdk`. This mode accepts one explicit source
directory, an existing private destination directory, and console/user/title
labels. It preserves empty directories, rejects links and unsupported entries,
checks for source changes, hashes copied files, verifies readback, and retains
prior generations. The usage, storage layout, and test evidence are in
[native acquisition notes](docs/M2_NATIVE.md).

Three bounded helpers support an already-exported tree: `discover EXPORT_ROOT`
lists `ACCOUNT_ID`/`TITLE_ID` directories without following symlinks,
`capture-export EXPORT_ROOT ACCOUNT_ID TITLE_ID DESTINATION CONSOLE_ID` backs up
one selected title, and `watch SOURCE_DIR DESTINATION CONSOLE_ID USER_ID TITLE_ID
INTERVAL_SECONDS` repeats the listed backup until SIGINT or SIGTERM. None of
them inspects the live save database or discovers the active title. Do not run
any of them against a live save until the target process access, filesystem
semantics, and save quiescence have been validated on hardware.

## Safety boundary

Archives contain original save bytes. Store them in a private location. Hashes
detect accidental corruption, not malicious replacements of both data and
manifest. Labels are not hardware authentication. Per-file mutation checks do not
prove a title-level consistent snapshot, so pause the writer first. There is no
cloud upload, save resigning, cross-console restore, registry write, active-game
detection, or live-save apply command.

The old secret-scanner concept is superseded; its notes in
[research.md](research.md) are historical only. Current scope is defined by
[Prompt.md](Prompt.md), the [product plan](plan.md), and [roadmap.md](roadmap.md).
See [installation and platform limits](INSTALL.md) and the evidence in
[docs/](docs/M0.md).

## License

Not chosen yet. Treat as all rights reserved until a license is added.
