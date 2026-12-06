# -*- coding: utf-8 -*-
"""
our_system —— 我们的记忆系统（抽取器）接入 MemoryAgentBench 的薄适配。

1. memorize：把 benchmark 喂来的 chunk **攒起来**，第一次 query 时**并发**交给抽取器 extract()
   （chunk 独立、可并行；改前是逐段串行）。
2. query：折叠去重（_fold_latest：只去逐字重复、不按版本删行），BM25+向量+RRF 混合检索，再 **LLM 重排**（RankGPT 式
   listwise，照 sunnweiwei/RankGPT 的 permutation_pipeline），拼进 prompt 交给 gpt-4o-mini 作答。
3. 不夹带：不做翻译 / 兜底 / 重排之外的重排。

⑤ memory_construction_time 语义：从「检索耗时」改成「累计抽取耗时」。
"""

import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# l1test 根：our_system.py -> methods -> MemoryAgentBench -> l1test
L1TEST = Path(__file__).resolve().parent
EXTRACTOR_DIR = L1TEST / "抽取器"
if str(EXTRACTOR_DIR) not in sys.path:
    sys.path.insert(0, str(EXTRACTOR_DIR))

SCHEMA_PATH = EXTRACTOR_DIR / "schema.json"
RULES_PATH = EXTRACTOR_DIR / "extract_rules.json"


_PREP = ("by", "in", "to", "at", "of", "with", "from", "on", "for", "under")
_STOP = ("the", "a", "an")


def _fact_subject(row):
    """事实身份键 = 等式主语 + 关系（copula 用主语，relation 用主语|动词短语）。
    确定性 regex 抠，不靠 LLM 填离散字段。"""
    eq = str(row.get("等式") or row.get("左值指标名") or "").strip()
    m = re.match(r"(.*?)\s+(is|was|plays|speaks|works|died|worked)\b", eq)
    if not m:
        return eq.strip().lower()
    subj = m.group(1).strip().lower()
    verb = m.group(2)
    right = eq[m.end():].strip()
    rw = [w for w in right.lower().split() if w not in _STOP]
    if not any(w in _PREP for w in rw[:3]):
        return subj
    phrase = []
    for w in right.lower().split():
        phrase.append(w)
        if w in _PREP:
            break
    vp = " ".join(phrase).strip()
    if verb in ("plays", "speaks", "works", "died", "worked"):
        vp = verb + " " + vp
    return subj + "|" + vp


def _item_key(row, table):
    """item 键 = 4 表自身主键（metrics 用指标名、facts 用等式主语）。"""
    if table == "metrics":
        return "metric:" + str(row.get("指标名", ""))
    if table == "facts":
        return "fact:" + _fact_subject(row)
    return None


def _row_sig(row):
    """内容指纹：**同内容才算重复**（判真/判新不在这里做，放在检索与作答侧）。

    ⚠️ 取法与插件 `whale_memory.model.text_of()` **必须一致** —— 两个入口对「什么算同一行」
    的定义一旦分叉，同一份库就会给不同答案（`tmp\test_fold_p2.py` 用同一份 fixture 交叉验）。
    """
    t = row.get("table")
    if t == "facts":
        body = str(row.get("等式") or "")
    elif t == "metrics":
        body = "%s = %s" % (row.get("指标名", ""), row.get("值", ""))
    elif t == "cards":
        body = "%s | %s" % (row.get("action", ""), row.get("result", ""))
    elif t == "identities":
        body = str(row.get("完整原文写法") or row.get("名称") or "")
    else:  # raw 及其他
        body = str(row.get("verbatim") or row.get("text") or "")
    return (t, body)


def _mentions(blob, obj):
    """`deleted` 的 object 是不是**作为一个词**出现在这一行里（与插件同一口径）。

    ⚠️ 旧写法是裸子串：`object="a"` 会命中几乎所有 card（M3 复审 2026-12-07 第 1 条；
    插件侧 `whale_memory/fold.py:_mentions` 已经改过，两个入口对同一份库要给出同一答案）。
    ASCII 走词边界；CJK 没有词边界，仍用子串但要求长度 ≥2，避免单字误伤。
    """
    if not obj:
        return False
    if re.fullmatch(r"[0-9a-z_\-./ ]+", obj):
        return re.search(r"(?<![0-9a-z_\-./])%s(?![0-9a-z_\-./])" % re.escape(obj), blob) is not None
    return len(obj) >= 2 and obj in blob


def _fold_latest(rows):
    """折叠 = **只去逐字重复**，不按版本/时间删行（P2，2026-12-06 维护者拍）。

    为什么不再「留最新」：旧策略在这个事实冲突语料上系统性删掉真值 ——
    折叠后金标在库 90/100，不折叠 100/100，而覆盖@10 两者都是 15
    ⇒ 删行零收益、白丢 10% 金标（流水 1205-25 / 1206-4 / 1206-5）。
    做法与 VersionRAG（arXiv 2510.08109）/ bitemporal 一致：**版本留在库里**，
    判真、判新放到检索与作答侧。
    逐字重复只留 `_version` 最新的那份；同键多值不删，只标 `conflict=True`。
    """
    deleted_objs = set()
    for r in rows:
        if r.get("table") == "deleted":
            obj = r.get("object")
            if obj:
                deleted_objs.add(str(obj).lower())
    picked = {}
    order = []
    for r in rows:
        t = r.get("table")
        if t == "deleted":
            continue
        if t == "cards" and deleted_objs:
            txt = json.dumps(r, ensure_ascii=False, default=str).lower()
            if any(_mentions(txt, obj) for obj in deleted_objs):
                continue
        sig = _row_sig(r)
        old = picked.get(sig)
        if old is None:
            picked[sig] = r
            order.append(sig)
        elif (r.get("_version") or 0) >= (old.get("_version") or 0):
            picked[sig] = r
    out = [picked[s] for s in order]

    # 同键多值：不删，只标冲突（下游据此知道「这条有争议」，别当成唯一真值）
    values = {}
    for r in out:
        k = r.get("_item_key")
        if r.get("table") in ("facts", "metrics") and k:
            values.setdefault(k, set()).add(_row_sig(r))
    for i, r in enumerate(out):
        k = r.get("_item_key")
        want = bool(r.get("table") in ("facts", "metrics") and k and len(values.get(k, ())) > 1)
        # ⚠️ 先清零再标（M3 复审第 5 条）：只 `dict(r, conflict=True)` 的话，同一批行折两次
        # 会把上一次留下的 True 粘住；插件侧 `fold_latest` 已经是「先清零」。
        if bool(r.get("conflict")) != want:
            out[i] = dict(r, conflict=want)
    return out


