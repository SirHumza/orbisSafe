# Graph Report - orbisSafe  (2026-12-03)

## Corpus Check
- 25 files · ~14,082 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 2)

## Summary
- 246 nodes · 477 edges · 11 communities (7 shown, 4 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 10 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c343cab9`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- orbissafe.py
- README.md
- BackupTest
- PROGRESS.md
- test_copy_pump.c
- test_backup.py
- CollectionTest
- steps
- Dot responsibility — fully ship orbisRPC and the three orbis tools
- InvalidBackup
- PRIOR_ART.md

## God Nodes (most connected - your core abstractions)
1. `BackupTest` - 32 edges
2. `require()` - 25 edges
3. `stage_restore()` - 17 edges
4. `CollectionTest` - 15 edges
5. `create_backup()` - 14 edges
6. `scan_once()` - 14 edges
7. `verify_zip()` - 12 edges
8. `run_command()` - 12 edges
9. `Dot responsibility — fully ship orbisRPC and the three orbis tools` - 12 edges
10. `walk_saves()` - 11 edges

## Surprising Connections (you probably didn't know these)
- `Host workflow` --references--> `diagnose()`  [INFERRED]
  README.md → src/orbissafe.py
- `main()` --calls--> `orbissafe_copy_init()`  [INFERRED]
  tests/test_copy_pump.c → src/copy_pump.c
- `run()` --calls--> `orbissafe_copy_init()`  [INFERRED]
  tests/test_copy_pump.c → src/copy_pump.c
- `main()` --calls--> `orbissafe_copy_step()`  [INFERRED]
  tests/test_copy_pump.c → src/copy_pump.c
- `run()` --calls--> `orbissafe_copy_step()`  [INFERRED]
  tests/test_copy_pump.c → src/copy_pump.c

## Import Cycles
- None detected.

## Communities (11 total, 4 thin omitted)

### Community 0 - "orbissafe.py"
Cohesion: 0.17
Nodes (33): backup_inventory(), candidates(), bounded_json(), check_binding(), collection_directory(), collection_profile(), create_backup(), diagnose() (+25 more)

### Community 1 - "README.md"
Cohesion: 0.06
Nodes (33): Back up a collection on a host, Find a generation after the scan logs are gone, Installation and use, Data and safety rules, Delivery order, Implementation evidence, orbisSafe — product plan, Product (+25 more)

### Community 3 - "PROGRESS.md"
Cohesion: 0.10
Nodes (16): M0: Verified backup and non-writing restore plan, M1: Automatic host baseline, Conventional target compile, Copy core, Host regression evidence, Linked PS4 storage probe, M2 compile-only evidence: bounded copy and storage, M2 storage acceptance probe (host only) (+8 more)

### Community 4 - "test_copy_pump.c"
Cohesion: 0.09
Nodes (11): orbissafe_copy_init(), orbissafe_copy_step(), main(), run(), clear_own_entries(), main(), make_hardlink(), new_file() (+3 more)

### Community 5 - "test_backup.py"
Cohesion: 0.16
Nodes (3): main(), run(), build()

### Community 7 - "steps"
Cohesion: 0.12
Nodes (16): runs-on, steps, strategy, jobs, host, os, name, on (+8 more)

### Community 8 - "Dot responsibility — fully ship orbisRPC and the three orbis tools"
Cohesion: 0.15
Nodes (12): Autonomy and approvals, Definition of done for this responsibility, Dot responsibility — fully ship orbisRPC and the three orbis tools, Hard platform rules (all projects), orbisMusic — full roadmap, orbisRPC — make it really good, orbisSafe — save backup roadmap, orbisStats — full roadmap (+4 more)

## Knowledge Gaps
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `diagnose()` connect `orbissafe.py` to `README.md`?**
  _High betweenness centrality (0.314) - this node is a cross-community bridge._
- **Should `README.md` be split into smaller, more focused modules?**
  _Cohesion score 0.05897435897435897 - nodes in this community are weakly interconnected._
- **Why does `Host workflow` connect `README.md` to `orbissafe.py`?**
  _High betweenness centrality (0.310) - this node is a cross-community bridge._
- **Should `BackupTest` be split into smaller, more focused modules?**
  _Cohesion score 0.10084033613445378 - nodes in this community are weakly interconnected._
- **Should `PROGRESS.md` be split into smaller, more focused modules?**
  _Cohesion score 0.09956709956709957 - nodes in this community are weakly interconnected._
- **Should `test_copy_pump.c` be split into smaller, more focused modules?**
  _Cohesion score 0.09032258064516129 - nodes in this community are weakly interconnected._
- **Should `steps` be split into smaller, more focused modules?**
  _Cohesion score 0.11764705882352941 - nodes in this community are weakly interconnected._