"""Recount paired outcomes. Only the public r1 column has answers here."""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from replay_results import ARCHIVES, DEFAULT_DIR, QUESTION_IDS, normalize

COLUMNS = ("archive_r1", "3D_H-O", "3D_H-N", "3D_H-R",
           "3C_3B_N", "3C_3B_O", "3C_mini_N", "3C_mini_O")
PAIRS = (("archive_r1", "3D_H-O"), ("3D_H-N", "3D_H-O"), ("3D_H-R", "3D_H-O"),
         ("3C_3B_N", "3C_3B_O"), ("3C_mini_N", "3C_mini_O"))


def read_outcomes(directory):
    correct = {name: set() for name in COLUMNS}
    seen = set()
    with (directory / "paired-outcomes.csv").open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["qid", *COLUMNS]:
            raise ValueError("Unexpected column names or order")
        for row in reader:
            if None in row or not row["qid"] or not row["qid"].isascii() or not row["qid"].isdigit():
                raise ValueError("Invalid row or qid")
            qid = int(row["qid"])
            if qid in seen or qid not in QUESTION_IDS:
                raise ValueError(f"Duplicate or unexpected qid {qid}")
            seen.add(qid)
            for name in COLUMNS:
                if row[name] not in ("0", "1"):
                    raise ValueError(f"Expected 0/1 at qid {qid}, column {name}")
                if row[name] == "1":
                    correct[name].add(qid)
    if seen != QUESTION_IDS:
        raise ValueError("Missing question IDs")
    r1 = json.loads((directory / ARCHIVES["3B BM25"][0]).read_text(encoding="utf-8-sig"))
    if len(r1) != len(seen) or {r["qid"] for r in r1} != seen:
        raise ValueError("Archive question IDs do not match")
    hits = {r["qid"] for r in r1 if normalize(r["gold"]) == normalize(r["final"])}
    if hits != correct["archive_r1"]:
        raise ValueError("The r1 column disagrees with the public answers")
    return correct


def main():
    outcomes = read_outcomes(DEFAULT_DIR)
    print("100 shared questions. Paired counts from saved flags. Only r1 rescored here.")
    for before, after in PAIRS:
        a, b = outcomes[before], outcomes[after]
        print(f"{before} -> {after}   {len(a)} -> {len(b)} correct"
              f"   gained {len(b-a)}, lost {len(a-b)}, net {len(b)-len(a):+d}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Comparison failed: {exc}")
