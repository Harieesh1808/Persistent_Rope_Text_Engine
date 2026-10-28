"""Generate all benchmark figures from bench/results.json (no hand-edited numbers)."""

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

STYLE = {
    "rope":          dict(color="#1f77b4", marker="o", linestyle="-",  label="Rope (persistent)"),
    "string":        dict(color="#d62728", marker="s", linestyle="--", label="Python str (+history)"),
    "gap_nohist":    dict(color="#2ca02c", marker="^", linestyle="-",  label="Gap buffer (no history)"),
    "gap_snapshots": dict(color="#ff7f0e", marker="v", linestyle=":",  label="Gap buffer + snapshots"),
}


def main():
    bench_dir = Path(__file__).resolve().parent
    with open(bench_dir / "results.json") as f:
        data = json.load(f)
    meta = data["meta"]
    plt.rcParams.update({"font.size": 10})

    # ---- Figure 1: latency, three workloads ---------------------------------
    fig, axes = plt.subplots(1, 3, figsize=(18, 5), sharey=True)
    titles = {"random": "Random-position edits", "sequential": "Sequential typing (same cursor)",
              "mixed": "Mixed (80% local / 20% jumps)"}
    for ax, wname in zip(axes, ["random", "sequential", "mixed"]):
        w = data["latency"][wname]
        for system, st in STYLE.items():
            ax.plot(w["sizes"], w[system], linewidth=2, **st)
        ax.set_xscale("log"); ax.set_yscale("log")
        ax.set_xlabel("Document size (characters)")
        ax.set_title(titles[wname]); ax.grid(True, which="both", alpha=0.3)
    axes[0].set_ylabel("Median latency per edit (ms)")
    axes[0].legend(fontsize=8)
    fig.suptitle(f"Edit latency (median of {meta['trials']} trials x {meta['num_ops']} ops; "
                 f"snapshot baselines capped at {meta['history_cap']} versions)")
    fig.tight_layout(); fig.savefig(bench_dir / "bench_latency.png", dpi=200); plt.close(fig)

    # ---- Figure 2: small documents -------------------------------------------
    fig, ax = plt.subplots(figsize=(7, 4.5))
    s = data["small"]
    for system in ["rope", "string", "gap_nohist"]:
        ax.plot(s["sizes"], s[system], linewidth=2, **STYLE[system])
    ax.set_xlabel("Document size (characters)"); ax.set_ylabel("Median latency per insert (ms)")
    ax.set_title("Small documents (insert-only, random positions)")
    ax.grid(True, alpha=0.3); ax.legend()
    fig.tight_layout(); fig.savefig(bench_dir / "bench_small_docs.png", dpi=200); plt.close(fig)

    # ---- Figure 3: memory ------------------------------------------------------
    mem = data["memory"]
    sizes = [str(x) for x in mem["sizes"]]
    fig, axes = plt.subplots(1, len(sizes), figsize=(6.5 * len(sizes), 4.5))
    if len(sizes) == 1:
        axes = [axes]
    for ax, sz in zip(axes, sizes):
        for system in ["rope", "string", "gap_snapshots"]:
            series = mem["extra_mb"][sz][system]
            ax.plot(range(1, len(series) + 1), series, linewidth=2, **STYLE[system])
        ax.set_yscale("log")
        ax.set_xlabel("Versions created (one edit each)")
        ax.set_ylabel("Extra memory over fresh document (MB, log scale)")
        ax.set_title(f"{int(sz):,}-char document (tracemalloc)")
        ax.grid(True, which="both", alpha=0.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(bench_dir / "bench_memory.png", dpi=200); plt.close(fig)

    # ---- Figure 4: diff ----------------------------------------------------------
    d = data["diff"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 4.8))
    ax1.plot(d["sizes"], d["in_leaf_insert"], "o-", lw=2, color="#1f77b4", label="Rope diff: in-leaf edit")
    ax1.plot(d["sizes"], d["in_leaf_insert_no_suffix_skip"], "o--", lw=1.5, color="#9467bd",
             label="Rope diff: in-leaf, before right-side skipping")
    ax1.plot(d["sizes"], d["overflow_insert"], "s-", lw=2, color="#d62728", label="Rope diff: leaf-overflow insert")
    ax1.plot(d["sizes"], d["multi_leaf_delete"], "^-", lw=2, color="#2ca02c", label="Rope diff: multi-leaf delete")
    dl = [(s_, t) for s_, t in zip(d["sizes"], d["difflib"]) if t is not None]
    if dl:
        ax1.plot([x for x, _ in dl], [y for _, y in dl], "x-", lw=2, color="#7f7f7f", label="difflib (skipped above 100K)")
    ax1.set_xscale("log"); ax1.set_yscale("log")
    ax1.set_xlabel("Document size (characters)"); ax1.set_ylabel("Diff time (ms)")
    ax1.set_title("Diff time vs document size (single edit)")
    ax1.grid(True, which="both", alpha=0.3); ax1.legend(fontsize=7)
    ax2.plot(d["edit_sizes"], d["diff_vs_edit_size"], "o-", lw=2, color="#1f77b4")
    ax2.set_xscale("log"); ax2.set_yscale("log")
    ax2.set_xlabel("Inserted text size (characters)"); ax2.set_ylabel("Diff time (ms)")
    ax2.set_title(f"Diff time vs edit size ({d['edit_size_doc']:,}-char document)")
    ax2.grid(True, which="both", alpha=0.3)
    fig.tight_layout(); fig.savefig(bench_dir / "bench_diff.png", dpi=200); plt.close(fig)

    # ---- Figure 5: leaf-size tuning ------------------------------------------------
    t = data["tuning"]
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    ax.plot([str(b) for b in t["B"]], t["median_latency_ms"], "o-", lw=2, color="#1f77b4")
    ax.set_xlabel("Leaf size B (characters)"); ax.set_ylabel("Median edit latency (ms)", color="#1f77b4")
    ax2 = ax.twinx()
    ax2.plot([str(b) for b in t["B"]], t["height"], "s--", lw=1.5, color="#ff7f0e")
    ax2.set_ylabel("Tree height", color="#ff7f0e")
    ax.set_title(f"Leaf-size sweep ({t['doc_size']:,}-char document)")
    ax.grid(True, alpha=0.3)
    fig.tight_layout(); fig.savefig(bench_dir / "bench_tuning.png", dpi=200); plt.close(fig)

    print("Saved: bench_latency.png, bench_small_docs.png, bench_memory.png, bench_diff.png, bench_tuning.png")


if __name__ == "__main__":
    main()
