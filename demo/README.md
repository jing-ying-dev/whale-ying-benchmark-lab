# Multi-hop demo

[中文说明](../demo系统/README.md) · [Lab overview](../README.md) · [实验室首页](../README.zh-CN.md) · [Archived results](../results/README.md)

Run all commands from the **repository root**. This directory contains the English guide. The [runner](../demo系统/demo.py), [retrieval code](../demo系统/our_system.py), [data](../demo系统/data/) and [tests](../demo系统/tests/) live in `demo系统/`.

## Check the archive offline

These commands use the Python standard library. They need no credentials, model server or network access.

```shell
python -X utf8 demo系统/demo.py --help
python -X utf8 scripts/replay_results.py
```

The second command rescores saved final answers against gold labels. **The historical 3B score of 47/100 in each of three runs** belongs to those archived predictions. The demo uses the current P2 policy and its own prompt settings. A fresh demo run cannot establish that it reproduces the historical configuration.

## Answer a question locally

With an active Python environment, install the core packages. The OpenAI SDK also serves as the local Ollama client. Dense embeddings and image libraries are unnecessary.

```shell
python -m pip install "openai>=1.0.0" "rank-bm25>=0.2.2" "python-dotenv>=1.0.0"
```

Start Ollama with `qwen2.5-coder:3b` available at `http://127.0.0.1:11434/v1`. Run either example below. Each performs inference.

```shell
python -X utf8 demo系统/demo.py 0
python -X utf8 demo系统/demo.py 3b 1 20
```

The first command selects question 0. The second is equivalent to running without arguments. The model name is optional and precedes any IDs. The bundled question IDs run from 0 to 99. Unknown or repeated IDs stop the entire selection before inference.

The demo reads the prebuilt store once. P2 groups rows by table and content signature, handles deletions and flags conflicts. It keeps distinct versions even when marked invalid. The bundled store goes from 18,121 to 18,110 rows. Equal signatures can have different source quotes.

A `deleted` marker matches individual card fields (`agent`, `action`, `target`, `result`, `time_raw`, `text`, `verbatim`, a plain `quote` or its `原文` and `归一化` strings). A `table` marker can match a table in a quote. Field names, table labels and IDs are ignored. The source store stays intact.

For each saved route, BM25 retrieves up to ten records per hop. The runner prints up to three, then the answer used in the next query. The final score uses Lab normalized exact match. Both strings are lowercased, stripped of characters outside `a-z`, `0-9` and ASCII spaces, then trimmed. Internal spaces remain significant.

## Interpreting an interrupted run

If an answer request fails after retries or returns an empty or whitespace-only
answer, the demo stops before the next hop or question. It reports the question
and hop on stderr, exits with status 1 and omits the batch score. Earlier answers
may still appear in the output. Check the model service and rerun the selection.
A nonempty wrong answer such as `UNKNOWN` counts as an ordinary miss.

## Models and optional flags

| Selector | Configured model | Temperature / output limit | Requirement |
|---|---|---|---|
| `3b` | `qwen2.5-coder:3b` | 0 / 10 tokens | Local Ollama |
| `gpt` | `gpt-4o-mini` | 0.7 / 100 tokens | `OPENAI_API_KEY` |
| `deepseek` | `deepseek-flash` | 0.7 / 100 tokens | `DEEPSEEK_API_KEY` |

**Remote calls may incur charges.** Remote answer models receive retrieved evidence. Configure keys locally. Existing environment variables take precedence over `demo系统/.env`, then the root `.env`. Keep credentials out of version control.

- `--live` sends the original question to DeepSeek (`deepseek-chat`) for decomposition, even with `3b`. It requires `DEEPSEEK_API_KEY`. A missing key stops the run. If decomposition raises an exception, the runner warns and uses saved steps. A chain it cannot parse scores as incorrect.
- The default prompt includes a question card. `--template` replaces the card with a MemoryAgentBench query template. Use `--mab` only with `--template` and a trusted local checkout. Without an explicit path the loader uses `MAB_HOME` or an importable `utils.templates` module. An invalid directory, an unavailable template or a missing `{question}` placeholder stops the run before requests.

```shell
python -X utf8 demo系统/demo.py 3b 0 --template --mab "/path/to/MemoryAgentBench"
```