def _append_entities(agent, entities):
    """把一批抽取结果（四表行）及原文 fallback 追加进 agent.rows。"""
    if not isinstance(entities, dict):
        entities = {}
    for table in ("metrics", "facts", "cards", "identities"):
        for row in entities.get(table, []):
            if not isinstance(row, dict):
                continue
            key = _item_key(row, table)
            new_ver = len(agent.rows)
            vf = row.get("time_norm")
            row["_item_key"] = key
            row["_version"] = new_ver
            row["valid_from"] = vf
            row["valid_to"] = None
            row["invalidated_at"] = None
            if table in ("metrics", "facts") and key:
                for old in agent.rows:
                    if (old.get("table") == table and old.get("_item_key") == key
                            and old.get("invalidated_at") is None):
                        old["invalidated_at"] = new_ver
                        old["valid_to"] = vf
            agent.rows.append({"table": table, **row})

    for row in (entities.get("raw") or []):
        if not isinstance(row, dict):
            continue
        new_ver = len(agent.rows)
        row["_item_key"] = row.get("_item_key") or row.get("source_chunk_id")
        row["_version"] = new_ver
        row["valid_to"] = None
        row["invalidated_at"] = None
        agent.rows.append({**row, "table": "raw"})

def _fallback_entities(context_id, seq, text):
    """一片抽取失败 / 抽回空时的兜底：**原文进 raw 表**（`#1`）。

    ⚠️ `抽取位置: 0` 是必须的：`model.span_of` 只有拿到字符偏移才给 `level=char`，
    否则 `is_quotable` 恒 False —— 兜底行就变成「能检索、不可引用」，引用链断在这里。
    兜底行的 verbatim 就是**整片原文**，所以偏移恒为 0（`text[0:len(text)] == text`）。
    四个调用点（异常 / 空结果 / future 异常 / 结果缺失）共用这一个函数，
    以前是同一段 dict 抄 4 遍，改一处容易漏三处。
    """
    return {
        "raw": [{
            "verbatim": text,
            "text": text,
            "source_chunk_id": "ctx%d_c%d" % (context_id or 0, seq or 0),
            "抽取位置": 0,
            "valid_from": None,
        }]
    }


