#!/usr/bin/env python3
"""
Compare our SAT planner with HSP (A* planner of PDDL4J) on the benchmarks.

For each problem of each domain, both planners are run with the same timeout.
We record:
  - the total runtime reported by PDDL4J ("total time": parsing + encoding
    + search), and the wall-clock time of the process (JVM start included);
  - the makespan, i.e. the number of actions of the plan found;
  - for the SAT planner, whether VAL says the plan is valid.

Results are written to a CSV file (one line per planner/problem). Figures are
then made with plot_results.py.

The script works on Linux, macOS and Windows: the classpath separator is
os.pathsep (":" or ";") and every path is built with os.path.join. It can be
run from any directory (it moves to the root of the project itself).

Usage (after compiling):
    python3 scripts/benchmark.py                       # all domains
    python3 scripts/benchmark.py -d gripper -t 30      # one domain, 30 s
    python3 scripts/benchmark.py -j 2 -o results/results.csv

To save time, once a planner has failed (timeout / no plan) on `--max-fails`
consecutive problems of a domain (problems are taken in file order, which is
roughly by increasing size), it is not run on the remaining problems of that
domain: they are counted as failures. Since difficulty is not monotonic, run
afterwards with --fill-skipped: each skipped run whose problem was solved by the
other planner is then really executed and the CSV is updated.
"""

import argparse
import csv
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

DOMAINS = ["blocksworld", "depots", "gripper", "logistics"]
PLANNERS = ["HSP", "SAT"]

MAIN_CLASS = {
    "HSP": "fr.uga.pddl4j.planners.statespace.HSP",
    "SAT": "fr.uga.pddl4j.examples.sat.SAT",
}

# Root of the project (parent of the scripts/ directory)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Classpath of the planners: our compiled classes + the jars of lib/.
# os.pathsep is ":" on Linux/macOS and ";" on Windows.
CLASSPATH = os.pathsep.join(["classes", os.path.join("lib", "*")])

# The decimal separator depends on the locale of the JVM ("0.79" in English,
# "0,79" in French): we force an English locale (see run_planner) and the regex
# also accepts a comma, to be safe.
RE_TOTAL = re.compile(r"([0-9]+(?:[.,][0-9]+)?) seconds total time")
RE_STEP = re.compile(r"^\s*\d+:\s*\(", re.MULTILINE)


def run_planner(planner, domain_file, problem_file, timeout, xmx):
    """Runs one planner on one problem and returns a dict with the results."""
    # English locale: same number format on every machine (e.g. Windows in French)
    cmd = ["java", f"-Xmx{xmx}", "-Duser.language=en", "-Duser.country=US",
           "-cp", CLASSPATH, MAIN_CLASS[planner]]
    cmd += ["-t", str(timeout)]
    cmd += [domain_file, problem_file]

    env = dict(os.environ)
    # Avoid noise in the output (and possible extra JVM options of the machine)
    env.pop("JAVA_TOOL_OPTIONS", None)
    env.pop("_JAVA_OPTIONS", None)

    start = time.time()
    try:
        # Extra margin: the planner stops itself at `timeout` seconds
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout + 30, env=env)
        output = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        output = ""
    wall = time.time() - start

    solved = "found plan as follows" in output
    total = RE_TOTAL.search(output)
    result = {
        "solved": solved,
        "runtime": float(total.group(1).replace(",", ".")) if (solved and total) else "",
        "wall_time": round(wall, 3),
        "makespan": len(RE_STEP.findall(output)) if solved else "",
        "valid": "",
    }
    if planner == "SAT" and solved:
        result["valid"] = "VAL: the plan is VALID" in output
    return result


def problems_of(domain_dir):
    """Returns the sorted list of the problem files of a domain."""
    return sorted(f for f in os.listdir(domain_dir)
                  if f.endswith(".pddl") and f != "domain.pddl")


