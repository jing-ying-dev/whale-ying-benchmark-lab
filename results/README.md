# Multi-hop results and evidence

[Lab overview](../README.md) · [中文入口](../README.zh-CN.md) · [Demo](../demo/README.md)

**[3H input cap](3h/README.md) · [中文](3h/README.zh-CN.md)** — Two new local
3B runs with a 768-token input limit per step. Check [the final answers](3h/finals.csv)
and [recorded step sizes](3h/inputs.csv) with `python -X utf8 scripts/check_3h.py`.
The two O runs in 3D and 3H each scored 47 and shared 44 correct questions.

**[3G follow-up](3g/README.md) · [中文](3g/README.zh-CN.md)** — New Codex GPT-6.3
final answers for the N/O and H-R/H-O comparisons. Run
`python -X utf8 scripts/check_3g.py` from a checkout containing `results/3g/`.
The [new predictions](3g/finals.csv) are separate from the historical runs
and the eight-column outcome table below.

All tables below concern the **same 100 question IDs** in MemoryAgentBench
Conflict Resolution, `factconsolidation_mh_262k`. One question contributes one
final answer. All differences below are paired by question. Use Python 3.10+
from the repository root. All checks run offline with the standard library.

## 1. Rescore saved answers

```sh
python -X utf8 scripts/replay_results.py
python -X utf8 scripts/replay_results.py --json
```

[The scorer](../scripts/replay_results.py) lowercases the answer and gold,
removes every character outside `[a-z0-9 ]`, strips outer spaces, then tests
equality. It preserves repeated internal spaces. This is **Lab normalized
exact**. A gold substring inside a longer answer can fail this test.

| Archive label | Correct out of 100, by run | Mean | Saved predictions |
|---|---|---:|---|
| Qwen2.5-Coder-3B, BM25 | 47, 47, 47 | 47.0% | [r1](3b-全量100-r1.json) · [r2](3b-全量100-r2.json) · [r3](3b-全量100-r3.json) |
| GPT-4o-mini, BM25 | 51, 50, 54 | 51.7% | [Three runs](gpt4o-全量100x3.json) |
| GPT-4o-mini, hybrid | 49, 51, 49 | 49.7% | [Three runs](gpt4o-全量100x3-全检索.json) |

The scorer checks 900 predictions and compares computed correctness with the saved
`ok` flags. The 3B runs agree on the correct IDs. Their final answers match except
for q36 in r2. The archive alone cannot establish independent sampling, a precise
model snapshot, the complete original prompts or the original runtime.

## 2. Recount paired comparisons

```sh
python -X utf8 scripts/compare_runs.py
```

[The table](paired-outcomes.csv) contains a question ID and eight binary outcomes
(1 correct, 0 incorrect). [The recount](../scripts/compare_runs.py) validates IDs,
checks the archive column against r1, then counts gains and losses. The remaining
seven columns were derived from local run records after matching the IDs and gold
answers to r1. Only correctness flags are included for these columns. Readers can
check the arithmetic. Rescoring those seven runs or verifying individual requests
would require the corresponding prediction files.

| From | To | Correct before → after | Gained | Lost | Net, percentage points |
|---|---|---:|---:|---:|---:|
| Archive r1 | 3D H-O | 47 → 47 | 1 | 1 | 0 |
| 3D H-N | 3D H-O | 12 → 47 | 43 | 8 | +35 |
| 3D H-R | 3D H-O | 4 → 47 | 46 | 3 | +43 |
| 3C 3B N | 3C 3B O | 6 → 39 | 37 | 4 | +33 |
| 3C mini N | 3C mini O | 31 → 37 | 17 | 11 | +6 |

### 3D · Reconstructing the archived 3B setup

The reconstruction used the earlier demo recipe, supplied decomposition steps,
BM25, ten retrieved rows per hop and a ten-token answer limit at temperature
zero. Each arm followed its own earlier answers through 254 steps.

| Arm | Input rows | How each step receives evidence |
|---|---:|---|
| H-O | 11,354 | Older current-value view, structured rows, subject and body BM25 weighted 3 to 1, JSON |
| H-N | 18,121 | All structured rows with the same ranker and display |
| H-R | 18,332 | Original text records, single-field BM25, source serial and text |

H-O matched the archived r1 step-by-step answers on 97 questions in the local
trace comparison. It lost q6, gained q60 and gave another incorrect answer on
q36. The paired table exposes the first two changes. It cannot show a change
between two wrong answers. The original evaluation script and complete request
settings remain unavailable. Treat the matching total as a reconstruction.

H-N → H-O changes eligible records, corpus statistics, ranking and evidence
windows. A changed answer can also change a later query. H-R → H-O additionally
changes indexing fields, representation and evidence length. The +43 points
measure the combined workflow on these questions. H-R retrieves passages from
the original text. It never sends the whole document to the answer model.

### 3C · Testing the current-value view under a shorter prompt

N searches the full structured store. O uses the older current-value view.
This comparison uses a quotation as the BM25 body and displays serials with
quotations. The answer models were Qwen2.5-Coder-3B and
`gpt-4o-mini-2024-07-18`. The 3B O run lost q8, q11, q34 and q88. At q88 the
invalidation marker excluded evidence containing the gold answer. A user who
needs history or cannot trust those markers should retain access to every row.

The mini comparison had a descriptive 95% paired question-bootstrap interval
of −4 to +16 points. Resampling these seen questions omits model rerun variation.
The observed gains cannot set a general size threshold for choosing a view.

## 3. Reading the older notes

- The current [demo](../demo系统/demo.py) uses P2. It preserves many invalidated
  alternatives. It is a separate configuration from O and N.
- A separate exploratory 49/100 run changed multiple settings together. It has
  no prediction file here and does not establish an improvement over 47 or 39.
- [Dated notes](../docs/INDEX.md) include other metrics and experiments. The
  older 91/48 summary, substring scores and LoCoMo evaluations cannot be
  recomputed from these five JSON files. The [prior results guide](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/blob/4fa3d6dc6f5efc23582ca0864d73603745825a2b/results/README.md)
  is preserved at its reviewed revision.
- These tests supply steps. They leave autonomous tool use, fresh decomposition
  quality, and generalization to unseen benchmarks open.