def _extract_one(agent, context_id, seq, text):
    """抽一段 chunk，返回 (entities, dt)；异常或空结果时按原文 fallback。"""
    chunk = {"source_chunk_id": "ctx%d_c%d" % (context_id or 0, seq),
             "text": text, "time_ref": ""}
    fallback = _fallback_entities(context_id, seq, text)
    t0 = time.time()
    try:
        result = agent.ex.extract(chunk, agent.schema, rules=agent.rules)
        entities = (result or {}).get("entities", {})
        if not isinstance(entities, dict):
            entities = {}
        has_rows = False
        for table in ("metrics", "facts", "cards", "identities"):
            rows = entities.get(table) or []
            if (isinstance(rows, (list, tuple))
                    and any(isinstance(row, dict) for row in rows)):
                has_rows = True
                break
        if not has_rows:
            entities = fallback
            print("[our_system] 第 %d 片 chunk 抽取失败（结果为空），已按原文入库" %
                  (seq + 1), file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print("[our_system] 第 %d 片 chunk 抽取失败，已按原文入库: %s" %
              (seq + 1, e), file=sys.stderr)
        entities = fallback
    return entities, time.time() - t0

def _extract_pending(agent):
    """把攒下的 chunk 并发抽完，按原顺序合并进 agent.rows（保 _version 的 serial 语义）。"""
    chunks = agent._pending_chunks
    agent._pending_chunks = []
    if not chunks:
        return
    results = [None] * len(chunks)
    with ThreadPoolExecutor(max_workers=min(len(chunks), 8)) as ex:
        futs = {ex.submit(_extract_one, agent, c["context_id"], c["seq"], c["text"]): i
                for i, c in enumerate(chunks)}
        for fut in as_completed(futs):
            i = futs[fut]
            try:
                results[i] = fut.result()
            except Exception as e:  # noqa: BLE001
                c = chunks[i]
                results[i] = (_fallback_entities(c.get("context_id"), c.get("seq"), c["text"]), 0.0)
                print("[our_system] 第 %d 片 chunk 抽取失败，已按原文入库: %s" %
                      (c["seq"] + 1, e), file=sys.stderr)
    for i, (c, r) in enumerate(zip(chunks, results)):
        if r is None:
            entities = _fallback_entities(c.get("context_id"), c.get("seq"), c["text"])
            dt = 0.0
            print("[our_system] 第 %d 片 chunk 抽取失败，已按原文入库" %
                  (c["seq"] + 1), file=sys.stderr)
        else:
            entities, dt = r

        is_fallback = isinstance(entities, dict) and bool(entities.get("raw"))
        if not is_fallback:
            has_rows = False
            if isinstance(entities, dict):
                for table in ("metrics", "facts", "cards", "identities"):
                    rows = entities.get(table) or []
                    if (isinstance(rows, (list, tuple))
                            and any(isinstance(row, dict) for row in rows)):
                        has_rows = True
                        break
            if not has_rows:
                entities = _fallback_entities(c.get("context_id"), c.get("seq"), c["text"])
                is_fallback = True
                print("[our_system] 第 %d 片 chunk 抽取失败（结果为空），已按原文入库" %
                      (c["seq"] + 1), file=sys.stderr)

        agent._extract_time += dt
        agent._n_chunks += 1
        _append_entities(agent, entities)
        if not is_fallback:
            print("[our_system] chunk %d extract %.1fs (累计 %.0fs)" %
                  (c["seq"] + 1, dt, agent._extract_time), file=sys.stderr)

# ---------------- query 模板（benchmark 的硬前提；见 docs/评测配置与数字-20261207.md §2） ----------------
# ⚠️ **谁套模板是有分工的，两边都套就重复了**：
#   - 走 MemoryAgentBench 框架时，`conversation_creator.py:184` 已经用
#     `get_template(sub_dataset, "query", agent_name)` 把模板套好，再把 message 交给 `handle_our_agent`
#     ⇒ `handle_our_agent` 里**不要**再套；
#   - `demo.py` / `tmp\` 脚本是**绕过框架**直接调 `_direct_answer` 的，必须自己套。
#     不套 = 裸问题：多跳实测 24/100、弃权 52%（`docs/评测配置与数字-20261207.md` §3 反例）。
# 默认不套（与旧行为逐字一致）；显式设 `agent.query_template=<模板串>`，
# 或设环境变量 `OUR_SYSTEM_QUERY_TEMPLATE=1` 让它自己去取。
QUERY_TEMPLATE_ENV = "OUR_SYSTEM_QUERY_TEMPLATE"


def load_query_template(sub_dataset, agent_name, mab_home=""):
    """从 MemoryAgentBench 的 `utils.templates` 取 query 模板；取不到返回 `""`（不抛）。

    mab_home：MemoryAgentBench 根目录（也可用环境变量 `MAB_HOME`）；为空就只试已装的 import。
    """
    import importlib
    if mab_home and mab_home not in sys.path:
        sys.path.insert(0, mab_home)
    try:
        mod = importlib.import_module("utils.templates")
    except Exception:  # noqa: BLE001  没装 / 路径不对，都算「没有」
        return ""
    try:
        return mod.get_template(sub_dataset, "query", agent_name) or ""
    except Exception:  # noqa: BLE001
        return ""


def apply_query_template(agent, question):
    """把 query 模板套在问题上。没模板 / 没开启 ⇒ **原样返回问题**（旧行为）。

    开关顺序：`agent.query_template`（显式字符串；`""` ＝ 明确关闭）＞ 环境变量 ＞ 不套。
    取到的模板会缓存在 agent 上（含「取不到」的 `""`），每题不再重复 import。
    """
    tpl = getattr(agent, "query_template", None)
    if tpl is None:
        on = os.environ.get(QUERY_TEMPLATE_ENV, "").strip().lower() in ("1", "true", "yes")
        if not on:
            return question
        tpl = load_query_template(getattr(agent, "sub_dataset", "") or "",
                                  getattr(agent, "agent_name", "") or "",
                                  os.environ.get("MAB_HOME", ""))
        agent.query_template = tpl
    if not tpl:
        return question
    return tpl.replace("{question}", question)


def initialize_our_agent(agent, agent_config=None):
    config = agent_config or {}
    agent.retrieve_num = config.get("retrieve_num", 10)
    agent.rows = []
    agent._chunk_seq = 0
    agent._pending_chunks = []   # 并行抽取：先攒后抽
    agent._extract_time = 0.0    # ⑤ 累计抽取耗时（memorize 阶段）
    agent._n_chunks = 0
    agent._bm25 = None
    agent._bm25_texts = None
    agent._emb_model = None
    agent._emb_failed = False    # 向量模型加载失败就永久退回 BM25-only
    agent._retr_cache = None     # 检索缓存：BM25 索引 + 整库向量只建一次（治每题全库重编码 ~60s）
    # query 模板：None=未指定（交给 apply_query_template 按环境变量决定）；""=明确关闭
    agent.query_template = config.get("query_template")
    # 显式加载 l1test\.env，确保 DEEPSEEK_API_KEY 进环境（抽取器走 DeepSeek）
    try:
        from dotenv import load_dotenv
        load_dotenv(str(L1TEST / ".env"))
    except Exception:
        pass
    import extract as ex
    agent.ex = ex
    agent.schema = ex.load_json(str(SCHEMA_PATH), "schema")
    agent.rules = ex.load_rules(agent.schema, str(RULES_PATH))
    print("\n[our_system] extractor loaded\n")


# ---------------- 检索：多字段 BM25（subject 3:1 body）+ 向量 + RRF ----------------
# 依据 ADR-079（ruflo）：json 字段名污染 + bi-encoder 小语料噪声 是「噪声事实顶替」两个元凶；
# subject 短字段单独建 IDF 才救回信号。tokenizer：ASCII 只留 a-z0-9_-/.、长度≥3、去停用词；
# **CJK 走 bigram**（`#6`：只留 ASCII 时中文整段被切空，BM25 对中文语料整体失效）。
_TOKEN_RE = re.compile(r"[a-z0-9_\-/.]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_STOPWORDS = frozenset({
    "the", "a", "an", "of", "in", "to", "at", "for", "with", "on", "by", "from",
    "is", "was", "are", "were", "be", "been", "and", "or", "that", "this",
    "it", "its", "as", "has", "have", "had", "which", "who", "what", "where",
    "when", "how", "do", "does", "did", "not", "no", "he", "she", "they", "we",
    "you", "i",
})


