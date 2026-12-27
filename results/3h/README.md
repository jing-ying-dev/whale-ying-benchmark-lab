# How do retrieved text and current-value records compare under a 768-token cap?

[中文](README.zh-CN.md) · [Lab overview](../../README.md) · [Final answers](finals.csv) · [Step counts](inputs.csv) · [Checker](../../scripts/check_3h.py)

**3H · 27 December 2026**

On the 262k multi-hop conflict-resolution task in MemoryAgentBench, local Qwen2.5-Coder-3B got **4/100** with retrieved text and **47/100** with current-value records. Both workflows could use up to 768 input tokens per step. The structured run used 1.88% more input overall. Only **29 of 100** question totals were within 5% of each other.

| Same known questions and supplied steps | R768 · retrieved text | O768 · current-value records |
|---|---:|---:|
| Correct final answers | 4 | 47 |
| Calls | 254 | 254 |
| Total input tokens | 176,362 | 179,678 |
| Largest prompt | 768 | 766 |
| Median records per step | 20 | 4 |
| Records shown across all steps | 4,733 | 990 |
| Empty windows | 1 | 0 |
| Length stops | 2 | 3 |

The two runs shared one correct answer and both missed 50 questions. O alone was correct on 46 questions and R alone on three. The paired difference was **+43 percentage points**, with a 95% paired bootstrap interval of **[+32, +54]**. The interval measures resampling variation across these questions. It excludes variation from rerunning the model or changing the corpus.

## Same scores, different answers

The [earlier 3D comparison](../README.md) used ten records per step and also scored 4 and 47. We ran both workflows again for 3H with the same supplied steps, removed the ten-record limit, kept only positive scores and capped the complete prompt. R again got q11, q57, q83 and q88 right. The two sets of 47 shared 44 successes. O gained q6, q65 and q75 and lost q38, q55 and q60. IDs start at zero.

For example, the reference answer to q11 is Epworth. The first prompts used 763 and 756 tokens. Both runs answered Methodism. On the next step R found only two positive records and used 186 tokens. It eventually answered Epworth. O answered Berlin. The totals for the question came to 1,715 and 2,188 tokens. Similar first steps can lead to different later searches and costs. This example uses local traces. The public tables include final answers and counts.

| Executed hops | Questions | R correct | O correct |
|---|---:|---:|---:|
| 1 | 1 | 0 | 0 |
| 2 | 57 | 2 | 40 |
| ≥3 | 42 | 2 | 7 |

Two-hop questions accounted for 38 of the 43 net gains. We count executed calls. The inherited parser skipped a relation on q33, leaving two hops. The first step on q57 already specifies a relation, giving three hops. The groups contain different questions, so these figures cannot isolate the cost of an extra hop.

## What you can check

From the repository root with Python 3.10+, the first command uses the standard library. The second requires NumPy 1.22+ for the interval. We used NumPy 2.5.5.

~~~sh
python -X utf8 scripts/check_3h.py
python -X utf8 scripts/check_3h.py --bootstrap
~~~

- The checker aligns 200 predictions to [archived labels](../3b-全量100-r1.json) by ID and applies [Lab normalized exact](../../scripts/replay_results.py). UNKNOWN scores zero. The 3D comparison uses [published flags](../paired-outcomes.csv).
- For the interval, sort O minus R correctness by ID. Use NumPy default_rng(20261225) to sample 100 paired differences with replacement 10,000 times. Multiply each mean by 100 and take the linear 2.5th and 97.5th percentiles.
- Each inputs.csv row covers one call. The prompt and empty_prompt columns count the full input and the same question without evidence. The kept, positive and reason columns record window size, positive candidates and why packing stopped. The output and finish columns record output length and stop type. On first hops, first_prefixes lists full prompt costs for one through kept records in order, separated by spaces. It is blank for empty windows and later hops.
- Divide each absolute difference by the larger count. Within 5% were 97/254 step pairs, 37/100 first hops and 29/100 whole questions. No question had exactly equal totals. Shortening the first windows could give equal nonempty prefixes on 11 questions. Actual runs took each side's longest fitting prefix.
- Readers can rescore predictions, summarize recorded sizes and check overlap with 3D. Full prompts, receipts and search traces remain local. The tables alone cannot reconstruct rankings, independently tokenize inputs or establish backend identity. Local engineering checks covered the raw records. Third-party inference replication remains open.

## Protocol and limits

The task is Conflict_Resolution / factconsolidation_mh_262k. R ranks 18,332 passages with BM25 and shows text with a serial number. O takes 11,354 of 18,121 structured records using the earlier current-value view. It ranks by three times the subject BM25 score plus the body score and displays whole JSON records. The [demo](../../demo/README.md) defaults to P2, which can retain conflicts. Both arms take positive scores in descending order, preserve source order on ties and stop at the first record that will not fit. R had no positive result at q32 hop 1 and still sent the question.

Q4_K_M, Ollama 0.40.13, four CPU threads, one call at a time, temperature 0, context 4,096. The 768 tokens cover the system message, user message and chat template. Output has a separate ten-token limit. Each arm follows its own answers. The arm going first alternates by question position. We kept the first 54 technical pilot calls intact, completed 454 more calls and scored after sealing both runs. We chose 768 by comparing first-hop capacity at seven limits before seeing 3H scores. Existing gaps in extracted quotes remain.

The current-value workflow performed better on this set. Filtering, indexed text, rankings, representation and later queries vary together. The comparison cannot isolate their contributions. It excludes extraction and indexing costs and does not test whether an agent initiates retrieval. These data postdate the v0.2.0 archive.
