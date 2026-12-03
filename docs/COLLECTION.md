# Back up a collection on a host

This is automatic backup of an explicitly selected set of local folders. It
does not discover directories or active games on the PS4. Pause the writer
or explicitly skip any title that could still be writing.

Build the offline single-file CLI and create two disposable synthetic titles:

```sh
make host-package
d=$(mktemp -d)
mkdir -p "$d/source/alice/demo-a" "$d/source/bob/demo-b" "$d/backups"
printf 'fixture one\n' > "$d/source/alice/demo-a/save.dat"
printf 'fixture two\n' > "$d/source/bob/demo-b/save.dat"
cat > "$d/collection.json" <<'JSON'
{
  "format": "orbissafe-collection/1",
  "console": "demo-console",
  "sources": [
    {"user": "alice", "title": "DEMOA", "folder": "alice/demo-a"},
    {"user": "bob", "title": "DEMOB", "folder": "bob/demo-b"}
  ]
}
JSON
./build/orbissafe.pyz scan-collection "$d/source" "$d/backups" "$d/collection.json"
```

A profile maps each console/user/title label to its source-relative folder.
The label is not device or account authentication. Profiles have at most 256
entries. The full profile is checked before any backup starts; invalid
identity, duplicate or overlapping folders, traversal, and unknown skip
labels reject the invocation without writing an archive. Given a valid
profile, one missing/unreadable/unsafe source fails only that title and
other configured titles still run. The two roots must not overlap. Keep the
profile outside mapped source folders and the backup destination private.
Profile folders use the same portable path restrictions as archive content.

Run `watch-collection` with the same arguments and `--interval 60` to
repeat. The interval (10 to 3,600 seconds) starts after each finished attempt.
The profile is read again for each cycle; use atomic replacement to change
it and stop the process before changing skip arguments. Repeat
`--skip alice:DEMOA` for any deliberately excluded titles. No watcher
sends files or deletes old generations.

Each invocation prints a JSON line with counts and one record per identity:
`created`, `unchanged`, `busy`, `skipped`, or `failed`. For successful
titles, `generation` is the basename (without `.zip`) under the backup root.
An unchanged generation is hash-verified before being reported. The command
returns 0 if all attempted titles succeeded, 75 if the lock was busy and no
title failed, or 2 for a bad profile or any title failure. The watch command
waits and retries automatically; stop with Ctrl-C. Results contain identity
labels and counts, not source paths or save bytes.

Recover individual generations using `verify` and `stage-restore` per the
[README](../README.md); keep them separate from a real save directory.
No raw console data is inspected or restored by this host CLI.

## Find a generation after the scan logs are gone

```sh
./build/orbissafe.pyz inventory "$d/backups" \
  --console demo-console --user alice --title DEMOA
```

The inventory is read-only. It scans collection-style hash-named archives,
validates every candidate on the page, and lists verified generations only
for the requested identity. Verification rereads payload bytes; use a
smaller page (for example `--limit 2`) for large archives. Candidate order is
by generation ID, not by age, and each page includes other identities in
its work budget. Pass the exact `next_after` value as `--after VALUE` to see
more until the cursor is null. A null cursor means this pass found no more
candidates, not that no archive can be added later. One-off archives at
user-chosen filenames are excluded.

An unreadable, corrupt, symlinked, or renamed candidate is listed as
`invalid`; its intended owner cannot be trusted and is not reported.
Inventory exits 2 if a page contains an invalid candidate but still prints
the page results and cursor. It never deletes or repairs any file. Stage
only a verified generation, and keep the original archive.
