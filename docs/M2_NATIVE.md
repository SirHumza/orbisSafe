# M2 native acquisition

## Scope

`build/orbissafe_native.elf` performs a backup from one explicitly supplied
save directory. It can also list account/title directories under a
caller-selected export root and back up one selected title there. It does not
inspect the live save database, discover the active title, query system
identity, suspend a game, or restore data. The labels are caller supplied and
bind the generation manifest; they do not authenticate the console.

The native directory format is:

```text
DESTINATION/<manifest-sha256>/
  COMPLETE
  manifest.json
  files/<original relative paths>
```

The compact manifest uses `orbissafe-backup/2`, lists sorted directories and
files, and records each file's size and SHA-256. The generation name is the
SHA-256 of the UTF-8 manifest bytes. `COMPLETE` is a zero-byte marker created
last after file, directory, and manifest synchronization. A repeat with the
same manifest verifies and reuses the existing generation. New content creates
another generation without replacing the old one. Incomplete generations are
not considered successful backups.

Acquisition walks without following symlinks, rejects non-regular files and
unsupported path names, enforces 10,000 total files/directories and 16 GiB, and
checks the source tree and file metadata before, during, and after copying. It
hashes source bytes, checks the copied bytes against those hashes, reads files
and directories back before commit, then relies on the store to flush and mark
the generation complete. Source and destination trees may not overlap.

## Build and host exercise

With OpenOrbis installed and its LLVM tools on PATH:

```sh
make ps4-native-backup PS4_PAYLOAD_SDK=/path/to/ps4-payload-sdk
```

This produces `build/orbissafe_native.elf`. A linked ELF proves compiler and
linker compatibility only. It does not prove that the target process has access
to the requested source path, that the selected destination supports the
required operations, or that successful flushes survive power loss.

A host build exercises the same acquisition and storage code on disposable
fixtures:

```sh
make native-test
```

The CLI invocations are:

```text
orbissafe_native.elf SOURCE_DIR DESTINATION CONSOLE_ID USER_ID TITLE_ID
orbissafe_native.elf discover EXPORT_ROOT
orbissafe_native.elf capture-export EXPORT_ROOT ACCOUNT_ID TITLE_ID DESTINATION CONSOLE_ID
orbissafe_native.elf watch SOURCE_DIR DESTINATION CONSOLE_ID USER_ID TITLE_ID INTERVAL_SECONDS
```

`discover` only reads directory names (8- or 16-hex account IDs and
`AAAA00000`-shaped title IDs) under the export root and never follows symlinks.
`capture-export` opens only the named account/title directories below that root.
`watch` repeats a listed-directory backup at 1-3600 second intervals and stops
cleanly on SIGINT/SIGTERM. `SOURCE_DIR` must be a selected/exported directory.
`DESTINATION` must already exist as an owner-only private directory. The
operation never modifies its source. It refuses to overwrite a generation.
USB/exFAT support and PS4 runtime support remain unverified until the build is
exercised on hardware against a disposable save and destination.
