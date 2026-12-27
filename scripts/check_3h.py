"""Rescore 3H and compare paired input budgets. Only --bootstrap needs NumPy."""

import argparse
import csv
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_runs import read_outcomes
from replay_results import ARCHIVES, DEFAULT_DIR, QUESTION_IDS, normalize

ARMS = ("R768", "O768")
HEADER = "qid arm hop prompt empty_prompt kept positive reason output finish first_prefixes"
CAP = 768


def number(value):
    if not value.isascii() or not value.isdecimal() or str(int(value)) != value:
        raise ValueError(f"Invalid unsigned integer: {value!r}")
    return int(value)


def rows(path, header):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        if next(reader, None) != header.split():
            raise ValueError(f"Unexpected columns in {path.name}")
        for row in reader:
            if len(row) != len(header.split()) or number(row[0]) not in QUESTION_IDS:
                raise ValueError(f"{path.name}: invalid row at line {reader.line_num}")
            yield number(row[0]), row[1:]


def rescore(folder):
    labels = json.loads((folder / ARCHIVES["3B BM25"][0]).read_text(encoding="utf-8-sig"))
    gold = {r["qid"]: normalize(r["gold"]) for r in labels}
    if (len(labels) != len(QUESTION_IDS) or gold.keys() != QUESTION_IDS
            or any(type(q) is not int or not ref for q, ref in gold.items())):
        raise ValueError("Expected one nonempty reference per question")
    seen = set()
    hits = {a: set() for a in ARMS}
    for q, answers in rows(folder / "3h/finals.csv", "qid R768 O768"):
        if q in seen:
            raise ValueError(f"Repeated final pair at q{q}")
        seen.add(q)
        for arm, value in zip(ARMS, answers):
            if not value.strip() or value != value.strip() or len(value.splitlines()) != 1:
                raise ValueError(f"Invalid {arm} final at q{q}")
            if value.upper() != "UNKNOWN" and normalize(value) == gold[q]:
                hits[arm].add(q)
    if seen != QUESTION_IDS:
        raise ValueError("Missing final pairs")
    return hits


def read_steps(path):
    steps = {a: {} for a in ARMS}
    for q, fields in rows(path, HEADER):
        arm, h, p, base, kept, positive, reason, out, finish, costs = fields
        h, p, base, kept, positive, out = map(number, (h, p, base, kept, positive, out))
        key = (q, h)
        if arm not in ARMS or key in steps[arm] or not 1 <= h <= 5:
            raise ValueError(f"Unexpected or repeated step {arm} q{q} hop {h}")
        if not 0 < base <= p <= CAP or (kept == 0) != (p == base):
            raise ValueError(f"Bad input size for {arm} q{q} hop {h}")
        if not 1 <= out <= 10 or finish not in {"length", "stop"} or (finish == "length" and out != 10):
            raise ValueError(f"Bad output size or finish for {arm} q{q} hop {h}")
        expected = ("no_positive" if not positive else "exhausted" if kept == positive
                    else "first_too_long" if not kept else "next_too_long")
        if kept > positive or reason != expected:
            raise ValueError(f"Bad candidate counts for {arm} q{q} hop {h}")
        prefixes = [number(v) for v in costs.split()] if costs else []
        if (len(prefixes) != (kept if h == 1 else 0)
                or any(not base < v <= CAP for v in prefixes)
                or any(x >= y for x, y in zip(prefixes, prefixes[1:]))
                or (prefixes and prefixes[-1] != p)):
            raise ValueError(f"Inconsistent first-hop prefix costs for {arm} q{q} hop {h}")
        steps[arm][key] = (p, base, kept, prefixes, finish)
    raw, current = (steps[a] for a in ARMS)
    if len(raw) != 254 or raw.keys() != current.keys():
        raise ValueError("Expected 254 matched steps")
    lengths = Counter(q for q, h in raw)
    for q in QUESTION_IDS:
        if not lengths[q] or any((q, h) not in raw for h in range(1, lengths[q] + 1)):
            raise ValueError(f"Missing or non-contiguous hops at q{q}")
        if raw[q, 1][1] != current[q, 1][1]:
            raise ValueError(f"Different first-hop base costs at q{q}")
    return steps, lengths


def close(a, b):
    """Relative difference at most 5%, using the larger member of each pair."""
    return abs(a - b) * 20 <= max(a, b)


def interval(raw, current):
    import numpy as np

    delta = [int(q in current) - int(q in raw) for q in sorted(QUESTION_IDS)]
    draws = np.random.default_rng(20261225).choice(delta, (10_000, len(delta)), replace=True)
    return np.percentile(draws.mean(axis=1) * 100, [2.5, 97.5], method="linear").tolist()


def report(folder=DEFAULT_DIR, bootstrap=False):
    prior = read_outcomes(folder)
    hits = rescore(folder)
    steps, lengths = read_steps(folder / "3h/inputs.csv")
    r, o = (hits[a] for a in ARMS)
    x, y = (steps[a] for a in ARMS)
    result = {"questions": len(lengths), "correct": {a: len(hits[a]) for a in ARMS},
              "both": len(r & o), "O_only": len(o - r), "R_only": len(r - o),
              "neither": len(QUESTION_IDS - r - o), "delta_pp": len(o) - len(r)}
    if bootstrap:
        result["paired_95_pct_pp"] = interval(r, o)
    for a, old_key in zip(ARMS, ("3D_H-R", "3D_H-O")):
        data = steps[a]
        result[a] = {
            "steps": len(data), "prompt": sum(v[0] for v in data.values()),
            "max_prompt": max(v[0] for v in data.values()),
            "rows": sum(v[2] for v in data.values()),
            "median_rows": statistics.median(v[2] for v in data.values()),
            "empty": sum(v[2] == 0 for v in data.values()),
            "length_stops": sum(v[4] == "length" for v in data.values()),
            "shared_with_3D": len(prior[old_key] & hits[a]),
            "gained_vs_3D": sorted(hits[a] - prior[old_key]),
            "lost_vs_3D": sorted(prior[old_key] - hits[a]),
        }
    totals = {a: Counter() for a in ARMS}
    for a in ARMS:
        for (q, h), row in steps[a].items():
            totals[a][q] += row[0]
    result["O_vs_R_input_pct"] = round(100 * (result["O768"]["prompt"] / result["R768"]["prompt"] - 1), 2)
    result["within_5_pct"] = {
        "steps": sum(close(x[k][0], y[k][0]) for k in x),
        "first": sum(close(x[q, 1][0], y[q, 1][0]) for q in lengths),
        "questions": sum(close(totals["R768"][q], totals["O768"][q]) for q in lengths),
    }
    result["equal_question_totals"] = sum(totals["R768"][q] == totals["O768"][q] for q in lengths)
    result["equal_first_prefix_possible"] = sum(
        bool(set(x[q, 1][3]).intersection(y[q, 1][3])) for q in lengths
    )
    result["by_executed_hops"] = {}
    for n, label in ((1, "1"), (2, "2"), (3, "3+")):
        ids = {q for q, hops in lengths.items() if min(hops, 3) == n}
        result["by_executed_hops"][label] = dict(n=len(ids), R=len(ids & r), O=len(ids & o))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", action="store_true", help="Repeat the paired interval with NumPy >= 1.22")
    try:
        print(json.dumps(report(bootstrap=parser.parse_args().bootstrap), indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error, ImportError) as error:
        sys.exit(f"3H check failed: {error}")
