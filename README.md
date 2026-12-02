# orbisSafe

Local-first save backup and verification utility for PS4 homebrew. The current
product target is a host tool that backs up opaque save files, verifies archived
bytes, and prepares disposable recovery staging. A native PS4 adapter is a later
goal and is not yet supported or hardware-verified.

**Support status:** the host workflow is the initial target; no physical PS4
validation or native adapter support is claimed.

The tool must preserve previous generations, refuse to overwrite backups, and
never apply data to a live save. Console, user, and title labels bind a backup
for accidental-mismatch checks; they do not authenticate a device or account.
Back up only while the save writer is stopped.

Use these documents as the source of truth:

- [Build brief](Prompt.md)
- [Product plan](plan.md)
- [Roadmap](roadmap.md)
- [Historical scanner research](research.md)

The scanner described in earlier drafts was superseded by the save-backup scope.
Old scanner research is retained for project history and is not an implementation
requirement.

## Safety boundary

Verification detects byte corruption; it does not prove authenticity or that a
console will accept a save. Restore planning is read-only. Any host recovery
rehearsal must write only to a newly created private staging directory. The tool
may not overwrite, delete, or repair an existing backup or live save. No cloud
upload, save resigning, cross-console restore, registry writes, or hardware
compatibility is claimed.

## License

Not chosen yet. Treat as all rights reserved until a license is added.
