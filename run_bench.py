"""Benchmark harness: persistent Rope vs Python str vs Gap Buffer.

Everything written to bench/results.json comes straight from this script.
Nothing is edited by hand.

Systems compared (identical interface, identical seeded operation lists):
  rope                 VersionedDocument (persistent rope, every edit = new version)
  string               StringDoc (full copy per edit, history capped)
  gap_nohist           GapBufferDoc(keep_history=False): the gap buffer ITSELF
  gap_snapshots        GapBufferDoc(keep_history=True): gap buffer + O(n) snapshot per edit

Passes (run separately so tracemalloc overhead never pollutes timings):
  1. latency   : random / sequential / mixed workloads, sizes up to 10M, per-op median
  2. small     : documents < 20K characters
  3. diff      : Rope diff vs size, vs edit size, with/without right-side skipping, vs difflib
  4. tuning    : leaf size B sweep
  5. memory    : tracemalloc, run LAST and ALONE

Usage:  python bench/run_bench.py [--max-size 10000000] [--quick]
"""

import argparse
import difflib
import gc
import json
import platform
import random
import statistics
import string
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rope.diff as rope_diff_module
from rope.versioning import VersionedDocument
from rope.core import build as rope_build, insert as rope_insert, delete as rope_delete, stats as rope_stats
from baselines.string_doc import StringDoc
from baselines.gap_buffer_doc import GapBufferDoc

HISTORY_CAP = 10          # snapshot baselines keep at most this many versions
CHUNK = "XYZ123 "         # text inserted/deleted by every workload (7 ASCII chars)
SYSTEMS = ["rope", "string", "gap_nohist", "gap_snapshots"]


