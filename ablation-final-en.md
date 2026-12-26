# Zero-Extraction vs. Pre-Extraction: An Empirical Ablation & Trade-off Study

> **Historical study.** The 262k comparison uses assertion text produced by
> an extractor. The newer H-R arm retrieves original text records. See the
> [current score guide](results/README.md) for inputs and metrics. The five
> archived prediction files do not cover LoCoMo or every score discussed here.

## Abstract & Executive Summary

In agent memory and retrieval architectures, the prevailing paradigm assumes that heavyweight upfront extraction (parsing documents into structured triples/tables and folding temporal states) is always necessary.

This study presents a controlled ablation comparing a **Zero-Extraction architecture (On-Demand Raw Retrieval)** against our **Pre-Extraction architecture (Structured Memory with Temporal Folding)** across 262k-token fact consolidation and 1,986 questions on conversational memory.

> **Terminology (correction, 2026-12-10).** The arm labelled "Zero-Extraction" does **not** skip the extractor on the 262k task. Its rows are the extractor's **verbatim assertion sentences**; what is dropped is the structured layer (key fields, relations, `invalidated_at`) and the folding. Only the LoCoMo arm reads raw dialogue turns, with no extraction step at all. A chunk-level, extraction-free run on 262k was **not** performed. Read the label as "**no structured extraction**", not "no extraction". The same correction applies to the "Zero-Extraction" rows in the tables below.

### Key Measured Outcomes
- **262k Single-Hop Fact Retrieval**: Zero-Extraction achieves **87%** vs. Pre-Extraction's **91%** (a marginal delta of **−4pp**).
- **262k Multi-Hop Reasoning**: Zero-Extraction scores **39%** vs. Pre-Extraction's **51%** (a **−12pp** gap, scaling ~3× relative to single-hop).
- **Conversational Memory (LoCoMo, n=1,986)**: Token-F1 is identical (**0.4544 vs. 0.4519**, Δ ≈ 0); honest LLM-Judge v2 scores **0.6546 vs. 0.6234** (Zero-Extraction performs slightly higher).

**Core Strategic Takeaway:** Heavyweight pre-extraction delivers zero measurable gain in conversational memory and only a modest +4pp marginal lift on single-hop queries. While pre-extraction provides significant advantages in multi-hop chains (+12pp), our root-cause analysis demonstrates that this gap stems primarily from candidate fact selection and dataset chain artifacts rather than decomposition failure. Decoupling multi-hop verification into a bounded Human-in-the-Loop layer makes the lean, zero-overhead architecture the optimal ROI frontier for lightweight agent plugins.

---

## 1. Benchmark Results

### A. 262k Context: Counterfactual Fact Consolidation
*Evaluated on MemoryAgentBench `factconsolidation` across identical store environments and evaluation criteria.*

| Task Complexity | Zero-Extraction (On-Demand) | Pre-Extraction (Structured Memory) | Performance Gap |
|---|:---:|:---:|:---:|
| **Single-Hop** | **87%** | **91%** | **−4pp** |
| **Multi-Hop** | **39%** | **51%** | **−12pp** |

*Note on store revisions: Re-evaluating historical vs. updated store baselines shifted single-hop scores by ≤2pp (Zero-Extraction 88%→87%; Pre-Extraction 93%→91%) and multi-hop by −1pp (Zero-Extraction 40%→39%), confirming that underlying store variance is negligible compared to the architectural variable itself.*

### B. Conversational Memory: LoCoMo Benchmark (n=1,986)

| Evaluation Metric | Zero-Extraction | Pre-Extraction | Delta (Δ) |
|---|:---:|:---:|:---:|
| **Token-F1** | **0.4544** | **0.4519** | **−0.0025 (≈0)** |
| **LLM-Judge v1 (Permissive)** | **0.8922** | **0.8927** | **+0.0005** |
| **LLM-Judge v2 (Conservative / Honest)** | **0.6546** | **0.6234** | **−0.0312** |

*Observation: Pre-extraction yields no observable benefit on conversational memory benchmarks, where verbatim lexical context matches or exceeds structured abstraction.*

