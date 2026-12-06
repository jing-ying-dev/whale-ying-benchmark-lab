# 🐋 WhaleYing Benchmark Lab

### Does Pre-Extraction Pay Off? An Empirical Reversal Study

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](#reproduction)
[![Benchmark](https://img.shields.io/badge/benchmark-MemoryAgentBench%20%2F%20LoCoMo-orange.svg)](https://github.com/jing-ying-dev/whale-ying-benchmark-lab)

> **A reproducible benchmark lab for external memory scaffolding.**
> We measure where pre-extraction (4-table + temporal folding) actually pays off,
> where it doesn't, and where the *dataset itself* — not the architecture — is the bottleneck.

---

## TL;DR

> ⚠️ **先把口径看这里**：下表是 2026-11-2x 那版配置（旧折叠＝按版本留最新、向量+RRF 默认开）在 **gpt-4o-mini、且注入了 benchmark query 模板**下测的。
> 2026-12-07 起有四处变化：**折叠改成 P2**（只去逐字重复）、**作答回退一步作答**、**demo 入口默认纯 BM25**、**模板注入被写成硬前提**（`docs/评测配置与数字-20261207.md` §2；仓内入口 `demo.py ... --template`，框架入口已由 `conversation_creator` 注入、别重复套）。
> 当前最新口径下的复测（P2 折叠 18,110 行、deepseek-chat、注入模板）：**单跳 91/100、多跳 48/100**（gpt-4o 历史三次 51/50/54%）。
> 没有注入模板的配置**不能用来评价系统**（实测掉到 20–24%），详见 `docs/评测配置与数字-20261207.md`。

| Setup | 262k Single-Hop | 262k Multi-Hop | LoCoMo token-F1 | LoCoMo judge v2 |
|---|:---:|:---:|:---:|:---:|
| **Zero-Extraction** (raw retrieval) | 87% | 39% | 0.4544 | 0.6546 |
| **Pre-Extraction** (4-table + fold) | 91% | 51% | 0.4519 | 0.6234 |
| **Gap**（Pre − Zero） | +4pp | +12pp | ≈0 | −0.031 |

**The Reversal:** When pre-extraction does **not** clearly beat raw retrieval, the lean
architecture is the better choice. On conversational memory it pays **zero**; on
single-hop facts it pays only **+4pp**; only on multi-hop chains does it pay **+12pp**.
We therefore keep the multi-hop gap as an explicit, *bounded* Human-in-the-Loop layer
instead of paying for a heavyweight pipeline everywhere.

---

## 1. Research Questions

1. **Does pre-extraction (structured 4-table + temporal folding) pay off?**
2. **Where does the "reversal" (drop pre-extraction, retrieve raw text) lose?**
3. **Where does the dataset itself break, independent of the architecture?**

## 2. Benchmark Setup

- **Fact consolidation (262k)**: MemoryAgentBench `factconsolidation` — a *counterfactual*
  benchmark: facts in the store are reversed from the real world. n=100 questions
  (single-hop subset and multi-hop subset).
- **Conversational memory (LoCoMo)**: n=1,986 dialogue questions, official token-F1 plus
  two LLM judges (v1 = permissive, v2 = honest / conservative).

Both configurations are evaluated on the **same store** and the **same scoring**.

## 3. Two Configurations

### Zero-Extraction (On-Demand Raw Retrieval)
1. **Query-side decomposition**: `deepseek-flash` turns the question into a chain of
   single-hop cards (`{"hops": [{subject, relation}]}`).
2. **Corpus**: **no pre-extraction** — BM25 over the raw verbatim assertion sentences
   (no 4-table parsing, no folding, no structured schema).
3. **Answering**: opinion-based ("in Bob's opinion") prompting + counterfactual
   in-context demonstrations (context-faithful prompting, arXiv:2303.11315),
   `gpt-4o-mini` @ `temperature = 0`.

### Pre-Extraction (Structured Memory + Temporal Folding)
1. **Corpus**: extractor → 4 tables (`facts`, `metrics`, `cards`, `identities`),
   then **fold** (mechanically invalidate obsolete versions, keep latest serial).
2. **Retrieval**: multi-field BM25 (subject 3 : 1 body, separate IDF).
3. **Answering**: knowledge-management query template (serial = freshest wins) +
   direct answer, `gpt-4o-mini` @ `temperature = 0.7`.

## 4. Where the Reversal Costs Us: A Three-Layer Root Cause

A fine-grained analysis of 12 failed multi-hop instances (from the 39% Zero-Extraction
run) isolates three **distinct** causes — they are not the same bug:

| Layer | Cause | Share | Example |
|---|---|---|---|
| **1. Decomposition** | decomposed relation asks for a relation absent from the store | minority | `"director of Revolver"` — but the counterfactual store only has `performed by Madonna` |
| **2. Fact mis-selection** | the chosen answer **is** in the retrieved top-K, but it answers a *different relation* | dominant | `"country of origin of cornerback"` → answers `"American football"` (which sport it belongs to), not the origin country |
| **3. Dataset artifact** | the gold entity is attached to a **disconnected node** in the counterfactual store | data-level | gold `"Philippines"` is indexed under `field hockey`, not under Abbiati's sport |

**Why this matters:** a naive "is the answer grounded in the retrieved facts?" check
**fails completely at Layer 2** — the wrong answer *is* factually grounded. Grounding
verification cannot catch mis-selection among grounded candidates.

## 5. Human-in-the-Loop is a *Bounded* Layer, Not a Crutch

We re-ran the 12 failures with a **human-corrected decomposition** (fixing relation
labels, merging over-fragmented hops):

- **Recovery: 2/12** — of which only **1 is a genuine fix**
  (`author of Esperanto` → `founder of Esperanto`); the other was sampling noise
  under an identical decomposition.
- **Real gain ≈ 1/12.** The bottleneck is **Layer 2 (fact selection)** and
  **Layer 3 (chain breakage)** — not decomposition.

So the right division of labor is precise, not "throw multi-hop at a human":
**the engine does single-hop retrieval (87%), the human only arbitrates *which
candidate fact to trust*.**

## 6. Reproduction

The repository ships a self-contained demo pipeline under `demo系统/` (4-table store +
BM25 retrieval + LLM answering). It is a *demo*, not the ablation harness.

```bash
cd demo系统
pip install -r ../requirements.txt
py -3 demo.py gpt 1 20      # gpt-4o-mini
py -3 demo.py deepseek 1 20 # deepseek-flash
```

Pre-extracted stores and decomposed question sets are under `demo系统/data/`.
Raw run traces are under `results/`.

## 7. Attribution

- **Benchmark data**: MemoryAgentBench (`factconsolidation`), MIT.
- **Upstream memory core**: [WhaleYing Memory](https://github.com/jing-ying-dev/whale-ying-memory), Apache-2.0.
- See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## 8. Related Work / Plugins

This lab is the **data & evaluation** home. The shipping plugins live in separate repos:

- Memory system plugin: **`whale-ying-memory`** — v0 skeleton (4-table ingest, fold, CJK-bigram BM25,
  extraction gate with decision record, spec checks C1–C4); public URL pending.
- Web-retrieval plugin (API-based, fill-card + mechanical retrieval): **`whale-ying-web-retrieval`** — v0 skeleton
  (arXiv / Crossref / Semantic Scholar, mechanical ranking, SSRF guard, spec checks C5–C8); public URL pending.

> **Scope note:** this repository intentionally contains **no application code**.
> It is a benchmark lab: data, scripts, results, and trace. Applications are linked,
> not vendored, so the lab stays focused.

## Contributors

See [CONTRIBUTORS.md](CONTRIBUTORS.md) — including the **AI collaborator** (DeepSeek), which GitHub's sidebar does not count because it only tracks commit authors.

---

## License

Apache-2.0. See [LICENSE](LICENSE).
