"""Build the README figures from the committed results in docs/results/.

    python scripts/make_figures.py            # writes docs/figures/*.png

Colors: an ordinal blue ramp for the four load-test configurations (an ordered
progression: baseline -> verifier off -> + MTP -> + check fix), the categorical palette
for unordered parts. Both validated for colour-vision deficiency and contrast; every figure has its
numbers in a table in the README.
"""

import json
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS = Path("docs/results")
OUT = Path("docs/figures")

TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
ORDINAL = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]  # blue 250 / 400 / 550 / 700
CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
OTHER = "#b3b3b3"

CONFIGS = [
    ("loadtest_baseline", "Initial design"),
    ("loadtest_noverify", "LLM verifier removed"),
    ("loadtest_mtp", "+ speculative decoding (MTP)"),
    ("loadtest_checkfix", "+ fewer false alarms in the checks"),
]
# The last two configurations were also tested at 16 and 32 in flight
HIGH_LOAD = {"loadtest_mtp": "loadtest_mtp_high", "loadtest_checkfix": "loadtest_checkfix_high"}

plt.rcParams.update(
    {
        "font.size": 10,
        "text.color": TEXT,
        "axes.labelcolor": TEXT_2,
        "axes.edgecolor": GRID,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.axisbelow": True,
        "legend.frameon": False,
        "figure.dpi": 150,
        "savefig.bbox": "tight",
        "savefig.facecolor": "white",
    }
)


def _load(name: str):
    return json.loads((RESULTS / f"{name}.json").read_text())


def _subtitle(ax, text: str) -> None:
    ax.text(0, 1.02, text, transform=ax.transAxes, color=TEXT_2, fontsize=9, va="bottom")


def latency() -> None:
    """p50 and p95 latency per concurrency level, for each configuration."""
    data = [(label, _load(name)["levels"]) for name, label in CONFIGS]
    levels = [lv["concurrency"] for lv in data[0][1]]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    width = 0.2
    for ax, pct in zip(axes, ("p50", "p95"), strict=True):
        for i, (label, lvls) in enumerate(data):
            xs = [j + (i - (len(data) - 1) / 2) * (width + 0.015) for j in range(len(levels))]
            vals = [lv["latency_s"][pct] for lv in lvls]
            bars = ax.bar(xs, vals, width, color=ORDINAL[i], label=label, zorder=2)
            if i in (0, len(data) - 1):  # label first and last configuration only
                ax.bar_label(bars, fmt="%.1f", padding=2, fontsize=8, color=TEXT)
        ax.set_xticks(range(len(levels)), [f"{c} concurrent" for c in levels])
        ax.grid(axis="x", visible=False)
        ax.set_title(f"{pct} latency")
    axes[0].set_ylabel("seconds per question")
    axes[0].legend(loc="upper left", fontsize=9)
    fig.suptitle(
        "Latency: each optimization, measured (220 questions per configuration)",
        x=0.01,
        ha="left",
        fontsize=13,
        fontweight="bold",
        y=1.04,
    )
    fig.savefig(OUT / "latency.png")
    plt.close(fig)


def throughput() -> None:
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    for i, (name, label) in enumerate(CONFIGS):
        lvls = _load(name)["levels"]
        if name in HIGH_LOAD:
            lvls = lvls + _load(HIGH_LOAD[name])["levels"]
        xs = [lv["concurrency"] for lv in lvls]
        ys = [lv["throughput_per_min"] for lv in lvls]
        ax.plot(xs, ys, color=ORDINAL[i], linewidth=2, marker="o", markersize=7, label=label)
        ax.annotate(
            f"{ys[-1]:.0f}/min",
            (xs[-1], ys[-1]),
            xytext=(6, -2),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=TEXT,
        )
    ax.annotate(
        "GPU cache full:\nmore questions only queue",
        xy=(24, 72),
        xytext=(18, 40),
        fontsize=9,
        color=TEXT_2,
        arrowprops={"arrowstyle": "-", "color": TEXT_2, "linewidth": 0.8},
    )
    ax.set_xticks([1, 4, 8, 16, 32])
    ax.set_xlabel("questions in flight (simultaneous users)")
    ax.set_ylabel("answered questions per minute")
    ax.set_ylim(0, 85)
    ax.set_title("Throughput: vLLM batches requests until the GPU cache is full")
    ax.legend(loc="upper left", fontsize=9)
    fig.savefig(OUT / "throughput.png")
    plt.close(fig)


COMPONENTS = [
    ("Writing the answer", ["synthesize"]),
    ("LLM verifier", ["verify"]),
    ("Triage", ["analyze"]),
    ("Planning", ["plan"]),
    ("Risk classification", ["tool: classify_risk"]),
    ("Search (grading, retrieval)", ["search: grade", "search: retrieval", "search: rewrite"]),
]


