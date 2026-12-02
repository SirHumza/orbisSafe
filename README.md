# orbisSafe

Automatic local save backups for PS4 is the goal. The current implementation
is a **host prototype**, not a PS4 payload: it backs up a directory of opaque
files, verifies each archived file, and plans a same-console restore without
writing it. No PS4 deployment or actual restore has been verified.

## Try it with disposable fixtures

Use CPython 3.9+ on Linux or macOS and a local filesystem supporting POSIX
locks, same-directory hard links, and directory sync. Only Linux was tested
for this milestone. No packages or credentials are required.

```sh
make test
tmp=$(mktemp -d)
mkdir "$tmp/fixture"
printf 'synthetic save\n' > "$tmp/fixture/save.dat"
python3 src/orbissafe.py backup "$tmp/fixture" "$tmp/backup.zip" \
  --console test-console --user test-user --title test-title
python3 src/orbissafe.py verify "$tmp/backup.zip"
python3 src/orbissafe.py restore-plan "$tmp/backup.zip" "$tmp/stage" \
  --console test-console --user test-user --title test-title
```

Backups contain your original save bytes. Store them in a private location.
Hashes detect corruption, not malicious replacements of both content and
manifest. Supplied console/user/title IDs are labels, not hardware
authentication. Pause the writer before backing up a real save: per-file
mutation checks do not prove an application-level consistent save.
No cloud upload, save resigning, cross-console restore, registry writes,
console access or active-game detection is included.

See [installation](INSTALL.md), [roadmap](roadmap.md) and
[verification evidence](docs/M0.md). The older secret-scanner concept is not
the scope of this project.