def _tokenize(text):
    """干净分词：ASCII 只留 a-z0-9_-/.、长度≥3、去停用词（治字段名污染 + 高频词稀释）；
    CJK 切 bigram（治中文整段被切空 —— `#6`）。bigram 实现抄 `whale_memory/bm25.py`：
    单字 run 保留该字本身（`range(max(1, len-1))`），不把单字丢掉。"""
    text = str(text or "").lower()
    out = [t for t in _TOKEN_RE.findall(text)
           if len(t) >= 3 and t not in _STOPWORDS]
    for run in _CJK_RE.findall(text):
        out.extend(run[i:i + 2] for i in range(max(1, len(run) - 1)))
    return out

def _subject_body(row):
    """(subject, body)：subject=高信号短字段（3 权），body=长内容（1 权）。"""
    t = row.get("table")
    if t == "raw":
        return ("", str(row.get("verbatim") or row.get("text") or ""))
    if t == "facts":
        return (str(row.get("左值指标名") or ""), str(row.get("等式") or ""))
    if t == "metrics":
        return (str(row.get("指标名") or ""), "%s = %s" % (row.get("指标名", ""), row.get("值", "")))
    if t == "cards":
        return (str(row.get("action") or ""), "%s | %s" % (row.get("action", ""), row.get("result", "")))
    return (str(row.get("名称") or row.get("完整原文写法") or ""), "")

def _build_retrieval_cache(agent, rows):
    """把检索要用的「BM25 索引 + 整库向量」一次建好缓存；之后每题只算 query 侧。
    之前每题全库重编码（16k 条 ~60s），是 262k 复测 1h 的主因（照 FAISS「索引一次、查询多次」）。"""
    from rank_bm25 import BM25Okapi
    subj_strs, body_strs = [], []
    for r in rows:
        s, b = _subject_body(r)
        subj_strs.append(s)
        body_strs.append(b)
    subj_tok = [_tokenize(s) for s in subj_strs]
    body_tok = [_tokenize(b) for b in body_strs]
    subjects = [st or bt for st, bt in zip(subj_tok, body_tok)]
    bodies = [bt or st for st, bt in zip(subj_tok, body_tok)]
    bm25_s = BM25Okapi(subjects) if subjects else None
    bm25_b = BM25Okapi(bodies) if bodies else None
    ce = None
    if not agent._emb_failed:
        try:
            if agent._emb_model is None:
                from sentence_transformers import SentenceTransformer
                agent._emb_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
            # 向量侧用正文（body 等式为主，空则回退 subject），不再喂整条 json
            vec_texts = [b or s for s, b in zip(subj_strs, body_strs)]
            ce = agent._emb_model.encode(vec_texts, normalize_embeddings=True)
        except Exception as e:  # noqa: BLE001
            print("[our_system] vector model failed, fallback to BM25-only: %s" % e,
                  file=sys.stderr)
            agent._emb_failed = True
    agent._retr_cache = {"n": len(rows), "bm25_s": bm25_s, "bm25_b": bm25_b, "ce": ce}
    return agent._retr_cache


def _hybrid_retrieve(agent, message, rows):
    """多字段 BM25（subject 3:1 body 各自建 IDF）+ 向量 + RRF 混合检索。
    BM25 索引与整库向量只建一次（缓存复用），每题只算 query 编码 + 点积。"""
    cache = agent._retr_cache
    if cache is None or cache.get("n") != len(rows):
        cache = _build_retrieval_cache(agent, rows)
    n = cache["n"]
    bm25_s, bm25_b, ce = cache["bm25_s"], cache["bm25_b"], cache["ce"]
    q = _tokenize(message)
    if bm25_s is not None and q:
        ss = bm25_s.get_scores(q)
        bb = bm25_b.get_scores(q) if bm25_b is not None else [0.0] * n
        bm25_scores = [3.0 * a + 1.0 * b for a, b in zip(ss, bb)]
    else:
        bm25_scores = [0.0] * n

    vec_sims = None
    if ce is not None:
        try:
            qe = agent._emb_model.encode([message], normalize_embeddings=True)[0]
            vec_sims = ce @ qe
        except Exception as e:  # noqa: BLE001
            print("[our_system] query encode failed, fallback to BM25-only: %s" % e,
                  file=sys.stderr)
            cache["ce"] = None

    if vec_sims is not None:
        bm25_order = sorted(range(n), key=lambda i: -float(bm25_scores[i]))
        vec_order = sorted(range(n), key=lambda i: -float(vec_sims[i]))
        bm25_rank = {i: r for r, i in enumerate(bm25_order, 1)}
        vec_rank = {i: r for r, i in enumerate(vec_order, 1)}
        scores = {i: 1.0 / (60 + bm25_rank[i]) + 1.0 / (60 + vec_rank[i]) for i in range(n)}
    else:
        scores = {i: float(bm25_scores[i]) for i in range(n)}
    order = sorted(range(n), key=lambda i: -scores[i])
    return order


# ---------------------------------------------------------------- LLM 重排（RankGPT 式，纯排序）
# ⚠️ 旧标题写的是「LLM 重排 + 去重（+ 同主语留最新）」：去重已经挪到存储侧折叠（P2），
#    这里只排序、不选版本（2026-12-06 把标题改齐，别再被旧标题误导）。

def _card_pos(r):
    """抽卡片的原文位置（抽取位置），用于排序（旧→新）。"""
    if isinstance(r, dict):
        try:
            return int(r.get("抽取位置") or 0)
        except (TypeError, ValueError):
            return 0
    return 0


