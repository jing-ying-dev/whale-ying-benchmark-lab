"""Run the interactive multi-hop demo with provided steps or live decomposition."""

import argparse
import json
import os
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

MODELS = {
    "3b":       dict(model="qwen2.5-coder:3b", temperature=0.0, max_tokens=10,
                     base_url="http://127.0.0.1:11434/v1", api_key="ollama"),
    "gpt":      dict(model="gpt-4o-mini", temperature=0.7, max_tokens=100,
                     api_key_env="OPENAI_API_KEY"),
    "deepseek": dict(model="deepseek-flash", temperature=0.7, max_tokens=100,
                     base_url="https://api.deepseek.com", api_key_env="DEEPSEEK_API_KEY"),
}


class IncompleteRun(RuntimeError):
    """An answer could not be obtained, so the run cannot be scored."""


def make_agent(model_name):
    cfg = MODELS[model_name]

    class A:
        pass
    agent = A()
    agent.model = cfg["model"]
    agent.temperature = cfg["temperature"]
    agent.max_tokens = cfg["max_tokens"]
    agent.retrieve_num = 10
    agent.raise_on_answer_error = True
    agent.sub_dataset = "factconsolidation_mh_262k"
    agent.agent_name = "Agentic_memory_our_system"
    agent._retr_cache = None
    agent._emb_model = None
    agent._emb_failed = True  # BM25-only demo

    def _client(self, _cfg=cfg):
        from openai import OpenAI

        kw = dict(max_retries=3, timeout=600.0)
        if "base_url" in _cfg:
            kw["base_url"] = _cfg["base_url"]
        if "api_key" in _cfg:
            kw["api_key"] = _cfg["api_key"]
        elif "api_key_env" in _cfg:
            kw["api_key"] = os.environ.get(_cfg["api_key_env"])
        return OpenAI(**kw)
    A._create_oai_client = _client
    return agent


def norm(s):
    return re.sub(r"[^a-z0-9 ]", "", str(s).lower()).strip()


def eq(a, b):
    return norm(a) == norm(b)


def steps_to_hops(steps):
    start = None
    rels = []
    for s in steps:
        m = re.search(r"return the (.+?) of #\d+", s)
        if m:
            rels.append(m.group(1).strip())
            continue
        m2 = re.search(r"return the (.+?) of (.+)", s)
        if m2:
            if start is None:
                start = m2.group(2).strip()
                rels.append(m2.group(1).strip())
            else:
                rels.append(m2.group(1).strip())
            continue
        m3 = re.match(r"return (.+)", s)
        if m3 and start is None:
            start = m3.group(1).strip()
    return start, rels


def system_module():
    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    import our_system
    return our_system


def single_hop_card(agent, query, rows, card_text, hop_no, total):
    system = system_module()
    order = system._hybrid_retrieve(agent, query, rows)
    topk_rows = [rows[i] for i in order[:agent.retrieve_num]]
    if getattr(agent, "query_template", ""):
        message = system.apply_query_template(agent, query)
    else:
        message = ("QUESTION CARD (the multi-hop question decomposed into a chain of single-hop questions; "
                   "「{上一步答案}」 means the previous step's answer fills this blank):\n%s\n\n"
                   "Now Answer the Question (step %d of %d): %s\nAnswer:"
                   % (card_text, hop_no, total, query))
    try:
        ans, _, _ = system._direct_answer(agent, message, topk_rows)
    except Exception as exc:
        raise IncompleteRun(f"hop {hop_no} answer failed ({type(exc).__name__})") from None
    if not isinstance(ans, str) or not ans.strip():
        raise IncompleteRun(f"hop {hop_no} returned an empty answer")
    return ans.strip(), topk_rows