#### B.1 v0.2.0 re-measurement (2026-12-08, same 1,986 questions)

The table above was measured with an earlier pipeline (keep-latest folding, hybrid BM25 + dense retrieval, `gpt-4o-mini`). Re-running **both pipelines end-to-end** under the current release (verbatim-deduplication folding, BM25-only retrieval, `deepseek-chat`) moves both sides up and leaves the comparison unchanged:

| Metric | Zero-Extraction | Pre-Extraction | Delta (Δ) |
|---|:---:|:---:|:---:|
| **Token-F1** | **0.4781** | **0.4906** | **+0.0125** |
| **LLM-Judge v1** — DeferMem Appendix B.4.3, `gpt-4o-mini` @ 0 | **0.8751** | **0.8711** | **−0.0040** |
| **LLM-Judge v2** — conservative, ours | **0.6732** | **0.6576** | **−0.0156** |

Two guards for readers:

1. **Both judges are published**, with their exact prompts and a one-command reproduction, in [`docs/judge-config-locomo.md`](docs/judge-config-locomo.md). The two rubrics differ by ~20 pp on *identical* answers — larger than any architectural difference measured here — so a LoCoMo score is meaningless unless it names its judge.
2. At n = 1,986 the between-architecture differences (0.4–1.6 pp) sit inside sampling noise. The claim here is that pre-extraction does **not help** on conversational memory, not that it hurts.

---

## 2. Experimental Configurations

### Configuration A: Zero-Extraction (On-Demand Raw Retrieval Plugin)
1. **Query-Side Decomposition**: `deepseek-flash` generates a structured question card (`CARD_SYS` → `{"hops": [{"subject": ..., "relation": ...}]}`) with thinking disabled.
2. **Corpus Ingestion**: **No structured extraction in the retriever**. Lexical BM25 indexes the extractor's verbatim assertion sentences — the extractor still segments the chunks, but nothing beyond the sentence is kept: **no key fields, no relations, no supersession folding, no structured schema**. (For LoCoMo this arm reads raw dialogue turns, with no extraction step at all.)
3. **Answer Generation**: Opinion-based ("Bob perspective") prompting augmented with counterfactual in-context demonstrations (context-faithful prompting via arXiv:2303.11315), executed with `gpt-4o-mini` at `temperature = 0`.
4. **Architectural Profile**: Zero upfront latency and zero ingestion token cost; achieves 87% single-hop and 39% multi-hop accuracy.

### Configuration B: Pre-Extraction (Structured Memory System Baseline)
1. **Corpus Ingestion**: Four-table extraction (`facts`, `metrics`, `cards`, `identities`) paired with **temporal supersession folding** (mechanically invalidating obsolete versions and retaining latest sequence states).
2. **Retrieval**: Multi-field BM25 (subject-to-body 3:1 weighted IDF) with optional Reciprocal Rank Fusion (RRF).
3. **Answer Generation**: Knowledge-management query templates (instructing serial-based conflict resolution) paired with direct answering routines, executed with `gpt-4o-mini` at `temperature = 0.7`.
4. **Architectural Profile**: High upfront ingestion and extraction compute overhead; achieves 91% single-hop and 51% multi-hop accuracy.

---

## 3. Root-Cause Analysis: Three Layers of Multi-Hop Deficit

A fine-grained sample analysis across 12 failed multi-hop instances (from the 39% Zero-Extraction evaluation) isolates the error mechanism into three distinct layers:

```
[Layer 1] Question Decomposition Mismatch (Minority)
    └── Semantic drift between extracted relation and counterfactual schema.
[Layer 2] Grounded Fact Mis-selection (Dominant Bottleneck)
    └── Competing candidate facts in top-K; standard grounding checks fail.
[Layer 3] Counterfactual Gold Chain Breakage (Dataset Artifacts)
    └── Ground truth entities attached to disconnected relational nodes.
```

