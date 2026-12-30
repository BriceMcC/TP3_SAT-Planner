#!/usr/bin/env python3
"""
Makes the 8 figures of the comparison SAT vs HSP from the CSV written by
benchmark.py: one figure per domain and per metric (runtime, makespan).

On the X axis, the problems are ordered from the simplest to the most difficult
for HSP (increasing HSP runtime); the problems not solved by HSP come last.
Runs that failed (timeout / no plan) are drawn as crosses on top of the runtime
figures and are simply missing on the makespan figures.

Usage:
    python3 scripts/plot_results.py [-i results/results.csv] [-o results/figures]
"""

import argparse
import csv
import os
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"HSP": "#257de0", "SAT": "#f47230"}
MARKERS = {"HSP": "o", "SAT": "s"}


def load(path):
    """Returns data[domain][planner][problem] = row (dict)."""
    data = defaultdict(lambda: defaultdict(dict))
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row["solved"] = row["solved"] == "True"
            data[row["domain"]][row["planner"]][row["problem"]] = row
    return data


def hsp_order(domain_data):
    """Problems sorted by HSP runtime; problems unsolved by HSP at the end."""
    hsp = domain_data["HSP"]
    problems = sorted(set(hsp) | set(domain_data["SAT"]))
    solved = sorted((p for p in problems if p in hsp and hsp[p]["solved"]),
                    key=lambda p: (float(hsp[p]["runtime"]), p))
    unsolved = [p for p in problems if p not in solved]
    return solved, unsolved


def plot_domain(domain, domain_data, metric, out_dir, timeout):
    solved_hsp, unsolved_hsp = hsp_order(domain_data)
    order = solved_hsp + unsolved_hsp
    x = list(range(len(order)))

    fig, ax = plt.subplots(figsize=(10, 4.2))
    for planner in ["HSP", "SAT"]:
        rows = domain_data[planner]
        # NaN for the failed runs: the line is broken instead of joining distant points
        xs, ys, fail_x = [], [], []
        for i, p in enumerate(order):
            r = rows.get(p)
            xs.append(i)
            if r and r["solved"]:
                ys.append(float(r[metric]))
            else:
                ys.append(float("nan"))
                fail_x.append(i)
        n_solved = len(xs) - len(fail_x)
        ax.plot(xs, ys, marker=MARKERS[planner], markersize=5, linewidth=1.6,
                color=COLORS[planner], label=f"{planner} ({n_solved}/{len(order)} résolus)")
        if metric == "runtime" and fail_x:
            # failures drawn above the timeout line (one row per planner)
            y_fail = timeout * (1.5 if planner == "HSP" else 2.3)
            ax.scatter(fail_x, [y_fail] * len(fail_x), marker="x", s=30,
                       color=COLORS[planner], linewidths=1.5, label=f"{planner} : échec")

    if metric == "runtime":
        ax.set_yscale("log")
        ax.axhline(timeout, color="#999999", linewidth=1, linestyle="--")
        ax.text(len(order) - 0.5, timeout * 0.8, f"timeout ({timeout} s)",
                ha="right", va="top", fontsize=8, color="#666666")
        ax.set_ylabel("Temps total (s, échelle log)")
        title = "temps total"
    else:
        ax.set_ylabel("Longueur du plan (nb d'actions)")
        title = "longueur du plan (makespan)"

    if unsolved_hsp:
        ax.axvline(len(solved_hsp) - 0.5, color="#bbbbbb", linewidth=1, linestyle=":")

    ax.set_xticks(x)
    ax.set_xticklabels(order, rotation=60, fontsize=8)
    ax.set_xlim(-0.7, len(order) - 0.3)
    ax.set_xlabel("Problèmes, du plus simple au plus difficile pour HSP"
                  + (" (à droite du pointillé : non résolus par HSP)" if unsolved_hsp else ""))
    ax.set_title(f"{domain} : {title}")
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    ax.legend(frameon=False, loc="lower right" if metric == "runtime" else "upper left", fontsize=8)
    fig.tight_layout()

    path = os.path.join(out_dir, f"{domain}_{metric}.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-i", "--input", default=os.path.join("results", "results.csv"),
                        help="CSV file (relative to the project root)")
    parser.add_argument("-o", "--output", default=os.path.join("results", "figures"),
                        help="output directory (relative to the project root)")
    parser.add_argument("-t", "--timeout", type=int, default=60,
                        help="timeout used by benchmark.py (for the runtime figures)")
    args = parser.parse_args()

    # Paths are relative to the root of the project, wherever the script is run from
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.makedirs(args.output, exist_ok=True)
    data = load(args.input)
    for domain in sorted(data):
        for metric in ["runtime", "makespan"]:
            print(plot_domain(domain, data[domain], metric, args.output, args.timeout))

    # Small summary table printed on the terminal
    print(f"\n{'domain':12} {'planner':7} {'solved':>7} {'mean time (s)':>14} {'mean length':>12}")
    for domain in sorted(data):
        for planner in ["HSP", "SAT"]:
            rows = [r for r in data[domain][planner].values() if r["solved"]]
            n = len(data[domain][planner])
            t = sum(float(r["runtime"]) for r in rows) / len(rows) if rows else float("nan")
            m = sum(int(r["makespan"]) for r in rows) / len(rows) if rows else float("nan")
            print(f"{domain:12} {planner:7} {len(rows):>3}/{n:<3} {t:>14.2f} {m:>12.1f}")


if __name__ == "__main__":
    main()
