# M3 host slice: disposable staging and mismatch diagnostics

The host slice demonstrates mechanics only; M2 and full M3 are not done.

## Staging only

`stage-restore ARCHIVE EMPTY_PRIVATE_PARENT` checks the console/user/title
labels and ZIP manifest before creating a private random child in the empty
caller-owned directory. It streams and rehashes each file from the same
archive descriptor, uses exclusive new file creation, and only publishes a
`stage-manifest.json` completion marker after verifying and syncing the files.
Its output is a relative child name, not a location of live saves. It does
not open live files or a registry for writing, apply an archive, or authenticate
a hardware identity. Only use a fresh host directory, never a save root.
If the process fails, it attempts to remove only its own new stage. After
power loss or forced termination, ignore any stage missing its complete marker
and verify the recorded hashes before use.

## Read-only synthetic diagnostic

`diagnose SOURCE METADATA [--archive ARCHIVE]` uses the same
`--console test-console --user test-user --title test-title` labels as the
backup. For a synthetic `METADATA` file:

```json
{"format":"orbissafe-registry-fixture/1","console":"test-console","user":"test-user","title":"test-title","registered":false}
```

`relationship` is one of `neither`, `files_without_registration`,
`registration_without_files`, or `both_present`. A missing or empty save
fixture has no files; inaccessible or unsafe inputs fail instead of being
reported missing. With an archive supplied, the tool checks all file hashes
and the identity before reporting `verified`, `verified_matches_files`, or
`verified_differs_from_files`. A mismatched/corrupt archive fails rather than
asserting recovery is available. The tool does not read Sony databases or
infer that a game will accept the save.

## Evidence

CPython 3.12.16 on Linux x86_64:

```text
$ make test
test_diagnose_all_registry_file_combinations_without_write ... ok
test_diagnose_rejects_malformed_and_duplicate_fixture ... ok
test_diagnose_verifies_archive_and_reports_stale_copy ... ok
test_failed_stage_removes_temporary_tree_and_preserves_backup ... ok
test_stage_refuses_nonempty_public_symlink_wrong_identity_or_corrupt ... ok
test_stage_restore_roundtrip_only_private_disposable_directory ... ok
Ran 22 tests
OK
```

Not tested: macOS, PS4 execution, a real registry, removable-media durability,
and end-to-end console recovery. No claim about native, USB, or firmware
compatibility follows from host behavior.
