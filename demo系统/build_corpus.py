"""从 MemoryAgentBench 数据集重建 chunk 原文 —— 给记忆插件验 C1（`text[start:end] == verbatim`）用。

为什么需要它：记忆插件只存行（四表），不存原文；没有 chunk 原文，`quotable` 的分母恒为空。
本脚本按 benchmark 自己的切法（`utils.eval_other_utils.chunk_text_into_sentences`，句子边界 + 4096 token）
重建 chunk，输出 `{chunk_id: text}`，喂给 `whale_memory quotable --source-texts`。

依赖：`datasets`、`nltk`（本地已有 punkt）、`tiktoken`；数据集缓存在 benchmark 的 `.hf_cache`（离线可读）。
用法：
    py -3 build_corpus.py --out chunks_mh262k.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BENCH = Path(os.environ.get("MAB_HOME", r"C:\path\to\MemoryAgentBench"))


def arrow_path() -> Path:
    """在 benchmark 的 HF 缓存里找 Conflict_Resolution 分片（hash 目录名会变，不写死）。"""
    hits = sorted((BENCH / ".hf_cache").rglob("memory_agent_bench-Conflict_Resolution.arrow"))
    if not hits:
        raise SystemExit("找不到 Conflict_Resolution.arrow（设 MAB_HOME 指向 MemoryAgentBench 根目录，先跑一次 benchmark 让它下载）")
    return hits[-1]


def load_context(sub_dataset: str = "factconsolidation_mh_262k") -> str:
    sys.path.insert(0, str(BENCH))
    import nltk

    nltk.download = lambda *a, **k: True  # 本地已有 punkt，别联网

    from datasets import Dataset

    ds = Dataset.from_file(str(arrow_path()))
    for row in ds:
        ids = (row.get("metadata") or {}).get("qa_pair_ids") or []
        if ids and ids[0].startswith(sub_dataset):
            return row["context"]
    raise SystemExit("找不到子集：" + sub_dataset)


def main() -> int:
    parser = argparse.ArgumentParser(description="重建 chunk 原文")
    parser.add_argument("--sub-dataset", default="factconsolidation_mh_262k")
    parser.add_argument("--chunk-size", type=int, default=4096, help="token 上限（训练/评测用的 4096）")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    sys.path.insert(0, str(BENCH))
    from utils.eval_other_utils import chunk_text_into_sentences

    context = load_context(args.sub_dataset)
    chunks = chunk_text_into_sentences(context, chunk_size=args.chunk_size)
    payload = {"ctx0_c%d" % i: text for i, text in enumerate(chunks)}
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print("chunks %d ｜ bytes %d ｜ out %s" % (len(payload), len(json.dumps(payload, ensure_ascii=False)), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
