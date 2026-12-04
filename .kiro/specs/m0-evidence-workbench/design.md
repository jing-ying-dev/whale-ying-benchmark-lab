# Design Document

## Overview

`m0-evidence-workbench` 是一个仅绑定本机回环地址的最小证据工作台。后端使用 Python 3.14，前端只使用原生 HTML、CSS 和 JavaScript。用户提交一个研究问题和 1–20 个公开网页 URL；主 Web 进程为每个 URL 启动独立、短生命周期的 `Fetch_Worker` 子进程，安全抓取并提取正文，再通过共享 BM25 组件检索稳定段落，最后把用户选择的命中与可选相邻上下文导出为版本化 Markdown。

本设计只更新规格，不表示功能已经实现。本次不修改生产代码、不创建或执行测试、不安装依赖、不修改上游 `whale-ying-memory`。

M0 保持以下产品边界：

- 不调用本地或远程模型 API，不自动拆题、生成结论或验证事实。
- 不使用数据库、Docker、向量数据库、dense vector 或工作台侧混合检索。
- 会话、抓取结果、索引、选择和 CSRF 状态只保存在主 Web 进程内。
- `.env` 是运行配置的唯一来源。M0 没有密钥，但仍要求用户先从 `.env.example` 创建仓库根 `.env`；缺失时启动立即失败，不回退到系统环境变量。
- 所有必要安全验收必须可通过受控 fake 在离线环境执行，不依赖真实 DNS、socket、TLS、公网或真实 worker 子进程。

### Design goals

1. **进程隔离且等待有界**：每个 URL 独占一个 worker；主进程最多同时监控 4 个 worker，并对启动、IPC、超时终止、强杀和回收实施有界等待。
2. **网络边界可审计**：URL、DNS 全地址、固定 IP 连接、TLS 前后 peer、SNI/证书、重定向和流式解压限制由同一套生产逻辑执行，fake 只替换窄系统边界。
3. **检索实现唯一**：共享 core 只负责 tokenization 与 BM25；benchmark 的 vector query encoding、RRF=60 和失败状态留在 `Legacy_Benchmark_Adapter`，工作台不启用这些能力。
4. **证据可追溯**：每个命中或上下文都保留 `Raw_Content_Hash`、`Document_Hash`、`Paragraph_ID`、版本和来源 URL。
5. **结果可复现**：版本化 framing、段落顺序、稳定排序、fixture、完整 float 十六进制表示和 Markdown 渲染均有确定性规则。
6. **依赖最小**：运行时优先使用 Python 3.14 标准库，并复用已声明的 `python-dotenv` 与 `rank-bm25`；可选 Hypothesis 只有在用户另行批准并选择后才成为测试依赖。
7. **审批状态显式**：规格执行工作流只依据自身记录的 `Human_Approval_A`、`Human_Approval_B` 状态放行任务；fixture 文件存在、任务标为 complete、验证通过或说明性文字均不能代替人工明确批准。

### Research findings informing the design