def _card_summary(r):
    """卡片的自然语言一句话总结（给重排/去重 LLM 读，只看这一句，不看 json 字段名）。"""
    t = r.get("table")
    if t == "facts":
        return str(r.get("等式") or r.get("左值指标名") or "")
    if t == "metrics":
        return "%s = %s" % (r.get("指标名", ""), r.get("值", ""))
    if t == "cards":
        return "%s | %s" % (r.get("action", ""), r.get("result", ""))
    return str(r.get("名称") or r.get("完整原文写法") or "")


def _build_rerank_prompt(query, summaries):
    """纯排序：按相关度从高到低排。去重已由存储侧确定性主语折叠做完，这里只排序。"""
    num = len(summaries)
    parts = ["query: %s" % query, ""]
    parts.append("下面有 %d 张记忆卡片（每张编号 [i]，内容=一句自然语言总结）：" % num)
    for i, s in enumerate(summaries, 1):
        parts.append("[%d] %s" % (i, " ".join(s.split())[:300]))
    parts.append("")
    parts.append("注意：卡片中有很多出乎常识的东西，不许按照自己的世界知识进行排序。")
    parts.append("任务：浏览每张记忆卡片，判断与 query 的相关度，按相关度从高到低排序。")
    parts.append("任务内容只为排序，不要偏离，不要解释排序理由，最终排序完成后结束轮次。输出格式 [] > []。")
    return "\n".join(parts)


def _parse_rank(text, num):
    """解析 LLM 输出的排序编号（去重 + 补漏，保证是全排列）。"""
    order = []
    for d in re.findall(r"\d+", text):
        i = int(d) - 1
        if 0 <= i < num and i not in order:
            order.append(i)
    order += [i for i in range(num) if i not in order]
    return order


def _llm_rerank(agent, query, rows):
    """对 top-K 行做 listwise **纯排序**（去重已在存储侧 P2 折叠做完，这里不选版本）。
    返回重排后的行列表（LLM 给序）。失败则原序。

    ⚠️ 旧版 docstring 写的是「排序+留最新」，但 prompt 早在 1124 就改成「只排序」了
    —— 代码与注释不一致，2026-12-06 改齐（以代码为准）。"""
    if len(rows) <= 1:
        return list(rows)
    if os.environ.get("OUR_SYSTEM_MECH_RERANK", "").strip() in ("1", "true", "yes"):
        return list(rows)
    sorted_rows = sorted(rows, key=_card_pos)
    summaries = [_card_summary(r) for r in sorted_rows]
    try:
        import deepseek_api
        resp = deepseek_api.call(_build_rerank_prompt(query, summaries),
                                 temperature=0.0, max_tokens=500,
                                 response_format_json=False,
                                 disable_thinking=True)
        order = _parse_rank(resp.get("text") or "", len(summaries))
        return [sorted_rows[i] for i in order]
    except Exception as e:  # noqa: BLE001
        print("[our_system] rerank failed, keep original order: %s" % e, file=sys.stderr)
        return list(rows)


# ---------------------------------------------------------------- ⚠️ 已下线（未接线）：旧的「抽候选 → 按 serial 取最新」
# 1124 已回退成「一步作答」（候选抽取把 produced/developed 谓词搞混，见流水 1117-22）。
# 保留这两段只为对照实验；**当前调用链不经过它们**（别误以为作答还在按 serial 选版本）。
# 注意：按 serial 取最新 = 取「插入更晚」的那条，在本语料里恰好是干扰项 —— 这也是 P2 的心结所在。

CANDIDATE_PROMPT = """You are given retrieved items from a knowledge pool. Each item has a FRESHNESS marker (the prefix integer) — higher marker = newer version.

Your job: identify EVERY item that DIRECTLY answers the question, and extract the answer entity from each.

Do NOT compare freshness markers. Do NOT pick a "best" one. Include ALL items that match.

Rules:
1. An item directly answers the question only if BOTH its subject AND its predicate exactly match what the question asks about. The predicate noun used in the question (e.g., "spouse", "sport", "profession", "religion") must be the same noun used in the item. Related-but-different predicates do NOT match.
2. The subject named in the question must appear verbatim in the matching item. A different entity with a similar name does NOT match.
3. If a subject has multiple conflicting values (e.g., the same person with two different values at different freshness markers), INCLUDE BOTH as separate candidates. Do not pick.
4. If no item answers the question, return an empty list.
5. Copy the item's text verbatim into `fact_text`.

Question: {question}

Items:
{pool}

Return ONLY valid JSON: {"candidates": [{"serial": <int>, "fact_text": "<verbatim>", "answer_entity": "<extracted>"}, ...]}"""


def _format_pool(rows):
    """把 top-K 行格式化成「序号. 等式」的知识池（序号 = _version 即插入序 ≈ 基准 serial）。"""
    lines = []
    for r in rows:
        serial = r.get("_version") if isinstance(r.get("_version"), int) else 0
        text = str(r.get("等式") or r.get("左值指标名") or "").strip()
        lines.append("%d. %s" % (serial, text))
    return "\n".join(lines)


def _extract_candidates(agent, query, rows):
    """LLM 抽候选：只找语义匹配项、不选赢家（照 CAR CANDIDATE_PROMPT）。返回 (candidates, in_tok, out_tok)。"""
    pool = _format_pool(rows)
    try:
        resp = agent._create_oai_client().chat.completions.create(
            model=agent.model,
            response_format={"type": "json_object"},
            temperature=0.0,
            messages=[{"role": "user",
                       "content": CANDIDATE_PROMPT.replace("{question}", query).replace("{pool}", pool)}],
        )
        raw = resp.choices[0].message.content or "{}"
        candidates = json.loads(raw).get("candidates", [])
        in_tok = resp.usage.prompt_tokens
        out_tok = resp.usage.completion_tokens
    except Exception:  # noqa: BLE001 —— 解析/调用失败返空，交给兜底
        return [], 0, 0
    out = [c for c in candidates if isinstance(c, dict) and c.get("answer_entity")]
    return out, in_tok, out_tok