def time_breakdown(concurrency: int = 4) -> None:
    """Where a question's time goes, per configuration (stacked, mean seconds)."""
    fig, ax = plt.subplots(figsize=(10, 3.8))
    rows = []
    for name, label in CONFIGS:
        level = next(lv for lv in _load(name)["levels"] if lv["concurrency"] == concurrency)
        ms = level["node_ms_mean"]
        parts = [sum(ms.get(k, 0) for k in keys) / 1000 for _, keys in COMPONENTS]
        known = {k for _, keys in COMPONENTS for k in keys}
        parts.append(sum(v for k, v in ms.items() if k not in known) / 1000)
        rows.append((label, parts))
    names = [c for c, _ in COMPONENTS] + ["Other"]
    colors = CATEGORICAL[: len(COMPONENTS)] + [OTHER]
    if max(parts[-1] for _, parts in rows) < 0.05:  # nothing worth showing as "Other"
        names, colors = names[:-1], colors[:-1]
        rows = [(label, parts[:-1]) for label, parts in rows]
    for y, (_label, parts) in enumerate(reversed(rows)):
        left = 0.0
        for j, value in enumerate(parts):
            ax.barh(
                y, value, left=left, color=colors[j], edgecolor="white", linewidth=2,
                height=0.6, label=names[j] if y == 0 else None, zorder=2,
            )  # fmt: skip
            left += value
        ax.text(left + 0.15, y, f"{left:.1f} s", va="center", fontsize=9, color=TEXT)
    ax.set_yticks(range(len(rows)), [label for label, _ in reversed(rows)])
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(f"mean seconds per question ({concurrency} questions in flight)")
    ax.set_title("Where the time goes: generating the answer dominates")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.4, -0.2), fontsize=9)
    fig.savefig(OUT / "time_breakdown.png")
    plt.close(fig)


RETRIEVAL_METHODS = [
    ("keyword (ts_rank)", "Keyword (Postgres ts_rank)"),
    ("keyword (BM25)", "Keyword (BM25)"),
    ("dense", "Dense (bge-m3)"),
    ("hybrid", "Hybrid"),
    ("hybrid, 1 chunk/article", "Hybrid, 1 chunk per article"),
    ("RAG subgraph (graded, rewrites)", "RAG subgraph (+ LLM grading)"),
]


def retrieval() -> None:
    search_set = _load("retrieval_retrieval")["methods"]
    dev = _load("retrieval_dev")["methods"]
    series = [
        ("42 search queries", lambda m: search_set[m]["question_mode"]["recall@5"]),
        ("Dev questions, as asked", lambda m: dev[m]["question_mode"]["recall@5"]),
        ("Dev questions, planner's queries", lambda m: dev[m]["planner_mode"]["recall@5"]),
    ]
    fig, ax = plt.subplots(figsize=(8, 5))
    height = 0.25
    for i, (label, get) in enumerate(series):
        ys = [j + (1 - i) * (height + 0.02) for j in range(len(RETRIEVAL_METHODS))]
        vals = [get(key) for key, _ in RETRIEVAL_METHODS]
        bars = ax.barh(ys, vals, height, color=CATEGORICAL[i], label=label, zorder=2)
        ax.bar_label(bars, fmt="%.2f", padding=2, fontsize=7.5, color=TEXT)
    ax.set_yticks(range(len(RETRIEVAL_METHODS)), [name for _, name in RETRIEVAL_METHODS])
    ax.invert_yaxis()
    ax.set_xlim(0, 1.08)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("recall@5 (expected provisions among the top 5, article level)")
    ax.set_title("Retrieval: hybrid search with one chunk per article")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.4, -0.12), fontsize=9)
    fig.savefig(OUT / "retrieval.png")
    plt.close(fig)


QUALITY = [
    ("Answered fully correctly", lambda s: s["correct"] / s["questions"]),
    ("Triage (intent)", lambda s: _ratio(s["intent"])),
    ("Risk category", lambda s: _ratio(s["risk_category"])),
    ("Evidence recall", lambda s: float(s["evidence_recall"])),
    ("Citation recall", lambda s: float(s["cited_recall"])),
    ("Key facts in the answer", lambda s: _ratio(s["facts"])),
]


def _ratio(text: str) -> float:
    a, b = text.split("/")
    return int(a) / int(b)


def quality() -> None:
    """Each stage's score on the dev and test sets: mean over runs, with the min-max range."""
    sets = [
        ("Dev set", _load("final/agent_dev_x3"), CATEGORICAL[0]),
        ("Test set (held out)", _load("final/agent_test_x3"), CATEGORICAL[1]),
    ]
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for i, (label, runs, color) in enumerate(sets):
        offset = -0.17 if i == 0 else 0.17
        for y, (_name, get) in enumerate(QUALITY):
            vals = [get(r["summary"]) for r in runs]
            mean = statistics.mean(vals)
            yy = y + offset
            if max(vals) > min(vals):
                ax.plot(
                    [min(vals), max(vals)], [yy, yy], color=color, alpha=0.35,
                    linewidth=6, solid_capstyle="round", zorder=2, clip_on=False,
                )  # fmt: skip
            ax.plot(mean, yy, "o", color=color, markersize=8, zorder=3,
                    markeredgecolor="white", markeredgewidth=1.5, clip_on=False,
                    label=label if y == 0 else None)  # fmt: skip
            ax.text(1.03, yy, f"{mean:.2f}", va="center", fontsize=8.5, color=TEXT,
                    transform=ax.get_yaxis_transform())  # fmt: skip
    ax.set_yticks(range(len(QUALITY)), [name for name, _ in QUALITY])
    ax.invert_yaxis()
    ax.set_xlim(0.6, 1.0)  # a dot plot needs no zero baseline; all scores are above 0.7
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("share, axis from 0.6 (dot: mean of 3 runs; bar: min–max over the runs)")
    ax.set_title("End-to-end quality: 15 dev and 15 held-out test questions")
    ax.legend(ncol=2, loc="upper center", bbox_to_anchor=(0.4, -0.16), fontsize=9)
    fig.savefig(OUT / "quality.png")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    latency()
    throughput()
    time_breakdown()
    retrieval()
    quality()
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