def run_question(agent, e, rows):
    qid = e.get("qid")
    q = e["question"]
    gold = e.get("gold", "")
    steps = e.get("steps", [])
    trace = []
    start, rels = steps_to_hops(steps)
    if not start or not rels:
        return {"qid": qid, "question": q, "gold": gold, "ok": False,
                "final": None, "hops": [], "trace": trace, "note": "decomposition failed"}
    hops = [(start, rels[0])] + [("", r) for r in rels[1:]]
    card_lines = []
    for i, (subj, rel) in enumerate(hops):
        tail = "  【最终答案：只写答案实体，禁止复述整句】" if i == len(hops) - 1 else ""
        card_lines.append("%d. %s of %s%s" % (i + 1, rel, subj if subj else "{上一步答案}", tail))
    card_text = "\n".join(card_lines)
    prev = None
    final = None
    for i, (subj, rel) in enumerate(hops):
        s = subj or prev
        query = "What is the %s of %s?" % (rel, s)
        ans, topk_rows = single_hop_card(agent, query, rows, card_text, i + 1, len(hops))
        trace.append({"hop": i + 1, "query": query, "ans": ans,
                      "top": [str(r.get("等式") or r.get("左值指标名") or "").strip()
                              for r in topk_rows[:3]]})
        prev = ans
        final = ans
    ok = final is not None and eq(final, gold)
    return {"qid": qid, "question": q, "gold": gold, "ok": ok,
                "final": final, "hops": hops, "trace": trace}



DECOMPOSE_PROMPT = """You are a linguistic expert specializing in Semantic Role Labeling (SRL).
Decompose the complex multi-hop question into sequential single-hop steps.
Allowed relations: {relations}

Question: {question}

Return JSON with "steps": ["return the <relation> of <entity>", "return the <relation> of #1", ...]"""


def live_decompose(question, relset):
    from openai import OpenAI

    client = OpenAI(base_url="https://api.deepseek.com", api_key=os.environ.get("DEEPSEEK_API_KEY"))
    REL_STR = ", ".join(relset)
    prompt = DECOMPOSE_PROMPT.replace("{relations}", REL_STR).replace("{question}", question)
    r = client.chat.completions.create(
        model="deepseek-chat",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        response_format={"type": "json_object"}
    )
    return json.loads(r.choices[0].message.content)


def parse_cli(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        allow_abbrev=False,
        usage="%(prog)s [3b|gpt|deepseek] [QID ...] [--live] [--template [--mab MAB_ROOT]]",
        epilog="The 3b default uses local Ollama. Remote models and --live may incur charges.",
    )
    parser.add_argument("items", nargs="*", metavar="MODEL_OR_QID",
                        help="Optional model (default 3b), then zero-based question IDs (default 1 20)")
    parser.add_argument("--live", action="store_true",
                        help="Request new steps from DeepSeek instead of using the saved chain")
    parser.add_argument("--template", action="store_true",
                        help="Require a MemoryAgentBench query template before answering")
    parser.add_argument("--mab", metavar="MAB_ROOT",
                        help="MemoryAgentBench root for --template (default MAB_HOME or installed module)")
    args = parser.parse_intermixed_args(argv)
    if args.mab is not None and not args.mab.strip():
        parser.error("--mab requires a nonempty path")
    if args.mab is not None and not args.template:
        parser.error("--mab requires --template")
    items = args.items
    args.model = items.pop(0) if items and items[0] in MODELS else "3b"
    if any(not re.fullmatch(r"[0-9]+", token) for token in items):
        parser.error("expected an optional model followed by nonnegative question IDs")
    try:
        args.qids = [int(token) for token in items] or [1, 20]
    except ValueError:
        parser.error("invalid question ID")
    if len(set(args.qids)) != len(args.qids):
        parser.error("duplicate question IDs")
    return parser, args


