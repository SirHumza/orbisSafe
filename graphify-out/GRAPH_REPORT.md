# Graph Report - orbisSafe  (2026-12-03)

## Corpus Check
- 34 files · ~22,274 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 2)

## Summary
- 354 nodes · 793 edges · 16 communities (11 shown, 5 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 35 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `6fc958d3`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- orbissafe.py
- README.md
- BackupTest
- M2 compile-only evidence: bounded copy and storage
- test_copy_pump.c
- test_backup.py
- CollectionTest
- steps
- Dot responsibility — fully ship orbisRPC and the three orbis tools
- store.c
- PRIOR_ART.md
- acquire.c
- Host-only recovery staging and diagnostics
- Progress
- M1.md
- NativeImportTest

## God Nodes (most connected - your core abstractions)
1. `BackupTest` - 32 edges
2. `require()` - 30 edges
3. `acquire()` - 23 edges
4. `stage_restore()` - 17 edges
5. `create_backup()` - 15 edges
6. `CollectionTest` - 15 edges
7. `scan_once()` - 14 edges
8. `file_path()` - 13 edges
9. `import_generation()` - 13 edges
10. `run_command()` - 13 edges

## Surprising Connections (you probably didn't know these)
- `Host workflow` --references--> `diagnose()`  [INFERRED]
  README.md → src/orbissafe.py
- `main()` --calls--> `native_store_begin()`  [INFERRED]
  tests/test_native_store.c → native/store.c
- `main()` --calls--> `native_store_mkdir()`  [INFERRED]
  tests/test_native_store.c → native/store.c
- `main()` --calls--> `native_store_open_new_file()`  [INFERRED]
  tests/test_native_store.c → native/store.c
- `main()` --calls--> `native_store_write_manifest()`  [INFERRED]
  tests/test_native_store.c → native/store.c

## Import Cycles
- None detected.

## Communities (16 total, 5 thin omitted)

### Community 0 - "orbissafe.py"
Cohesion: 0.13
Nodes (42): backup_inventory(), candidates(), bounded_json(), check_binding(), collection_directory(), collection_profile(), _copy_generation_files(), create_backup() (+34 more)

### Community 1 - "README.md"
Cohesion: 0.05
Nodes (38): Back up a collection on a host, Find a generation after the scan logs are gone, M0: Verified backup and non-writing restore plan, Build and host exercise, M2 native acquisition, Scope, Installation and use, Data and safety rules (+30 more)

### Community 3 - "M2 compile-only evidence: bounded copy and storage"
Cohesion: 0.18
Nodes (9): Conventional target compile, Copy core, Host regression evidence, Linked PS4 storage probe, M2 compile-only evidence: bounded copy and storage, Current host evidence, M2 storage acceptance probe, Remaining console acceptance (+1 more)

### Community 4 - "test_copy_pump.c"
Cohesion: 0.11
Nodes (11): orbissafe_copy_init(), orbissafe_copy_step(), main(), run(), clear_own_entries(), main(), make_hardlink(), new_file() (+3 more)

### Community 5 - "test_backup.py"
Cohesion: 0.13
Nodes (3): main(), run(), NativeAcquireTest

### Community 7 - "steps"
Cohesion: 0.12
Nodes (16): runs-on, steps, strategy, jobs, host, os, name, on (+8 more)

### Community 8 - "Dot responsibility — fully ship orbisRPC and the three orbis tools"
Cohesion: 0.15
Nodes (12): Autonomy and approvals, Definition of done for this responsibility, Dot responsibility — fully ship orbisRPC and the three orbis tools, Hard platform rules (all projects), orbisMusic — full roadmap, orbisRPC — make it really good, orbisSafe — save backup roadmap, orbisStats — full roadmap (+4 more)

### Community 9 - "store.c"
Cohesion: 0.17
Nodes (21): ascii_equal_fold(), check_name_free(), fail(), find_component(), native_store_abort(), native_store_begin(), native_store_commit(), native_store_mkdir() (+13 more)

### Community 11 - "acquire.c"
Cohesion: 0.10
Nodes (34): acquire(), append(), buffer_reserve(), copy_file(), fail(), file_add(), hash_source_file(), hex_digest() (+26 more)

### Community 12 - "Host-only recovery staging and diagnostics"
Cohesion: 0.33
Nodes (5): Evidence, Host-only recovery staging and diagnostics, Native generation import, Staging only, Synthetic diagnostic

### Community 13 - "Progress"
Cohesion: 0.50
Nodes (3): Open, Progress, Verification

## Knowledge Gaps
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `diagnose()` connect `orbissafe.py` to `README.md`?**
  _High betweenness centrality (0.234) - this node is a cross-community bridge._
- **Are the 8 inferred relationships involving `acquire()` (e.g. with `sha256_final()` and `sha256_init()`) actually correct?**
  _`acquire()` has 8 INFERRED edges - model-reasoned connections that need verification._
- **Should `orbissafe.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13389830508474576 - nodes in this community are weakly interconnected._
- **Why does `Host workflow` connect `README.md` to `orbissafe.py`?**
  _High betweenness centrality (0.231) - this node is a cross-community bridge._
- **Should `README.md` be split into smaller, more focused modules?**
  _Cohesion score 0.04995374653098982 - nodes in this community are weakly interconnected._
- **Should `BackupTest` be split into smaller, more focused modules?**
  _Cohesion score 0.10084033613445378 - nodes in this community are weakly interconnected._
- **Should `test_copy_pump.c` be split into smaller, more focused modules?**
  _Cohesion score 0.10541310541310542 - nodes in this community are weakly interconnected._