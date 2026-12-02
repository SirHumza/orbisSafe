# Design decisions and unknowns

- A generation belongs to exactly one console/user/title namespace. Use
  SHA-256 per payload file and a content-addressed manifest to reuse a
  verified generation; don't treat timestamps as content proof.
- Archives hold opaque file bytes. A restore plan checks supplied identity
  labels, but real console identity and a verified same-console round trip
  are separate gates.
- Host checks detect observable concurrent file mutations, not coherent
  application transactions. The console design must skip an active title
  and prove its file-set/metadata checks using disposable saves.
- Registry mismatch diagnostics should distinguish "files still present",
  "verified archive available", and "unknown". No automatic repair.
- The host verifier uses atomic no-clobber publication on a local POSIX
  filesystem. USB filesystem semantics, removable-media sync, and console
  shutdown handling need independent validation before making durability
  claims.
- See [prior art](docs/PRIOR_ART.md) for externally documented approaches.