def run_domain_planner(domain, planner, args):
    """Runs one planner on all the problems of a domain (sequentially)."""
    domain_dir = os.path.join(args.benchmarks, domain)
    domain_file = os.path.join(domain_dir, "domain.pddl")
    rows = []
    fails = 0
    for pb in problems_of(domain_dir):
        name = pb[:-len(".pddl")]
        if fails >= args.max_fails:
            res = {"solved": False, "runtime": "", "wall_time": "",
                   "makespan": "", "valid": "", "skipped": True}
        else:
            res = run_planner(planner, domain_file, os.path.join(domain_dir, pb),
                              args.timeout, args.xmx)
            res["skipped"] = False
            fails = 0 if res["solved"] else fails + 1
        res.update({"domain": domain, "problem": name, "planner": planner})
        rows.append(res)
        status = "skip" if res["skipped"] else (
            f"ok   t={res['runtime']}s len={res['makespan']}" if res["solved"] else "FAIL")
        print(f"[{planner}] {domain}/{name}: {status}", flush=True)
    return rows


FIELDS = ["domain", "problem", "planner", "solved", "runtime", "wall_time",
          "makespan", "valid", "skipped"]


def fill_skipped(args):
    """Runs the skipped (planner, problem) pairs whose problem was solved by the
    other planner, and updates the CSV file in place."""
    with open(args.output, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    solved = {(r["domain"], r["problem"], r["planner"]) for r in rows if r["solved"] == "True"}
    other = {"HSP": "SAT", "SAT": "HSP"}
    todo = [r for r in rows if r["skipped"] == "True"
            and (r["domain"], r["problem"], other[r["planner"]]) in solved]
    print(f"{len(todo)} skipped runs to execute")

    def work(r):
        domain_dir = os.path.join(args.benchmarks, r["domain"])
        res = run_planner(r["planner"], os.path.join(domain_dir, "domain.pddl"),
                          os.path.join(domain_dir, r["problem"] + ".pddl"),
                          args.timeout, args.xmx)
        r.update(res)
        r["skipped"] = False
        print(f"[{r['planner']}] {r['domain']}/{r['problem']}: "
              + (f"ok   t={r['runtime']}s len={r['makespan']}" if r["solved"] else "FAIL"), flush=True)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(work, todo))
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Results updated in {args.output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-d", "--domains", nargs="+", default=DOMAINS)
    parser.add_argument("-p", "--planners", nargs="+", default=PLANNERS, choices=PLANNERS)
    parser.add_argument("-t", "--timeout", type=int, default=60, help="timeout per run (s)")
    parser.add_argument("-j", "--jobs", type=int, default=1,
                        help="number of (domain, planner) pairs run in parallel")
    parser.add_argument("--max-fails", type=int, default=3,
                        help="stop a planner on a domain after this many consecutive failures")
    parser.add_argument("--xmx", default="3g", help="max heap of each JVM")
    parser.add_argument("-b", "--benchmarks", default="benchmarks",
                        help="benchmarks directory (relative to the project root)")
    parser.add_argument("-o", "--output", default=os.path.join("results", "results.csv"),
                        help="CSV file (relative to the project root)")
    parser.add_argument("--fill-skipped", action="store_true",
                        help="only run the skipped runs solved by the other planner (updates the CSV)")
    args = parser.parse_args()

    # All the paths used below are relative to the root of the project
    os.chdir(PROJECT_ROOT)
    if not os.path.isfile(os.path.join("classes", "fr", "uga", "pddl4j", "examples", "sat", "SAT.class")):
        parser.error("compile the planner first (see README.md)")

    if args.fill_skipped:
        fill_skipped(args)
        return

    tasks = [(d, p) for d in args.domains for p in args.planners]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        all_rows = [row for rows in pool.map(lambda dp: run_domain_planner(*dp, args), tasks)
                    for row in rows]

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"Results written to {args.output}")


if __name__ == "__main__":
    main()