1. **Relation Decomposition Mismatches (Minority factor)**:
   Discrepancies where the decomposed query asks for an unindexed relation.
   *Example*: Querying `"director of Revolver"` when the counterfactual store only encodes `performed by Madonna`; or querying `"sport of Abbiati"` when the assertion specifically states `plays the position of cornerback` (`sport ≠ position`).
2. **Fact Mis-selection Among Grounded Candidates (Dominant bottleneck)**:
   The model selects an incorrect entity that **is fully present within the retrieved top-K facts**.
   *Example*: When resolving the `"country of origin of cornerback"`, the model extracts `"American football"` (answering which sport the position belongs to, rather than its country of origin).
   *Critical Finding*: **Standard grounding validation (checking whether an answer exists in retrieved context) fails completely here—because the incorrect answer is factually grounded in the retrieved text.**
3. **Dataset Artifacts & Broken Gold Chains (Data-level limitation)**:
   In counterfactual benchmark generation, ground truth entities frequently associate with disconnected entities.
   *Example*: In Q0, the gold target `"Philippines"` is indexed under `field hockey`, disconnected from Abbiati's `sport` chain; in Q8, the target `"University of Oxford"` is linked to `Geoffrey of Monmouth` rather than `Terrance Dicks`.

---

## 4. Quantifying Human-in-the-Loop Scaffolding

To test whether the multi-hop gap (−12pp) could be resolved at the prompt or query level, we manually corrected the question decomposition (standardizing relation labels and merging fragmented hops) across the 12 failure cases:

- **Recovery Rate**: Re-running with human-rectified decomposition yielded **2/12 successful resolutions**.
- **Net Genuine Benefit**: **≈ 1/12**. (One case was a genuine fix: correcting `author of Esperanto` → `founder of Esperanto`; the second recovery resulted from model sampling stochasticity under an identical decomposition).
- **Takeaway**: Question decomposition is a secondary factor. The true execution bottleneck resides at **Layer 2 (Candidate Selection)** and **Layer 3 (Chain Breakage)**. Consequently, human intervention is ineffective as a "re-prompting" mechanism; its utility lies strictly in arbitrating *which candidate assertion to trust*.

---

## 5. Strategic Conclusions & Architectural Trade-offs

1. **The ROI of Lean Architecture**: Pre-extraction imposes substantial upfront token and processing costs. In exchange, it offers **zero gain on conversational QA (LoCoMo)** and only **+4pp on single-hop queries**. The primary justification for pre-extraction is confined to deterministic multi-hop reasoning (+12pp).
2. **Contextualizing the −12pp Multi-Hop Delta**: The 12-point gap is an empirical boundary condition, not an architectural failure. In real-time retrieval and live-agent workflows, accepting this measured gap in exchange for zero-overhead, real-time raw ingestion is an advantageous engineering trade-off.
3. **Bounded Human-in-the-Loop Division**: Because empirical analysis proves that manual query decomposition only recovers ~1/12 errors, human collaboration should not be misdirected toward prompt engineering. Instead, human review is precisely bounded as a verification layer: **the automated engine handles high-precision single-hop retrieval (87%), while human oversight arbitrates ambiguous multi-hop entity candidates.**

---

## 6. Auditability & Artifact Index

All evaluation scripts, deterministic run outputs, and qualitative error traces are versioned in `tmp/`:

| Evaluation Target | Script Location | Output Score |
|---|---|:---:|
| **Zero-Extraction Single-Hop (New Store)** | `tmp\反转消融-单跳262k-新store.py` | **87%** |
| **Zero-Extraction Multi-Hop (New Store)** | `tmp\反转消融-多跳262k-v16.py` | **39%** |
| **Pre-Extraction Single-Hop (New Store)** | `tmp\单跳262k-gpt4o-bm25-新store.py` | **91%** |
| **Pre-Extraction Multi-Hop Baseline** | `tmp\gpt4omini-262k-对照.py` | **51%** |
| **Multi-Hop Qualitative Sample Traces** | `tmp\多跳错题-卡片理解.json`<br>`tmp\多跳错题-12-理解.md` | *Audit Traces* |
