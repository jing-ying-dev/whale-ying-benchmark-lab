# 🐋 WhaleYing Benchmark Lab

### Does Pre-Extraction Pay Off? An Empirical Reversal Study

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](#6-reproduction)
[![Benchmark](https://img.shields.io/badge/benchmark-MemoryAgentBench%20%2F%20LoCoMo-orange.svg)](https://github.com/jing-ying-dev/whale-ying-benchmark-lab)

> **A reproducible benchmark lab for external memory scaffolding.**
> We measure where pre-extraction (4-table + temporal folding) yields a measurable
> benefit, where it does not, and where the *dataset itself* — rather than the
> architecture — is the bottleneck.

---

## TL;DR

> **Calibration (unified 2026-12-08).** All figures below are measured under the
> **v0.2.0 configuration**: verbatim-deduplication folding, **BM25-only retrieval**
> (dense retrieval disabled), `deepseek-chat`, and the benchmark's own query template
> for the 262k task.
> Figures from the earlier configuration (gpt-4o-mini, latest-version folding,
> BM25 + dense union) are retained only as a same-question control: 262k single-hop
> 87 → **91**, multi-hop 39 → **48**; LoCoMo token-F1 0.4544 → **0.4781**
> (zero-extraction) and 0.4519 → **0.4906** (pre-extraction); judge v2 0.6551 →
> **0.6732** and 0.6234 → **0.6576** (see [Configuration and Numbers](docs/configuration-and-numbers-20261207.md) §7).
> Configurations that omit the query template must not be used to evaluate the
> system: accuracy drops to 20–24% (§2 of the same document).
> English-named pages under `docs/` are aliases that summarise the canonical
> (Chinese) documents; see [docs/INDEX.md](docs/INDEX.md).

| Setup | 262k Single-Hop | 262k Multi-Hop | LoCoMo token-F1 | LoCoMo judge v2 |
|---|:---:|:---:|:---:|:---:|
| **Raw retrieval** (sentence text only; no fields, no fold) | 77% | 33% | 0.4781 | **0.6732** |
| **Pre-Extraction** (4-table + fold) | **91%** | **48%** | **0.4906** | 0.6576 |
| **Gap** (Pre − Raw) | +14pp | +15pp | +0.013 | −0.016 |

> **What "raw" means here (the earlier "Zero-Extraction" label was misleading).** For the
> 262k task the retriever reads the **extractor's verbatim assertion sentences** — the
> extractor still runs; what is removed is everything beyond the sentence itself: key
> fields, relations, `invalidated_at`, and folding. For LoCoMo it really is raw dialogue
> turns, with no extraction step at all. A chunk-level, extraction-free run on 262k was
> **not** performed (see `docs/configuration-and-numbers-20261207.md` §5.3). So this arm
> is *not* "no four tables"; it is "no structured fields and no folding".

> **Judge anchor (please read before comparing with other papers).** The LoCoMo judge
> column above is **v2**, our own conservative judge. For comparability with published
> systems we also report **judge v1**, whose prompt is reproduced verbatim from
> DeferMem (arXiv 2605.22411) Appendix B.4.3 — **judge model `gpt-4o-mini`, temperature 0**,
> **answers `deepseek-chat`** (the table's configuration), n=1,986:
> **0.8751** (raw retrieval) / **0.8711** (pre-extraction).
> ⚠️ `gpt-4o-mini` appears in two different roles here: as the **judge** in every row of
> this page, and as the **answer model** in the block below. Same judge, different answers —
> that block scores **0.8998 / 0.8787**, and the 2 pp difference comes from the answers,
> not from the judge. The two rubrics differ by ~20 pp on identical answers, which is larger
> than any architecture difference measured here; both scripts and their exact settings are
> published in [`docs/judge-config-locomo.md`](docs/judge-config-locomo.md). Quote both the
> judge **and** the answer model, or the number means nothing.

> **LoCoMo under its official answer model (`gpt-4o-mini`, n=1,986).** token-F1 **0.4433**
> (raw retrieval) / **0.4424** (pre-extraction); judge v1 **0.8998** / **0.8787**; judge v2
> **0.6360** / **0.6098**. The raw arm is ahead on all three metrics — inside sampling noise
> at this n, but enough to rule out "pre-extraction helps on conversational memory". The full
> matrix (both answer models × both arms × three metrics) is in the memory repository's README.

**The reversal, restated — two benchmarks, two answers, do not merge them.**

- **On LoCoMo (conversational memory) pre-extraction yields no material advantage.** With
  `deepseek-chat` answers, token-F1 moves by +0.013 and judge v2 by −0.016: the two metrics
  disagree in sign and both deltas sit inside sampling noise. With LoCoMo's **official answer
  model** (`gpt-4o-mini`) the raw-retrieval arm is ahead on all three metrics — token-F1
  0.4433 vs 0.4424, judge v1 0.8998 vs 0.8787, judge v2 0.6360 vs 0.6098 (see §LoCoMo below).
  So the honest statement for this benchmark is "no benefit, and under the official model
  slightly negative".
- **On the 262k fact benchmark the picture is different**: pre-extraction is worth **+14pp**
  single-hop and **+15pp** multi-hop. That is where its cost is justified; elsewhere the
  raw-retrieval arm avoids the structured layer (fields, relations, folding) and its
  failure-handling cost.

---

## 1. Research Questions

1. **Does pre-extraction (structured 4-table + temporal folding) yield a measurable benefit?**
2. **Where does the "reversal" (drop pre-extraction, retrieve raw text) lose accuracy?**
3. **Where does the dataset itself break, independent of the architecture?**

## 2. Benchmark Setup

- **Fact consolidation (262k)**: MemoryAgentBench `factconsolidation` — a *counterfactual*
  benchmark, in which facts in the store are reversed relative to the real world.
  n=100 questions (single-hop and multi-hop subsets).
- **Conversational memory (LoCoMo)**: n=1,986 dialogue questions, scored with the
  official token-F1 and two LLM judges (v1 = permissive, v2 = conservative). v2 is
  reported here.

Both configurations are evaluated on the **same store**, with the **same scoring**
and the **same answer prompt**; only the ingestion form differs.

## 3. Two Configurations

### Raw Retrieval (sentence text only)

1. **Query-side decomposition**: `deepseek-flash` converts the question into a chain of
   single-hop cards (`{"hops": [{subject, relation}]}`).
2. **Corpus**: for 262k, BM25 over the **extractor's verbatim assertion sentences** — no
   key fields, no relations, no folding, no structured schema. The extractor still
   segments the chunks; it is not bypassed. For LoCoMo, raw dialogue turns with no
   extraction step at all.
3. **Answering**: the benchmark query template (serial rule: larger serial = newer)
   for 262k, and a session-dated context prompt for LoCoMo; `deepseek-chat`
   (temperature 0.7 for 262k, 0.0 for LoCoMo).

### Pre-Extraction (Structured Memory + Temporal Folding)

1. **Corpus**: extractor → 4 tables (`facts`, `metrics`, `cards`, `identities`),
   then **fold** (verbatim deduplication; obsolete versions are marked invalid rather
   than deleted).
2. **Retrieval**: multi-field BM25 (subject : body = 3 : 1, separate IDF) for 262k;
   BM25 over the union of `facts` and `cards` for LoCoMo, top-10.
3. **Answering**: identical to Raw Retrieval for each benchmark.

## 4. Where the Reversal Costs Us: A Three-Layer Root Cause

A fine-grained analysis of 12 failed multi-hop instances (from the raw-retrieval run
of 2026-12-04, 39/100 under the pre-v0.2.0 configuration) isolates three **distinct**
causes — they are not the same failure:

| Layer | Cause | Share | Example |
|---|---|---|---|
| **1. Decomposition** | decomposed relation asks for a relation absent from the store | minority | `"director of Revolver"` — but the counterfactual store only has `performed by Madonna` |
| **2. Fact mis-selection** | the chosen answer **is** in the retrieved top-K, but it answers a *different relation* | dominant | `"country of origin of cornerback"` → answers `"American football"` (which sport it belongs to), not the origin country |
| **3. Dataset artifact** | the gold entity is attached to a **disconnected node** in the counterfactual store | data-level | gold `"Philippines"` is indexed under `field hockey`, not under Abbiati's sport |

**Why this matters:** a naive check of whether the answer is grounded in the retrieved
facts **fails completely at Layer 2** — the wrong answer *is* factually grounded.
Grounding verification cannot detect mis-selection among grounded candidates.

## 5. Human-in-the-Loop is a *Bounded* Layer, Not a Crutch

We re-ran those 12 failures with a **human-corrected decomposition** (fixing relation
labels, merging over-fragmented hops):

- **Recovery: 2/12**, of which only **1 is a genuine fix**
  (`author of Esperanto` → `founder of Esperanto`); the other was sampling noise under
  an identical decomposition.
- **Effective gain ≈ 1/12.** The bottleneck is **Layer 2 (fact selection)** and
  **Layer 3 (chain breakage)**, not decomposition.

The correct division of labour is therefore specific rather than sweeping: **the engine
performs single-hop retrieval (87% under that configuration, 77% under v0.2.0), and the
human arbitrates only *which candidate fact to trust*.**

## 6. Reproduction

The repository ships a self-contained demo pipeline (English entry point:
[demo/README.md](demo/README.md); 4-table store + BM25 retrieval + LLM answering).
It is a *demo*, not the ablation harness. The pipeline directory itself keeps a Chinese
name (`demo系统/`, "demo system").

```bash
cd demo系统                  # pipeline directory (name kept in Chinese)
pip install -r ../requirements.txt
py -3 demo.py gpt 1 20      # gpt-4o-mini
py -3 demo.py deepseek 1 20 # deepseek-flash
```

Pre-extracted stores and decomposed question sets are under the pipeline's `data/`
directory. Raw run traces are under `results/`.

The LoCoMo v0.2.0 re-measurement and its reproduction commands are documented in
[Configuration and Numbers](docs/configuration-and-numbers-20261207.md) §7.

## 7. Attribution

- **Benchmark data**: MemoryAgentBench (`factconsolidation`), MIT.
- **Upstream memory core**: [WhaleYing Memory](https://github.com/jing-ying-dev/whale-ying-memory), Apache-2.0.
- See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## 8. Related Work / Plugins

This lab is the **data and evaluation** home. The shipping plugins live in separate repositories:

- Memory system plugin: **`whale-ying-memory`** — v0 skeleton (4-table ingest, fold, CJK-bigram BM25,
  extraction gate with decision record, spec checks C1–C4); public URL pending.
- Web-retrieval plugin (API-based, fill-card + mechanical retrieval): **`whale-ying-web-retrieval`** — v0 skeleton
  (arXiv / Crossref / Semantic Scholar, mechanical ranking, SSRF guard, spec checks C5–C8); public URL pending.

> **Scope note:** this repository intentionally contains **no application code**.
> It is a benchmark lab: data, scripts, results, and traces. Applications are linked,
> not vendored, so that the lab stays focused.

## Contributors

See [CONTRIBUTORS.md](CONTRIBUTORS.md) — including the **AI collaborator** (DeepSeek), which GitHub's sidebar does not count because it only tracks commit authors.

---

## License

Apache-2.0. See [LICENSE](LICENSE).
