"""Rescore 3G final answers and recount earlier paired outcomes offline."""

import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_runs import read_outcomes
from replay_results import ARCHIVES, DEFAULT_DIR, QUESTION_IDS, normalize

ARMS = ("N", "O", "H-R", "H-O")
SIZES = ("steps", "records", "evidence_chars", "user_chars")


def rows(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != list(columns):
            raise ValueError(f"{path.name}: unexpected header")
        for row in reader:
            if len(row) != len(columns) or not row[0].isascii() or not row[0].isdigit():
                raise ValueError(f"{path.name}: invalid row at line {reader.line_num}")
            qid = int(row[0])
            if qid not in QUESTION_IDS:
                raise ValueError(f"{path.name}: invalid qid {qid}")
            yield qid, row[1:]


def read_finals(path):
    answers = {}
    for qid, values in rows(path, ("qid", *ARMS)):
        if qid in answers:
            raise ValueError(f"Duplicate qid {qid}")
        if any(not v.strip() or v != v.strip() or len(v.splitlines()) != 1 for v in values):
            raise ValueError(f"Use one nonblank answer or UNKNOWN at qid {qid}")
        answers[qid] = dict(zip(ARMS, values))
    if answers.keys() != QUESTION_IDS:
        raise ValueError("Incomplete final answers")
    return answers


def input_totals(path):
    totals = {arm: Counter() for arm in ARMS}
    seen = set()
    for qid, (arm, *values) in rows(path, ("qid", "arm", *SIZES)):
        if arm not in totals or (qid, arm) in seen:
            raise ValueError(f"Invalid or duplicate input row at qid {qid}, arm {arm}")
        seen.add((qid, arm))
        if not all(v.isascii() and v.isdigit() and int(v) > 0 for v in values):
            raise ValueError("Expected positive integer counts")
        steps, records, evidence, user = map(int, values)
        if not steps <= records <= 10 * steps or evidence >= user:
            raise ValueError(f"Inconsistent counts at qid {qid}, arm {arm}")
        if arm.startswith("H-") and records != 10 * steps:
            raise ValueError("Expected ten records per H-R or H-O step")
        totals[arm].update(dict(zip(SIZES, map(int, values))))
    if len(seen) != len(ARMS) * len(QUESTION_IDS):
        raise ValueError("Incomplete input counts")
    return totals


def interval(before, after):
    """Resample paired question IDs. With 100 questions, net counts equal points."""
    delta = [int(i in after) - int(i in before) for i in sorted(QUESTION_IDS)]
    rng = random.Random(20261227)
    draws = sorted(sum(rng.choices(delta, k=len(delta))) for _ in range(10_000))
    return draws[249], draws[9749]


def score(answers, gold):
    if gold.keys() != QUESTION_IDS or any(not normalize(v) for v in gold.values()):
        raise ValueError("Missing question IDs or empty normalized gold")
    return {a: {i for i, row in answers.items()
                if row[a].upper() != "UNKNOWN" and normalize(row[a]) == normalize(gold[i])}
            for a in ARMS}


def main():
    prior = read_outcomes(DEFAULT_DIR)
    source = DEFAULT_DIR / ARCHIVES["3B BM25"][0]
    gold = {r["qid"]: r["gold"] for r in json.loads(source.read_text(encoding="utf-8-sig"))}
    folder = DEFAULT_DIR / "3g"
    answers = read_finals(folder / "finals.csv")
    counts = input_totals(folder / "inputs.csv")
    hits = score(answers, gold)
    print("3G | Codex GPT-6.3 | Lab normalized exact | 100 questions per arm")
    for a in ARMS:
        unknown = sum(row[a].upper() == "UNKNOWN" for row in answers.values())
        correct = len(hits[a])
        sizes = " ".join(f"{k}={counts[a][k]}" for k in SIZES)
        print(f"{a}: correct={correct} wrong={len(gold)-correct-unknown} UNKNOWN={unknown} {sizes}")

    print("\nPaired changes in percentage points (95% question bootstrap)")
    for a, b in (("N", "O"), ("H-R", "H-O")):
        x, y = hits[a], hits[b]
        same = sum(r[a] == r[b] for r in answers.values())
        print(f"{a} -> {b}: {len(x)} -> {len(y)}, net {len(y)-len(x):+d} {interval(x, y)}")
        print(f"  gained {sorted(y-x)}, lost {sorted(x-y)}, identical finals {same}")
        changes = sorted(i for i, r in answers.items() if r[a] != r[b])
        print(f"  changed finals {changes}")

    print("\nEarlier comparisons from paired-outcomes.csv (flags only)")
    for a, b in (("3C_3B_N", "3C_3B_O"), ("3C_mini_N", "3C_mini_O"), ("3D_H-R", "3D_H-O")):
        x, y = prior[a], prior[b]
        print(f"{a} -> {b}: {len(x)} -> {len(y)}, gained {len(y-x)}, lost {len(x-y)}, "
              f"net {len(y)-len(x):+d} {interval(x, y)}")
    x = prior["3D_H-O"]
    for a in ("H-R", "H-O"):
        y = hits[a]
        print(f"3B 3D H-O vs 3G {a}: both correct {len(x & y)}, 3B only {len(x-y)}, "
              f"3G only {len(y-x)}, neither correct {len(QUESTION_IDS - x - y)}")
    for k in ("evidence_chars", "user_chars"):
        print(f"H-O / H-R {k}: {counts['H-O'][k] / counts['H-R'][k]:.2f}x")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        sys.exit(f"3G check failed: {exc}")