def _freshness_pick(candidates):
    """确定性执行「取最新」：serial 最大者胜（照 CAR max(candidates, key=serial)）。"""
    if not candidates:
        return ""
    chosen = max(candidates, key=lambda c: c.get("serial") if isinstance(c.get("serial"), int) else 0)
    return str(chosen.get("answer_entity") or "").strip()




def _mech_answer(row):
    """机械作答：从事实的「等式」里确定性抠出答案对象（copula 优先 + last-preposition 规则），不调 LLM。"""
    eq = str(row.get("等式") or "").strip().rstrip(".").strip()
    if not eq:
        return ""
    m = re.search(r"\b(is|was)\b", eq)
    if not m:
        m = re.search(r"\b(plays|speaks|works|died|worked|founded|produced|performed|located|associated|employed|affiliated|married|educated|born)\b", eq)
    if not m:
        return eq
    tail = eq[m.end():].strip()
    tail = re.sub(r"^(?:a|an|the)\s+", "", tail)
    best = -1
    for p in (" of ", " by ", " to ", " at ", " in ", " from ", " under ", " for ", " as ", " with "):
        idx = tail.rfind(p)
        if idx > best:
            best = idx + len(p)
    if best > 0:
        return tail[best:].strip()
    return tail

def _direct_answer(agent, message, final_rows, chain=None):
    """一步作答。返回 (text, in_tok, out_tok)。chain 可选：[(子问题, 中间答案)] 拼在记忆前。"""

    if os.environ.get("OUR_SYSTEM_MECH_ANSWER", "").strip() in ("1", "true", "yes"):
        if final_rows:
            return (_mech_answer(final_rows[0]), 0, 0)
        return ("", 0, 0)

    mem_lines = []
    if chain:
        mem_lines.append("Resolved intermediate steps (sub-question -> answer):")
        mem_lines.extend("%s -> %s" % (q, a) for q, a in chain)
        mem_lines.append("")
    mem_lines += ["Memory %d:\n%s" % (i + 1, json.dumps(r, ensure_ascii=False, default=str))
                  for i, r in enumerate(final_rows)]
    memory_string = "\n".join(mem_lines)
    ask = (memory_string + "\n" + message) if memory_string else message

    try:
        from utils.templates import get_template
        from utils.eval_data_utils import format_chat
        system_message = get_template(agent.sub_dataset, "system", agent.agent_name)
        format_message = format_chat(message=ask, system_message=system_message)
    except ImportError:
        system_message = "You are a helpful assistant that can read the context and memorize it for future retrieval."
        format_message = [
            {"role": "system", "content": system_message},
            {"role": "user", "content": ask}
        ]
    # 机场掉线（SSL EOF）会抛 APIConnectionError：答不出返空（该题计错），别让整轮崩掉
    for attempt in range(3):
        try:
            kwargs = dict(
                model=agent.model,
                messages=format_message,
                temperature=agent.temperature,
                max_tokens=agent.max_tokens,
            )
            if "deepseek" in agent.model:
                kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
            response = agent._create_oai_client().chat.completions.create(**kwargs)
            return (response.choices[0].message.content or "",
                    response.usage.prompt_tokens, response.usage.completion_tokens)
        except Exception as e:  # noqa: BLE001
            if attempt < 2:
                print("[our_system] answer retry %d/3 after %s: %s"
                      % (attempt + 1, type(e).__name__, str(e)[:120]), file=sys.stderr)
                time.sleep(10)
                continue
            print("[our_system] answer gave up after 3 attempts: %s"
                  % type(e).__name__, file=sys.stderr)
            return ("", 0, 0)
    return ("", 0, 0)


# ---------------------------------------------------------------- Self-Ask 式迭代（多跳：首答→自评→子问题→再检索→重答）

SELFCHECK_PROMPT = """You are checking whether an answer to a question is fully supported by retrieved memory facts.

Question: {question}
Current answer: {answer}

Resolved intermediate steps:
{chain}

Retrieved memory facts:
{facts}

Decide:
- If the answer is definitely correct and fully supported, reply {"ok": true}.
- Otherwise (e.g. a multi-hop question whose intermediate entity is still missing), reply {"ok": false, "followup": "<ONE single-hop sub-question naming concrete entities>"}.

Return a json object and nothing else."""


ANSWER_SHORT_PROMPT = """Given the memory facts, answer the question with ONLY the answer entity (no explanation, no extra punctuation). Answer ONLY from the memory facts — do NOT use your own world knowledge (many facts here contradict the real world).

Question: {question}

Memory facts:
{facts}

Answer:"""


def _chat(agent, messages, max_tokens=300, temperature=0.0, json_mode=False):
    """简单 OpenAI-compatible 调用，返回 (text, in_tok, out_tok)；失败 ("", 0, 0)。"""
    try:
        kwargs = dict(model=agent.model, messages=messages,
                      temperature=temperature, max_tokens=max_tokens)
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if "deepseek" in agent.model:
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        resp = agent._create_oai_client().chat.completions.create(**kwargs)
        return (resp.choices[0].message.content or "",
                resp.usage.prompt_tokens, resp.usage.completion_tokens)
    except Exception as e:  # noqa: BLE001
        print("[our_system] chat failed: %s" % e, file=sys.stderr)
        return ("", 0, 0)


def _facts_text(rows, limit=20):
    """行 → 「一行一条自然语言」给 LLM 读（复用 _card_summary，只看这句不看 json 字段名）。"""
    return "\n".join(_card_summary(r) for r in rows[:limit]) or "(none)"


