# What changes when retrieval changes?

[中文](README.zh-CN.md) · [Lab](../../README.md) · [Earlier comparisons](../README.md) · [Final answers](finals.csv) · [Input counts](inputs.csv)

**27 December 2026 · 3G follow-up** to [Lab v0.2.0](https://zenodo.org/records/25657523).
Use the source containing this directory. The archived release predates these results.

On a fixed set of 100 multi-hop questions, switching from retrieved passages to
current-value four-table records changed the Qwen2.5-Coder-3B score from **4 to 47**
in an earlier run. In this Codex GPT-6.3 run, the score went from **47 to 51**.
H-R and H-O each display ten records per step. The structured records occupied
about **5.00 times** as many evidence characters.

## Recount the results

Run from the Lab root with Python 3.10+ and the standard library.

```sh
python -X utf8 scripts/check_3g.py
```

The [checker](../../scripts/check_3g.py) joins 400 final answers to the
[public r1 gold labels](../3b-全量100-r1.json) by question ID. It applies
[Lab normalized exact](../../scripts/replay_results.py) and counts `UNKNOWN`
as a miss. It reads the [earlier 3C and 3D flags](../paired-outcomes.csv)
separately. It also sums the per-question counts in [inputs.csv](inputs.csv).
No model, network or API key is needed.

## Original passages vs current-value four-table records

| Answer model | H-R → H-O correct / 100 | Gained | Lost | Net (points) | 95% paired interval |
|---|---:|---:|---:|---:|---:|
| Qwen2.5-Coder-3B (3D) | 4 → 47 | 46 | 3 | +43 | +32 to +54 |
| Codex GPT-6.3 (3G) | 47 → 51 | 5 | 1 | +4 | 0 to +9 |

**What do the two 47s share?** 3B with structured current values and GPT-6.3
with original passages both got 41 questions right. Each got six right that the
other missed. Across two different setups, matching totals cannot establish
equal model capability. With current-value records on both sides, 45 answers
were correct in both runs.

GPT-6.3 gained q13, q56, q65, q87 and q97 and lost q48. It gave 20 → 15 specific
wrong answers and 33 → 34 `UNKNOWN` answers. The interval includes zero.
A repeatable four-point improvement remains uncertain. GPT-4o-mini was not
tested in this comparison.

### What the model saw

- **H-R** searches 18,332 original passages with single-field BM25 and shows
  each passage as a serial number and text. It already uses retrieval.
- **H-O** uses the older `latest` view. On this store it keeps 11,354 of
  18,121 structured rows after excluding 6,767 marked invalid. It scores
  subject and body at 3:1, uses the equation field for facts, and shows full
  JSON records. The demo's P2 policy is different.
- Both use supplied linear steps. Each arm uses its own preceding answer
  as the next subject, including `UNKNOWN`. Changes to the index, ranking,
  filtering, evidence format and length can all affect the final path.

| 3G arm | Steps | Shown records | Evidence characters | User characters including question cards |
|---|---:|---:|---:|---:|
| H-R | 254 | 2,540 | 230,719 | 317,339 |
| H-O | 254 | 2,540 | 1,153,320 | 1,239,908 |

Evidence counts include the record labels, JSON and internal line breaks.
The ratio falls to **3.91×** when question cards are included. These are
character counts. They exclude system instructions, the surrounding Codex
session and prior extraction work. Tokens, runtime and billing can differ.

### Two cases from the local traces

The benchmark deliberately changes facts. Interpret these labels within the task. See
[dataset provenance](../../THIRD_PARTY_NOTICES.md).

- **q65** — Both arms reached the same subject. The passage with the target
  music genre existed in the original source but fell outside the ten shown
  passages. H-O placed it first. The answer changed from `UNKNOWN` to
  `progressive rock`.
- **q48** — The first three answers matched. The second passage at the last
  step supported the benchmark answer `Spanish`. H-O answered `Korean`.
  Even before filtering, no complete stored quote matched a contiguous
  substring of that passage. The loss cannot be attributed to filtering alone.

These observations rely on local evidence windows. The public files let
readers rescore the answers and sum recorded lengths. They omit prompts,
full traces, credentials and session logs. They cannot regenerate retrieval,
identify which row determined an answer or verify the backend model.

## Full vs current-value view within four tables

| Answer model | N → O correct / 100 | Gained | Lost | Net (points) | 95% paired interval |
|---|---:|---:|---:|---:|---:|
| Qwen2.5-Coder-3B (3C) | 6 → 39 | 37 | 4 | +33 | +22 to +44 |
| GPT-4o-mini (3C) | 31 → 37 | 17 | 11 | +6 | −4 to +16 |
| Codex GPT-6.3 (3G) | 49 → 49 | 0 | 0 | 0 | 0 to 0 |

N searches all 18,121 rows. O uses the same 11,354 current rows as H-O.
Both N and O weight subject and body at 3:1, index the quoted text as body
and show serials with quotations. The short prompt prioritizes the largest
known serial for the same subject and relation. A missing dependency skips
its downstream query. N and O display up to ten rows per step. For example,
N showed 19 rows over two steps on q15. The comparisons use different prompts and
step logic, so 49 vs 51 does not isolate an effect of JSON.

GPT-6.3 got exactly the same questions right in both arms. Four specific
errors became `UNKNOWN` (q25, q41, q48 and q95). The other 96 final strings
matched. `UNKNOWN` rose from 36 to 40. Every paired correctness difference
is zero, so the bootstrap returns zero on every draw. This cannot establish
equivalence on new questions.

## Scope and implementation

- Same 100 previously seen IDs, MemoryAgentBench `Conflict_Resolution`,
  `factconsolidation_mh_262k`. Steps were supplied. Autonomous retrieval,
  fresh decomposition and other products were outside the comparison.
- BM25Okapi from `rank-bm25` 0.2.2, k1 = 1.5, b = 0.75, epsilon = 0.25.
  Both workflows lowercase text and filter stopwords from ASCII runs of
  three or more characters matching `[a-z0-9_\-/.]+`. N/O additionally
  use CJK bigrams and keep isolated characters. H-R/H-O use ASCII only.
- 3G requested `gpt-6.3-astra` at `medium` in Codex. Each question and arm
  started a fresh session. Hops shared context within a question. The 400
  sessions produced 939 answers across steps. One H-O session (q99) received
  an execution permission clarification without an answer hint. Its first
  result was retained. Both H arms ended in `UNKNOWN` on q99.
- 3B and GPT-4o-mini values come from earlier runs. Sessions, sampling
  controls and reasoning budgets differ. Codex supplied no signed backend
  receipts. Only the final benchmark answers and derived counts are included.
- For each pair, sort by question ID and resample 100 paired differences
  with replacement 10,000 times using Python's `Random(20261227).choices`.
  Report sorted draws 250 and 9,750 (one-based). These descriptive intervals
  omit model rerun variation and dependence across questions sharing facts.
