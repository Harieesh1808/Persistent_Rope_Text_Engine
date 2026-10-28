# Persistent Rope Text Engine

**Immutable Text Editing • Structural Sharing • AVL Balancing**

A persistent (immutable, structurally shared) **rope** for text editing with version history, benchmarked against Python `str` and a gap buffer. The aim is to find where the rope wins **and where it does not**. Every number in the "Measured results" section is copied from `bench/results.json`, which is produced by `bench/run_bench.py`.

## 1. Quick start

```bash
pip install -r requirements.txt          # rich, matplotlib, pytest
python -m pytest tests/ -q               # run the test suite
python demo.py                           # interactive demo (add --ascii on old consoles)
python bench/run_bench.py                # full benchmark up to 10M chars (several minutes)
python bench/run_bench.py --max-size 1000000 --quick    # fast smoke run
python bench/plots.py                    # regenerate the PNG figures from results.json
python bench/tables.py                   # regenerate bench/tables.md from results.json
```

Demo commands: `init <text>`, `load <file>`, `show`, `insert <i> <text>`, `delete <i> <j>`, `substr <i> <j>`, `tree [v1 [v2]]`, `undo`, `redo`, `checkout <k>`, `versions`, `diff <a> <b>`, `stats`, `demo small|big [size]|main|reset`, `stress [n]`, `race [size]`, `plots [open]`, `menu` / `repl`, `help`, `exit`. Workspaces (`main`, `small`, `big`) keep separate histories.

## 2. Architecture

```
 demo.py (REPL / menu)
        |
 VersionedDocument (rope/versioning.py)   versions[], cur, operations[]
   insert / delete / substring / undo / redo / checkout(k) / diff(a, b)
        |                         |
 Rope core (rope/core.py)    Diff engine (rope/diff.py)
 build, index, concat,       parallel prefix + suffix descent skipping `a is b`,
 split, insert, delete,      leaf-identity walk fallback, then a single hunk
 substring, stats
        |
 Immutable nodes (rope/node.py): Leaf(text) | Node(left, right, weight, length, height)

 baselines/: StringDoc, GapBufferDoc (ASCII bytearray; keep_history on/off)
 bench/:     run_bench.py -> results.json -> plots.py (PNGs) and tables.py (tables.md)
 tests/:     oracle-based randomized tests + invariant checker
```

## 3. Design decisions

| Decision | Choice | Why / trade-off |
|---|---|---|
| Representation | Pointer-based immutable binary tree | Persistence needs structural sharing; a heap-layout array would have to be copied on each edit. |
| Immutability | `__slots__` for memory **plus** a `__setattr__`/`__delattr__` guard that raises `AttributeError` | `__slots__` alone does not stop assignment; the guard does, and a test checks it. |
| Leaves | Chunks of up to `B` = 512 characters (up to `2B` after edits) | Far fewer nodes than one node per character. Costs O(B) work when an edit lands in a leaf. |
| Internal node | `weight` (left subtree length), `length`, `height` | `weight` gives O(1) navigation per level for `index`/`split`/`substring`. |
| Balancing | Join-based AVL: `concat` descends the taller tree's spine and rotates on the way back up | Height is bounded by the AVL bound on the number of leaves (see limitations). |
| Leaf merging | In `concat` only, when both inputs are leaves and the combined length is at most `B` | Reduces fragmentation locally; it is **not** a global guarantee. |
| In-leaf fast path | Insert/delete inside one leaf path-copies only the root-to-leaf spine; an emptied leaf is removed and the sibling joined | Keeps tree shape, so diffs of such edits align. |
| History | `versions` list of roots + `cur` index; editing after undo truncates the redo tail | undo/redo/checkout are pointer moves. |
| `build` | Cut the text into chunks once, then build over index ranges of the chunk list | Each character is copied once (no repeated slicing). |

## 4. Complexity: theory (derived, not measured)

`n` = document length, `B` = leaf size, `m` = output length, `L` = number of leaves.

| Operation | Rope | `str` | Gap buffer |
|---|---|---|---|
| `index(i)` | O(log n) | O(1) | O(1) |
| `build(text)` | O(n) | O(1) | O(n) |
| `insert(i, s)` (m = len(s)) | O(log n + B + m) | O(n + m) | O(n + m) worst (gap move), O(m) amortized at the gap |
| `delete(i, j)` | O(log n + B) | O(n) | O(n) worst (gap move), O(1) amortized at the gap |
| `substring` (length m) | O(log n + m) | O(m) | O(m) |
| `concat` / `split` | O(log n) / O(log n + B) | O(n) | O(n) |
| extra space per version | O(log n + B) | O(n) | O(n) with snapshots |
| `undo` / `redo` / `checkout` | O(1) | O(1) (pointer; snapshot already paid O(n)) | O(n) here (restore from snapshot) |
| `diff(a, b)` | O(log n + B) only when the tree shapes still line up (e.g. in-leaf edits); otherwise O(n/B) leaf walk; worst case O(n) | O(n) | O(n) |