def _chain_text(chain):
    return "\n".join("%s -> %s" % (q, a) for q, a in chain) or "(none yet)"


def _selfcheck(agent, question, answer, facts_rows, chain):
    """自评：答案是否充分。返回 (dict, in_tok, out_tok)。解析失败按 {ok:true}（不折腾）。"""
    raw, in_tok, out_tok = _chat(
        agent,
        [{"role": "user", "content": SELFCHECK_PROMPT.replace("{question}", question)
          .replace("{answer}", answer).replace("{chain}", _chain_text(chain))
          .replace("{facts}", _facts_text(facts_rows))}],
        max_tokens=300, json_mode=True)
    try:
        return json.loads(raw), in_tok, out_tok
    except Exception:  # noqa: BLE001
        return {"ok": True}, in_tok, out_tok


def _answer_short(agent, question, facts_rows):
    """子问题短答（只回实体）。返回 (text, in_tok, out_tok)。"""
    return _chat(
        agent,
        [{"role": "user", "content": ANSWER_SHORT_PROMPT.replace("{question}", question)
          .replace("{facts}", _facts_text(facts_rows))}],
        max_tokens=100)


def _iterative_answer(agent, message, retrieval_query, rows, initial_rows, max_rounds=2):
    """Self-Ask 式迭代：首答 → 自评「是否合理/充分」→ 若需子问题 → 检索+短答 → 拼进证据重答。
    治多跳：单次检索链不起中间实体。上限 max_rounds 轮。返回 (text, in_tok, out_tok)。"""
    total_in = 0
    total_out = 0
    evidence = list(initial_rows)
    seen = {id(r) for r in evidence}
    chain = []

    def add(rs):
        for r in rs:
            if id(r) not in seen:
                seen.add(id(r))
                evidence.append(r)

    answer, ain, aout = _direct_answer(agent, message, evidence, chain=chain)
    total_in += ain
    total_out += aout

    for _ in range(max_rounds):
        check, cin, cout = _selfcheck(agent, retrieval_query, answer, evidence, chain)
        total_in += cin
        total_out += cout
        if check.get("ok"):
            break
        fq = (check.get("followup") or "").strip()
        if not fq:
            break
        order = _hybrid_retrieve(agent, fq, rows)
        sub_rows = [rows[i] for i in order[:agent.retrieve_num]]
        sub_rows = _llm_rerank(agent, fq, sub_rows)
        add(sub_rows)
        sub_ans, sin, sout = _answer_short(agent, fq, sub_rows)
        total_in += sin
        total_out += sout
        if not sub_ans.strip():
            break
        chain.append((fq, sub_ans.strip()))
        print("[our_system] iter round: %s -> %s" % (fq, sub_ans.strip()), file=sys.stderr)
        answer, ain, aout = _direct_answer(agent, message, evidence, chain=chain)
        total_in += ain
        total_out += aout

    return answer, total_in, total_out




CARD_PROMPT = """You decompose a multi-hop question into an ordered chain of [subject, relation] hops. Each hop asks about ONE fact.

Rules:
1. "relation" must be a RELATION NOUN (the kind of fact), e.g. author, citizenship, spouse, language, religion, sport, position, founder, employer, birthplace, country of origin. NOT a verb (wrote, played, speaks).
2. Hops must be in the correct order: the first hop is the fact you can look up directly; later hops depend on earlier answers.
3. For a subject that must be found by an earlier hop, leave it empty ("") and it will be filled in later.

Examples:
Question: "What is the country of citizenship of the author of Homage to Catalonia?"
{"hops": [{"subject": "Homage to Catalonia", "relation": "author"}, {"subject": "", "relation": "citizenship"}]}

Question: "What is the name of the language in which Valmiki wrote his notable works?"
{"hops": [{"subject": "Valmiki", "relation": "language"}]}

Question: "Which religion is the country of citizenship of Karl Lueger predominantly associated with?"
{"hops": [{"subject": "Karl Lueger", "relation": "citizenship"}, {"subject": "", "relation": "religion"}]}

Question: {question}

Return ONLY valid JSON: {"hops": [{"subject": "...", "relation": "..."}, ...]}"""


FILL_PROMPT = """You are filling in the blanks of a multi-hop question card. Each hop has a subject and a relation. Hops with an empty subject ("") need their subject filled with the correct intermediate answer found in the retrieved facts.

Card hops (index. subject | relation):
{card_lines}

Retrieved facts:
{facts_text}

Fill each empty subject with the specific entity found in the retrieved facts (the answer of the previous hop). Keep the relation unchanged, and keep already-filled subjects unchanged.

Return ONLY valid JSON: {"hops": [{"subject": "...", "relation": "..."}, ...]}"""


def _fill_card(agent, question):
    """agent 填卡：拆成主体/关系跳链。返回 [{"subject","relation"}]；失败空。"""
    raw, _, _ = _chat(
        agent,
        [{"role": "user", "content": CARD_PROMPT.replace("{question}", question)}],
        max_tokens=600, json_mode=True)
    try:
        hops = json.loads(raw).get("hops", [])
        return [{"subject": (h.get("subject") or "").strip(),
                 "relation": (h.get("relation") or "").strip()}
                for h in hops if isinstance(h, dict)]
    except Exception:
        return []


