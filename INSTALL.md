# Installation and use

Clone the project on a host and run `make test` with CPython 3.9+.
The suite was exercised on macOS Darwin 21.6.0 and is configured for Linux and
macOS CI. No installation step beyond cloning is needed. Use a user-owned backup
directory on a local filesystem that supports hard links, flock, and
directory fsync; don't put it inside the save source. Keep sufficient free
space for a new generation and leave the destination private. A synthetic
end-to-end example is in the [README](README.md).

There is no supported PS4 installation yet. Do not copy this host tool to a
console or point its restore plan at a live save directory. A restore plan is
an integrity/identity check against a missing staging destination; it doesn't
extract anything or modify a registry. Treat every untrusted archive as
unauthenticated even when verification passes.

An OpenOrbis native acquisition ELF can be built with
`make ps4-native-backup PS4_PAYLOAD_SDK=/path/to/ps4-payload-sdk`. It requires an
explicitly selected source directory and an existing owner-only destination.
The build is not a hardware validation or supported PS4 installation; see
[native acquisition limits](docs/M2_NATIVE.md) before considering any console
use. No firmware or USB/exFAT support is claimed.

For disposable recovery rehearsal only, use `stage-restore` per the README.
It requires an existing empty owner-only parent and never overwrites files.
Ignore any child without a complete `stage-manifest.json`; staging does not
restore a save to a PS4.

For a portable single-file host CLI, run `make host-package`. Copy the
resulting `build/orbissafe.pyz` to a host with Python 3.9+ and run
`python3 orbissafe.pyz --help`. The package does not need the checkout or
internet afterward. Build and runtime have been exercised on macOS; console operation remains
unverified. For multi-title automation, follow
[collection setup](docs/COLLECTION.md).
