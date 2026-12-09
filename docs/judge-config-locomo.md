# LoCoMo: which judge, and why we report two

LoCoMo's official metric is token-F1. LLM-as-judge scores published for LoCoMo are
**not comparable across papers unless the judge is the same** — the rubric, the model and
the treatment of abstentions move the number by far more than the architecture does.
This page states exactly which judge produced which number here, and publishes both
scripts so anyone can re-run them.

Both judges score the **same 1,986 answers**, one label per item (CORRECT / WRONG).

| | **judge v1 — the anchor** | **judge v2 — ours** |
|---|---|---|
| Origin | prompt reproduced verbatim from DeferMem (arXiv 2605.22411), Appendix B.4.3 — the instrument used by several published memory systems | same task, our own stricter reading |
| Model / temperature | `gpt-4o-mini`, `0.0` | `gpt-4o-mini`, `0.0` |
| Time clause | permissive ("same date or time period") | strict-dial variant: explicit mismatches (Tuesday ≠ Thursday, June 21 ≠ June 25) are WRONG |
| Abstentions | only the empty-gold rule (category 5 gets `gold = ""`) | **plus one mechanical rule outside the model**: if gold is non-empty and the prediction is a bare abstention phrase (`no information available`, `not mentioned`, …), the item is forced WRONG |
| Script | [`judges/judge-v1-defermem.py`](../judges/judge-v1-defermem.py) | [`judges/judge-v2-conservative.py`](../judges/judge-v2-conservative.py) |

**Why both.** v1 is the number outsiders can compare against other systems, so we quote it
first and never substitute v2 for it. v2 exists because v1 is generous by construction
("as long as it touches on the same topic"), and a bare *"no information available"* can
still pass for a positive answer. Reporting only v2 would make our own architecture look
worse than it is; reporting only v1 would hide that we know it is generous. So: **v1 is the
anchor, v2 is our stricter reading, and every table says which one a cell uses.**

**One trap worth naming: `gpt-4o-mini` plays two roles here.** It is the **judge** in every
row of the tables on this page, and it is also LoCoMo's official **answer** model. So
`0.8751 / 0.8711` is judge v1 *with `deepseek-chat` answers*, while `0.8998 / 0.8787` is the
**same judge v1** *with `gpt-4o-mini` answers* (also 0.8922 / 0.8927 for the older v0.1.x
calibration). These are not conflicting reports of one experiment: they are three
answer-model settings measured with one instrument, and the ~2 pp spread between the first
two is the answer model, not the judge. Any table that names only one of the two roles is
unreadable — state **judge model** and **answer model** together.

## Numbers (n = 1,986)

| Configuration | token-F1 | judge **v1** (anchor) | judge v2 (ours) |
|---|---|---|---|
| Raw turns, v0.2.0, `deepseek-chat` answers | 0.4781 | **0.8751** | 0.6732 |
| Pre-extraction, v0.2.0, `deepseek-chat` answers | 0.4906 | **0.8711** | 0.6576 |
| Raw turns, v0.2.0, **`gpt-4o-mini` answers** (LoCoMo's official model) | 0.4433 | **0.8998** | 0.6360 |
| Pre-extraction, v0.2.0, **`gpt-4o-mini` answers** (LoCoMo's official model) | 0.4424 | **0.8787** | 0.6098 |
| Raw turns, v0.1.x (previous calibration) | 0.4544 | **0.8922** | 0.6546 |
| Pre-extraction, v0.1.x (previous calibration) | 0.4519 | **0.8927** | 0.6234 |

Reading rules:

1. **Within a judge, the two architectures differ by 0.4–1.6 pp** — smaller than the
   ~2–3 pp you should assume as sampling noise at n = 1,986.
2. **Between judges, the same answers move by ~20 pp.** A 20-point gap between two
   rubrics is larger than any difference between the architectures compared here, which is
   why quoting a single judge without naming it makes the comparison meaningless.
3. Per-category (judge v1, v0.2.0) — zero-extraction: multi-hop 0.752, single-hop 0.907,
   temporal 0.771, open-domain 0.866, adversarial 0.971 (n = 282 / 321 / 96 / 841 / 446);
   pre-extraction: 0.752 / 0.900 / 0.833 / 0.845 / 0.982.

## Reproducing a judge run

```bash
pip install openai
export OPENAI_API_KEY=...            # never committed

JUDGE_IN=answers.json  JUDGE_OUT=v1.json  python judges/judge-v1-defermem.py
JUDGE_IN=answers.json  JUDGE_OUT=v2.json  python judges/judge-v2-conservative.py
```

`answers.json` is a list of `{sample_id, category, question, answer, prediction}`.
Both scripts print overall and per-category accuracy, and write one record per item
including the judge's one-sentence reason, so a disagreement can be inspected rather than
argued about.

## What is *not* claimed here

- We do not claim v1 is more correct than v2, or the reverse. They answer different
  questions: "would a generous grader accept this?" versus "would a strict grader accept a
  bare abstention as an answer?".
- We do not compare these numbers with papers that used a different judge prompt, a
  different judge model, or a different LoCoMo split. Same instrument or no comparison.
