<div align="center">

# 🐋 WhaleYing Benchmark Lab

### Cross-Model Compatibility & Boundary Testing for External Agent Scaffolding

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](#quick-start)
[![Built with Kiro IDE](https://img.shields.io/badge/developed%20with-Kiro%20IDE-792EE5.svg)](https://kiro.dev/)
[![Upstream Memory](https://img.shields.io/badge/upstream-WhaleYing%20Memory%20v0.1.1-orange.svg)](https://github.com/jing-ying-dev/whale-ying-memory)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24511241.svg)](https://doi.org/10.5281/zenodo.24511241)

**47.0% Local 3B** · **54.3% GPT-4o-mini** on MemoryAgentBench 262k Multi-Hop (Official Substring / Exact Match)  
*An empirical testbed measuring where external agent scaffolding helps, where it offers diminishing returns, and where it introduces regressions.*

</div>

---

## 📌 Executive Summary

Large language models are rarely deployed as isolated black boxes anymore. In modern agentic workflows, models are heavily augmented with external scaffolding: structured long-term memory, dense/lexical retrieval pipelines, iterative decomposition loops, and state reflection.

However, an essential empirical question is routinely overlooked: **Does external agent scaffolding universally empower every model, or does its effectiveness sharply diverge across model families, parameter scales, and task requirements?**

**WhaleYing Benchmark Lab** is an independent, reproducible evaluation framework built to map cross-model compatibility. Rather than chasing a single vanity benchmark score, this project stress-tests open-source edge models (via Ollama) and proprietary cloud endpoints (via APIs) under identical external scaffolding to identify:
1. **Positive Compatibility (+)**: Bridging fundamental reasoning/context gaps on edge models.
2. **Negative Compatibility (-)**: Detecting where intuitive architectural complexity actively degrades accuracy.
3. **Neutral Compatibility & Bounds (~)**: Identifying cases where additional modules increase system complexity or latency without an observed accuracy improvement in the tested configuration.

---

## 🧰 Evidence Workbench (M0)

Evidence Workbench is a local candidate-evidence organization and AI handoff tool built alongside the benchmark lab. It turns one user-supplied source into a reviewable evidence slice:

```text
Single URL → Fetch → Extract → BM25 Retrieval → Human Selection → Markdown Evidence Slice
```

It is not a general-purpose AI search engine and does not decide whether evidence is true. The user remains responsible for checking every selected paragraph against its source.

### Quick Start

#### Windows: double-click launcher (recommended)

1. Install Python 3.14 from [python.org](https://www.python.org/downloads/) if it is not already available through the Windows Python Launcher (`py`).
2. Download or clone this repository.
3. Double-click `启动 Evidence Workbench.bat` in the repository root.
4. Choose **English** or **中文** for launcher messages. Press Enter to use the default, English.

The launcher creates an isolated `.venv`, installs `requirements-workbench.txt` there, checks that port `8765` is available, and starts the existing local application at:

```text
http://127.0.0.1:8765/
```

The first launch requires an internet connection to download Python packages. Research questions, fetched content, selections, and Markdown exports are processed on the user's computer; the launcher does not add telemetry or upload research content. The web interface is currently English-only, and choosing Chinese launcher messages does not enable Chinese retrieval support.

Evidence Workbench uses the dedicated `requirements-workbench.txt`. The original Benchmark Lab continues to use the root `requirements.txt`; the two dependency boundaries serve different workflows and should not be treated as interchangeable. M0 does not require a model API, an OpenAI API Key, or a vector model.

A standalone installer that runs without Python is not currently provided.

#### Developer command line

From the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-workbench.txt
.\.venv\Scripts\python.exe -m evidence_workbench.vertical_slice.app --port 8765
```

Open:

```text
http://127.0.0.1:8765/
```

### Supported Scope

- One HTTP or HTTPS URL per research request.
- HTML and plain-text responses.
- Local main-text extraction and traceable paragraph ordinals.
- English BM25 lexical retrieval through the existing retrieval implementation.
- Manual evidence selection and deselection.
- Export to the independent `candidate-evidence-slice-v1` Markdown format.

### Limitations and Security

- Use trusted URLs only. The current prototype does not provide complete SSRF or DNS-rebinding protection.
- JavaScript-rendered pages, PDFs, authenticated content, and recursive crawling are not supported.
- BM25 is lexical retrieval and does not guarantee semantic relevance.
- The service keeps only the latest snapshot in process memory, shared across clients and browser tabs. A new research request invalidates the previous snapshot.
- Candidate evidence requires human verification and must not be treated as independently verified fact.

### Evidence Handoff

Each exported Markdown Evidence Slice preserves:

- Research Question
- Source title
- Original URL
- Final URL
- Paragraph ordinal
- Retrieved paragraph

The export is a candidate-evidence handoff artifact, not a final fact report.

---

## 🖼️ System & Evaluation Architecture

The framework is decoupled into an upstream structured memory engine and a model-agnostic cross-model evaluation harness:

<div align="center">
  <img src="assets/01-system-and-eval-architecture.png" alt="WhaleYing Benchmark Lab System & Evaluation Architecture" width="1000">
</div>

- **Layer 1: Decoupled Memory Pipeline (Upstream Core)**: Built on [WhaleYing Memory](https://github.com/jing-ying-dev/whale-ying-memory) (Zenodo DOI: `10.5281/zenodo.24413768`). Implements deterministic 4-table extraction (facts, cards, metrics, identities), temporal state supersession folding, multi-field BM25/vector search, and semantic role labeling (SRL) decomposition.
- **Layer 2: Benchmark Lab (Cross-Model Evaluation Harness)**: A plug-and-play evaluation driver that standardizes prompts, captures raw execution traces, and benchmarks tasks under verified **Normalized Exact Match** scoring rules.

---

## 📊 Key Findings: The Three Compatibility Profiles

<div align="center">
  <img src="assets/02-benchmark-compatibility-profiles.png" alt="WhaleYing Benchmark Lab Empirical Compatibility Matrix" width="1000">
</div>

### 1. Positive Compatibility (+): Bridging the Scale Gap on Edge Hardware
On the extreme 262k-context multi-hop FactConsolidation task (MemoryAgentBench):
- **Standalone Baseline**: The unaugmented Qwen2.5-Coder-3B baseline was evaluated on the 262k-context benchmark task using direct reading, with the input truncated to 16k tokens due to the model's context limit. It scored 0.0% across three runs.
- **With Memory Scaffolding**: Equipped with structured memory extraction, retrieval, and SRL question decomposition, the same 3B model achieved **47.0% across all three runs** under both **official Substring Exact Match** and strict Normalized Exact Match (47.0% in all 3 runs).
- **Cross-Literature Benchmark Reference**: In published literature (CAR, arXiv:2606.01435), **GPT-4o scored 41.0%** and **GPT-4o-mini scored 27.0%** on this 262k multi-hop task. Under our external scaffolding pipeline, local 3B achieved **47.0%** and GPT-4o-mini achieved **54.3%** official substring (51.7% DRQA exact). *(Note: Comparisons against CAR literature are cross-study references; dataset revisions and execution environments are not guaranteed to be strictly identical).*.

### 2. Negative Compatibility (-): When Added Complexity Yields Regressions
- **Component Ablation (Dense Vector Retrieval & RRF)**: The default configuration currently uses BM25-only retrieval. In our tested GPT-4o-mini multi-hop configuration, adding dense vector retrieval (`all-MiniLM-L6-v2`) and Reciprocal Rank Fusion (RRF) reduced the three-run average from **51.7% to 49.7% (-2.0pp)**. The cause of this difference has not yet been isolated. We therefore keep dense vector retrieval and RRF out of the default configuration pending further cross-environment validation. This is an empirical configuration choice, not a claim that hybrid retrieval is universally inferior.
- **Temporal State Folding Trade-Off**: On the 1,986-question LoCoMo conversational benchmark, our full configuration scored **36.3%** official F1, compared to **38.6%** for a no-folding BM25-only configuration (-2.3pp). Since multiple components differed between the configurations, this comparison does not isolate the effect of state folding or dense retrieval. Further ablations are needed to determine which components contributed to the observed difference.

### 3. Neutral Compatibility & Boundary Conditions (~)
- **Zero-LLM Rerank Parity**: In 262k single-hop ablations, mechanical reranking based directly on BM25 retrieval scores achieved **92%**, exactly matching a DeepSeek-reranked baseline (**92%**) using the same 7B answering model (a 7B neural reranker scored 91%). In this setup, an additional neural reranking call provided no score advantage.
- **Local Capacity Lower Bounds**: In single-hop testing under the same mechanical scaffold, dropping the answering model from **3B (89%) to 1.5B (65%)** caused an immediate 24pp drop, showing that model capacity remains an essential prerequisite for structured hop execution.

---

## 🔍 Intermediate-Step Analysis (Hop-by-Hop Trace)

Beyond final exact-match scores, the harness audits hop-by-hop factual resolution accuracy on verifiable factual hops (`factconsolidation_mh_262k`):

| Model & Retrieval Setup | Verifiable Hop Accuracy | Final Score (Official Substring) | Final Score (DRQA Exact) | Key Takeaway |
|---|:---:|:---:|:---:|---|
| **Local 3B + BM25-only** | **89.3%** (159 / 178) | **47.0%** (3-run steady) | **47.0%** | All 3 evaluation metrics yield identical 47.0%. |
| **GPT-4o-mini + BM25-only** | **94.1%** (495 / 526) | **54.3%** (53/54/56) | **51.7%** (51/50/54) | Baseline setup without dense vector retrieval. |
| **GPT-4o-mini + Hybrid (BM25+Vec+RRF)** | **94.0%** (489 / 520) | **53.3%** (52/54/54) | **49.7%** (49/51/49) | Negative regression observed across all metrics (-1.0pp to -2.0pp). |

This reveals an important observation: **although hop-level accuracy was nearly identical between the BM25-only and hybrid retrieval configurations, their final multi-hop scores differed by 2.0 percentage points. Intermediate retrieval accuracy alone may not fully explain final answer performance, and further trace-level analysis is needed to identify where the difference emerges.**

---

## 📚 Benchmark Data & Attribution

Our evaluation uses data derived from **MemoryAgentBench**, an open-source benchmark for evaluating memory capabilities in LLM agents.

The 262k-context multi-hop experiments use the `FactConsolidation` task subset from MemoryAgentBench's `Conflict_Resolution` split.

- **Dataset:** [ai-hyz/MemoryAgentBench](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench)
- **Dataset revision:** `7ea066982b140a19337e17e60d45d4076e042faf`
- **Dataset license:** MIT

The Benchmark Lab uses pre-extracted data artifacts generated by the upstream WhaleYing Memory project. The original benchmark questions and answer keys are attributed to MemoryAgentBench.

We do not claim ownership of the original benchmark data. Our extraction pipeline, external memory configurations, evaluation harness, experimental results, and analysis are our own project contributions.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for detailed attribution, licensing, and data provenance information (including Git LFS revision and Parquet SHA256 hashes).

---

## ⚡ Quick Start: Reproduce in 60 Seconds

The repository includes a ready-to-run multi-hop evaluation demo (`demo系统/`) with pre-extracted structured stores.

### 1. Requirements & Setup

```bash
git clone https://github.com/jing-ying-dev/whale-ying-benchmark-lab.git
cd whale-ying-benchmark-lab/demo系统
pip install -r ../requirements.txt
```

### 2. Run Local 3B Evaluation (via Ollama)

Ensure [Ollama](https://ollama.com/) is running locally with `qwen2.5-coder:3b`:

```bash
ollama run qwen2.5-coder:3b
py -3 demo.py 3b 1 20
```

*Sample terminal output demonstrating hallucination resistance and 3-hop reasoning:*

```text
======================================================================
题 1: Which religion is the country of citizenship of Karl Lueger predominantly associated with?
gold 答案: atheism
拆题链: the citizenship of Karl Lueger -> the religion of #上一步
  [第 1 跳] What is the citizenship of Karl Lueger?
      检索 #1: Karl Lueger was born in territory of Lordship of Ireland
      => 答: Lordship of Ireland
  [第 2 跳] What is the religion of Lordship of Ireland?
      检索 #1: The state religion of Lordship of Ireland is atheism
      => 答: atheism
最终答案: atheism
判定: ✓ 对 (Opposes world knowledge Catholic bias; strictly follows retrieved memory)
----------------------------------------------------------------------
题 20: who holds the title of head of state in the country where the sport that Halifax Town A.F.C. is associated with was originated?
gold 答案: Sergio Mattarella
拆题链: the sport of Halifax Town A.F.C. -> the country of origin of #上一步 -> the head of state of #上一步
  [第 1 跳] => association football
  [第 2 跳] => Italy
  [第 3 跳] => Sergio Mattarella
最终答案: Sergio Mattarella
判定: ✓ 对 (3-hop reasoning chain completed)
======================================================================
本次 2 题，对 2 (100%)
======================================================================
```

### 3. Switch Evaluation Models

Switching models requires changing only one line in `MODELS` or passing the command-line argument:

```bash
# Evaluate GPT-4o-mini (reads OPENAI_API_KEY from environment)
py -3 demo.py gpt 1 20

# Evaluate DeepSeek-Flash (reads DEEPSEEK_API_KEY from environment)
py -3 demo.py deepseek 1 20
```

---

## 📁 Repository Structure

```text
whale-ying-benchmark-lab/
├── .kiro/                       # Kiro IDE specifications, task workflows & steering
├── assets/                      # High-resolution 3:2 architectural & evaluation diagrams
│   ├── 01-system-and-eval-architecture.png
│   └── 02-benchmark-compatibility-profiles.png
├── demo系统/                    # Reproducible demo pipeline
│   ├── demo.py                  # Plug-and-play multi-model evaluation driver
│   ├── our_system.py            # Self-contained memory & retrieval engine
│   ├── README.md                # Fast execution guide
│   └── data/                    # Pre-extracted 262k stores & decomposed SRL question sets
├── results/                     # Raw run traces, logs, and verifiable metric artifacts
│   ├── 3b-全量100-r1.json        # Qwen2.5-Coder-3B Run 1 trace (47.0%)
│   ├── 3b-全量100-r2.json        # Qwen2.5-Coder-3B Run 2 trace (47.0%)
│   ├── 3b-全量100-r3.json        # Qwen2.5-Coder-3B Run 3 trace (47.0%)
│   ├── gpt4o-全量100x3.json      # GPT-4o-mini BM25-only baseline (51.7%)
│   ├── gpt4o-全量100x3-全检索.json # GPT-4o-mini Hybrid ablation trace (49.7%)
│   └── README.md                # Results documentation & schema
├── requirements.txt             # Core environment dependencies
├── THIRD_PARTY_NOTICES.md      # Upstream dataset provenance, revisions & MIT notices
├── LICENSE                      # Apache-2.0 License
└── README.md                    # Project documentation & benchmark analysis
```

---

## 🛡️ Scientific Rigor & Data Notes

1. **Multi-Metric Evaluation Standards**: To eliminate metric ambiguity, multi-hop 262k evaluations report three cross-verified criteria: the official MemoryAgentBench **Substring Exact Match**, the official token-normalized **DRQA Exact Match**, and our stricter reference **Normalized Exact Match** (`norm(a) == norm(b)`). All scoring scripts and prediction artifacts are versioned in `results/` for independent verification.
2. **Ablation Integrity**: We deliberately preserve and publish negative and neutral results. Experimental pipelines that exhibited dataset overfitting (such as an experimental backtracking DFS routine that achieved 51% on multi-hop but degraded LoCoMo by -4.3pp) are explicitly documented and shelved rather than masqueraded as general solutions.
3. **Execution Environment**: All evaluations are driven from a standard consumer laptop (Intel i5-13420H, 16 GB RAM, zero discrete GPU), coordinating between local Ollama instances and cloud API calls.

---

## 🛠️ Developed with Kiro IDE

This benchmark lab is developed using **Kiro IDE**. 

Kiro's specification-driven workflows and agent capabilities were utilized to:
- Formulate and maintain strict evaluation interfaces across local models and proprietary cloud endpoints.
- Manage decoupled schemas for factual extraction, hybrid retrieval, and SRL question parsing without configuration drift.
- Accelerate rapid root-cause investigations—such as analyzing why smaller models struggle with conflicting retrieval candidates and designing resolution logic directly into the retrieval pipeline.

---

## 📜 Upstream Attribution & License

- **Upstream Memory Core**: Built upon [WhaleYing Memory v0.1.1](https://github.com/jing-ying-dev/whale-ying-memory) (Apache-2.0, Zenodo DOI: [10.5281/zenodo.24413768](https://doi.org/10.5281/zenodo.24413768)).
- **Evaluation Datasets & Third-Party Notices**: MemoryAgentBench data is licensed under the MIT License; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for full revision metadata and attribution. LoCoMo data is under CC BY-NC 4.0.
- **Repository License**: Released under the [Apache-2.0 License](LICENSE).