def read_data(name):
    """Prefer data/ and retain the original flat directory as a fallback."""
    path = BASE_DIR / "data" / name
    if not path.is_file():
        path = BASE_DIR / name
    if not path.is_file():
        raise ValueError(f"missing {name} in {BASE_DIR / 'data'} or {BASE_DIR}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_environment():
    for path in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
        if path.is_file():
            from dotenv import load_dotenv
            load_dotenv(path)


def check_runtime(model, live):
    # Check all dependencies before the first potentially billable request.
    import openai  # noqa: F401
    import rank_bm25  # noqa: F401

    keys = [MODELS[model].get("api_key_env")]
    if live:
        keys.append("DEEPSEEK_API_KEY")
    for key in keys:
        if key and not os.environ.get(key, "").strip():
            raise ValueError(f"missing {key}")


def prepare(args):
    """Validate the entire selection before running either remote or local models."""
    routes = read_data("route1-100题.json")
    if not isinstance(routes, dict):
        raise ValueError("expected a map of question IDs")
    questions = []
    for qid in args.qids:
        entry = routes.get(str(qid))
        if not isinstance(entry, dict) or entry.get("qid") != qid:
            raise ValueError(f"question ID {qid} is missing or inconsistent in the route file")
        if not isinstance(entry.get("question"), str) or not isinstance(entry.get("gold"), str):
            raise ValueError(f"question ID {qid} lacks a question or gold label")
        questions.append(entry)

    load_environment()
    agent = make_agent(args.model)
    system = system_module()
    if args.template:
        root = args.mab if args.mab is not None else os.environ.get("MAB_HOME", "")
        if root and not Path(root).is_dir():
            raise ValueError(f"MemoryAgentBench directory does not exist: {root}")
        template = system.load_query_template(agent.sub_dataset, agent.agent_name, str(root))
        if not isinstance(template, str) or "{question}" not in template:
            raise ValueError("--template requires a query template with {question}. "
                             "Check --mab, MAB_HOME or the installed MemoryAgentBench module.")
        agent.query_template = template

    relations = set(read_data("规范关系表-清洗.json")) if args.live else None
    raw_rows = read_data("our_system_store_mh262k_new.json")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise ValueError("expected a nonempty store array")
    rows = system._fold_latest(raw_rows)
    if not rows:
        raise ValueError("P2 returned an empty store")
    check_runtime(args.model, args.live)
    print(f"Model = {args.model} ({agent.model})")
    print(f"Store rows = {len(raw_rows)} before P2, {len(rows)} after signature deduplication "
          "and deletion handling")
    if args.template:
        print(f"Query template loaded ({len(agent.query_template)} characters)")
    return questions, agent, rows, relations


def main(argv=None):
    parser, args = parse_cli(argv)
    try:
        questions, agent, rows, relations = prepare(args)
    except ImportError as exc:
        parser.error(f"missing runtime dependency ({exc}). See requirements.txt")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    n_right = 0
    for entry in questions:
        qid = entry["qid"]
        if args.live:
            try:
                decomposition = live_decompose(entry["question"], relations)
                entry = dict(entry, steps=decomposition.get("steps", []),
                             srl=decomposition.get("srl", []))
            except Exception as exc:
                print(f"Question {qid} live decomposition failed ({type(exc).__name__}). "
                      "Using saved steps.", file=sys.stderr)
        try:
            result = run_question(agent, entry, rows)
        except IncompleteRun as exc:
            parser.exit(1, f"Question {qid}, {exc}. Run incomplete. No score reported.\n")
        n_right += int(result["ok"])
        print(f"\nQuestion {qid} = {result['question']}")
        print(f"Gold = {result['gold']}")
        print("Chain = " + " -> ".join(
            f"the {rel} of {subject or '#previous'}" for subject, rel in result["hops"]))
        for hop in result["trace"]:
            print(f"  Hop {hop['hop']} = {hop['query']}")
            for k, fact in enumerate(hop["top"], 1):
                print(f"      Record {k} = {fact}")
            print(f"      Answer = {hop['ans']}")
        print(f"Final = {result['final']}")
        print("Correct" if result["ok"] else "Incorrect")

    count = len(questions)
    print(f"\nLab normalized exact = {n_right}/{count} ({100 * n_right / count:.0f}%)")


if __name__ == "__main__":
    main()