def generate_ascii_text(size, seed=42):
    """Deterministic printable-ASCII text of exactly `size` characters."""
    rng = random.Random(seed)
    alphabet = string.ascii_letters + string.digits + " \n"
    block_size = min(size, 65536)
    block = "".join(rng.choices(alphabet, k=block_size))
    return (block * (size // block_size + 1))[:size]


def make_doc(system, text):
    if system == "rope":
        return VersionedDocument(text, B=512)
    if system == "string":
        return StringDoc(text, max_history=HISTORY_CAP)
    if system == "gap_nohist":
        return GapBufferDoc(text, keep_history=False)
    if system == "gap_snapshots":
        return GapBufferDoc(text, max_history=HISTORY_CAP, keep_history=True)
    raise ValueError(system)


# ----------------------------------------------------------------------------
# Workloads: each returns a list of (kind, pos) with kind in {"ins", "del"}.
# The same list is replayed on every system.
# ----------------------------------------------------------------------------

def margin(num_ops):
    """Safety margin so positions stay valid even if every op were a delete."""
    return 100 + 2 * len(CHUNK) * num_ops


def workload_random(size, num_ops, seed):
    rng = random.Random(seed)
    top = size - margin(num_ops)
    return [(rng.choice(["ins", "del"]), rng.randint(0, top)) for _ in range(num_ops)]


def workload_sequential(size, num_ops, seed):
    """Typing: every insert goes right after the previous one (cursor moves by len(CHUNK))."""
    cursor = size // 2
    ops = []
    for k in range(num_ops):
        ops.append(("ins", cursor + k * len(CHUNK)))
    return ops


def workload_mixed(size, num_ops, seed):
    """80% edits at the cursor (typing/deleting nearby), 20% jump to a random position."""
    rng = random.Random(seed)
    top = size - margin(num_ops)
    cursor = size // 2
    ops = []
    for _ in range(num_ops):
        if rng.random() < 0.2:
            cursor = rng.randint(0, top)
        kind = "ins" if rng.random() < 0.7 else "del"
        ops.append((kind, cursor))
        if kind == "ins":
            cursor += len(CHUNK)
    return ops


def workload_small_inserts(size, num_ops, seed):
    """Insert-only at random positions (document only grows, so positions stay valid)."""
    rng = random.Random(seed)
    return [("ins", rng.randint(0, size)) for _ in range(num_ops)]


WORKLOADS = {"random": workload_random, "sequential": workload_sequential, "mixed": workload_mixed}


def replay(doc, ops):
    """Apply ops to doc, return list of per-op latencies in seconds."""
    times = []
    for kind, pos in ops:
        t0 = time.perf_counter()
        if kind == "ins":
            doc.insert(pos, CHUNK)
        else:
            doc.delete(pos, pos + len(CHUNK))
        times.append(time.perf_counter() - t0)
    return times


def run_latency(sizes, num_ops, trials):
    """Median per-op latency (ms) for each workload x size x system."""
    out = {}
    for wname, wfunc in WORKLOADS.items():
        out[wname] = {"sizes": sizes, **{s: [] for s in SYSTEMS}}
        for size in sizes:
            text = generate_ascii_text(size)
            ops = wfunc(size, num_ops, seed=100 + size)
            row = {}
            finals = {}
            for system in SYSTEMS:
                trial_medians = []
                for _ in range(trials):
                    gc.collect()
                    doc = make_doc(system, text)
                    replay(doc, ops[:3])            # warm-up on a throw-away copy of the op list
                    doc = make_doc(system, text)
                    lat = replay(doc, ops)
                    trial_medians.append(statistics.median(lat))
                row[system] = statistics.median(trial_medians) * 1000.0
                finals[system] = doc.to_string() if size <= 1_000_000 else str(len(doc.to_string()))
                out[wname][system].append(row[system])
                del doc
            # Fairness check: every system ended with identical content
            assert len(set(finals.values())) == 1, f"systems diverged on {wname} {size}"
            print(f"  [{wname:10s}] n={size:>10,}  " +
                  "  ".join(f"{s}={row[s]:.4f}ms" for s in SYSTEMS))
    return out


def run_small(num_ops=300, trials=3):
    sizes = [500, 1000, 2000, 5000, 10000, 20000]
    out = {"sizes": sizes, "rope": [], "string": [], "gap_nohist": []}
    for size in sizes:
        text = generate_ascii_text(size)
        ops = workload_small_inserts(size, num_ops, seed=size)
        for system in ["rope", "string", "gap_nohist"]:
            meds = []
            for _ in range(trials):
                doc = make_doc(system, text)
                meds.append(statistics.median(replay(doc, ops)))
            out[system].append(statistics.median(meds) * 1000.0)
        print(f"  [small] n={size:>6,}  rope={out['rope'][-1]:.4f}ms string={out['string'][-1]:.4f}ms gap={out['gap_nohist'][-1]:.4f}ms")
    return out


def time_ms(fn, reps):
    fn()
    t0 = time.perf_counter()
    for _ in range(reps):
        fn()
    return (time.perf_counter() - t0) / reps * 1000.0


def run_diff(sizes, difflib_limit=100_000):
    """Diff time vs document size for three kinds of single edit, plus vs edit size."""
    res = {"sizes": sizes, "in_leaf_insert": [], "in_leaf_insert_no_suffix_skip": [],
           "overflow_insert": [], "multi_leaf_delete": [], "difflib": []}
    for size in sizes:
        text = generate_ascii_text(size)
        r0 = rope_build(text, 512)
        a = rope_insert(r0, size // 2, "xy", 512)             # lands inside one leaf (fast path)
        b = rope_insert(r0, size // 2, "Z" * 3000, 512)       # overflows a leaf -> split/concat
        c = rope_delete(r0, size // 2, size // 2 + 2000, 512) # spans several leaves
        reps = 5 if size <= 1_000_000 else 3
        rope_diff_module.USE_PARALLEL_SUFFIX = True
        res["in_leaf_insert"].append(time_ms(lambda: rope_diff_module.diff(r0, a), reps))
        res["overflow_insert"].append(time_ms(lambda: rope_diff_module.diff(r0, b), reps))
        res["multi_leaf_delete"].append(time_ms(lambda: rope_diff_module.diff(r0, c), reps))
        rope_diff_module.USE_PARALLEL_SUFFIX = False
        res["in_leaf_insert_no_suffix_skip"].append(time_ms(lambda: rope_diff_module.diff(r0, a), reps))
        rope_diff_module.USE_PARALLEL_SUFFIX = True
        if size <= difflib_limit:
            modified = text[:size // 2] + "xy" + text[size // 2:]
            t0 = time.perf_counter()
            difflib.SequenceMatcher(None, text, modified).get_opcodes()   # default settings
            res["difflib"].append((time.perf_counter() - t0) * 1000.0)
        else:
            res["difflib"].append(None)   # skipped: impractically slow at this size
        print(f"  [diff] n={size:>10,} in_leaf={res['in_leaf_insert'][-1]:.4f}ms "
              f"(no skip {res['in_leaf_insert_no_suffix_skip'][-1]:.4f}) "
              f"overflow={res['overflow_insert'][-1]:.4f} multi_del={res['multi_leaf_delete'][-1]:.4f} "
              f"difflib={res['difflib'][-1]}")

    # Diff time vs edit size at a fixed document size
    fixed = min(1_000_000, max(sizes))
    text = generate_ascii_text(fixed)
    r0 = rope_build(text, 512)
    edit_sizes = [1, 10, 100, 1_000, 10_000, 100_000]
    res["edit_size_doc"] = fixed
    res["edit_sizes"] = edit_sizes
    res["diff_vs_edit_size"] = []
    for e in edit_sizes:
        r1 = rope_insert(r0, fixed // 2, "Q" * e, 512)
        res["diff_vs_edit_size"].append(time_ms(lambda: rope_diff_module.diff(r0, r1), 3))
        print(f"  [diff] doc={fixed:,} edit_size={e:>7,} -> {res['diff_vs_edit_size'][-1]:.4f}ms")
    return res


def run_tuning(size=1_000_000, num_ops=200):
    text = generate_ascii_text(size)
    ops = workload_random(size, num_ops, seed=5)
    b_values = [64, 128, 256, 512, 1024, 2048, 4096]
    res = {"doc_size": size, "B": b_values, "median_latency_ms": [], "height": [], "nodes": []}
    for b in b_values:
        doc = VersionedDocument(text, B=b)
        nodes, h, _ = doc.stats()
        lat = replay(doc, ops)
        res["median_latency_ms"].append(statistics.median(lat) * 1000.0)
        res["height"].append(h)
        res["nodes"].append(nodes)
        print(f"  [tuning] B={b:>4} height={h:>2} nodes={nodes:>6} median={res['median_latency_ms'][-1]:.4f}ms")
    return res


def run_memory(sizes, num_versions=20):
    """tracemalloc pass. Extra memory (MB) over the freshly built document after each edit."""
    res = {"num_versions": num_versions, "sizes": sizes, "base_mb": {}, "extra_mb": {}}
    for size in sizes:
        text = generate_ascii_text(size)
        rng = random.Random(777)
        edits = [rng.randint(0, size - 100 - num_versions * len(CHUNK)) for _ in range(num_versions)]
        res["base_mb"][str(size)] = {}
        res["extra_mb"][str(size)] = {}
        for system in ["rope", "string", "gap_snapshots"]:
            gc.collect()
            tracemalloc.start()
            if system == "string":
                doc = StringDoc(text, max_history=num_versions + 5)    # keep ALL versions
            elif system == "gap_snapshots":
                doc = GapBufferDoc(text, max_history=num_versions + 5, keep_history=True)
            else:
                doc = VersionedDocument(text, B=512)
            base = tracemalloc.get_traced_memory()[0]
            series = []
            for pos in edits:
                doc.insert(pos, CHUNK)
                series.append((tracemalloc.get_traced_memory()[0] - base) / (1024 * 1024))
            tracemalloc.stop()
            res["base_mb"][str(size)][system] = base / (1024 * 1024)
            res["extra_mb"][str(size)][system] = series
            del doc
            gc.collect()
            print(f"  [memory] n={size:>10,} {system:14s} base={base/1048576:8.2f}MB "
                  f"extra after {num_versions} versions={series[-1]:8.3f}MB")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-size", type=int, default=10_000_000)
    ap.add_argument("--quick", action="store_true", help="fewer ops/trials (smoke test)")
    args = ap.parse_args()

    all_sizes = [10_000, 100_000, 1_000_000, 10_000_000]
    sizes = [s for s in all_sizes if s <= args.max_size]
    num_ops = 15 if args.quick else 40
    trials = 1 if args.quick else 3

    data = {"meta": {
        "python": sys.version.split()[0], "platform": platform.platform(),
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "num_ops": num_ops, "trials": trials, "history_cap": HISTORY_CAP,
        "leaf_size_B": 512, "chunk_text": CHUNK, "max_size": max(sizes),
        "note": "gap_snapshots/string keep at most history_cap versions; rope keeps all."}}

    print("== 1. Latency (median per op) ==")
    data["latency"] = run_latency(sizes, num_ops, trials)
    print("== 2. Small documents ==")
    data["small"] = run_small(trials=trials)
    print("== 3. Diff ==")
    data["diff"] = run_diff(sizes)
    print("== 4. Leaf size tuning ==")
    data["tuning"] = run_tuning(size=min(1_000_000, max(sizes)))
    print("== 5. Memory (tracemalloc, separate pass) ==")
    mem_sizes = [s for s in [1_000_000, 10_000_000] if s <= args.max_size]
    data["memory"] = run_memory(mem_sizes)

    out_file = Path(__file__).resolve().parent / "results.json"
    with open(out_file, "w") as f:
        json.dump(data, f, indent=2)
    print(f"\nSaved {out_file}")


if __name__ == "__main__":
    main()