def _fill_blanks(agent, card, evidence_rows):
    """agent 读证据填空：把中间答案填进「无」的主体。返回 (新卡, in_tok, out_tok)。"""
    card_lines = "\n".join(
        "%d. %s | %s" % (i + 1, (h.get("subject") or "(空)"), h.get("relation", ""))
        for i, h in enumerate(card))
    facts_text = _facts_text(evidence_rows, limit=20)
    raw, ain, aout = _chat(
        agent,
        [{"role": "user", "content": FILL_PROMPT.replace("{card_lines}", card_lines)
          .replace("{facts_text}", facts_text)}],
        max_tokens=600, json_mode=True)
    try:
        hops = json.loads(raw).get("hops", [])
        return [{"subject": (h.get("subject") or "").strip(),
                 "relation": (h.get("relation") or "").strip()}
                for h in hops if isinstance(h, dict)], ain, aout
    except Exception:
        return list(card), ain, aout


def _card_answer(agent, message, retrieval_query, rows, initial_rows, max_rounds=5):
    """卡片式多跳：3b 填卡 -> 系统只检索就绪跳 -> 3b 读证据填空 -> 传链聚合作答。"""
    card = _fill_card(agent, retrieval_query)
    if not card:
        return _direct_answer(agent, message, initial_rows)
    evidence = list(initial_rows)
    seen = {id(r) for r in evidence}
    total_in = 0
    total_out = 0
    done = [False] * len(card)
    for _ in range(max_rounds):
        progressed = False
        for i, h in enumerate(card):
            if done[i] or not h.get("subject"):
                continue
            q = "%s of %s" % (h["relation"], h["subject"])
            order = _hybrid_retrieve(agent, q, rows)
            sub_rows = [rows[j] for j in order[:agent.retrieve_num]]
            sub_rows = _llm_rerank(agent, q, sub_rows)
            for r in sub_rows:
                if id(r) not in seen:
                    seen.add(id(r))
                    evidence.append(r)
            done[i] = True
            progressed = True
        if not progressed:
            break
        new_card, ain, aout = _fill_blanks(agent, card, evidence)
        total_in += ain
        total_out += aout
        for i, h in enumerate(card):
            if not done[i] and i < len(new_card):
                h["subject"] = new_card[i].get("subject", "") or ""
    # 传链：每跳 query -> 下一跳主体（= 该跳的中间答案）
    chain = []
    for i in range(len(card) - 1):
        if card[i].get("subject") and card[i + 1].get("subject"):
            q = "%s of %s" % (card[i]["relation"], card[i]["subject"])
            chain.append((q, card[i + 1]["subject"]))
    answer, ain, aout = _direct_answer(agent, message, evidence, chain=chain)
    total_in += ain
    total_out += aout
    return answer, total_in, total_out

def handle_our_agent(agent, message, memorizing, query_id=None, context_id=None):
    if memorizing:
        # 并行抽取：先攒，不立即抽；第一次 query 时并发抽完
        agent._pending_chunks.append(
            {"context_id": context_id or 0, "seq": agent._chunk_seq, "text": message})
        agent._chunk_seq += 1
        return "Memorized"

    # query
    start = time.time()
    # 两阶段分进程跑：阶段2 设 OUR_SYSTEM_STORE_LOAD 直接读已抽好的 store（跳过 DeepSeek 抽取）
    load_path = os.environ.get("OUR_SYSTEM_STORE_LOAD", "").strip()
    if load_path:
        agent.rows = json.load(open(load_path, encoding="utf-8"))
    else:
        _extract_pending(agent)   # 把攒下的 chunk 并发抽完（空则跳过，幂等）
    # 阶段1：设 OUR_SYSTEM_STORE_SAVE 则抽完即存盘退出（只抽不答）
    save_path = os.environ.get("OUR_SYSTEM_STORE_SAVE", "").strip()
    if save_path:
        json.dump(agent.rows, open(save_path, "w", encoding="utf-8"), ensure_ascii=False)
        print("[our_system] store saved (%d rows) -> %s, exit extract-only"
              % (len(agent.rows), save_path), file=sys.stderr)
        sys.exit(0)
    rows = _fold_latest(agent.rows)
    final_rows = []
    if rows:
        # 检索/重排用「干净问题」：MAB 的 message 夹着 ~200 token 的任务 boilerplate + 一个 example，
        # 直接拿整段去检索 = 拿噪声检索（向量被 example 里的 "president of Russia"/"Donald Trump" 带偏）。
        # 照 knowl：_extract_retrieval_query 抠出真问题，作答仍用完整 message（保留任务指令）。
        retrieval_query = agent._extract_retrieval_query(message)
        order = _hybrid_retrieve(agent, retrieval_query, rows)
        k = min(agent.retrieve_num, len(order))
        topk = order[:k]
        # LLM 重排 top-K（纯排序；先把 top-K 按抽取位置升序再交给 LLM，便于它看到上下文顺序）
        topk_rows = [rows[i] for i in topk]
        final_rows = _llm_rerank(agent, retrieval_query, topk_rows)
    retrieval_time = time.time() - start

    # 作答：OUR_SYSTEM_ITERATIVE=1 走 Self-Ask 迭代（多跳）；否则一步作答（回退大头 r1 基线）
    if os.environ.get("OUR_SYSTEM_CARD", "").strip() in ("1", "true", "yes") and rows:
        answer, input_len, output_len = _card_answer(
            agent, message, retrieval_query, rows, final_rows)
    elif os.environ.get("OUR_SYSTEM_ITERATIVE", "").strip() in ("1", "true", "yes") and rows:
        answer, input_len, output_len = _iterative_answer(
            agent, message, retrieval_query, rows, final_rows)
    else:
        answer, input_len, output_len = _direct_answer(agent, message, final_rows)

    query_time = time.time() - start - retrieval_time
    return {
        "output": answer,
        "input_len": input_len,
        "output_len": output_len,
        # ⑤ memory_construction_time 改成「累计抽取耗时」（记忆构造真正的大头）
        "memory_construction_time": agent._extract_time,
        "query_time_len": query_time,
    }