Justification sketch: AVL balance gives height O(log L); `concat` walks one spine, so O(|h_a - h_b|); `split` makes one root-to-leaf descent with a `concat` per level (heights telescope) plus O(B) to cut a leaf; path copying allocates one node per level.

## 5. Measured results

All tables below are copied verbatim from `bench/tables.md`. Plots: `bench/bench_latency.png`, `bench/bench_small_docs.png`, `bench/bench_memory.png`, `bench/bench_diff.png`, `bench/bench_tuning.png`.

Fairness notes: every system replays the same seeded operation list and the final text of all systems is asserted equal. "Gap (no hist)" is the gap buffer itself; "Gap + snapshots" adds an O(n) snapshot per edit for undo/redo, so its cost mixes the structure with the snapshot copy. `str` keeps a (capped) list of versions. The gap buffer is ASCII-only (`bytearray`), so all benchmark text is ASCII. `difflib` was skipped above 100,000 characters because it is impractically slow. Memory is measured in a separate `tracemalloc` pass; `str` shows 0.00 initial structure only because its text was created before tracing started (the 10 MB text itself is not counted for `str`).

<!-- generated by bench/tables.py from results.json (2026-10-27 22:12:58, Python 3.13.7) -->
Run: Windows-11-10.0.26300-SP0, Python 3.13.7, 2026-10-27 22:12:58; 40 ops x 3 trials per cell, median; baseline history capped at 10 versions; leaf size B=512.

**Random-position edits: median latency per edit (ms)**

| Size | Rope | str | Gap (no hist) | Gap + snapshots | Fastest |
|---|---|---|---|---|---|
| 10,000 | 0.0096 | 0.0027 | 0.0023 | 0.0068 | Gap (no hist) |
| 100,000 | 0.0144 | 0.0117 | 0.0040 | 0.0212 | Gap (no hist) |
| 1,000,000 | 0.0216 | 0.8117 | 0.0477 | 1.31 | Rope |
| 10,000,000 | 0.0268 | 5.54 | 1.40 | 10.05 | Rope |

**Sequential typing: median latency per edit (ms)**

| Size | Rope | str | Gap (no hist) | Gap + snapshots | Fastest |
|---|---|---|---|---|---|
| 10,000 | 0.0126 | 0.0032 | 0.0025 | 0.0051 | Gap (no hist) |
| 100,000 | 0.0175 | 0.0151 | 0.0016 | 0.0438 | Gap (no hist) |
| 1,000,000 | 0.0228 | 0.7767 | 0.0021 | 1.01 | Gap (no hist) |
| 10,000,000 | 0.0298 | 7.14 | 0.0015 | 8.68 | Gap (no hist) |

**Mixed (80% local, 20% jumps): median latency per edit (ms)**

| Size | Rope | str | Gap (no hist) | Gap + snapshots | Fastest |
|---|---|---|---|---|---|
| 10,000 | 0.0194 | 0.0037 | 0.0015 | 0.0051 | Gap (no hist) |
| 100,000 | 0.0197 | 0.0182 | 0.0015 | 0.0384 | Gap (no hist) |
| 1,000,000 | 0.0233 | 0.8774 | 0.0031 | 0.9313 | Gap (no hist) |
| 10,000,000 | 0.0281 | 6.27 | 0.0028 | 8.98 | Gap (no hist) |

**Small documents (insert-only): median latency per edit (ms)**

| Size | Rope | str | Gap (no hist) |
|---|---|---|---|
| 500 | 0.0048 | 0.0019 | 0.0033 |
| 1,000 | 0.0117 | 0.0020 | 0.0019 |
| 2,000 | 0.0069 | 0.0026 | 0.0020 |
| 5,000 | 0.0093 | 0.0028 | 0.0019 |
| 10,000 | 0.0107 | 0.0031 | 0.0024 |
| 20,000 | 0.0116 | 0.0049 | 0.0021 |

**Rope diff time (ms) for a single edit**

| Doc size | In-leaf edit | In-leaf, before right-side skipping | Leaf-overflow insert | Multi-leaf delete | difflib |
|---|---|---|---|---|---|
| 10,000 | 0.0688 | 0.0791 | 0.1612 | 0.1227 | 9.23 |
| 100,000 | 0.0702 | 0.1621 | 0.3039 | 0.3192 | 77.02 |
| 1,000,000 | 0.0624 | 1.17 | 2.01 | 1.93 | n/a |
| 10,000,000 | 0.0792 | 12.12 | 19.58 | 20.30 | n/a |

**Rope diff time vs inserted-text size (1,000,000-char document, ms)**

| Inserted chars | 1 | 10 | 100 | 1,000 | 10,000 | 100,000 |
|---|---|---|---|---|---|---|
| Diff time | 0.0828 | 0.0790 | 0.0821 | 2.62 | 2.02 | 3.26 |

**Memory after 20 versions (tracemalloc, separate pass, MB)**

