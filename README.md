# orbisSafe

Automatic local save backups for PS4 is the goal. The current implementation
is a **host prototype**, not a PS4 payload: it backs up a directory of opaque
files, verifies each archived file, and previews or stages a same-console
restore without writing live saves. No PS4 deployment or actual restore has been verified.

## Try it with disposable fixtures

Use CPython 3.9+ on Linux or macOS and a local filesystem supporting POSIX
locks, same-directory hard links, and directory sync. Only Linux was tested
for this milestone. No packages or credentials are required.

```sh
make test
tmp=$(mktemp -d)
mkdir "$tmp/fixture" "$tmp/snapshots"
printf 'synthetic save\n' > "$tmp/fixture/save.dat"
python3 src/orbissafe.py scan-once "$tmp/fixture" "$tmp/snapshots" \
  --console test-console --user test-user --title test-title
python3 src/orbissafe.py verify "$tmp"/snapshots/*.zip
python3 src/orbissafe.py restore-plan "$tmp"/snapshots/*.zip "$tmp/stage" \
  --console test-console --user test-user --title test-title
```

Run `watch SOURCE DEST --console ID --user ID --title ID --interval 60` with
the same CLI to scan repeatedly on the host. It waits between finished attempts,
doesn't overlap scans sharing a destination, and reports `created`,
`unchanged`, or `busy`. A changed snapshot adds a generation; an unchanged
snapshot verifies and reuses the existing one. It does not silently replace a
corrupt existing generation or delete old ones. `backup SOURCE ARCHIVE` with
the same IDs instead makes a one-off archive at a new path.

For a host-only recovery rehearsal, create a new empty directory owned by
you (`mkdir -m 700 "$tmp/recovery"`) and run:

```sh
python3 src/orbissafe.py stage-restore "$tmp"/snapshots/*.zip "$tmp/recovery" \
  --console test-console --user test-user --title test-title
```

This writes into a newly generated private child and never applies the result
to a live save. The `diagnose` command compares a synthetic registry fixture
against local files and an optional verified archive; see the fixture and
output fields in [M3 host evidence](docs/M3_HOST.md).

Backups contain your original save bytes. Store them in a private location.
Hashes detect corruption, not malicious replacements of both content and
manifest. Supplied console/user/title IDs are labels, not hardware
authentication. Pause the writer before backing up a real save: per-file
mutation checks do not prove an application-level consistent save.
No cloud upload, save resigning, cross-console restore, registry writes,
console access or active-game detection is included.

See [installation](INSTALL.md), [roadmap](roadmap.md) and
[verification evidence](docs/M0.md). A [host storage probe](docs/M2_STORAGE.md)
checks the filesystem primitives required for atomic publishing. The older
secret-scanner concept is not
the scope of this project.

## Automatic backups for a collection

Build the portable offline CLI with `make host-package`, then use
`./build/orbissafe.pyz` (or `python3 build/orbissafe.pyz`). It is one executable
file for hosts with Python, not a PlayStation package. No pip or network is
needed. See [collection setup](docs/COLLECTION.md) to back up multiple
user/title folders, skip a selected title, inspect outcomes, and rehearse
recovery from an individual generation.
