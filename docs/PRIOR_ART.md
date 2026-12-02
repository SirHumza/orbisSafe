# Prior art for save backup and recovery

All implementation here is original. The following projects were compared
for design ideas only; none of their code or dependencies are vendored.

| Project | User problem and architecture | Idea worth reusing | What does not carry over |
| --- | --- | --- | --- |
| [Apollo Save Tool (PS4)](https://github.com/bucanero/apollo-ps4), [usage and warnings](https://github.com/bucanero/apollo-ps4/blob/main/docs/usage.md) | Interactive OpenOrbis homebrew application with save export and separate database backup/restore. GPL-3.0-or-later per its README. | Separate file backups from database operations and make account mismatch a first-class recovery check. | Application UI, save edits/resigning and database writes aren't daemon backup interfaces. No Apollo code. |
| [PS5Save](https://github.com/heni0xyz/PS5Save/blob/main/README.md) | PS5 background payload with bounded intervals, USB snapshots and optional raw encrypted copy. [GPL-3.0](https://github.com/heni0xyz/PS5Save/blob/main/LICENSE). | Avoid reading the active title and keep independent versions, with local storage as the default. | Its PS5 mount/runtime behavior and decrypted save path do not establish PS4 compatibility. No GPL source. |
| [PS5SavesBackup](https://github.com/Sabissimo/PS5SavesBackup) | PS5Save derivative with background versions, USB/Drive backends, settings page and an undo copy on restore. Treat fork code as license-encumbered; [upstream lineage](https://github.com/heni0xyz/PS5Save) is GPL. | Explicit restore selection, verify before restore, and plan a recovery point independently of transport. | PS5 storage conventions, web server, credential workflow and in-place restoration aren't needed or validated for a PS4 daemon. No fork source. |

Spotless concerns Spotify rather than save backups, so it isn't a technical
precedent for this adapter.
