#!/usr/bin/env python3
"""LoCoMo judge v1 — permissive, DeferMem-style.

This is the *external* judge: the prompt is reproduced verbatim from
DeferMem (arXiv 2605.22411), Appendix B.4.3 ("LoCoMo Judge Prompt"), which is
itself the judge used by several published memory systems.  We use it as an
anchor: readers can compare our numbers against the same instrument other
reports use, without having to trust a rubric we invented.

Settings (must be stated whenever these scores are quoted):
  - model: gpt-4o-mini
  - temperature: 0.0
  - adversarial (category 5) questions: gold is set to the empty string, so the
    "EMPTY gold" rule applies
  - one label per item: CORRECT / WRONG

Usage:
  JUDGE_IN=answers.json JUDGE_OUT=judged.json OPENAI_API_KEY=... python judge-v1-defermem.py

Input : JSON list of {sample_id, category, question, answer, prediction}
Output: JSON list of {sample_id, category, question, gold, prediction, label, reasoning}
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from openai import OpenAI

MODEL = os.environ.get("JUDGE_MODEL", "gpt-4o-mini")
WORKERS = int(os.environ.get("JUDGE_WORKERS", "6"))

JUDGE_SYSTEM = 'You must output only one JSON object with keys "reasoning" and "label".'

JUDGE_USER = """Your task is to label an answer to a question as "CORRECT" or "WRONG".

You will be given:

(1) a question posed by one user to another user,

(2) a gold ground-truth answer,

(3) a generated answer.

The point of the question is to ask about something one user should know about the other user based on their prior conversations.

The gold answer will usually be concise and short.

The generated answer might be much longer, but you should be generous with your grading: as long as it touches on the same topic as the gold answer, it should be counted as CORRECT.

For time-related questions, the gold answer will be a specific date, month, year, or time period.

The generated answer might be longer or use relative time references, but it should be counted as CORRECT as long as it refers to the same date or time period as the gold answer.

Even if the format differs, consider it CORRECT if it refers to the same date.

Special rule for EMPTY gold answer:

If the gold answer is an empty string, then the answer is CORRECT ONLY if the generated answer clearly indicates that the question cannot be answered based on the provided information.

Otherwise, it is WRONG.

Question: {{QUERY}}

Gold answer: {{GOLD_ANSWER}}

Generated answer: {{GENERATED_ANSWER}}

First, provide a short (one sentence) explanation of your reasoning, then finish with CORRECT or WRONG.

Do NOT include both CORRECT and WRONG in your response, or it will break the evaluation script.

Return your response in JSON format with two keys: "reasoning" for your explanation and "label" for CORRECT or WRONG."""


def judge_one(client, item):
    gold = "" if item["category"] == 5 else str(item.get("answer") or "")
    pred = str(item.get("prediction") or "")
    prompt = (JUDGE_USER
              .replace("{{QUERY}}", str(item["question"]))
              .replace("{{GOLD_ANSWER}}", gold)
              .replace("{{GENERATED_ANSWER}}", pred))
    label, reason = "PARSE_ERR", ""
    for _ in range(3):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": JUDGE_SYSTEM},
                          {"role": "user", "content": prompt}],
                temperature=0.0, max_tokens=200)
            txt = (resp.choices[0].message.content or "").strip()
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                obj = json.loads(m.group(0))
                label = str(obj.get("label", "")).upper()
                reason = str(obj.get("reasoning", ""))[:120]
            else:
                if "WRONG" in txt.upper():
                    label = "WRONG"
                elif "CORRECT" in txt.upper():
                    label = "CORRECT"
                reason = txt[:120]
            if label in ("CORRECT", "WRONG"):
                break
        except Exception as e:  # noqa: BLE001
            label, reason = "ERR:%s" % type(e).__name__, str(e)[:80]
    return {"sample_id": item.get("sample_id"), "category": item["category"],
            "question": item["question"], "gold": gold, "prediction": pred,
            "label": label, "reasoning": reason}


def main():
    src = os.environ.get("JUDGE_IN")
    dst = os.environ.get("JUDGE_OUT")
    if not src or not dst:
        raise SystemExit("set JUDGE_IN and JUDGE_OUT")
    rows = json.load(open(src, encoding="utf-8"))
    limit = os.environ.get("JUDGE_LIMIT")
    if limit:
        rows = rows[:int(limit)]
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"), max_retries=3, timeout=60.0)
    print("judge v1 (DeferMem B.4.3): %d items, model=%s, temp=0" % (len(rows), MODEL), flush=True)

    out, done = [], 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(judge_one, client, item) for item in rows]
        for fut in as_completed(futures):
            out.append(fut.result())
            done += 1
            if done % 200 == 0:
                print("... %d/%d" % (done, len(rows)), flush=True)

    correct = sum(1 for r in out if r["label"] == "CORRECT")
    print("\n===== judge v1 (permissive, DeferMem B.4.3): %.4f (n=%d) ====="
          % (correct / max(1, len(out)), len(out)))
    by_cat = {}
    for r in out:
        by_cat.setdefault(r["category"], []).append(1 if r["label"] == "CORRECT" else 0)
    for c in sorted(by_cat):
        v = by_cat[c]
        print("  cat%d: %.4f (n=%d)" % (c, sum(v) / len(v), len(v)))
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", dst)


if __name__ == "__main__":
    sys.exit(main())
