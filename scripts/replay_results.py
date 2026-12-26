"""Rescore archived answers offline with the Lab normalized exact metric."""

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parents[1] / "results"
QUESTION_IDS = frozenset(range(100))
# File group labels describe the archive. They do not identify model snapshots.
ARCHIVES = {
    "3B BM25": [f"3b-全量100-r{i}.json" for i in range(1, 4)],
    "GPT-4o-mini BM25": ["gpt4o-全量100x3.json"],
    "GPT-4o-mini hybrid": ["gpt4o-全量100x3-全检索.json"],
}


def normalize(answer: str) -> str:
    """Match demo系统/demo.py exactly, including its handling of internal spaces."""
    return re.sub(r"[^a-z0-9 ]", "", answer.lower()).strip()


def load_runs(directory: Path, names: list[str]):
    """Read three flat files or one file containing three runs."""
    for name in names:
        data = json.loads((directory / name).read_text(encoding="utf-8-sig"))
        runs = data if len(names) == 1 else [data]
        if not isinstance(runs, list) or len(runs) * len(names) != 3:
            raise ValueError(f"{name} has an unexpected number of runs")
        for index, rows in enumerate(runs, 1):
            yield name, index, rows


def replay(directory: Path) -> dict:
    """Check the shared question set and gold labels before returning any scores."""
    gold_by_id = {}
    groups = {}
    mismatches = []
    for label, names in ARCHIVES.items():
        scores = []
        for name, index, rows in load_runs(directory, names):
            where = f"{name} (run {index} within file)"
            if not isinstance(rows, list):
                raise ValueError(f"{where} must contain an array of answers")
            seen = set()
            correct = 0
            for row in rows:
                qid = row.get("qid") if isinstance(row, dict) else None
                if type(qid) is not int or qid not in QUESTION_IDS:
                    raise ValueError(f"{where} has an invalid qid")
                if qid in seen:
                    raise ValueError(f"{where} has duplicate qid {qid}")
                seen.add(qid)
                gold, final = row.get("gold"), row.get("final")
                if not isinstance(gold, str) or not normalize(gold):
                    raise ValueError(f"{where} qid {qid} has invalid gold")
                if not isinstance(final, str) or type(row.get("ok")) is not bool:
                    raise ValueError(f"{where} qid {qid} needs a string final and boolean ok")
                if gold_by_id.setdefault(qid, gold) != gold:
                    raise ValueError(f"{where} qid {qid} has inconsistent gold")
                match = normalize(final) == normalize(gold)
                correct += match
                if match != row["ok"]:
                    mismatches.append({"file": name, "run_in_file": index, "qid": qid})
            if seen != QUESTION_IDS:
                raise ValueError(f"{where} lacks qids {sorted(QUESTION_IDS - seen)}")
            scores.append(correct)
        groups[label] = {
            "correct_per_run": scores,
            "mean_percent": round(100 * sum(scores) / (len(scores) * len(QUESTION_IDS)), 1),
        }
    return {
        "metric": "Lab normalized exact (distinct from official SubEM)",
        "questions_per_run": len(QUESTION_IDS),
        "groups": groups,
        "stored_ok_mismatches": mismatches,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit 0 for agreement, 1 for stored verdict differences, 2 for invalid input.",
    )
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_DIR,
                        help="Directory containing all five archive files (default: repo results/)")
    parser.add_argument("--json", action="store_true", help="Print machine-readable scores")
    args = parser.parse_args()
    try:
        report = replay(args.results_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    mismatches = report["stored_ok_mismatches"]
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(report["metric"])
        print(f"Each run uses the same {report['questions_per_run']} question IDs.")
        for label, group in report["groups"].items():
            counts = " / ".join(map(str, group["correct_per_run"]))
            print(f"{label}    {counts}    mean {group['mean_percent']:.1f}%")
        print(f"Stored ok mismatches = {len(mismatches)}")
        if mismatches:
            print("Scores use final and gold. Use --json to locate verdict differences.")
    return int(bool(mismatches))


if __name__ == "__main__":
    sys.exit(main())