| Doc size | System | Initial structure | Extra after 20 versions |
|---|---|---|---|
| 1,000,000 | Rope (keeps all) | 1.38 | 0.037 |
| 1,000,000 | str (keeps all) | 0.00 | 19.077 |
| 1,000,000 | Gap + snapshots (keeps all) | 1.91 | 20.030 |
| 10,000,000 | Rope (keeps all) | 13.80 | 0.044 |
| 10,000,000 | str (keeps all) | 0.00 | 190.738 |
| 10,000,000 | Gap + snapshots (keeps all) | 19.07 | 200.275 |

**Leaf size sweep (1,000,000-char document)**

| B | Tree height | Nodes | Median edit latency (ms) |
|---|---|---|---|
| 64 | 15 | 31,249 | 0.0325 |
| 128 | 14 | 15,625 | 0.0293 |
| 256 | 13 | 7,813 | 0.0274 |
| 512 | 12 | 3,907 | 0.0250 |
| 1024 | 11 | 1,953 | 0.0232 |
| 2048 | 10 | 977 | 0.0258 |
| 4096 | 9 | 489 | 0.0205 |

### Benchmark figures

![Edit Latency Across Workloads](bench/bench_latency.png)

![Small-Document Crossover](bench/bench_small_docs.png)

![Memory Growth Across 20 Versions](bench/bench_memory.png)

![Diff Scaling and Inserted-Text Sensitivity](bench/bench_diff.png)

![Leaf Size B Tuning Sweep](bench/bench_tuning.png)

### What the measurements show

- **Random edits:** the rope is flat-ish (0.0096 ms at 10K to 0.0268 ms at 10M, consistent with logarithmic growth but not a proof). It beats the plain gap buffer only from about 1M characters (about 2.2x at 1M, about 52x at 10M) and beats `str` by roughly 38x at 1M and 207x at 10M. At 10K and 100K, `str` and the gap buffer are faster.
- **Sequential typing and mixed local editing:** the **gap buffer without history wins at every size** (0.0015 ms at 10M against 0.0298 ms for the rope). The rope does not win this workload.
- **With history:** compared with the snapshot-based baselines, the rope is faster from 1M characters up, and its memory per version is tiny (0.044 MB against 190.7 MB for `str` over 20 versions of a 10M document). The rope's initial structure is larger than the raw text (13.80 MB for a 10M-character document).
- **Small documents (20K characters or fewer):** `str` and the gap buffer are faster than the rope at every measured size; the rope takes about 2.4 to 5.9 times as long as `str` and 1.5 to 6.2 times as long as the gap buffer (500-character documents are the closest).
- **Diff:** for an edit that stays inside one leaf, the diff time is flat (about 0.06 to 0.08 ms from 10K to 10M). Right-side subtree skipping is what made this true; before it, the same diff took 12.12 ms at 10M. For edits that overflow a leaf or span many leaves the tree shape changes, the fast tiers do not apply, and diff time grows roughly linearly with document size (19.58 ms and 20.30 ms at 10M). Diff time also jumps once the inserted text is 1,000 characters or more.
- **Leaf size:** B=512 is a reasonable default but **not** the fastest here; in this sweep B=4096 had the lowest median latency (0.0205 ms against 0.0250 ms for B=512), and B=512 to B=4096 span only 0.0205 to 0.0258 ms.

## 6. Correctness testing

- `check_invariants` (weight, length, height, AVL balance, leaf size at most `2B`) is run on every version after every operation in the randomized tests.
- Randomized oracle tests (`tests/test_random.py`): 4 tiny leaf sizes x 8 seeds x 150 random insert / large insert / delete / large delete / undo / redo / checkout operations, comparing against a plain-string oracle that keeps its own version list; every retained version is re-checked for unchanged content after every step.
- Diff results are validated by applying the hunk to the old text; the optimized diff is compared with the unoptimized one on 300 random cases.
- Node immutability, boundary cases (empty document, index 0 and n, delete everything, undo at v0, redo with nothing to redo, out-of-range indices) and the gap-buffer baselines are covered in `tests/`.

## 7. Limitations (stated up front)

- **Leaf count is not guaranteed to be about n/B.** Leaves are merged only inside `concat`; repeated splits can leave small leaves. The AVL height bound applies to the number of leaves L (height at most about 1.44 log2 L), and tests only enforce leaf size at most `2B`. The `stats` screen in the demo estimates the bound from n/B.
- Diff is O(log n + B) only while tree shapes still line up; otherwise it is an O(n/B) leaf walk, and measured times above show it is effectively linear for leaf-overflow and multi-leaf edits.
- `diff` returns a single hunk (common prefix and suffix), not a minimal multi-hunk diff.
- Python object overhead makes the rope slower than `str` and a gap buffer on small documents and on local sequential editing.
- The gap-buffer baseline is ASCII-only; "Gap + snapshots" is deliberately a simple history scheme (full snapshot per edit) with history capped at 10 in the benchmark.
- Benchmarks come from one machine and one run; absolute times will differ elsewhere, and the 10M `difflib` comparison was skipped.