- 现有 `demo系统/our_system.py` 的 `_tokenize` 使用 `[a-z0-9_\-/.]+`、小写、长度至少 3 和停用词过滤；`_build_retrieval_cache` 对 subject/body 分别建 `BM25Okapi`，空字段互相回退；`_hybrid_retrieve` 使用 `3 * subject + body`，向量可用时使用常数 60 的 RRF。现有 query encode 异常会把当前 cache 的向量矩阵设为 `None`。迁移后的 adapter 还必须把 adapter-lifetime failure state 设为 BM25-only，满足当前请求及后续请求均不再编码。
- Python `ipaddress.ip_address(...).is_global` 可作为公网准入必要条件，但必须额外拒绝 loopback、private、link-local、multicast、reserved、unspecified、文档示例范围和 IPv4-mapped 非公网地址。[Python 3.14 `ipaddress`](https://docs.python.org/3.14/library/ipaddress.html)
- 默认 `SSLContext` 应保持 `check_hostname=True` 与 `verify_mode=CERT_REQUIRED`；`wrap_socket(..., server_hostname=original_hostname)` 在连接固定 IP 时保留 SNI 与证书主机名验证。[Python 3.14 `ssl`](https://docs.python.org/3.14/library/ssl.html)
- 默认 hostname opener 与 `urllib.request` 可能发现环境或系统代理，因此 worker 不使用它们。连接必须由 `socket(family, socktype, protocol).connect(sockaddr)` 发起。[Python 3.14 `socket`](https://docs.python.org/3.14/library/socket.html)
- `subprocess.Popen` 支持显式 argv、stdin/stdout pipe 和最小化 `env`。生产 runner 使用隔离 Python 子进程和显式环境 allowlist，避免 worker 获得无关配置；IPC 不经临时文件。[Python 3.14 `subprocess`](https://docs.python.org/3.14/library/subprocess.html)
- `HTMLParser` 可容忍不完整 HTML，但不构建完整浏览器 DOM；M0 使用版本化、保守的屏蔽子树与块边界提取算法。[Python 3.14 `html.parser`](https://docs.python.org/3.14/library/html.parser.html)
- Hypothesis 可由普通 Python 脚本调用，不要求 pytest，但它不是必要安全验收的前置条件。[Hypothesis 文档](https://hypothesis.readthedocs.io/en/latest/quickstart.html)

Content was rephrased for compliance with licensing restrictions.

## Architecture

### Process and trust architecture

```mermaid
flowchart LR
    B[Local Browser\nNative HTML/CSS/JS]
    H[Loopback HTTP Boundary\nHost / Origin / CSRF / JSON / CSP]
    A[Main Web Process\nApplication API]
    S[In-Memory SessionStore]
    R[SharedLexicalRetriever\nBM25 only]
    P[EvidencePackage Renderer]
    WR[FetchWorkerRunner\nmax 4 active]
    W1[Fetch_Worker\nURL 1]
    W2[Fetch_Worker\nURL 2]
    W4[Fetch_Worker\nURL n]
    WEB[(Public Web)]
    L[Legacy Benchmark Adapter\nvector + RRF remain here]

    B <--> H
    H --> A
    A <--> S
    A --> R
    A --> P
    A --> WR
    WR --> W1
    WR --> W2
    WR --> W4
    W1 --> WEB
    W2 --> WEB
    W4 --> WEB
    L --> R
```

主 Web 进程是唯一持有 `SessionState`、CSRF、检索索引和 EvidencePackage 选择的进程。每个 `Fetch_Worker` 只处理一个 `Submitted_URL`，执行 DNS、连接、TLS、所有重定向、读取、Content-Encoding 解码、charset 解码、正文提取、哈希/段落组装和 IPC 序列化，然后退出。worker 不能访问或修改主进程会话。

### Spec execution approval gate

`Spec_Execution_Workflow` 必须把审批建模为持久于本次规格执行的显式状态，而不是从交付文件或任务标记推断。唯一允许的状态迁移为：

```text
Task 1.1 running
  -> Task 1.1 complete
  -> STOP and display Benchmark_Fixture_Review_Package
  -> wait for explicit Human_Approval_A
  -> Task 1.2 running
  -> Task 1.2 complete
  -> STOP and display Chinese_Fixture_Review_Package
  -> wait for explicit Human_Approval_B
  -> foundation tasks permitted by tasks.md dependencies
```

执行工作流必须记录并在每次任务准入前检查 `Human_Approval_A = approved` 和 `Human_Approval_B = approved`。只有用户在对应 review package 完整展示后作出的明确批准才能改变状态。文件存在、任务 complete、脚本成功、验证报告通过、说明性批准文字或代理自行判断均不得创建或推断批准状态。

准入规则如下：

- Task 1.1 独立运行。Task 1.1 运行或等待 `Human_Approval_A` 时，Task 1.2 与所有后续任务均被阻塞。
- `Human_Approval_A` 明确记录后，只允许 Task 1.2 作为下一项 fixture 任务。Task 1.1 与 Task 1.2 不得并行或处于重叠执行窗口。
- Task 1.2 独立运行。Task 1.2 完成后必须再次停止并展示完整 `Chinese_Fixture_Review_Package`。
- `Human_Approval_B` 明确记录前，所有 foundation tasks 均被阻塞，并且不得创建或修改 `shared_retrieval/`、Chinese_Bigram_Tokenizer、`demo系统/our_system.py` 或 LegacyBenchmarkAdapter 实现 artifact。
- `Human_Approval_B` 明确记录后，后续任务仍须遵守 `tasks.md` 的其余依赖，批准状态不表示任何任务已完成或任何验证已通过。

`Benchmark_Fixture_Review_Package` 必须一次性展示：Frozen_Benchmark_Fixture 的全部用户要求字段，包括原始 rows/query、subject/body token、双向 fallback、逐字段与 3:1 weighted 完整 float/`float.hex()`、完整 BM25 排名与 tie、空查询与零重叠行为、确定性 vector 输入与排名、RRF 常数、fused score/hex/完整排名与 tie、vector encode failure latch 状态与调用序列；fixture 版本、Python patch version、精确 `rank-bm25` version、retrieval config version；每个交付文件的仓库相对路径及对完整文件 bytes 计算的小写 SHA-256；以及三次冻结读取/捕获的完整验证报告。报告必须明确环境是否匹配，且不得因不匹配或失败更新 golden。

`Chinese_Fixture_Review_Package` 必须一次性展示：fixture 版本；每个固定 query；全部候选 Paragraph 的 Paragraph_ID；每个 query 的显式非空 gold Paragraph_ID 集合；每个 gold 标签的来源证据；标签修正规则及已有修正记录；每个交付文件的仓库相对路径及对完整文件 bytes 计算的小写 SHA-256；以及完整验证报告。此阶段的报告验证 fixture 结构、标签证据完整性和读取确定性，不运行或预判尚未实现的 bilingual retriever Recall@10。

### Worker lifecycle and bounded waiting

对每个 URL，`FetchWorkerRunner` 在首次启动该 worker **之前**记录 `started_at = Clock.monotonic()` 与 `deadline = started_at + 20.0`。20 秒包含进程启动、请求消息传输、首个 DNS、每次连接与 TLS、全部重定向、body 读取、Content-Encoding 解码、正文提取、结果序列化、结果 IPC 传输和主进程 schema 验证。

主进程最多同时保有 4 个 active worker。runner 的状态机为：

```text
queued
  -> start isolated single-URL worker
  -> monitor process exit and IPC readiness with each wait <= min(100 ms, remaining)
  -> read exactly one bounded fetch-worker-result-v1 frame
  -> validate complete frame and schema before publishing
  -> join/reap without an unbounded wait

on deadline:
  -> atomically mark URL timeout and invalidate its generation token
  -> discard any buffered, available, or later result
  -> terminate
  -> poll/wait at most 1 second, each wait <= 100 ms
  -> if still alive, kill
  -> poll/wait at most 1 additional second, each wait <= 100 ms
  -> perform non-blocking final join/reap and close OS handles
  -> never wait indefinitely
```

若 OS 调度或进程控制延迟，20 秒不是硬实时完成保证；设计保证的是应用发起超时处理后不进入无界等待，并且 terminate 与 kill 两个等待预算各不超过 1 秒。任何未被主进程完整验证并在 generation token 仍有效时提交的结果都不能改变会话。

生产 worker 使用隔离解释器进程（例如 `sys.executable -I -m evidence_workbench.fetch_worker`）和显式最小环境 allowlist。主进程只通过请求 IPC 传入当前 URL、输入序号、安全上限与版本，不向 worker 传递 `.env` 映射、session/CSRF、代理变量、API key 或其他无关环境。worker 禁止创建子进程，禁止临时文件，禁止环境代理和代理 tunnel。

### End-to-end sequence

```mermaid
sequenceDiagram
    participant UI as Browser
    participant API as Main Web API
    participant ST as SessionStore
    participant WR as FetchWorkerRunner
    participant FW as Single-URL Fetch_Worker
    participant FG as FetchGuard
    participant NET as Public Web
    participant LR as SharedLexicalRetriever

    Note over API,ST: Startup creates SessionStore before route registration
    UI->>API: GET /api/session
    API->>ST: create/read session + CSRF
    API-->>UI: cookie + CSRF token
    UI->>API: POST /api/research-sessions
    API->>ST: validate, dedupe, publish pending entries
    loop At most 4 active URLs
        WR->>WR: set 20s deadline before start
        WR->>FW: start isolated process + one request
        FW->>FG: validate/resolve/connect/TLS/redirect/read/decode/extract
        FG->>NET: fresh pinned connection per hop
        FW-->>WR: one fetch-worker-result-v1 frame
        WR->>WR: bounded read + strict validation
        WR->>ST: publish only if before deadline and generation matches
    end
    alt worker reaches deadline
        WR->>WR: invalidate result, terminate, <=1s, kill, <=1s, reap
        WR->>ST: publish timeout only
    end
    ST->>LR: atomically build index from successful records
    UI->>API: POST retrieval
    API->>LR: Normalized_Query
    LR-->>UI: ranked hits + separate context
    UI->>API: POST evidence-package selection
    API-->>UI: versioned Markdown
```

### Directory and module plan

以下是未来实现布局，本设计更新不创建这些文件：

```text
shared_retrieval/
  lexical.py                 # 唯一 BM25/tokenizer/scoring core
  profiles.py                # legacy_benchmark_v1 / evidence_bilingual_v1

evidence_workbench/
  app.py                     # .env gate, minimal SessionStore, server startup
  server.py                  # loopback HTTP boundary and route registration
  api.py                     # API DTO mapping
  models.py                  # domain and IPC schemas
  sessions.py                # in-memory SessionStore
  worker_runner.py           # bounded subprocess lifecycle and IPC validation
  fetch_worker.py            # isolated one-URL worker entry
  fetch_guard.py             # URL/DNS/pinned transport/redirect/limits
  extraction.py              # HTML/plain extraction and stable records
  retrieval.py               # EvidenceRecord adapter to shared BM25
  package.py                 # EvidencePackage and Markdown
  static/index.html
  static/styles.css
  static/app.js

docs/
  m0_quick_start.md          # first-run local instructions
.env.example                 # all supported M0 keys, no secrets
```

## Components and Interfaces

### 1. Configuration, `.env.example`, and quick start

```python
@dataclass(frozen=True, slots=True)
class AppConfig:
    listen_host: Literal["127.0.0.1"]
    listen_port: int
    connect_timeout_seconds: float = 5.0
    total_fetch_deadline_seconds: float = 20.0
    max_transfer_bytes: int = 5 * 1024 * 1024
    max_decoded_bytes: int = 20 * 1024 * 1024
    max_redirect_hops: int = 5
    max_fetch_workers: int = 4
    max_worker_output_bytes: Literal[33554432] = 32 * 1024 * 1024


def load_config(repo_root: Path) -> AppConfig:
    """Require repo_root/.env, load it with override=True, and read only file-declared keys."""
```

启动顺序固定为：确认 `.env` 存在；用 `dotenv_values(repo_root / ".env")` 读取文件实际声明键；调用 `load_dotenv(repo_root / ".env", override=True)`；只从第一步映射构造 `AppConfig`。若 `.env` 缺失，程序在读取任何 process-environment 配置前退出，并显示：先复制 `.env.example` 为 `.env`，再重试。未写入 `.env` 的键不能从系统环境回退。

`.env.example` 只列 M0 支持的非秘密配置及安全默认值，例如 loopback 端口与可降低的网络资源上限；不得含 credential、API key、token、代理 URL、模型名或路径。connect、total deadline、transfer、decoded、redirect 和 worker-concurrency 上限只能降低，不能提高需求规定的 5 秒、20 秒、5 MiB、20 MiB、5 hops 和 4 workers；完整 IPC frame 上限固定为 32 MiB，不从 `.env` 调高或调低。

`docs/m0_quick_start.md` 是必要交付物，至少包含：

```powershell
Copy-Item .env.example .env
py -3.14 -m evidence_workbench.app
```

文档说明 M0 无需任何密钥，不执行依赖安装，浏览器访问启动日志给出的 `http://127.0.0.1:<port>`。缺失 `.env` 的示例错误必须指向 `.env.example`，并明确程序不会使用系统环境替代。

### 2. SessionStore lifecycle and loopback HTTP boundary

最小依赖顺序是：`load_config` → 创建可用的 `InMemorySessionStore` → 创建 `LocalRequestHandler`/应用对象并注入该 store → 注册静态路由和 `/api/session` → 启动 loopback listener。静态资源处理不依赖 placeholder store；`/api/session` 只能在真实 store 已可创建 session 与 CSRF 后注册。

```python
class SessionStore(Protocol):
    def create_or_get(self, session_id: str | None) -> SessionState: ...
    def replace_research(self, session_id: str, draft: ResearchDraft) -> ResearchState: ...
    def snapshot(self, session_id: str, research_id: str) -> ResearchSnapshot: ...
    def publish_worker_result(
        self,
        session_id: str,
        research_id: str,
        generation: int,
        result: FetchOutcome,
    ) -> bool: ...


class LocalRequestHandler(BaseHTTPRequestHandler):
    session_store: SessionStore
    config: AppConfig

    def do_GET(self) -> None: ...
    def do_POST(self) -> None: ...
```

每个 session cookie 至少 256 bit，属性为 `HttpOnly; SameSite=Strict; Path=/`。所有 mutation 只接受 POST，并依次要求精确 `Host == 127.0.0.1:<port>`、精确 Same-Origin、当前 session 的 CSRF、`application/json` 和不超过 64 KiB 的 body。Host 在路由和读取 body 前校验。非 JSON 返回 415，其他方法返回 405。

每个响应发送：

```text
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
Cache-Control: no-store
```

静态文件来自包内 allowlist，不把 URL 映射到任意文件路径。所有不可信文本通过 JSON 编码和 DOM `textContent` 渲染，不进入响应头、`innerHTML`、脚本、样式或其他 executable context。

### 3. Application API

| Method | Path | Purpose | Response |
|---|---|---|---|
| GET | `/`、`/static/*` | 固定静态资源 | HTML/CSS/JS |
| GET | `/api/session` | 创建/读取 session 与 CSRF | `200 SessionView` |
| POST | `/api/research-sessions` | 验证问题/URL 并启动 worker 队列 | `202 ResearchSessionView` |
| GET | `/api/research-sessions/{id}` | 轮询按输入序的状态 | `200 ResearchSessionView` |
| POST | `/api/research-sessions/{id}/retrieval` | 对保存的 Normalized_Query 检索 | `200 RetrievalView` |
| POST | `/api/research-sessions/{id}/evidence-package` | 校验选择并生成 Markdown | `200 {markdown, package_version}` |

创建研究会话会增加 `generation` 并原子替换旧研究状态。所有 runner callback 必须携带 `(session_id, research_id, generation)`；不匹配即丢弃。package 请求只发送当前结果的 Paragraph_ID 与 previous/next flags，后端重新解析 rank、score、来源和上下文，拒绝未知、重复或过期引用。

### 4. FetchWorkerRunner and process boundary

```python
@dataclass(frozen=True, slots=True)
class WorkerRequest:
    protocol_version: Literal["fetch-worker-request-v1"]
    submitted_url: str
    normalized_submitted_url: str
    input_order: int
    deadline_monotonic: float
    limits: WorkerLimits


@dataclass(frozen=True, slots=True)
class RequestContext:
    submitted_url: str
    normalized_submitted_url: str
    input_order: int
    deadline_monotonic: float
    limits: WorkerLimits


class WorkerProcess(Protocol):
    def poll(self) -> int | None: ...
    def poll_result_ready(self, timeout_seconds: float) -> bool: ...
    def read_result_chunk(self, max_bytes: int) -> bytes: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...
    def join(self, timeout_seconds: float) -> bool: ...
    def reap_nonblocking(self) -> None: ...
    def close_handles(self) -> None: ...


class WorkerProcessFactory(Protocol):
    def start(self, request: WorkerRequest, minimal_env: Mapping[str, str]) -> WorkerProcess: ...


class FetchWorkerRunner(Protocol):
    def submit(
        self,
        session_id: str,
        research_id: str,
        generation: int,
        entries: Sequence[FetchEntry],
    ) -> None: ...
    def cancel_generation(self, session_id: str, research_id: str, generation: int) -> None: ...
```

生产 `SubprocessFetchWorkerRunner` 使用 `Clock`、`WorkerProcessFactory` 和最多 4 个 slot。fake runner 使用内存状态机，可模拟正常结果、重复消息、截断 frame、hang、忽略 terminate、kill 后延迟退出和 late result。主进程使用同一 validation/publish 逻辑处理 production/fake 结果。

worker 只允许一个请求、一个结果消息和零个子进程。生产启动器使用显式最小 `env`，至少移除全部 proxy 变量和应用 `.env` 内容，不使用 shell，不把 URL 放入命令行。worker stdout 专用于 IPC，stderr 不得承载抓取内容；响应 bytes、提取文本、元数据和 IPC payload 均不得写临时文件。

#### `fetch-worker-result-v1` framing and schema

wire frame 为 `u64be(payload_byte_length) || canonical_utf8_json_payload`。完整 frame（8-byte prefix + payload）不得超过 32 MiB。runner 先读固定 prefix，若声明长度超限、为零、截断、尾随第二 frame 或尾随非空字节，立即拒绝；读取不得先按不可信长度分配超过上限的 buffer。

payload 顶层 strict allowlist 恰为 `protocol_version`、`status`、`reason_code`、`http_status`、`source` 和 `paragraphs`，其中前四项必需。`success` 必须携带一个 `source` 和有序 `paragraphs`；任何非 `success` 状态都禁止出现 `source` 或 `paragraphs`。成功 source 的 strict allowlist 恰为 `submitted_url`、`normalized_submitted_url`、`final_url`、`title`、`media_type`、`charset`、`input_order`、`raw_content_hash`、`document_hash`、`extraction_version`、`fetched_at_utc`、`redirect_chain`、`transfer_bytes` 和 `decoded_bytes_count`。worker source 中出现 `source_id` 或任何其他字段时，完整结果按 unknown-field violation 拒绝。

```json
{
  "protocol_version": "fetch-worker-result-v1",
  "status": "success",
  "reason_code": null,
  "http_status": 200,
  "source": {
    "submitted_url": "https://example.org/article",
    "normalized_submitted_url": "https://example.org/article",
    "final_url": "https://www.example.org/article",
    "title": "Example Article",
    "media_type": "text/html",
    "charset": "utf-8",
    "input_order": 0,
    "raw_content_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "document_hash": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "extraction_version": "stdlib-block-extractor-v1",
    "fetched_at_utc": "2026-01-02T03:04:05.123456Z",
    "redirect_chain": [
      "https://example.org/article",
      "https://www.example.org/article"
    ],
    "transfer_bytes": 12345,
    "decoded_bytes_count": 45678
  },
  "paragraphs": [
    {"ordinal": 0, "paragraph_id": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc", "text": "..."}
  ]
}
```

schema 限制为：每个 URL 字段及每个 `redirect_chain` item 最多 8,192 Unicode 字符；title 最多 2,000 Unicode 字符；version/reason 最多 128 ASCII 字符；hash 恰为 64 个小写十六进制字符；paragraph 最多 10,000 个；每段 text 的 UTF-8 最多 1 MiB；全部 paragraph text 的 UTF-8 合计最多 24 MiB；ordinal 从 0 连续递增；只允许一个消息。

`fetched_at_utc` 必须是恰 27 个 ASCII 字符且可解析并严格 round-trip 为 UTC calendar timestamp，格式固定为 `YYYY-MM-DDTHH:MM:SS.ffffffZ`。worker 必须在最终响应 body 读取和 Content-Encoding 解压均完成时记录该值，不得使用 IPC 序列化、发送、接收或主进程验证时间。

`redirect_chain` 必须含 1–6 个 URL。首项必须等于 `normalized_submitted_url`，末项必须等于 `final_url`；无重定向时只有一个值。`transfer_bytes` 必须是非布尔整数且位于 `0..5 MiB`，`decoded_bytes_count` 必须是非布尔整数且位于 `0..20 MiB`。验证时还必须分别不超过当前 `RequestContext.limits.max_transfer_bytes` 与 `RequestContext.limits.max_decoded_bytes`，因此配置降低上限会同步收紧 IPC 准入。

成功结果中的 `submitted_url`、`normalized_submitted_url` 与 `input_order` 必须逐值等于可信 `RequestContext`。主进程只把 worker 的 `final_url`、标题、媒体类型、charset、双 hash、extraction version、完成时间、redirect chain 和 byte counts 作为待验证值；所有 schema、hash/ordinal/document consistency、deadline 和 generation 检查通过后，才可构造领域对象。`source_id` 只由主进程在验证后根据可信上下文派生。

validator 的顺序固定，避免部分发布或超限分配：

```python
def validate_worker_frame(stream: BoundedReader, ctx: RequestContext) -> ValidatedWorkerResult:
    declared = stream.read_exact_u64be()
    require(0 < 8 + declared <= 32 * MiB)
    payload = stream.read_exact_bounded(declared)
    require(stream.read_one_or_eof() == EOF)  # no trailing bytes or second frame

    value = parse_canonical_json_object(payload)
    require_exact_keys(value, TOP_LEVEL_ALLOWLIST)
    require_protocol_status_reason_http_fields(value)
    if value["status"] != "success":
        forbid_keys(value, {"source", "paragraphs"})
        return validate_failure_result(value)

    require_exact_keys(value["source"], SUCCESS_SOURCE_ALLOWLIST)
    forbid_key(value["source"], "source_id")
    validate_ascii_versions_and_reason(value)
    validate_urls_title_hashes_and_media(value["source"])
    validate_exact_utc_timestamp(value["source"]["fetched_at_utc"])
    validate_redirect_chain(value["source"])
    validate_byte_counts_against_schema_and_context(value["source"], ctx)
    require_context_equality(value["source"], ctx,
                             fields=("submitted_url", "normalized_submitted_url", "input_order"))
    validate_paragraph_allowlists_ordinals_sizes_hashes(value["paragraphs"])
    require(deadline_and_generation_still_current(ctx))
    return freeze_validated_result(value)
```

任何 unknown field、status-dependent presence、类型、字段范围、timestamp、Redirect_Chain、RequestContext consistency、paragraph、message count、declared length 或完整 frame 上限违规，都会整体丢弃结果，返回 `fetch_error/worker_output_invalid` 或 `worker_output_too_large`，并按有界 terminate/kill/join/reap 流程清理。任何字段均不得在完整验证前发布到 session。

### 5. Injectable security boundaries

生产代码的安全判断位于 `FetchGuard` 和 runner 中；以下 Protocol 只替换系统 I/O，不允许 fake 绕过准入、deadline、大小限制、状态转换或结果验证。

```python
@dataclass(frozen=True, slots=True)
class ResolvedAddress:
    family: int
    socktype: int
    protocol: int
    sockaddr: tuple[object, ...]
    ip: str


class Resolver(Protocol):
    def resolve(self, hostname: str, port: int) -> tuple[ResolvedAddress, ...]: ...


class Clock(Protocol):
    def monotonic(self) -> float: ...
    def remaining(self, deadline: float) -> float: ...


class SocketLike(Protocol):
    def settimeout(self, seconds: float) -> None: ...
    def connect(self, sockaddr: tuple[object, ...]) -> None: ...
    def getpeername(self) -> tuple[object, ...]: ...
    def sendall(self, data: bytes) -> None: ...
    def close(self) -> None: ...


class SocketFactory(Protocol):
    def socket(self, family: int, socktype: int, protocol: int) -> SocketLike: ...


class TLSFactory(Protocol):
    def wrap_client(self, sock: SocketLike, server_hostname: str) -> SocketLike: ...


class ResponseLike(Protocol):
    @property
    def status(self) -> int: ...
    def header_items(self) -> Sequence[tuple[str, str]]: ...
    def read(self, max_bytes: int, timeout_seconds: float) -> bytes: ...
    def close(self) -> None: ...
```

生产实现分别使用 `socket.getaddrinfo`、`time.monotonic`、`socket.socket`、`ssl.create_default_context` 和固定 IP HTTP response adapter。fake 实现完全内存化并记录调用，可生成混合公网/私网 DNS、peer 变化、TLS 前后 peer、SNI、证书失败、任意 response chunk 和时钟推进。`TLSFactory` 的 production smoke check 必须证明默认 context 的 `check_hostname is True` 且 `verify_mode == ssl.CERT_REQUIRED`；受控 TLS 集成可使用预生成、版本控制的测试证书或标准库 `ssl.MemoryBIO`，但不访问公网。

### 6. URL admission and fixed-IP transport

```python
@dataclass(frozen=True, slots=True)
class AdmittedURL:
    normalized_url: str
    scheme: Literal["http", "https"]
    hostname_ascii: str
    port: Literal[80, 443]
    request_target: str
    host_header: str


def normalize_and_admit_url(raw: str) -> AdmittedURL: ...
def resolve_approved_addresses(url: AdmittedURL, resolver: Resolver) -> tuple[ResolvedAddress, ...]: ...
def is_public_ip(value: str) -> bool: ...
```

URL 去外层空白后必须是绝对 HTTP/HTTPS，无 userinfo；HTTP 只允许 80，HTTPS 只允许 443；hostname 执行 IDNA/lowercase，禁止空 host 与 IPv6 zone ID；fragment 移除，空 path 变 `/`。resolver 返回值非空且每一个 IPv4/IPv6 都通过 Public_IP 才形成当前 hop 的 `Approved_IP_Set`。

每次连接必须执行：

```python
sock = socket_factory.socket(address.family, address.socktype, address.protocol)
sock.settimeout(min(5.0, clock.remaining(deadline)))
sock.connect(address.sockaddr)
verify_peer(sock.getpeername(), approved_ip_set)
if admitted.scheme == "https":
    sock = tls_factory.wrap_client(sock, server_hostname=admitted.hostname_ascii)
    verify_peer(sock.getpeername(), approved_ip_set)
```

生产路径明确禁止 `super().connect()`、`socket.create_connection()`、任何默认 hostname opener、`set_tunnel()`、代理或其他在连接阶段重新解析 hostname 的 API。HTTP 在发送请求前及响应连接 peer 可见后核验；HTTPS 在 TLS wrap 前后核验。TLS 的 SNI 和证书 hostname 始终是原始规范化 hostname，不是 IP。

每个 Redirect_Hop 关闭前一 response、TLS/socket，并创建 fresh connection；不得跨 hop 或跨 origin 复用连接。301/302/303/307/308 使用 `urljoin`，每跳重新做 URL admission、全量 DNS、Approved_IP_Set、固定 sockaddr、peer 和 TLS 校验，最多 5 跳。

### 7. FetchGuard, body limits, and worker extraction

```python
class FetchGuard:
    def __init__(
        self,
        resolver: Resolver,
        clock: Clock,
        socket_factory: SocketFactory,
        tls_factory: TLSFactory,
        response_factory: Callable[[SocketLike, AdmittedURL], ResponseLike],
        extractor: BodyExtractor,
    ) -> None: ...

    def fetch(self, request: WorkerRequest) -> WorkerResult: ...
```

worker 内部所有阶段共享主进程计算并传入的 20 秒 deadline；worker 不自行重置期限。每次可能阻塞的操作使用 `min(configured_limit, remaining)`，remaining≤0 即停止。固定 User-Agent 为 `WhaleYing-Evidence-Workbench/<application_version> (+local research tool)`，只发送必要头，不发送 Cookie、Authorization、Referer 或用户自定义头。

最终响应只接受 2xx 和大小写不敏感的 `text/html`/`text/plain`。读取小块累计 `Transfer_Bytes`，超过 5 MiB 即停止。identity/gzip/deflate 使用真实 `zlib.decompressobj` 流式产生 Decoded_Bytes，输出调用限制为“剩余上限 + 1”；超过 20 MiB 即停止。禁止先完整解压再检查。未支持或堆叠 Content-Encoding 返回 allowlisted fetch_error。

`Raw_Content_Hash = SHA-256(exact Content-Encoding-decoded bytes)`，即 charset 解码之前的 admitted bytes。在最终响应 body 读取与 Content-Encoding 解压两者完成的同一时点，worker 记录 `fetched_at_utc`，格式为 `YYYY-MM-DDTHH:MM:SS.ffffffZ`；之后发生的 charset 解码、提取、IPC 序列化、传输或验证不得改变该时间。worker 随后完成 charset 解码、正文提取、规范化、Document_Hash、Paragraph_ID 和 EvidenceRecord 所需字段，再序列化 IPC；这些步骤都属于同一 deadline。

### 8. Body extraction and identity framing

`StdlibBodyExtractor` 的 `EXTRACTION_VERSION = "stdlib-block-extractor-v1"`。plain text 统一 CRLF/CR 为 LF、做 NFKC、按空白行切块并折叠段内空白。HTML 使用 `HTMLParser(convert_charrefs=True)`，忽略 `script/style/nav/form/template/svg/canvas/iframe/object/noscript/header/footer/aside/menu` 子树，在固定 block 边界按 `handle_data` 到达顺序刷新文本。空段丢弃，无 title 时用规范化 hostname。

所有身份哈希使用统一的 `frame(parts)`：每个 part 先编码为确定的 bytes，再写 `u64be(byte_length) || bytes`。整数使用无符号 64-bit big-endian bytes；文本使用 UTF-8。具体输入为：

```text
Raw_Content_Hash = sha256(decoded_bytes)

Document_Hash = sha256(frame(
  utf8("document-hash-v1"),
  utf8(Extraction_Version),
  u64be(paragraph_count),
  u64be(paragraph_0.ordinal), utf8(paragraph_0.text),
  ...,
  u64be(paragraph_n.ordinal), utf8(paragraph_n.text),
))

Paragraph_ID = sha256(frame(
  utf8("paragraph-id-v1"),
  ascii(Document_Hash),
  u64be(paragraph.ordinal),
  utf8(paragraph.text),
))
```

hash 输出均为 64 位小写十六进制，不加运行时随机前缀。Raw_Content_Hash 只反映 admitted decoded bytes；Document_Hash 只反映 extraction 版本与有序规范化段落，因此不同 raw bytes 若产生相同段落序列可得到相同 Document_Hash。Paragraph_ID 不含 URL、抓取时间或 Python `hash()`。

### 9. Shared BM25 and Legacy Benchmark Adapter

```python
@dataclass(frozen=True, slots=True)
class LexicalProfile:
    config_id: str
    tokenizer: Tokenizer
    fields: tuple[WeightedField, ...]
    include_zero_overlap: bool
    k1: float = 1.5
    b: float = 0.75
    epsilon: float = 0.25


class SharedLexicalRetriever:
    @classmethod
    def build(cls, documents: Sequence[LexicalDocument], profile: LexicalProfile) -> "SharedLexicalRetriever": ...
    def score_all(self, query: str) -> tuple[LexicalHit, ...]: ...
    def search(self, query: str, limit: int) -> tuple[LexicalHit, ...]: ...


class LegacyBenchmarkAdapter:
    vector_disabled_for_lifetime: bool
    def retrieve(self, query: str, rows: Sequence[Mapping[str, object]]) -> tuple[int, ...]: ...
```

共享 core 是仓库唯一 `BM25Okapi` 建索引和字段加权打分实现，不负责 vector query encoding、向量相似度、RRF 或 vector failure state。`legacy_benchmark_v1` 保持 ASCII tokenizer、subject/body fallback、3:1 权重、原序 tie 和零重叠行为。`evidence_bilingual_bigram_v1` 使用单 text 字段、Latin 旧策略与 Han overlapping bigram，只返回有 token overlap 的段落。

adapter 持有向量缓存和 `vector_disabled_for_lifetime`。任一 vector corpus encode 或 query encode 失败时，当前请求立即使用 BM25-only，并把该 flag 设为 true；同一 adapter lifetime 的后续请求不得再次尝试向量编码。向量成功时 RRF 常数固定为 60：`1/(60+bm25_rank) + 1/(60+vector_rank)`，同分按原 row index。

#### Frozen benchmark characterization and compatibility gate

在修改 tokenizer、共享 core 或 adapter 前，characterization 脚本只调用现有 `_tokenize`、`_subject_body`、`_build_retrieval_cache`、`_hybrid_retrieve` 和可注入的确定性向量 stub 来观察现有路径；脚本可以读取现有 cache 中的 token、BM25 field score 和 vector ranking，但不得实现可被生产调用的第二套 BM25。捕获逻辑与 fixture 放在验证目录，production 不导入它。

`Frozen_Benchmark_Fixture` 固定记录：

- fixture 版本、Python 版本和精确 `rank-bm25` distribution version；
- 原始 rows/query 与 subject tokens、body tokens；
- subject-empty→body 和 body-empty→subject fallback 后 token；
- 每字段未加权 BM25 完整 float score及 `float.hex()`；
- 3:1 weighted 完整 float score及 `float.hex()`；
- 完整 BM25 排名、原 row tie、空 query 和零重叠行为；
- 确定性 corpus vector 和 query vector/相似度输入、vector 完整排名；
- RRF 常数 60、每行融合完整 float score及 `float.hex()`、完整融合排名和 tie；
- query encode 在指定请求失败后，当前与后续请求均 BM25-only 的状态序列。

`Compatibility_Gate` 先比较当前精确 `rank-bm25` 版本。版本不一致时立即返回 `environment_mismatch`，不执行 code-regression 判定、不更新 golden。版本一致后才离线比较 BM25-only、deterministic vector/RRF 和 query-encode failure-state 的每个字段、完整 score/hex 和完整排名。golden 只有在确认环境一致且需求明确变更时才能走独立审核，不得因失败自动重写。

### 10. Fixed Chinese Fixture

`Fixed_Chinese_Fixture` 必须在 `Chinese_Bigram_Tokenizer` 或 evidence bilingual profile 实现前冻结并提交。它包含不少于 10 个固定 query、候选 paragraph、显式非空 gold Paragraph_ID、fixture 版本和每个 gold 标签的来源证据。最终评估只读取该冻结版本，不得先看检索结果再改 gold。

若人工确认 gold 错误，修正提交必须同时记录来源证据、原因、旧标签、新标签和新 fixture 版本。缺少任一项时保留旧标签。最终脚本输出每题 top-10 IDs、每题 recall 和 macro Recall@10；只有实际运行达到 0.90 且重复排名相同才可声明满足。

### 11. Retrieval and context separation

`EvidenceRetrievalService` 把每个成功 `EvidenceRecord.paragraph_text` 映射为单字段 document，stable key 为 `(submitted_url_input_order, paragraph_ordinal)`。query 做 NFKC 与 Unicode 空白折叠。最多返回 10 个 token-overlap hit；context 只从同一 Document_Hash 的 ordinal±1 查找，不参与候选、score、rank 或 hit 去重。无 overlap 时返回空结果，不提升 context。

### 12. EvidencePackage renderer and clipboard

服务端 package 只接受当前 immutable retrieval snapshot 的 hit IDs 和 context flags。Markdown 固定按 metadata、人工核验声明、Research Question、rank 升序 hit、previous/next context 排列。每个 hit 包含 rank、BM25 score、title、original/final URL、Raw_Content_Hash、Document_Hash、Paragraph_ID 和 Extraction_Version。动态文本进入确定性 fenced block，score 固定 8 位小数。

前端调用 `navigator.clipboard.writeText`；失败时把完整 Markdown 放入只读、可选择 textarea 并显示手动复制提示。不引入浏览器自动化依赖；前端手工核验与纯 DOM/fetch/clipboard seam 检查足够覆盖 M0。

## Data Models

### Version constants

| Constant | Initial value | Bump rule |
|---|---|---|
| `APPLICATION_VERSION` | `0.1.0` | 用户可见行为或 API 兼容性改变 |
| `EXTRACTION_VERSION` | `stdlib-block-extractor-v1` | charset、提取、规范化或切段改变 |
| `DOCUMENT_HASH_VERSION` | `document-hash-v1` | Document_Hash framing/input 改变 |
| `PARAGRAPH_ID_VERSION` | `paragraph-id-v1` | Paragraph_ID framing/input 改变 |
| `EVIDENCE_PACKAGE_VERSION` | `evidence-package-v1` | Markdown schema/order/escaping 改变 |
| `RETRIEVER_CONFIG_ID` | `bm25-okapi-evidence-bilingual-bigram-v1` | tokenizer/BM25/candidate/tie 改变 |
| `LEGACY_RETRIEVER_CONFIG_ID` | `bm25-okapi-legacy-subject3-body1-v1` | legacy profile 语义改变 |
| `WORKER_RESULT_PROTOCOL_VERSION` | `fetch-worker-result-v1` | IPC framing/schema 改变 |

### Source and evidence records

```python
@dataclass(frozen=True, slots=True)
class SourceRecord:
    source_id: str
    submitted_url: str
    normalized_submitted_url: str
    final_url: str
    input_order: int
    title: str
    media_type: Literal["text/html", "text/plain"]
    charset: str
    raw_content_hash: str
    document_hash: str
    extraction_version: str
    fetched_at_utc: str
    redirect_chain: tuple[str, ...]
    transfer_bytes: int
    decoded_bytes_count: int


@dataclass(frozen=True, slots=True)
class Paragraph:
    paragraph_id: str
    document_hash: str
    ordinal: int
    text: str


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    raw_content_hash: str
    document_hash: str
    paragraph_id: str
    extraction_version: str
    original_submitted_url: str
    final_response_url: str
    source_title: str
    source_input_order: int
    paragraph_ordinal: int
    paragraph_text: str
```

#### SourceRecord field authority

只有通过完整 IPC validation 的成功结果才能构造 `SourceRecord`。worker 重复返回的 `submitted_url`、`normalized_submitted_url` 与 `input_order` 只用于一致性检查，最终值仍取自可信 `RequestContext`；`source_id` 不允许由 worker 提供。

| SourceRecord field | Authoritative source | Construction rule |
|---|---|---|
| `source_id` | Main-derived | IPC 完整验证后，由主进程基于可信 RequestContext 派生；worker 出现该字段即拒绝完整结果 |
| `submitted_url` | Request Context | 取原始 Submitted_URL；必须先与 worker IPC 同名字段逐值一致 |
| `normalized_submitted_url` | Request Context | 取主进程准入时保存的规范化初始 URL；必须先与 worker IPC 同名字段一致 |
| `input_order` | Request Context | 取首次出现 URL 的可信输入序号；必须先与 worker IPC 同名字段一致 |
| `final_url` | Verified IPC | 取 success source；必须等于 `redirect_chain` 末项 |
| `title` | Verified IPC | 取通过长度与文本验证的 success source 值 |
| `media_type` | Verified IPC | 取通过 final response admission 验证的 `text/html` 或 `text/plain` |
| `charset` | Verified IPC | 取通过 allowlist/长度验证的 charset 标识 |
| `raw_content_hash` | Verified IPC | 取通过 64 lowercase-hex 与内容一致性验证的值 |
| `document_hash` | Verified IPC | 取通过 64 lowercase-hex、paragraph framing 一致性验证的值 |
| `extraction_version` | Verified IPC | 取通过 128 ASCII 上限和支持版本验证的值 |
| `fetched_at_utc` | Verified IPC | 取恰 27 ASCII、严格 UTC calendar round-trip 的完成时间 |
| `redirect_chain` | Verified IPC | 取 1–6 个已验证 URL；首项等于 normalized initial URL，末项等于 final URL |
| `transfer_bytes` | Verified IPC | 取非布尔整数；同时满足 schema 5 MiB 与当前 RequestContext 动态上限 |
| `decoded_bytes_count` | Verified IPC | 取非布尔整数；同时满足 schema 20 MiB 与当前 RequestContext 动态上限 |

该映射覆盖 `SourceRecord` 的全部必需构造参数。任何来源缺失、冲突或验证失败都会拒绝整个 worker result，不创建部分 SourceRecord 或 EvidenceRecord。

### Fetch, worker, and session state

```python
FetchStatus = Literal[
    "pending", "fetching", "success", "blocked", "timeout",
    "redirect_error", "http_error", "unsupported_content_type",
    "transfer_too_large", "decoded_too_large", "empty_content", "fetch_error",
]


@dataclass(slots=True)
class FetchEntry:
    submitted_url: str
    normalized_url: str
    input_order: int
    generation: int
    status: FetchStatus
    reason_code: str | None
    http_status: int | None
    final_url: str | None
    paragraph_count: int | None
    source_id: str | None


@dataclass(slots=True)
class ResearchState:
    research_id: str
    generation: int
    question: str
    normalized_query: str
    fetch_entries: list[FetchEntry]
    sources: dict[str, SourceRecord]
    evidence_by_id: dict[str, EvidenceRecord]
    retrieval_index: object | None
    last_retrieval: RetrievalSnapshot | None
    selection: PackageSelection | None
    retrieval_ready: bool


@dataclass(slots=True)
class SessionState:
    session_id: str
    csrf_token: str
    active_research: ResearchState | None
    lock: threading.RLock
```

只有主进程创建和修改这些对象。worker result 在 framing、schema、hash/ordinal consistency、deadline 和 generation 全部验证后，才一次性转换为 `SourceRecord`/`EvidenceRecord` 并提交。

### Retrieval and package models

```python
@dataclass(frozen=True, slots=True)
class ContextReference:
    role: Literal["previous", "next"]
    label: Literal["Supplemental Context — Not a Retrieval Hit"]
    evidence: EvidenceRecord


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    rank: int
    bm25_score: float
    bm25_score_display: str
    retriever_config_id: str
    hit_label: Literal["Retrieval Hit"]
    hit: EvidenceRecord
    previous_context: ContextReference | None
    next_context: ContextReference | None


@dataclass(frozen=True, slots=True)
class EvidencePackageItem:
    rank: int
    bm25_score: float
    hit_label: Literal["Retrieval Hit"]
    hit: EvidenceRecord
    contexts: tuple[ContextReference, ...]


@dataclass(frozen=True, slots=True)
class EvidencePackage:
    evidence_package_version: str
    application_version: str
    extraction_versions: tuple[str, ...]
    retriever_config_id: str
    research_question: str
    generated_at_utc: str
    verification_notice: Literal["Candidate evidence requiring human verification; not a verified conclusion."]
    items: tuple[EvidencePackageItem, ...]
```

Package 中每个 `EvidenceRecord` 直接携带 Raw_Content_Hash 与 Document_Hash；顶层 extraction versions 是去重审计摘要。API 不返回 decoded bytes、Approved_IP_Set、Peer_IP、环境、路径、stack 或原始异常。浏览器 view 只暴露 allowlisted status/reason 和必要 provenance。

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

本 feature 包含大量纯逻辑和可由 fake 驱动的状态机，适合对规范化、framing、流式限制、tokenizer、排名、IPC validation 和 runner 决策使用 PBT。真实进程、OS 调度、TLS 实现、浏览器 clipboard 和固定 fixture 指标使用确定性离线集成脚本或手工核验。

### Correctness-property consolidation

预分析后进行了以下合并：URL scheme/userinfo/port/DNS 合并为 hop admission；peer membership、TLS 前后核验和 fresh connection 合并为 pinned transport；worker deadline、late-result invalidation、terminate/kill 和等待上限合并为 runner lifecycle；IPC 单消息、strict allowlist、status-dependent schema、timestamp/redirect/byte/context limits、32 MiB 与 malformed output 合并为 protocol validation；SourceRecord 的 RequestContext、verified IPC 与 main-derived authority 合并为一个构造属性；Raw_Content_Hash、Document_Hash 与 Paragraph_ID 合并为 versioned identity；fixture schema、environment mismatch、BM25/RRF 完整比较拆成两个互不包含的属性；Task 1.1/1.2、两个 STOP/review package、显式批准和受保护 artifact 准入合并为一个审批状态机属性；hit/context 与 package reference integrity 合并。固定 UI 文案、loopback bind、`.env.example`、Quick Start、依赖和仓库边界保留为 smoke/example，不伪装成随机属性。

### Property 1: Research input admission and first-occurrence deduplication

For all Unicode questions and submitted URL sequences, validation accepts exactly questions whose trimmed length is 1–2,000 and sequences whose length is 1–20, and normalized duplicates retain exactly their first occurrence in original order.

**Validates: Requirements 1.2, 1.3, 1.4**

### Property 2: URL hop admission is fail-closed

For all candidate URLs and resolver result sets, a hop is connectable only when the URL is absolute HTTP:80 or HTTPS:443 without userinfo, resolution is non-empty, and every returned IPv4/IPv6 address is public; every other input produces no connection attempt.

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.5**

### Property 3: Connections remain pinned and hop-local

For all redirect chains, Approved_IP_Set values, and observed peers, each hop uses a fresh socket connected to a sockaddr from that hop's set, continues only if every pre/post-wrap peer is public and in that set, supplies the original normalized hostname to TLS, and closes the prior connection before following the next hop.

**Validates: Requirements 2.6, 2.7, 2.8, 2.9, 2.13, 2.15, 2.16, 2.17, 2.18**

### Property 4: Worker scheduling is bounded and URL-isolated

For all URL queues and worker completion orders, each started worker receives exactly one URL, no more than four workers are active simultaneously, and worker completion order cannot change the input-order identity assigned to results.

**Validates: Requirements 3.12, 3.13, 3.14**

### Property 5: One parent deadline governs the whole worker lifecycle

For all generated process startup, DNS, connection, TLS, redirect, read, decode, extraction, serialization, IPC, and validation durations, the parent-created pre-start deadline is never reset; every monitor wait is at most 100 milliseconds and no operation receives a timeout greater than remaining time.

**Validates: Requirements 3.1, 3.2, 3.9, 3.39**

### Property 6: Timed-out and stale workers cannot mutate session state

For all deadline/result/generation race orders, once a worker reaches its deadline or its research generation is replaced, all available or later outputs are discarded, exactly one timeout or stale-discard decision wins, and no late callback changes the active session.

**Validates: Requirements 3.16, 3.38**

### Property 7: Worker escalation has bounded waits

For all fake worker states, including workers that hang or ignore terminate, timeout cleanup issues terminate, waits no more than one second, issues kill if still alive, waits no more than one additional second, then performs non-blocking join/reap/handle cleanup without an unbounded wait.

**Validates: Requirements 3.17, 3.18, 3.39**

### Property 8: Worker IPC validation is fail-closed

For all byte streams and parsed values offered as worker output, the runner accepts only one complete `fetch-worker-result-v1` length-prefixed frame whose declared and actual size remain within the unchanged 32 MiB frame limit; whose top-level, success source, paragraph, and failure schemas use exactly their status-dependent allowlists; whose version/reason, URL/title/hash, exact 27-ASCII UTC timestamp, 1–6-item redirect chain, paragraph, and byte-count fields satisfy every static limit; whose duplicated request fields and dynamic byte limits match the trusted RequestContext; and whose source omits `source_id`. Every other stream is wholly discarded without partial publication and maps to the required worker-output error.

**Validates: Requirements 3.19, 3.20, 3.21, 3.22, 3.23, 3.24, 3.25, 3.26, 3.27, 3.28, 3.30, 3.31, 3.32, 3.33, 3.34, 3.35, 3.36**

### Property 9: Body limits do not depend on chunk boundaries

For all identity/gzip/deflate bodies and all partitions into response/decompression chunks, accepted Transfer_Bytes never exceed 5 MiB, accepted Decoded_Bytes never exceed 20 MiB, and crossing either limit produces the corresponding terminal status independent of partitioning.

**Validates: Requirements 3.3, 3.4, 3.5, 3.6**

### Property 10: Final response admission follows status and media type

For all HTTP status codes and syntactically valid Content-Type values, extraction occurs only for 200–299 responses whose case-insensitive media type is `text/html` or `text/plain`; every other value maps to the specified terminal category.

**Validates: Requirements 3.7, 3.8, 3.10**

### Property 11: Extraction preserves normalized content order

For all generated plain-text blocks and HTML event streams, extraction emits only non-empty NFKC-normalized paragraphs in source order, excludes every blocked HTML subtree, and treats equivalent line endings identically.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4**

### Property 12: Evidence identities use distinct versioned framing

For all admitted Content-Encoding-decoded byte strings, Extraction_Version values and ordered normalized paragraphs, Raw_Content_Hash equals SHA-256 of the exact bytes; Document_Hash equals SHA-256 of the specified document tag/version/count/ordinal/text framing; each Paragraph_ID equals SHA-256 of the specified paragraph tag/document hash/ordinal/text framing; and every EvidenceRecord retains both hashes, ID, version and source fields.

**Validates: Requirements 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 4.11, 4.12**

### Property 13: Extraction and document identity are deterministic

For all equal decoded bytes processed under the same Extraction_Version, repeated processing yields equal Raw_Content_Hash, normalized paragraphs, order, Document_Hash and Paragraph_ID values; for all distinct raw inputs that yield equal ordered normalized paragraphs under that version, Document_Hash is equal independently of Raw_Content_Hash.

**Validates: Requirements 4.14, 4.15, 11.4, 11.5**

### Property 14: Shared BM25 is schema-independent and deterministic

For all lexical documents, fields, weights, stable keys and queries, the shared core exposes document IDs, each unweighted field score and weighted score without four-table/agent objects, and repeated builds return identical complete float scores and stable ordering.

**Validates: Requirements 5.3, 5.4, 5.5, 5.7**

### Property 15: Compatibility version mismatch precedes regression judgment

For all installed and frozen `rank-bm25` version pairs, differing exact versions return `environment_mismatch` before any golden comparison and leave the frozen fixture byte-identical; equal versions permit the complete comparison.

**Validates: Requirements 5.13, 5.14, 5.15**

### Property 16: Legacy BM25 and deterministic RRF match the frozen fixture

For all cases in Frozen_Benchmark_Fixture under the recorded environment, the migrated adapter reproduces subject/body tokens and fallback, each field score, 3:1 weighted score, every `float.hex()`, complete BM25 ranking/tie, empty-query/zero-overlap behavior, deterministic vector ranking, RRF=60 fused scores/hex, and complete fused ranking/tie.

**Validates: Requirements 5.9, 5.11, 5.12, 5.16, 5.17, 5.21**

### Property 17: Vector encoding failure latches BM25-only mode

For all adapter request sequences with a vector corpus or query encoding failure at any position, that request and every later request in the same adapter lifetime use BM25-only retrieval and make no later vector encoding attempt.

**Validates: Requirements 5.18, 5.19**

### Property 18: Bilingual tokenization preserves both selected policies

For all Latin runs, Han runs and mixtures, the selected Latin policy lowercases and filters exactly as configured, every Han run of length at least two yields all overlapping adjacent bigrams in source order, each one-Han run yields its unigram, and eligible tokens from both scripts remain in mixed text.

**Validates: Requirements 6.1, 6.2, 6.3, 6.4**

### Property 19: Fixture label corrections require evidence and versioning

For all proposed Fixed_Chinese_Fixture corrections, the gold set changes only when source evidence, rationale, prior label, corrected label and a new fixture version are all present; otherwise the prior gold set remains unchanged.

**Validates: Requirements 6.9, 6.10, 6.11**

### Property 20: Evidence indexing and retrieval are complete and bounded

For all research source sets, the index contains exactly all paragraphs from successful sources and none from failed sources; retrieval uses Normalized_Query, returns at most ten overlapping hits in non-increasing score order, and resolves each hit to one EvidenceRecord.

**Validates: Requirements 7.1, 7.2, 7.3, 11.6, 11.7**

### Property 21: Supplemental context is adjacency-only and score-neutral

For all ordered documents and hit sets, previous/next context is only ordinal−1/ordinal+1 in the same Document_Hash, shared context retains its role per result, adding context never changes hit score/rank, and no-overlap queries return no promoted context.

**Validates: Requirements 7.8, 7.9, 7.12, 7.13, 7.14**

### Property 22: Fetch status is isolated, terminal once, and publicly safe

For all per-URL outcomes and completion races, each URL reaches exactly one terminal status, one failure does not stop other URLs, all-failure disables retrieval, and browser views contain only allowlisted reason/status/provenance fields with no stack, environment, path or Peer_IP.

**Validates: Requirements 8.2, 8.4, 8.7, 8.8, 8.9, 8.10**

### Property 23: Context selection is independent

For all selected hits with zero, one or two available context records, every valid previous/next flag combination includes exactly the requested contexts in fixed order and never changes the Retrieval Hit identity.

**Validates: Requirements 9.2**

### Property 24: Evidence packages preserve complete typed provenance

For all valid non-empty server-side selections, the package contains its independent package version, research question, timestamp, retriever/application/extraction versions, and every selected hit's server-owned rank, score, title, original/final URLs, Raw_Content_Hash, Document_Hash, Paragraph_ID and Extraction_Version; hits and contexts retain distinct labels and resolve to unique active EvidenceRecords.

**Validates: Requirements 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 11.2, 11.3, 11.8**

### Property 25: Markdown is deterministic apart from generation time

For all valid EvidencePackage values, repeated rendering with the same timestamp is byte-identical, and changing only `generated_at_utc` changes no other rendered value, fence, order or score representation.

**Validates: Requirements 9.9**

### Property 26: Mutating-request gates are conjunctive

For all mutation requests, application processing occurs if and only if Host equals the configured loopback authority, Origin equals Same_Origin, CSRF belongs to the current session, media type is `application/json`, and method is POST; every failed predicate prevents mutation and non-JSON media returns 415.

**Validates: Requirements 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 10.10**

### Property 27: Untrusted values remain data

For all question, URL, title, paragraph and error-detail strings, API serialization and DOM rendering preserve them as text without creating executable HTML, CSS, JavaScript, URL-handler or response-header structure.

**Validates: Requirements 10.11, 10.13**

### Property 28: Production and fake boundaries yield the same security decisions

For all equivalent resolver, clock, socket, TLS, response and worker-lifecycle observations, production adapters and controlled fakes feed the same admission, deadline, limit, state-transition and result-validation logic and therefore yield the same decision and public status.

**Validates: Requirements 13.7**

### Property 29: SourceRecord authority is complete and immutable

For all trusted RequestContext values and fully validated successful worker IPC values, every constructed SourceRecord takes `submitted_url`, `normalized_submitted_url`, and `input_order` from RequestContext; takes final URL, title, media type, charset, hashes, extraction version, fetch completion time, redirect chain, and byte counts from verified IPC; derives `source_id` in the main process; and is not constructed if any required value is missing, inconsistent, unverified, or worker-supplied as `source_id`.

**Validates: Requirements 4.16, 4.17, 4.18**

### Property 30: Fixture execution permission follows explicit approval state

For all Spec_Execution_Workflow event histories and fixture delivery sets, the only admitted sequence is Task 1.1 alone, STOP with a complete checksummed Benchmark_Fixture_Review_Package, explicit recorded Human_Approval_A, Task 1.2 alone, STOP with a complete checksummed Chinese_Fixture_Review_Package, explicit recorded Human_Approval_B, then only foundation tasks whose remaining dependencies pass; no file, completion marker, validation result, report text, or explanatory wording changes either approval state, and every protected implementation-artifact modification before Human_Approval_B is rejected.

**Validates: Requirements 14.1, 14.2, 14.3, 14.4, 14.5, 14.6, 14.7, 14.8, 14.9, 14.10, 14.11, 14.12, 14.13, 14.14**

## Error Handling

### Worker and IPC failures

| Failure | Main-process behavior | Public status |
|---|---|---|
| Deadline reached at any stage | Invalidate generation result, terminate, bounded wait, kill if needed, bounded wait, non-blocking reap | `timeout` |
| Worker exits without a frame | Bounded cleanup; discard partial data | `fetch_error/worker_output_invalid` |
| Zero, duplicate, trailing or truncated frame | Discard complete output; cleanup | `fetch_error/worker_output_invalid` |
| Declared/actual frame over 32 MiB | Stop bounded read before oversized allocation; cleanup | `fetch_error/worker_output_too_large` |
| Field/paragraph/hash/ordinal/static-schema violation | Reject entire message; never partially publish records | `fetch_error/worker_output_invalid` |
| Timestamp is not exact 27-ASCII UTC calendar format | Reject entire message; never substitute receipt time | `fetch_error/worker_output_invalid` |
| Redirect chain is outside 1–6 items or endpoints disagree | Reject entire message | `fetch_error/worker_output_invalid` |
| Byte count exceeds schema or current RequestContext limit | Reject entire message | `fetch_error/worker_output_invalid` |
| RequestContext duplicate field disagrees | Reject entire message; retain trusted context unchanged | `fetch_error/worker_output_invalid` |
| Worker source contains `source_id` or another unknown field | Reject entire message; do not derive/publish a record | `fetch_error/worker_output_invalid` |
| Result arrives after timeout/replacement | Discard silently with internal fixed event category | Existing terminal state unchanged |
| Worker ignores terminate | Kill after at most 1 second; second bounded wait and non-blocking reap | `timeout` or prior worker-output error |

The runner never publishes worker-owned objects directly. It first parses into an isolated candidate, validates framing and all static/dynamic limits, checks RequestContext equality, deadline and generation under the session lock, then atomically constructs the fully populated SourceRecord/EvidenceRecord set or publishes nothing.

### Spec execution gate failures

| Attempt | Workflow response |
|---|---|
| Start Task 1.2 before recorded Human_Approval_A | Deny permission, keep approval state unchanged, and display the missing approval gate |
| Start Task 1.1 and Task 1.2 concurrently | Deny Task 1.2; Task 1.1 remains the sole runnable fixture task |
| Treat file existence, completion, validation, or report text as approval | Ignore as approval evidence; remain stopped and waiting for explicit user approval |
| Request approval before the corresponding complete review package is displayed | Keep approval absent and display the complete package first |
| Start a foundation task before Human_Approval_B | Deny permission and remain stopped |
| Create or modify a protected implementation artifact before Human_Approval_B | Deny the operation before file mutation |
| Start a foundation task after Human_Approval_B with unmet ordinary dependencies | Deny under the remaining `tasks.md` dependency rules |

Gate denial does not mark a task failed or complete and does not synthesize approval. The workflow records approval only from the explicit user action associated with the displayed package.

### Fetch status mapping

| Failure point | Terminal status | Browser-visible detail |
|---|---|---|
| Invalid URL/DNS/peer | `blocked` | allowlisted reason only |
| Redirect >5 or disallowed target | `redirect_error` | fixed redirect reason |
| Parent deadline | `timeout` | no network/process detail |
| Final non-2xx | `http_error` | numeric HTTP status only |
| Unsupported final media | `unsupported_content_type` | sanitized normalized type or generic reason |
| Transfer >5 MiB | `transfer_too_large` | configured limit only |
| Decoded >20 MiB | `decoded_too_large` | configured limit only |
| No paragraph | `empty_content` | fixed explanation |
| TLS, malformed HTTP, charset, encoding, network, internal error | `fetch_error` | allowlisted category |
| Success | `success` | paragraph count and final URL |

Every socket/response/TLS wrapper closes in `finally`. Redirect handling closes the prior connection before resolving or connecting the next hop. Worker stderr and browser responses exclude decoded content, stack traces, `.env`, filesystem paths, session/CSRF, Peer_IP and Approved_IP_Set.

### API and startup errors

| HTTP/process outcome | Use |
|---|---|
| Startup stop | `.env` missing; actionable message points to `.env.example` before process env config is read |
| 400 | Field validation, malformed JSON, empty selection |
| 403 | Host/Origin/CSRF rejection with generic body |
| 404 | Unknown/stale session or research ID |
| 405 | Non-POST mutation with fixed `Allow: POST` |
| 409 | Retrieval not ready or stale selection |
| 413 | Request body over 64 KiB |
| 415 | Mutation media type is not JSON |
| 500 | Opaque local request ID only |

A failed URL does not fail the whole research session. Index construction is atomic; failure preserves per-URL states, clears any partial index and disables retrieval.

## Testing Strategy

本次设计更新不创建或运行测试。未来实现使用普通 Python/原生 JavaScript 脚本与 `assert`，不引入 pytest，也不使用浏览器自动化。

### Required offline acceptance scripts

以下脚本是必要门禁，始终阻塞对应 checkpoint，与用户是否批准 Hypothesis 无关：

1. **Frozen benchmark characterization/compatibility gate**：改造前冻结；Task 1.1 独立执行后生成完整 Benchmark_Fixture_Review_Package，包含全部冻结字段、fixture/Python/`rank-bm25`/retrieval config 版本、每个交付文件的仓库相对路径与完整 bytes SHA-256、三次捕获的完整验证报告；工作流随后 STOP，直到显式 Human_Approval_A。改造后在精确 `rank-bm25` 版本一致时比较所有 token、fallback、field/weighted score+`float.hex()`、完整 BM25 ranking、deterministic vector inputs、RRF=60 score+hex/ranking 和 encode-failure state。版本不一致只报告 `environment_mismatch`。
2. **Fixed Chinese Fixture gate**：只在显式 Human_Approval_A 后独立执行 Task 1.2；生成完整 Chinese_Fixture_Review_Package，包含每个 query、全部候选 Paragraph_ID、非空 gold、每个 gold 的来源证据、修正规则/记录、fixture 版本、逐交付文件路径与完整 bytes SHA-256、结构/证据/读取确定性的完整验证报告；工作流随后 STOP，直到显式 Human_Approval_B。批准 B 后的最终检索门禁只运行冻结 fixture，至少 10 个 query，三次排名与 macro Recall@10 相同且实际值 ≥0.90。
3. **Security_Acceptance_Suite**：完全离线，使用 fake Resolver/Clock/SocketFactory/TLSFactory/ResponseLike/FetchWorkerRunner，覆盖全地址 DNS、固定 sockaddr、禁止二次 hostname resolve、TLS 前后 peer、SNI、fresh hop、deadline、100ms monitor、hang/terminate/kill/reap、并发≤4、late result，以及 IPC strict top/source/paragraph allowlist、failure success-only field rejection、27-ASCII UTC timestamp、redirect endpoints、RequestContext equality/dynamic limits、`source_id` rejection、32 MiB frame 和 malformed cases。
4. **Streaming/crypto acceptance**：fake ResponseLike 配合真实内存 `zlib.decompressobj` 覆盖 identity/gzip/deflate 的 limit/limit+1 与任意 chunk；`hashlib` 验证三类 identity framing。
5. **Offline end-to-end script**：fake worker/transport 从 session、乱序 fetch、worker IPC、最终 body read+Content-Encoding 解压完成时的 fake-clock timestamp capture、strict IPC validation、SourceRecord authority mapping、extraction、index、context、selection 到 Markdown 走通，并覆盖全部失败、空结果、空选择和 stale selection。
6. **Configuration and local Web security script**：用隔离配置目录验证 `.env` override/no-fallback、最小 SessionStore 先于 `/api/session` 注册、Host/Origin/CSRF/JSON/CSP 和 loopback bind 配置。
7. **Spec execution gate script**：用纯内存 workflow model 生成合法与非法事件序列，验证 Task 1.1/1.2 不并行、两个 STOP、review package 完整字段与逐文件 SHA-256、只有显式用户批准改变 A/B、批准 B 前 protected artifact 操作被拒、批准 B 后仍检查其余依赖。脚本不得实际执行 Task 1.1/1.2、修改 fixture 或触碰受保护实现 artifact。

必要安全脚本禁止真实 DNS、真实 outbound socket、真实 TLS、公网和真实 worker 子进程。worker 生命周期由 fake process 精确模拟，包括永不退出、忽略 terminate、kill 后延迟、重复/截断/超大 IPC 和晚到结果。IPC fake 还必须覆盖 success/failure presence、所有新增 source 字段、无效 calendar timestamp、redirect 长度与端点不一致、static/dynamic byte limit 分歧、RequestContext 不一致和 worker 注入 `source_id`。网络与 TLS 逻辑使用 fake；另有离线 production smoke 创建默认 `SSLContext`，断言 `check_hostname=True` 与 `CERT_REQUIRED`。若需要执行 TLS record/hostname 交互，可使用预生成测试证书或 `ssl.MemoryBIO`，不得访问公网。

### Optional property scripts

Hypothesis 属性测试只有同时满足“用户单独批准依赖变更”和“实施计划选择该可选任务”时才创建和执行。每个设计属性对应一个测试，至少 100 examples，并标注：

```text
Feature: m0-evidence-workbench, Property N: <property title>
```

若 Hypothesis 未批准或未选择，属性脚本不阻塞必要实现；不得把未运行属性标为通过。若已批准且已选择，则该属性脚本在其 checkpoint 阻塞。必要脚本不能因可选属性测试缺席而跳过，也不能被可选 PBT 替代。

### Checkpoint policy

- **必要门禁失败或未实际运行**：checkpoint 必须失败，后续依赖任务停止；不得更新 golden 或声称兼容/安全/Recall 达标。
- **可选属性测试未批准或未选择**：标记为未选择，不阻塞。
- **可选属性测试已选择**：失败或未运行会阻塞其 checkpoint。
- **`environment_mismatch`**：阻止 benchmark compatibility 结论，但不是代码回归；冻结 golden 保持不变。
- **审批门禁缺失**：Task 1.1 完成后无显式 Human_Approval_A 时只可保持 STOP；Task 1.2 完成后无显式 Human_Approval_B 时只可保持 STOP。package、文件、任务状态或验证结果不能替代批准。
- **受保护 artifact 准入**：Human_Approval_B 前任何 `shared_retrieval/`、Chinese_Bigram_Tokenizer、`demo系统/our_system.py` 或 LegacyBenchmarkAdapter 创建/修改尝试都使准入检查失败，并且必须在写文件前阻止。
- **手工浏览器检查**：验证 pending/fetching/terminal、hit/context 视觉区分、链接、clipboard 与 textarea fallback、恶意文本只作为文本。它不替代必要离线安全脚本，也不引入浏览器自动化。

### Fixture governance

Frozen Benchmark Fixture 与 Fixed Chinese Fixture 都必须先冻结再实现相应变化，并由 Spec_Execution_Workflow 强制执行 `Task 1.1 → STOP/package A → explicit approval A → Task 1.2 → STOP/package B → explicit approval B → foundation`。每个 review package 对每个交付文件显示仓库相对路径与完整 bytes SHA-256，并包含对应版本、用户要求字段和完整验证报告。最终运行只消费冻结版本。Chinese gold 修正必须有来源证据、理由、旧/新标签和新版本；benchmark golden 不因版本不匹配或回归失败而重写。所有实际输出记录 Python patch version、精确 dependency version、fixture version 与 config ID。

## Risks and Alternatives

### 1. OS process control is not hard real-time

**Risk:** 调度延迟可能使 terminate/kill 信号或进程退出晚于理想时间。

**Decision:** deadline 由主进程在启动前建立；所有 monitor wait≤100ms，terminate 与 kill 等待各≤1s，最终 join/reap 使用非阻塞操作并关闭句柄。设计承诺无界等待不会发生，不承诺 OS 硬实时退出时刻。late result 永远失效。

### 2. Worker IPC memory pressure

**Risk:** 恶意或损坏 worker 可声明巨大长度或发送大量段落。

**Decision:** prefix 先验证，完整 frame≤32 MiB，paragraph text 合计≤24 MiB，逐字段/逐段限制在构造领域对象前检查；超限整体丢弃。替代的临时文件传输被禁止，因为会增加清理、权限和残留风险。

### 3. Worker environment inheritance

**Risk:** 默认子进程会继承 proxy、凭据或无关配置。

**Decision:** production factory 使用显式最小 `env` 与隔离解释器，不用 shell；工作参数通过 bounded IPC 传递。worker 不能读取 `.env`，不能创建子进程或 tunnel。

### 4. Fixed-IP HTTPS complexity

**Risk:** 高层 HTTP 客户端可能重新解析 hostname、调用 `super().connect` 或通过 tunnel 绕过 pinning。

**Decision:** production transport 只允许 `SocketFactory.socket(...).connect(sockaddr)`，明确禁止 `super().connect`、`socket.create_connection`、默认 opener 与 `set_tunnel`；每 hop fresh socket，TLS 前后验 peer，SNI 使用原 hostname。若目标 Python 环境无法满足，应返回需求澄清，不得降级安全条件。

### 5. Strict all-address DNS policy reduces availability

**Risk:** 同时返回公网和非公网地址的站点会整体被阻止。

**Decision:** 按 fail-closed 需求拒绝整个 hop。可用性不能覆盖 SSRF 边界。

### 6. Stdlib HTML extraction quality

**Risk:** `HTMLParser` 不提供完整浏览器 DOM 或 readability 主体识别。

**Decision:** M0 使用可解释、版本化 block extractor。未来替换需声明依赖、提升 Extraction_Version，并重跑固定提取样本。

### 7. Raw and semantic identity may be confused

**Risk:** 若把 raw bytes hash 当成文档段落 hash，等价正文会错误失去稳定身份。

**Decision:** Raw_Content_Hash 只覆盖 Content-Encoding-decoded bytes；Document_Hash 覆盖版本化有序段落 framing；Paragraph_ID 再绑定 document hash、ordinal、text。模型与 package 同时保留二者。

### 8. Benchmark migration can conceal regression

**Risk:** 只比较 top-k 或格式化小数会漏掉 tokenizer、fallback、tie、RRF 和 float 差异。

**Decision:** characterization 从现有 cache/路径观察，不实现 production 第二套 BM25；fixture 保存完整 score 与 `float.hex()`、完整排名和失败状态。精确 dependency 版本不一致先报告环境不匹配。

### 9. Vector failure lifetime differs from current incidental cache behavior

**Risk:** 仅把当前 cache 的 `ce` 设为 `None`，重建 cache 后可能再次编码。

**Decision:** `LegacyBenchmarkAdapter.vector_disabled_for_lifetime` 是显式状态；corpus/query encode 任一失败都会锁定当前及后续请求 BM25-only。共享 core 仍完全不含 vector/RRF。

### 10. Chinese fixture overfitting or label drift

**Risk:** tokenizer 实现后修改 gold 会人为提高 Recall@10。

**Decision:** fixture 先冻结，最终只运行冻结版本。修正必须有证据和版本记录；缺失时保留旧 gold。

### 11. `http.server` is not a remote deployment platform

**Risk:** 标准库服务器不适合暴露给不可信网络。

**Decision:** M0 只绑定 loopback，实施严格 Host/Origin/CSRF/CSP，并服务 allowlisted 静态文件。远程部署属于新 feature。

### 12. Clipboard behavior varies by browser

**Risk:** 本机 HTTP 或浏览器权限可能拒绝 Clipboard API。

**Decision:** 后端先返回完整 Markdown，前端失败时显示完整只读 textarea。手工/DOM seam 检查足够，不增加浏览器自动化依赖。

### 13. Optional PBT dependency is not declared

**Risk:** 自动加入 Hypothesis 会违反依赖与安装约束。

**Decision:** 必要离线脚本使用标准库并始终阻塞。Hypothesis 只有单独获批且任务被选择后才声明、创建和执行；本设计阶段不安装。

## Requirement Traceability Summary

- **Requirement 1**：输入 validation、normalized first-occurrence dedupe、主进程 SessionStore 与原生 UI。
- **Requirement 2**：URL admission、Resolver、SocketFactory fixed sockaddr、TLS 前后 peer、fresh per-hop connection 和禁止 hostname/proxy/tunnel API。
- **Requirement 3**：主进程 FetchWorkerRunner、pre-start deadline、≤4 workers、≤100ms monitoring、terminate/kill/reap、strict status-dependent IPC、完整 success source 字段、timestamp/redirect/byte/RequestContext 校验和 worker 内完整 fetch/extraction。
- **Requirement 4**：BodyExtractor、Raw_Content_Hash、versioned Document_Hash framing、Paragraph_ID framing、EvidenceRecord，以及 RequestContext/verified IPC/main-derived 的完整 SourceRecord authority mapping。
- **Requirement 5**：BM25-only SharedLexicalRetriever、LegacyBenchmarkAdapter、Frozen Benchmark Fixture、environment mismatch 和离线 Compatibility_Gate。
- **Requirement 6**：先冻结 Fixed Chinese Fixture、versioned bilingual tokenizer、Recall@10 gate 和证据化 gold correction。
- **Requirement 7**：完整 paragraph index、Normalized_Query、stable top-10、hit/context 类型分离和 provenance UI。
- **Requirement 8**：per-URL state machine、terminal-once、failure isolation、late-result discard 和 browser field allowlist。
- **Requirement 9**：server-owned selection、双 hash package provenance、独立 package version、deterministic Markdown 和 clipboard fallback。
- **Requirement 10**：loopback listener、SessionStore-before-route lifecycle、Host/Origin/CSRF/JSON/POST gates、CSP 与 text-only rendering。
- **Requirement 11**：retriever config ID、独立版本字段、双 hash 可复现语义、稳定排名和唯一 EvidenceRecord 引用。
- **Requirement 12**：Python/native frontend、`.env` no-fallback、`.env.example`、M0 Quick Start、无模型/数据库/Docker/vector 和上游不变。
- **Requirement 13**：Resolver/Clock/SocketFactory/TLSFactory/ResponseLike/FetchWorkerRunner 窄接口及完全离线 Security_Acceptance_Suite。
- **Requirement 14**：Spec_Execution_Workflow 显式 A/B 审批状态、Task 1.1/1.2 串行与双 STOP、完整 checksummed review packages、批准 B 前 protected artifact 禁写，以及后续依赖继续生效。

若 fixed-IP transport 无法在目标 Python 3.14 环境满足 sockaddr pinning、peer/SNI/证书不变量，worker runner 无法提供有界 process cleanup，冻结 fixture 无法可信形成，或 Spec_Execution_Workflow 无法把 A/B 作为显式任务准入状态记录并检查，应返回 requirements clarification；不得放宽安全边界、复制 BM25、跳过 fixture/review package/人工批准或把未运行门禁写成已完成。
