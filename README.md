# WhaleYing Benchmark Lab

[中文](README.zh-CN.md) · [Results and scoring](results/README.md) · [Run the demo](demo/README.md) · [Research notes](docs/INDEX.md)

**How much does the choice of evidence change a small model's answer?**
On 100 multi-hop questions, Qwen2.5-Coder-3B answered 4 correctly with retrieved
original text, 12 with all structured records and 47 with the older current-value
view. All three runs used the same supplied steps. The comparison covers the
whole retrieval workflow, including the evidence shown to the model.

**What if both runs have the same input limit?** In a [new 3B run](results/3h/README.md)
with at most 768 input tokens per step, retrieved text again scored 4/100
and current-value records scored 47/100. The latter used 1.88% more input
overall. Only 29 of 100 question totals were within 5% of each other.

**How did GPT-6.3 do?** In a [follow-up on the same 100 questions](results/3g/README.md),
Codex GPT-6.3 scored 47 with retrieved passages and 51 with current-value
records. Five gains and one loss gave a 95% paired interval of 0 to +9 points.
The two scores of 47 came from different retrieval setups. The structured
evidence took about 5× as many characters. In a separate comparison within
four tables, GPT-6.3 scored 49 with both views. See the [400 final answers](results/3g/finals.csv).

[Lab v0.2.0 archive](https://zenodo.org/records/25657523) · [Initial v0.1.0 archive](https://zenodo.org/records/24511241) · [Download current source](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/archive/refs/heads/main.zip)

Unzip the v0.2.0 archive or the current source and open a terminal in the directory containing `README.md`. The v0.1.0 archive preserves the initial study.

## Check the evidence offline

Run these from the repository root with Python 3.10 or newer. No package
installation, API key or model download is needed.

```sh
python -X utf8 scripts/replay_results.py
python -X utf8 scripts/compare_runs.py
```

The first command rescores 900 saved predictions on the same 100 questions
across nine runs. Look for **47, 47, 47** for the three archived 3B runs.
The second recounts gains and losses from [per-question flags](results/paired-outcomes.csv).
Only the archive column in that table has public predictions here.

For the 3G follow-up, use source containing `results/3g/`. The following
command rescores the new answers and compares them with the earlier flags.
The v0.2.0 archive predates this addition.

```sh
python -X utf8 scripts/check_3g.py
```

For the 3H comparison, use source containing `results/3h/`. This command
rescores 200 final answers and checks the recorded sizes of 508 prompts.

```sh
python -X utf8 scripts/check_3h.py
```

## How the 3B archive compares with later runs

| Evidence | 3B correct out of 100 | What can be checked |
|---|---:|---|
| Historical BM25 archive | 47, 47, 47 | Rescore final answers against gold labels |
| Earlier demo reconstructed with supplied steps (3D) | 4 raw, 12 full, 47 current | Count gains and losses per question |
| Per-step input cap (3H) | 4 raw, 47 current | Rescore predictions and compare actual usage |
| Short-prompt comparison (3C) | 6 full, 39 current | Count the 37 gains and 4 losses |

The reconstruction matched the first archive's total. It lost q6, gained q60
and changed one wrong answer at q36. The original script is missing. The
short-prompt comparison also used different index text and a different evidence
format. **The difference between 39 and 47 cannot be assigned to one change.**

These are Lab normalized exact scores for the MemoryAgentBench 262k multi-hop
conflict-resolution task. See [all runs, the GPT-4o-mini comparison and
limitations](results/README.md). The tests use known questions and predefined
steps. They do not measure whether an agent will initiate retrieval on its own.

## Explore a question

```sh
python -X utf8 demo系统/demo.py --help
```

The [interactive demo](demo/README.md) uses the current P2 view. It can keep
competing values in the evidence window. The guide covers local Ollama,
optional paid providers, live decomposition and template setup. Read it
before starting inference.

## Development

Run the scoring tests with the standard library. For the demo tests, first
install the [demo dependencies](demo/README.md) in a separate environment.

```sh
python -X utf8 -m unittest discover -s scripts -v
python -X utf8 -m unittest discover -s demo系统/tests -v
```

[WhaleYing Memory](https://github.com/jing-ying-dev/whale-ying-memory) contains
the four-table extractor and retrieval plugin. Its archived substring metric
uses a different scoring rule. The [older ablation report](ablation-final-en.md)
and [previous overview](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/blob/4fa3d6dc6f5efc23582ca0864d73603745825a2b/README.md) describe earlier experiments.

DeepSeek collaborated on implementation and documentation. From 24 to 26 December 2026, ChatGPT and Codex helped with benchmark comparisons, scoring tools and demo tests.

[Changes](CHANGELOG.md) · [Contributors](CONTRIBUTORS.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Apache-2.0](LICENSE)
