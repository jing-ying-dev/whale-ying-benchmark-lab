# Implementation Plan: M0 Evidence Workbench

## Overview

本计划把 `m0-evidence-workbench` 分解为可由代码代理逐步执行的 Python 3.14 任务。顺序先冻结两个不可后补的 fixture，再建立领域与协议契约、配置和最小会话生命周期；随后注册本机 HTTP 边界，抽取唯一共享 BM25、迁移 benchmark adapter，实现受监控的单 URL worker、安全抓取、正文与证据身份、检索、API、原生前端和 EvidencePackage，最后运行全部必要离线门禁。

计划只描述未来实现。本阶段不修改实现代码、不创建或执行测试、不安装或声明依赖、不修改上游 `whale-ying-memory`。未来自动测试使用普通 Python/原生 JavaScript 脚本和 `assert`，不引入 pytest。任何任务都不得复制第二套 BM25，不得接入模型、数据库、Docker、向量数据库或工作台侧 dense/vector/RRF 检索。

任务图另设一个实现阶段的最小纵向切片 lane。该 lane 只贯通“单 URL 本地输入—受限抓取—正文段落—只读复用现有检索—证据展示—Markdown”，不扩展 M0 产品范围，也不表示完整网络安全、共享检索迁移、中文召回或最终 EvidencePackage 已满足。它不受 Human Approval A/B 阻塞，但必须遵守独立 Dependency Approval Gate，且在 Human Approval B 前不得创建或修改任何受保护 artifact。

## Tasks

- [ ] 1. 在实现改动前冻结 benchmark 与中文检索证据
  - [ ] 1.1 创建 Frozen Benchmark Fixture characterization 脚本与固定数据
    - 在任何 tokenizer、共享 BM25 core 或 `demo系统/our_system.py` 改动前，只调用现有 `_tokenize`、`_subject_body`、`_build_retrieval_cache`、`_hybrid_retrieve` 和可注入的确定性 vector stub，观察现有 cache/path；捕获逻辑不得实现可被生产导入的第二套 BM25。
    - fixture 固定记录输入 rows/query、subject/body 原始 token、subject-empty→body 与 body-empty→subject 双向 fallback、每字段未加权完整 float score、3:1 weighted 完整 float score及 `float.hex()`、完整 BM25 排名、原序 tie、空 query 和零重叠行为。
    - 同一 fixture 固定记录确定性 corpus/query vector 输入、vector 完整排名、RRF 常数 60、每行 fused 完整 score及 `float.hex()`、完整 fused 排名和 tie；记录 query vector encode 在指定请求失败后，当前请求及同一 adapter lifetime 后续请求均 BM25-only 的状态与调用序列。
    - 记录 fixture 版本、Python patch version 和精确 `rank-bm25` distribution version；版本不一致时 characterization/后续 gate 只能返回 `environment_mismatch`，不得判定代码回归、不得比较或更新 golden。
    - 生成完整 `Benchmark_Fixture_Review_Package`：包含全部 Frozen Benchmark Fixture 内容、Python patch version、精确 `rank-bm25` version、retrieval config version、fixture version、每个交付文件的仓库相对路径及对完整文件 bytes 计算的小写 SHA-256，以及三次冻结读取/捕获的完整验证报告。
    - **验收：** fixture 在未改动检索实现时由 `py -3.14` 连续读取/捕获三次得到逐字段相同结果；完整 score 同时保存数值和 hex；production 模块不导入 characterization 代码；golden 不会因失败或环境不匹配自动重写；review package 字段和每文件 checksum 完整。
    - _Requirements: 5.2, 5.9, 5.10, 5.11, 5.13, 5.14, 5.15, 5.16, 5.18, 5.21, 14.3, 14.4_

  - **Human Approval Checkpoint A（执行门禁，不是编码任务）**
    - Task 1.1 完成后，执行器必须停止，不得开始 Task 1.2 或任何其他任务，并向用户完整展示 `Benchmark_Fixture_Review_Package`。
    - 只有用户在审阅完整 package 后明确批准，执行器才可把 `Human_Approval_A` 记录为 `approved`，并且下一项只允许执行 Task 1.2。
    - Task complete、文件存在、验证通过、report 文本或说明性批准措辞均不得被推断为批准；缺少明确人工批准状态 A 时，执行器必须继续等待用户输入。
    - Task 1.1 与 Task 1.2 禁止并行或形成重叠执行窗口；本 checkpoint 必须独占一个 dependency wave。

  - [ ] 1.2 冻结 Fixed Chinese Fixture、标签证据和修正规则
    - 在 Chinese_Bigram_Tokenizer 或 evidence bilingual profile 实现前，创建版本控制的固定中文样本，包含至少 10 个 query、固定候选 Paragraph、显式非空 gold Paragraph_ID 集合、fixture 版本和每个 gold 标签的来源证据。
    - 将 gold 与检索结果解耦；标签修正记录来源证据、修正理由、旧标签、新标签和新 fixture 版本，缺失任一项时保留旧标签。
    - 生成完整 `Chinese_Fixture_Review_Package`：包含 fixture version、全部固定 queries、全部 candidate Paragraph_ID、每个 query 的显式非空 gold Paragraph_ID、每个 gold 标签的来源证据、标签修正规则与已有记录、每个交付文件的仓库相对路径及对完整文件 bytes 计算的小写 SHA-256，以及结构、证据完整性和读取确定性的完整验证报告。
    - **验收：** tokenizer/profile 文件仍未创建或改动时 fixture 已冻结；每个 query 都有可追溯非空 gold；评估脚本只能读取冻结版本，不能根据排名自动修改 gold；review package 字段和每文件 checksum 完整。
    - _Requirements: 6.5, 6.6, 6.9, 6.10, 6.11, 14.8, 14.9_

  - **Human Approval Checkpoint B（执行门禁，不是编码任务）**
    - Task 1.2 完成后，执行器必须停止，不得开始任何后续任务，并向用户完整展示 `Chinese_Fixture_Review_Package`。
    - 只有用户在审阅完整 package 后明确批准，执行器才可把 `Human_Approval_B` 记录为 `approved`；缺少明确人工批准状态 B 时，所有后续 foundation task 必须保持阻塞并等待用户输入。
    - Task complete、文件存在、验证通过、report 文本或说明性批准措辞均不得被推断为批准。
    - `Human_Approval_B = approved` 前，执行器必须在文件写入前拒绝创建或修改 `shared_retrieval/`、Chinese_Bigram_Tokenizer、`demo系统/our_system.py` 和 LegacyBenchmarkAdapter 实现 artifact。
    - 本 checkpoint 必须独占一个 dependency wave；批准 B 后，后续任务仍须满足 dependency graph 的普通依赖。

  - [ ]* 1.3 编写中文 fixture 标签修正属性测试
    - **Property 19: Fixture label corrections require evidence and versioning**
    - 对生成的修正请求验证仅在证据、理由、旧/新标签和新版本全部存在时改变 gold，否则保持原值。
    - **验收：** 只有 Hypothesis 依赖获单独批准且本任务被选择时才创建并运行至少 100 个 examples；否则保持未选择，不标注通过。
    - **Validates: Requirements 6.9, 6.10, 6.11**

  - [ ]* 1.4 经单独批准后声明 Hypothesis 测试依赖
    - 只有用户另行明确批准依赖变更后，才在依赖文档中加入兼容 Python 3.14 的 Hypothesis 精确版本范围；保留普通脚本入口，不引入 pytest、配置文件或自动安装逻辑。
    - **验收：** 获批时只声明依赖与用途；未获批时仓库无变化；两种情况都不执行 `pip install`、`uv sync` 或其他安装命令。
    - _Requirements: 12.13, 12.14_

- [ ] 2. 建立领域、证据身份和 worker 协议契约
  - [ ] 2.1 实现版本常量、不可变领域模型与 SourceRecord 字段权威映射
    - **Gate dependency:** 只有已记录 `Human_Approval_B = approved` 后才允许开始；不得从 fixture 文件、任务状态、验证或 report 推断批准。
    - 创建 `evidence_workbench/models.py`，定义独立的 application、extraction、document-hash、paragraph-ID、EvidencePackage、retriever config 和 worker protocol 版本，以及 SourceRecord、Paragraph、EvidenceRecord、FetchEntry、ResearchState、SessionState、RetrievalResult、ContextReference、selection 与 EvidencePackage 类型。
    - `SourceRecord` 必需字段完整覆盖：`submitted_url`、`normalized_submitted_url` 和 `input_order` 的权威值来自可信 RequestContext；`final_url`、`title`、`media_type`、`charset`、`raw_content_hash`、`document_hash`、`extraction_version`、`fetched_at_utc`、`redirect_chain`、`transfer_bytes` 和 `decoded_bytes_count` 来自完整验证后的 worker IPC；`source_id` 只允许主进程派生。
    - EvidenceRecord 必须携带 `raw_content_hash`、`document_hash`、`paragraph_id`、Extraction_Version、original/final URL、标题、输入顺序、ordinal 和文本；在类型上分离 Retrieval Hit 与 Supplemental Context，失败状态不能伪造 success-only SourceRecord。
    - **验收：** 每个浏览器显示或导出字段都映射到明确类型；三个 hash/ID 概念及各版本互不复用；hit/context 均解析到唯一 EvidenceRecord；SourceRecord 的每个必需构造字段都能且只能归入 RequestContext、verified IPC 或 main-derived 三类之一，任何缺失、冲突、未验证值或 worker-supplied `source_id` 都不能构造记录。
    - _Requirements: 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 4.11, 4.12, 4.16, 4.17, 4.18, 7.12, 9.3, 9.4, 11.3, 11.7, 11.8, 14.10, 14.11, 14.12_

  - [ ] 2.2 实现 worker request/result schema 与 length-prefixed framing 契约
    - 在模型层定义 `fetch-worker-request-v1`、`fetch-worker-result-v1`、WorkerLimits 和状态联合；wire format 固定为 `u64be(payload_length) || canonical_utf8_json_payload`，完整 frame 上限保持 32 MiB。
    - 顶层 exact allowlist 为 `protocol_version`、`status`、`reason_code`、`http_status`、`source`、`paragraphs`，前四项必需；非 `success` 结果禁止 `source` 和 `paragraphs`。`success.source` exact allowlist 为 `submitted_url`、`normalized_submitted_url`、`final_url`、`title`、`media_type`、`charset`、`input_order`、`raw_content_hash`、`document_hash`、`extraction_version`、`fetched_at_utc`、`redirect_chain`、`transfer_bytes`、`decoded_bytes_count`；worker 提供 `source_id` 或其他字段时拒绝完整结果。
    - 严格定义 URL 及每个 redirect item 最多 8,192 Unicode 字符、title 2,000 Unicode 字符、version/reason 128 ASCII、64 位小写 hex、最多 10,000 段、单段 UTF-8 1 MiB、段落文本合计 24 MiB、连续 ordinal；`redirect_chain` 为 1..6 项且首项等于 `normalized_submitted_url`、末项等于 `final_url`。
    - `fetched_at_utc` 必须是 exact `YYYY-MM-DDTHH:MM:SS.ffffffZ` 的 27 ASCII UTC calendar timestamp，语义固定为最终 response body 读取和 Content-Encoding 解码完成时；`transfer_bytes` 为非布尔整数 `0..5 MiB`，`decoded_bytes_count` 为非布尔整数 `0..20 MiB`，并同时不超过当前 RequestContext limits。
    - `submitted_url`、`normalized_submitted_url`、`input_order` 必须与 RequestContext 逐值一致；schema 只把其他 success source 字段作为待验证 IPC 值，`source_id` 由主进程在完整验证后派生。
    - **验收：** schema 可在分配大 buffer 前拒绝零长度、超长声明、截断、尾随数据、第二消息、未知字段、status-dependent presence、timestamp、redirect、byte range/dynamic limit、RequestContext consistency 和字段限制违规；失败结果不能携带伪造的成功 source/paragraph；32 MiB frame 上限不变。
    - _Requirements: 3.19, 3.20, 3.21, 3.22, 3.23, 3.24, 3.25, 3.26, 3.27, 3.28, 3.29, 3.30, 3.31, 3.32, 3.33, 3.34, 3.35, 3.36, 4.16, 4.17, 4.18_

- [ ] 3. 建立 `.env` 唯一来源配置和首次运行交付物
  - [ ] 3.1 实现有界配置加载与缺失 `.env` 启动门禁
    - 在 `evidence_workbench/app.py` 中先检查仓库根 `.env`，再用 `dotenv_values` 读取文件声明键并调用 `load_dotenv(..., override=True)`；AppConfig 只从文件映射构造，未声明键不得回退到 process environment。
    - 只允许 loopback host、监听端口和可降低但不可提高的 5 秒 connect、20 秒总 deadline、5 MiB transfer、20 MiB decoded、5 hops、4 workers、32 MiB worker output 上限。
    - **验收：** `.env` 缺失时，在读取任何 process-environment 配置前停止，错误明确要求从 `.env.example` 创建 `.env`；系统环境同名值不能绕过门禁；默认 host 仅为 `127.0.0.1`。
    - _Requirements: 2.12, 3.1, 3.2, 3.3, 3.5, 3.14, 3.22, 10.1, 12.3, 12.4, 12.18_

  - [ ] 3.2 创建 `.env.example` 与 M0 Quick Start
    - 创建版本控制的 `.env.example`，列出全部 M0 非秘密配置和安全默认值，不含 credential、API key、token、代理、模型名或真实路径。
    - 创建 `docs/m0_quick_start.md`，包含 Windows `Copy-Item .env.example .env` 与 `py -3.14 -m evidence_workbench.app`，说明 M0 无需密钥、不执行依赖安装、不会回退系统环境，并说明访问启动日志给出的 loopback URL。
    - **验收：** 新用户按文档可先建立 `.env` 再启动；文档与缺失 `.env` 错误互相指向；任务不运行安装命令且不添加秘密。
    - _Requirements: 12.15, 12.16, 12.17, 12.18_

- [ ] 4. 在路由注册前实现最小 SessionStore 生命周期
  - [ ] 4.1 实现 InMemorySessionStore 和 session/CSRF 创建
    - 创建 `evidence_workbench/sessions.py`，实现 `create_or_get`、research 原子替换、snapshot 和 generation-aware worker result publish；session、CSRF、抓取结果、索引和选择只保存在进程内。
    - session ID 与 CSRF token 使用至少 256 bit 随机值；每个 SessionState 使用锁；旧 research、超时或 generation 不匹配 callback 不能修改当前状态。
    - **验收：** store 可在不依赖 HTTP handler 的情况下创建/读取 session 与 CSRF；进程退出不持久化；原子替换后旧 generation 发布返回 false 且状态不变。
    - _Requirements: 1.7, 3.38, 10.6, 10.7, 12.7_

  - [ ] 4.2 实现研究输入验证、query 规范化和首次出现去重
    - question trim 后限制 1–2,000 Unicode 字符；URL 输入限制 1–20；按规范化 URL 保留第一次出现及原 input order；Normalized_Query 使用 NFKC 和 Unicode 空白折叠。
    - **验收：** 问题和 URL 数量错误返回字段级信息；去重不改变第一次出现顺序；有效 draft 可直接交给 SessionStore 原子替换。
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 7.2_

  - [ ]* 4.3 编写研究输入准入与首次出现去重属性测试
    - **Property 1: Research input admission and first-occurrence deduplication**
    - 生成 Unicode question 与 URL 序列，验证 trim 长度、数量边界和 normalized first occurrence 顺序。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples，覆盖 0/1/20/21 URL 与 0/1/2,000/2,001 字符。
    - **Validates: Requirements 1.2, 1.3, 1.4**

- [ ] 5. 建立安全系统边界接口和离线 fake seam
  - [ ] 5.1 实现 fetch I/O 窄接口及生产 adapter
    - 定义 Resolver、Clock、SocketFactory、TLSFactory 和 ResponseLike Protocol；生产 adapter 分别封装 `socket.getaddrinfo`、`time.monotonic`、`socket.socket`、默认验证 SSLContext 和有界 response 读取。
    - fake 只替换系统 I/O，不得绕过 URL admission、deadline、peer、大小、状态或结果验证逻辑。
    - **验收：** FetchGuard 只通过这些接口执行 DNS、时间、socket、TLS 和 response I/O；默认 TLS context 保持 `check_hostname=True` 与 `CERT_REQUIRED`；接口可由完全内存 fake 替换。
    - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5, 13.7_

  - [ ] 5.2 实现 worker 生命周期窄接口及 production/fake factory
    - 定义 WorkerProcess、WorkerProcessFactory 和 FetchWorkerRunner Protocol；production factory 使用显式 argv、`sys.executable -I`、最小环境 allowlist、无 shell，并把 URL 通过 bounded IPC 而非命令行传递。
    - 提供记录调用的内存 fake，可模拟正常结果、重复/截断/超大 frame、hang、忽略 terminate、kill 后延迟退出、late result 和乱序完成。
    - **验收：** 主应用只通过 FetchWorkerRunner 接触 worker 生命周期；fake 与 production 结果进入同一 framing/schema/deadline/publish 逻辑；production 环境不含 proxy 或 `.env` 映射。
    - _Requirements: 3.12, 3.15, 3.19, 3.24, 13.6, 13.7, 13.8_

  - [ ]* 5.3 编写 production/fake 决策等价属性测试
    - **Property 28: Production and fake boundaries yield the same security decisions**
    - 对等价 resolver、clock、socket、TLS、response 和 worker observations，验证生产 adapter/fake 进入相同安全逻辑并产生相同公开状态。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples；fake 不能直接构造绕过 validation 的成功领域对象。
    - **Validates: Requirements 13.7**

- [ ] 6. 注册 localhost HTTP 边界和 `/api/session`
  - [ ] 6.1 实现正确的应用启动和路由注册顺序
    - 固定启动顺序为 `load_config` → 创建可用 InMemorySessionStore → 注入 LocalRequestHandler/应用对象 → 注册静态路由和 `/api/session` → 绑定 loopback listener；禁止 placeholder store 或先注册后替换。
    - `/api/session` 创建/读取当前 session 与 CSRF，cookie 使用 `HttpOnly; SameSite=Strict; Path=/`。
    - **验收：** 路由注册时 store 已能创建 session/CSRF；静态处理不依赖空 store；listener 默认只绑定配置的 loopback authority。
    - _Requirements: 1.1, 10.1, 10.6, 12.1, 12.2_

  - [ ] 6.2 实现 Host、Origin、CSRF、method、JSON 和 body 边界
    - 在路由与读取 body 前精确校验 `Host == 127.0.0.1:<port>`；mutation 仅接受 POST，并依次要求 exact Same-Origin、session-bound CSRF、`application/json` 和不超过 64 KiB body，token 使用常量时间比较。
    - **验收：** 任一谓词失败时状态不变；Host/Origin 缺失、opaque 或不精确匹配被拒绝；非 JSON 返回 415；非 POST mutation 返回 405 和固定 `Allow: POST`。
    - _Requirements: 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 10.10_

  - [ ] 6.3 实现固定静态资源 allowlist 与响应安全头
    - 仅从包内 allowlist 提供 `/`、HTML、CSS、JavaScript；所有响应发送设计指定 CSP、nosniff、no-referrer 和 no-store；禁止 URL 到任意文件路径映射。
    - API 使用 JSON 编码，前端契约要求动态值经 DOM `textContent`，不可信值不得进入响应头或 executable context。
    - **验收：** CSP 禁止 inline/remote script、plugin 和 framing；路径穿越失败；响应不含 stack、环境、文件路径、Peer_IP、session 或 CSRF 之外的秘密。
    - _Requirements: 10.11, 10.12, 10.13_

  - [ ]* 6.4 编写 mutation 安全门联合属性测试
    - **Property 26: Mutating-request gates are conjunctive**
    - 生成 Host、Origin、CSRF、method 和 media type 组合，验证仅全部满足时进入应用处理。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples；每条拒绝路径证明状态未变，非 JSON 固定为 415。
    - **Validates: Requirements 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 10.10**

  - [ ]* 6.5 编写不可信值保持为数据的属性测试
    - **Property 27: Untrusted values remain data**
    - 对问题、URL、标题、段落和错误详情生成 HTML/JS/CSS/控制字符 payload，验证 JSON、DOM 渲染契约和响应头隔离。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples；payload 不能形成标签、handler、script、style、URL handler 或新响应头。
    - **Validates: Requirements 10.11, 10.13**

- [ ] 7. Checkpoint - Ensure all foundational checks pass
  - 确认两个 fixture 已在相关实现前冻结，领域/协议契约、`.env` 首次运行门禁、最小 SessionStore 和 `/api/session` 生命周期顺序已建立。必要检查未实际运行或失败时必须阻塞；可选 Hypothesis 仅在依赖获批且任务被选择后才阻塞。Ensure all tests pass, ask the user if questions arise.

- [ ] 8. 抽取唯一共享 BM25 并迁移 Legacy Benchmark Adapter
  - [ ] 8.1 实现 schema-independent SharedLexicalRetriever
    - **Gate dependency:** 只有已记录 `Human_Approval_B = approved` 后才允许开始；批准 B 前必须拒绝创建或修改 `shared_retrieval/`，且不得从 fixture 文件、任务状态、验证或 report 推断批准。
    - 创建 `shared_retrieval/lexical.py`，集中唯一 `BM25Okapi` 建索引、逐字段原始 score、字段权重、document ID、token-overlap 策略与 stable-key tie；不依赖四表、agent、vector model 或数据库。
    - **验收：** 相同文档/profile/query 重建返回相同完整 float score 和顺序；工作台与 benchmark 之外不存在第二处 BM25 pipeline；API 可接收普通字符串字段。
    - _Requirements: 5.1, 5.3, 5.5, 5.6, 5.7, 5.8_

  - [ ] 8.2 实现 legacy 与 evidence bilingual profiles
    - 在 Fixed Chinese Fixture 已冻结后创建 `shared_retrieval/profiles.py`；legacy profile 保持 ASCII tokenizer、停用词、最小长度、subject/body 双向 fallback、3:1 权重、原序 tie 与零重叠语义。
    - evidence profile 实现静态 Han 区间、连续 Han overlapping bigram、单 Han unigram和混合 Latin/Han 保留规则，并声明精确 config ID。
    - **验收：** legacy 固定样例 token 与旧实现一致；Han 长度 1/≥2 和混合输入满足设计；两个 profile 的候选策略和 config ID 明确不同。
    - _Requirements: 5.4, 6.1, 6.2, 6.3, 6.4, 11.1_

  - [ ] 8.3 迁移 LegacyBenchmarkAdapter 并保留 vector/RRF 边界
    - 让 `_tokenize`、BM25 cache/scoring 代理共享 core；四表映射保留 `_subject_body`、双向 fallback、row index ID 和原顺序；vector corpus/query encoding、vector ranking、RRF=60 和失败状态继续只存在 adapter。
    - adapter 增加 `vector_disabled_for_lifetime`；corpus 或 query encode 任一失败时，当前请求立即 BM25-only，后续请求不再尝试 vector encode。
    - **验收：** `demo.py` 调用面不变；`our_system.py` 不再创建独立 BM25；工作台不启用 vector/RRF；adapter 成功/失败路径可由冻结输入离线驱动。
    - _Requirements: 5.2, 5.4, 5.9, 5.18, 5.19, 5.20_

  - [ ] 8.4 实现完整 Compatibility Gate
    - 先比较精确 `rank-bm25` 版本；不一致立即返回 `environment_mismatch`，不执行回归判断或改写 fixture。
    - 版本一致时离线逐项比较 BM25-only tokens/fallback/field score/3:1 weighted score+hex/完整 ranking/tie/empty/zero-overlap，确定性 vector ranking 与 RRF fused score+hex/完整 ranking/tie，以及 encode-failure 当前与后续请求 latch/调用序列。
    - **验收：** 三类比较任一失败都使 gate 失败；不只比较 top-k 或格式化小数；gate 只消费 frozen fixture，不更新 golden。
    - _Requirements: 5.12, 5.13, 5.14, 5.15, 5.17, 5.21_

  - [ ] 8.5 执行迁移后的完整 Compatibility Gate
    - 在继续工作台抓取与检索接入前，用 Frozen Benchmark Fixture 连续三次执行 BM25-only、deterministic vector/RRF 和 encode-failure latch 比较；精确 `rank-bm25` 版本不一致时立即报告 `environment_mismatch`。
    - **验收：** 精确环境一致时三类完整比较全部通过才允许后续任务；失败或未运行必须阻塞，且不得更新 golden；`environment_mismatch` 阻塞兼容结论但不标记代码回归。
    - _Requirements: 5.9, 5.12, 5.13, 5.14, 5.15, 5.17, 5.18, 5.21_

  - [ ]* 8.6 编写共享 BM25 schema independence 与确定性属性测试
    - **Property 14: Shared BM25 is schema-independent and deterministic**
    - 验证 document ID、逐字段原始 score、weighted score 和 stable order 与四表/agent 无关，重复 build/search 完全一致。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples，不内嵌替代 BM25。
    - **Validates: Requirements 5.3, 5.4, 5.5, 5.7**

  - [ ]* 8.7 编写 dependency version mismatch 属性测试
    - **Property 15: Compatibility version mismatch precedes regression judgment**
    - 验证不同精确版本先返回 `environment_mismatch` 且 fixture byte-identical，相同版本才进入比较。
    - **验收：** 被选择且依赖获批时至少运行 100 个 version pairs。
    - **Validates: Requirements 5.13, 5.14, 5.15**

  - [ ]* 8.8 编写 legacy BM25 与 deterministic RRF 完整等价属性测试
    - **Property 16: Legacy BM25 and deterministic RRF match the frozen fixture**
    - 对冻结案例比较全部 token、fallback、score+hex、完整 BM25/vector/fused 排名与 tie。
    - **验收：** 被选择且依赖获批时逐 fixture case 断言完整字段，失败不得重写 golden。
    - **Validates: Requirements 5.9, 5.11, 5.12, 5.16, 5.17, 5.21**

  - [ ]* 8.9 编写 vector encode failure latch 属性测试
    - **Property 17: Vector encoding failure latches BM25-only mode**
    - 生成请求序列和失败位置，验证失败请求及后续请求 BM25-only 且无后续 encode 调用。
    - **验收：** 被选择且依赖获批时至少运行 100 个 sequences。
    - **Validates: Requirements 5.18, 5.19**

  - [ ]* 8.10 编写中英 tokenizer 属性测试
    - **Property 18: Bilingual tokenization preserves both selected policies**
    - 生成 Latin、Han 和混合输入，验证旧 Latin policy、全部相邻 bigram、单 Han unigram 和双脚本保留。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples，记录 profile/config 版本。
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.4**

- [ ] 9. 实现 single-URL worker、严格 IPC 和有界 runner
  - [ ] 9.1 实现隔离 Fetch_Worker 入口
    - 每个 worker 只接收一个 URL request，在子进程内完成 DNS、固定 IP 连接、TLS、全部 redirect、读取、Content-Encoding 解码、charset/正文提取、hash/Paragraph 组装和一个结果 frame 后退出。
    - `success.source` 只输出 Task 2.2 的 exact allowlist；`fetched_at_utc` 必须在最终 response body 读取与 Content-Encoding 解码均完成的时点记录为 exact `YYYY-MM-DDTHH:MM:SS.ffffffZ` 27 ASCII UTC 值；redirect chain、transfer/decoded byte counts 和 RequestContext 重复字段按协议输出。worker 不得输出 `source_id`，不得用 IPC 序列化、发送、接收或验证时间替代 fetch completion time。
    - worker 禁止创建子进程、临时文件、代理/tunnel，不能读取 `.env`、session/CSRF 或无关环境；stdout 专用于 IPC，stderr 不得包含抓取内容。
    - **验收：** 一个进程只处理一个 URL 并最多输出一个 frame；failure frame 不含 `source`/`paragraphs`；success frame 包含完整 allowlisted source 字段且无 `source_id`；响应 bytes、提取文本、metadata 和 IPC payload 不落盘；worker 无 child-process 路径。
    - _Requirements: 3.12, 3.13, 3.15, 3.19, 3.21, 3.23, 3.27, 3.28, 3.29, 3.30, 3.34, 3.37_

  - [ ] 9.2 实现 bounded IPC reader、严格 result validation 与 SourceRecord 构造
    - 先读取 8-byte prefix，再以固定小块读取且不按不可信长度超限分配；只接受一个完整 `fetch-worker-result-v1` frame，无 trailing bytes/第二消息，完整 frame 上限保持 32 MiB。
    - 在构造领域对象前执行 exact top/source/paragraph allowlist、success/failure presence、field/paragraph/aggregate、hash/ordinal/document consistency、exact 27-ASCII UTC timestamp、1..6 redirect chain 及首末一致、URL 长度、static/dynamic byte limits、RequestContext equality 和 32 MiB 完整 frame 校验；失败整体丢弃并映射 `worker_output_invalid` 或 `worker_output_too_large`。
    - 通过验证后，主进程从 RequestContext 取得 `submitted_url`、`normalized_submitted_url`、`input_order`，从 verified IPC 取得 final URL、title、media type、charset、双 hash、extraction version、fetch completion time、redirect chain 和 byte counts，并在主进程派生 `source_id`；worker source 含 `source_id` 时拒绝完整结果。
    - **验收：** 重复、截断、超大、声明长度错误、未知字段、非法 timestamp/redirect/count、context mismatch、worker `source_id` 和部分有效 payload 都不能部分发布；失败结果携带 source/paragraph 被拒；每个 SourceRecord 必需字段均可追溯到 RequestContext、verified IPC 或 main-derived 三类之一；清理走同一有界 runner 流程。
    - _Requirements: 3.19, 3.20, 3.21, 3.22, 3.23, 3.24, 3.25, 3.26, 3.27, 3.28, 3.30, 3.31, 3.32, 3.33, 3.34, 3.35, 3.36, 4.16, 4.17, 4.18_

  - [ ] 9.3 实现最多四个 active worker 的调度与 pre-start deadline
    - `SubprocessFetchWorkerRunner` 在启动每个 worker 前记录 `started_at/deadline`，20 秒覆盖 startup、DNS、I/O、extraction、serialization、transport 和主进程 validation；最多 4 个 active worker，其他 URL 排队。
    - monitor process state 与 IPC readiness 的每次阻塞不超过 `min(100ms, remaining)`；completion order 不改变 input-order identity。
    - **验收：** 任何时刻 active≤4；每个 worker 只有一个 URL；deadline 不重置；主进程不使用可能无限阻塞的 communicate/wait/read。
    - _Requirements: 3.2, 3.14, 3.39_

  - [ ] 9.4 实现 timeout/stale invalidation 与 terminate-kill-reap
    - deadline 到达时先原子标记 timeout 并 invalidate generation/result，再丢弃已缓存或晚到输出；terminate 后轮询等待总计≤1 秒，仍存活则 kill，再等待≤1 秒，最后 non-blocking join/reap 和关闭 handles。
    - schema invalid 的 active worker 也执行同样有界清理；OS 延迟不能转为无界等待。
    - **验收：** hang、忽略 terminate、kill 后延迟和 late result fake 都只产生一个终态；任何迟到 callback 不改变 session；所有单次 wait≤100ms。
    - _Requirements: 3.9, 3.16, 3.17, 3.18, 3.36, 3.38, 3.39_

  - [ ]* 9.5 编写 worker scheduling 属性测试
    - **Property 4: Worker scheduling is bounded and URL-isolated**
    - 验证 single URL、active≤4 和 completion order 不改变 input identity。
    - **验收：** 被选择且依赖获批时至少运行 100 个 queue/completion orders。
    - **Validates: Requirements 3.12, 3.13, 3.14**

  - [ ]* 9.6 编写 parent deadline 属性测试
    - **Property 5: One parent deadline governs the whole worker lifecycle**
    - 验证 pre-start deadline 不重置、每次 wait≤100ms、每个 timeout≤remaining。
    - **验收：** 被选择且依赖获批时至少运行 100 个阶段耗时组合。
    - **Validates: Requirements 3.1, 3.2, 3.9, 3.39**

  - [ ]* 9.7 编写 timeout/stale result 属性测试
    - **Property 6: Timed-out and stale workers cannot mutate session state**
    - 生成 deadline/result/generation race，验证 timeout 或 stale-discard 唯一胜出且无晚到 mutation。
    - **验收：** 被选择且依赖获批时至少运行 100 个 race orders。
    - **Validates: Requirements 3.16, 3.38**

  - [ ]* 9.8 编写 escalation bounded-wait 属性测试
    - **Property 7: Worker escalation has bounded waits**
    - 验证 terminate≤1s、必要时 kill≤1s、最终 non-blocking reap/close。
    - **验收：** 被选择且依赖获批时至少运行 100 个 fake states。
    - **Validates: Requirements 3.17, 3.18, 3.39**

  - [ ]* 9.9 编写 IPC fail-closed 属性测试
    - **Property 8: Worker IPC validation is fail-closed**
    - 生成任意 bytes/frame/schema 组合，验证只有一个完整合规消息被接受；覆盖 exact allowlists、failure 禁止 success-only 字段、27-ASCII timestamp、1..6 redirect 端点一致、URL 长度、static/dynamic byte limits、RequestContext equality、`source_id` rejection 和不变的 32 MiB frame limit。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples，覆盖全部上限和 trailing/duplicate frame。
    - **Validates: Requirements 3.19, 3.20, 3.21, 3.22, 3.23, 3.24, 3.25, 3.26, 3.27, 3.28, 3.30, 3.31, 3.32, 3.33, 3.34, 3.35, 3.36**

- [ ] 10. 实现 URL admission、fixed-IP transport 和有界响应处理
  - [ ] 10.1 实现 URL 规范化、Resolver 全地址准入和公网判定
    - 只接受 absolute HTTP:80/HTTPS:443，无 userinfo、空 host、zone ID 或非法端口；hostname IDNA/lowercase，fragment 移除，空 path 变 `/`。
    - Resolver 返回非空且每个 IPv4/IPv6 都通过公网判定才批准当前 hop；IPv4-mapped IPv6 重检映射地址。
    - **验收：** 混合公网/非公网整 hop 在连接前 blocked；规范化重复 URL 一致；公开 reason 不暴露解析地址或本机网络细节。
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

  - [ ] 10.2 实现 fixed-IP HTTP/HTTPS 直连与 peer/TLS 核验
    - 只调用 `socket_factory.socket(family, socktype, protocol).connect(sockaddr)`，sockaddr 必须来自当前 Approved_IP_Set；明确禁止 `super().connect`、`socket.create_connection`、default hostname opener、`set_tunnel` 和环境/系统代理。
    - HTTP 在发送 request 前和 response peer 可见后核验；HTTPS 在 TLS wrap 前后核验 Peer_IP；TLS SNI 与证书 hostname 始终使用原 normalized hostname。
    - **验收：** peer 非公网或不在 set 时立即关闭并 blocked；连接阶段没有第二次 hostname resolve；默认 CA/hostname verification 保持开启。
    - _Requirements: 2.6, 2.7, 2.8, 2.12, 2.13, 2.14, 2.15, 2.16, 2.17_

  - [ ] 10.3 实现 fresh-per-hop redirect 和共享 deadline
    - 301/302/303/307/308 每跳关闭 prior response/socket 后，重新 URL admission、DNS、Approved_IP_Set、fresh fixed connection、peer 和 TLS；最多 5 hops，第 6 次返回 `redirect_error`。
    - worker 使用主进程传入的同一 deadline；connect timeout 为 `min(5s, remaining)`，所有潜在阻塞操作使用 remaining。
    - **验收：** redirect 到非法 scheme/port 返回 redirect_error；每 hop 新 socket；remaining≤0 后无新 I/O；没有 operation 获得超出 remaining 的 timeout。
    - _Requirements: 2.9, 2.10, 2.11, 2.18, 3.1, 3.2, 3.9_

  - [ ] 10.4 实现 final response admission 和 chunk-independent 流式限制
    - 只接受 2xx 与大小写不敏感的 `text/html`/`text/plain`；固定 User-Agent，不发送 Cookie、Authorization、Referer 或用户自定义 header。
    - 逐块累计 Transfer_Bytes；identity/gzip/deflate 使用真实 `zlib.decompressobj` 流式累计 Decoded_Bytes，输出限制为剩余额度+1；禁止完整解压后检查。
    - **验收：** transfer>5 MiB、decoded>20 MiB、非 2xx、不支持媒体/encoding 各映射指定状态；分块方式不改变决定；所有资源在 finally 关闭。
    - _Requirements: 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.10, 3.11_

  - [ ] 10.5 实现 allowlisted FetchOutcome 与浏览器安全状态
    - 将 URL、redirect、deadline、HTTP、media、size、charset/encoding、TLS、network 和未知错误映射到唯一 Terminal_Fetch_Status/reason；成功只暴露 paragraph count/final URL。
    - **验收：** 每 fetch 恰好一个 terminal outcome；公开 detail 不含 stack、env、path、content、token、Peer_IP 或 Approved_IP_Set；未知错误为固定 fetch_error 类别。
    - _Requirements: 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.9_

  - [ ]* 10.6 编写 URL admission 属性测试
    - **Property 2: URL hop admission is fail-closed**
    - 验证仅合法 scheme/port/no-userinfo/non-empty/all-public 组合可连接。
    - **验收：** 被选择且依赖获批时至少运行 100 个 IPv4/IPv6/mapped/mixed examples。
    - **Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.5**

  - [ ]* 10.7 编写 pinned hop-local connection 属性测试
    - **Property 3: Connections remain pinned and hop-local**
    - 验证 fresh socket、approved sockaddr、TLS 前后 peer、原 hostname SNI 和 prior close。
    - **验收：** 被选择且依赖获批时至少运行 100 个 redirect/peer combinations。
    - **Validates: Requirements 2.6, 2.7, 2.8, 2.9, 2.13, 2.15, 2.16, 2.17, 2.18**

  - [ ]* 10.8 编写 body 双上限属性测试
    - **Property 9: Body limits do not depend on chunk boundaries**
    - 对 identity/gzip/deflate 与任意分块验证 5 MiB/20 MiB 边界和 limit+1 状态。
    - **验收：** 被选择且依赖获批时至少运行 100 个 partitions，超限不保留完整输出。
    - **Validates: Requirements 3.3, 3.4, 3.5, 3.6**

  - [ ]* 10.9 编写 final response admission 属性测试
    - **Property 10: Final response admission follows status and media type**
    - 生成 HTTP status 与 Content-Type 参数组合，验证仅 2xx HTML/plain 进入 extraction。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples。
    - **Validates: Requirements 3.7, 3.8, 3.10**

- [ ] 11. 实现正文提取和三层证据身份
  - [ ] 11.1 实现版本化 stdlib HTML/plain BodyExtractor
    - plain text 统一 CRLF/CR、NFKC、按空白行切块并折叠段内空白；HTML 使用 `HTMLParser(convert_charrefs=True)`，排除设计列出的非内容子树，在固定 block 边界按 data 到达顺序输出。
    - **验收：** 输出仅含非空规范化段落且保持 source order；blocked subtree 不泄露；无 title 回退规范化 hostname；空段落结果为 `empty_content`。
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.13_

  - [ ] 11.2 实现 Raw_Content_Hash
    - 在 charset decoding 前，对 exact Content-Encoding-decoded admitted bytes 计算小写 SHA-256，并记录到 SourceRecord/EvidenceRecord；提取后释放 raw bytes。
    - **验收：** 相同 decoded bytes 必得相同 hash；hash 不受 URL、时间、charset 文本结果或段落切分影响；输入严格为 admitted decoded bytes。
    - _Requirements: 4.5, 4.9, 4.14, 11.4_

  - [ ] 11.3 实现 Document_Hash、Paragraph_ID versioned framing 与完整记录组装
    - `Document_Hash` 按 design 对 document tag、Extraction_Version、paragraph count、每个 ordinal/text 进行 u64be length-prefixed framing；`Paragraph_ID` 按 paragraph tag、Document_Hash、ordinal/text framing。
    - worker 组装 allowlisted success source candidate 和 Paragraph 数据，但不得生成 `source_id`；`fetched_at_utc` 沿用最终 body read+Content-Encoding decode 完成时已记录的 27 ASCII UTC 值，不得在 extraction、组装或序列化阶段重写。
    - 主进程只在 Task 9.2 完整验证后组装记录：SourceRecord 的 submitted/normalized/input order 来自 RequestContext，final URL/title/media/charset/hashes/version/fetched time/redirect chain/byte counts 来自 verified IPC，`source_id` 由主进程派生；EvidenceRecord 携带双 hash、ID、版本、original/final URL、title、input order、ordinal/text。
    - **验收：** 等 ordered normalized paragraphs+version 独立于 raw bytes 得到相同 Document_Hash；Paragraph_ID 不含 URL、时间、随机值或 Python `hash()`；字段边界无歧义；SourceRecord 每个必需字段都有且只有 RequestContext、verified IPC 或 main-derived 权威来源，缺失或冲突时不创建任何部分记录。
    - _Requirements: 4.6, 4.7, 4.8, 4.10, 4.11, 4.12, 4.14, 4.15, 4.16, 4.17, 4.18, 11.5_

  - [ ]* 11.4 编写 extraction 属性测试
    - **Property 11: Extraction preserves normalized content order**
    - 验证 NFKC、换行等价、source order、非空和 blocked subtree。
    - **验收：** 被选择且依赖获批时至少运行 100 个 plain/HTML event examples。
    - **Validates: Requirements 4.1, 4.2, 4.3, 4.4**

  - [ ]* 11.5 编写 versioned identity framing 属性测试
    - **Property 12: Evidence identities use distinct versioned framing**
    - 验证 Raw_Content_Hash、Document_Hash、Paragraph_ID 的各自输入与 EvidenceRecord 字段。
    - **验收：** 被选择且依赖获批时至少运行 100 个 bytes/version/paragraph combinations。
    - **Validates: Requirements 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 4.11, 4.12**

  - [ ]* 11.6 编写 extraction/document identity 确定性属性测试
    - **Property 13: Extraction and document identity are deterministic**
    - 验证同 bytes/version 重复处理完全一致，以及不同 raw inputs 得到相同段落序列时 Document_Hash 一致。
    - **验收：** 被选择且依赖获批时至少运行 100 个 examples。
    - **Validates: Requirements 4.14, 4.15, 11.4, 11.5**

- [ ] 12. 协调 research worker 状态并发布检索快照
  - [ ] 12.1 接入 FetchWorkerRunner 与 generation-aware session 状态机
    - 创建 research 时先按 input order 发布 pending entries，再通过最多 4 个 worker runner 执行；状态转为 fetching/唯一 terminal，单 URL 失败不取消其余 URL。
    - callback 持有 `(session_id, research_id, generation)`；网络和 worker wait 不持 session lock；全部 terminal 后只聚合 success EvidenceRecord。
    - **验收：** completion order 不改变输入顺序；每 URL 恰好一个 terminal；timeout/replacement 后 late result 被拒；全部失败时 retrieval disabled 且说明无可搜索 Paragraph。
    - _Requirements: 3.14, 3.38, 7.1, 8.1, 8.2, 8.8, 8.10_

  - [ ] 12.2 原子构建并发布 immutable retrieval snapshot
    - 成功记录按 `(source_input_order, paragraph_ordinal)` 构建共享 index；构建成功后一次性替换 snapshot，失败则清除 partial index 并保持状态可审计。
    - **验收：** partial index 不可见；失败 source 零段落进入 index；snapshot 与 generation 绑定，旧选择不能跨 snapshot 使用。
    - _Requirements: 7.1, 9.12, 11.6, 11.7, 11.8_

  - [ ]* 12.3 编写 fetch status 隔离属性测试
    - **Property 22: Fetch status is isolated, terminal once, and publicly safe**
    - 生成 per-URL outcomes/completion races，验证 terminal once、failure isolation、all-failure disable 与 browser allowlist。
    - **验收：** 被选择且依赖获批时至少运行 100 个 schedules。
    - **Validates: Requirements 8.2, 8.4, 8.7, 8.8, 8.9, 8.10**

- [ ] 13. 接入 M0 段落检索和相邻上下文
  - [ ] 13.1 实现 EvidenceRetrievalService
    - 将每个成功 EvidenceRecord 转成共享 core 单 `text` 字段 document，stable key 为 `(source_input_order, paragraph_ordinal)`；使用 Normalized_Query 和 evidence profile 返回最多 10 个 token-overlap hits。
    - 保留完整 float score、8 位 display score、rank 和 retriever config ID；空 token/无 overlap 返回空。
    - **验收：** 模块不导入 `BM25Okapi`、不创建四表/agent、不启用 vector/RRF；相同输入返回相同 Paragraph_ID 排名和 score。
    - _Requirements: 5.1, 5.3, 5.5, 5.6, 5.20, 7.1, 7.2, 7.3, 7.4, 11.1, 11.6_

  - [ ] 13.2 实现 hit/context 分离的 RetrievalResult
    - context 只取同 Document_Hash 的 ordinal±1，不参与 candidate、score、rank 或 hit dedupe；共享 context 在每个 result 中保持 context role，同段可在另一 result 保持 hit role。
    - **验收：** 最多 10 hits，score 非增且 tie 按 stable key；无 overlap 不提升 context；每个 hit/context 唯一解析到 active EvidenceRecord。
    - _Requirements: 7.5, 7.6, 7.7, 7.8, 7.9, 7.12, 7.13, 7.14, 11.7_

  - [ ]* 13.3 编写 evidence indexing/retrieval 属性测试
    - **Property 20: Evidence indexing and retrieval are complete and bounded**
    - 验证成功/失败来源成员、Normalized_Query、top 10、score 顺序和唯一 EvidenceRecord。
    - **验收：** 被选择且依赖获批时至少运行 100 个 source/query examples。
    - **Validates: Requirements 7.1, 7.2, 7.3, 11.6, 11.7**

  - [ ]* 13.4 编写 supplemental context 属性测试
    - **Property 21: Supplemental context is adjacency-only and score-neutral**
    - 验证同文档 ordinal±1、shared context role、score/rank 不变和 no-overlap empty。
    - **验收：** 被选择且依赖获批时至少运行 100 个 ordered documents。
    - **Validates: Requirements 7.8, 7.9, 7.12, 7.13, 7.14**

- [ ] 14. 实现 EvidencePackage 全 provenance 和确定性 Markdown
  - [ ] 14.1 实现 server-owned EvidencePackage 构建
    - 只从当前 immutable retrieval snapshot 解析非空 hit IDs 和 previous/next flags；拒绝未知、重复、过期或 config mismatch 引用。
    - package 顶层包含独立 package/application/extraction/retriever 版本、Research Question、UTC timestamp 和人工核验声明；每个 hit 保留 rank、score、title、original/final URL、Raw_Content_Hash、Document_Hash、Paragraph_ID、Extraction_Version，context 使用独立标签。
    - **验收：** 客户端 rank/score/text 不成为可信来源；所有导出 hit/context 唯一解析到 active EvidenceRecord；空选择拒绝。
    - _Requirements: 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 9.12, 9.13, 11.2, 11.3, 11.8_

  - [ ] 14.2 实现 deterministic Markdown renderer
    - 按 metadata、verification notice、question、rank、previous/next 固定顺序渲染；动态文本进入确定性 fenced block，score 固定 8 位小数。
    - **验收：** 相同 package+timestamp byte-identical；只改 timestamp 不改变其他字节、fence、order 或 score；完整 Markdown 可交给 clipboard/fallback。
    - _Requirements: 9.9, 9.10, 9.11_

  - [ ]* 14.3 编写 context selection 属性测试
    - **Property 23: Context selection is independent**
    - 验证 0/1/2 context 的全部 valid flag 组合只包含请求 context 且 hit identity 不变。
    - **验收：** 被选择且依赖获批时至少运行 100 个 combinations。
    - **Validates: Requirements 9.2**

  - [ ]* 14.4 编写 EvidencePackage provenance 属性测试
    - **Property 24: Evidence packages preserve complete typed provenance**
    - 验证顶层版本/问题/时间/config 和每 hit 双 hash、ID、URL、score、label 的 server-owned 完整性。
    - **验收：** 被选择且依赖获批时至少运行 100 个 packages，跨 snapshot 引用失败。
    - **Validates: Requirements 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 11.2, 11.3, 11.8**

  - [ ]* 14.5 编写 Markdown 确定性属性测试
    - **Property 25: Markdown is deterministic apart from generation time**
    - 验证同 timestamp byte-identical，只改 timestamp 时其余输出不变。
    - **验收：** 被选择且依赖获批时至少运行 100 个 Unicode/反引号/换行 examples。
    - **Validates: Requirements 9.9**

- [ ] 15. 实现 research、retrieval 和 EvidencePackage API
  - [ ] 15.1 实现 research 创建和状态轮询 API
    - `POST /api/research-sessions` 验证后发布 ordered pending entries并返回 202；`GET /api/research-sessions/{id}` 按 input order 返回 allowlisted pending/fetching/terminal view。
    - **验收：** 一个 URL 失败不使 whole API 失败；success 包含 count/final URL，failure 只有固定 reason；unknown/stale ID 为 404；all-failure 为 `retrieval_ready=false`。
    - _Requirements: 1.2, 1.3, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.9, 8.10_

  - [ ] 15.2 实现 retrieval 与 evidence-package mutation API
    - retrieval 只用服务端保存的 Normalized_Query；package 只接收 hit ID 与 context flags；index 未就绪或 stale selection 返回 409，空选择 400。
    - **验收：** retrieval view 含 rank、score、config、title、final URL、Paragraph_ID 和分离 context；package response 返回完整 Markdown/version；所有 mutation 复用已建立的 HTTP 安全门。
    - _Requirements: 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 9.1, 9.2, 9.3, 9.6, 9.12, 11.1, 11.2_

- [ ] 16. 实现原生前端和复制 fallback
  - [ ] 16.1 实现 research input、URL 和 fetch status UI
    - 用 native HTML/CSS/JS 提供 question、1–20 URLs、字段错误、create/poll 和 input-order status；动态内容只经 `textContent`/DOM API。
    - **验收：** pending/fetching/每种 terminal 可显示；无 searchable paragraph 时 retrieval disabled；不使用框架、inline script 或不可信 `innerHTML`。
    - _Requirements: 1.1, 1.2, 1.3, 1.5, 1.6, 8.1, 8.2, 8.10, 10.11, 10.13, 12.2_

  - [ ] 16.2 实现 retrieval provenance 与 hit/context 显示
    - 显示 rank/score、title、final URL、Paragraph_ID、hit text；链接使用 `target="_blank"` 与 `rel="noopener noreferrer"`；固定标记 `命中段落` 与 `补充上下文（非命中）`。
    - **验收：** context 无额外 rank/score；空结果有明确消息；所有 fetched text 为纯文本；每 hit 可按 Paragraph_ID 回溯。
    - _Requirements: 7.3, 7.4, 7.5, 7.6, 7.7, 7.8, 7.9, 7.10, 7.11, 7.13, 7.14, 11.7_

  - [ ] 16.3 实现 selection、clipboard 和 textarea fallback
    - 每 hit 可选，previous/next context 独立选择；只发送 server ID/flags。调用 `navigator.clipboard.writeText`，失败时把完整 Markdown 放入 readonly selectable textarea 并显示失败提示。
    - **验收：** context 不能脱离 hit 导出；clipboard failure 不截断内容；页面声明 candidate evidence requires human verification；空选择显示 selection message。
    - _Requirements: 9.1, 9.2, 9.10, 9.11, 9.12, 9.13_

- [ ] 17. 创建并执行必要离线 acceptance scripts
  - [ ] 17.1 执行完整 benchmark Compatibility Gate
    - 使用 Frozen Benchmark Fixture 在精确版本一致时连续三次验证 BM25-only、deterministic vector/RRF 和 encode-failure latch 的所有完整字段、score+hex、排名和调用状态；版本不一致只报告 `environment_mismatch`。
    - **验收：** 三类比较全部实际通过才可声明兼容；`environment_mismatch` 阻塞兼容结论但不标为代码回归；任何失败都不得更新 golden。
    - _Requirements: 5.12, 5.13, 5.14, 5.15, 5.17, 5.18, 5.21_

  - [ ] 17.2 创建并执行 Fixed Chinese Fixture gate
    - 只读取 task 1 冻结 fixture，调用生产 shared retriever 输出每题 top-10 IDs、每题 recall 和 macro Recall@10，连续运行三次。
    - **验收：** 实际 macro Recall@10≥0.90 且三次 ranked IDs/metric 相同；记录 fixture/config/tokenizer/Python/dependency 版本；未运行不得上报分数。
    - _Requirements: 6.7, 6.8_

  - [ ] 17.3 创建并执行普通 `assert` Security_Acceptance_Suite
    - 使用 fake Resolver/Clock/SocketFactory/TLSFactory/ResponseLike/FetchWorkerRunner/WorkerProcessFactory，离线验证 all-address DNS、固定 sockaddr、无二次 resolve、禁止 API、TLS 前后 peer、SNI/certificate、fresh hops、pre-start deadline、≤100ms monitor、active≤4、terminate/kill/reap、late result 和全部 malformed IPC/limit case。
    - IPC acceptance 必须覆盖：顶层/source/paragraph exact allowlist；failure 禁止 `source`/`paragraphs`；success source 的 `normalized_submitted_url`、`fetched_at_utc`、`redirect_chain`、`transfer_bytes`、`decoded_bytes_count`；worker `source_id` rejection；submitted/normalized/input order 与 RequestContext 一致；redirect 1..6、首末一致和每 URL≤8192；exact 27 ASCII UTC timestamp 及非法 calendar 值；byte schema ranges 与更低 RequestContext dynamic limits；不变的 32 MiB frame、one-message 和 fail-closed malformed output。
    - 不使用真实 DNS、outbound socket、TLS handshake、公网或真实 worker subprocess；另用离线 production smoke 断言默认 SSLContext verification。
    - **验收：** `py -3.14` 普通脚本所有 assert 通过；验证 fetch completion timestamp 取自 final body read+Content-Encoding decode 完成时而非 IPC receipt/validation；验证每个 SourceRecord 必需字段均来自 RequestContext、verified IPC 或 main-derived 三类之一；失败输出固定案例且无秘密；该必要脚本不依赖 Hypothesis。
    - _Requirements: 3.19, 3.20, 3.21, 3.22, 3.23, 3.24, 3.25, 3.26, 3.27, 3.28, 3.29, 3.30, 3.31, 3.32, 3.33, 3.34, 3.35, 3.36, 4.16, 4.17, 4.18, 13.8, 13.9, 13.10, 13.11, 13.12, 13.13_

  - [ ] 17.4 创建并执行 streaming/crypto acceptance script
    - fake ResponseLike 配合真实内存 `zlib.decompressobj` 覆盖 identity/gzip/deflate 的 limit/limit+1 与任意 chunk；用 `hashlib` 验证 Raw_Content_Hash、Document_Hash 和 Paragraph_ID framing。
    - **验收：** 所有普通 assert 实际通过；任意 chunking 不改变状态/hash；三层身份输入保持区分。
    - _Requirements: 3.3, 3.4, 3.5, 3.6, 4.5, 4.6, 4.7_

  - [ ] 17.5 创建并执行 configuration/local Web security script
    - 用隔离配置目录验证 `.env` override/no-fallback、缺失 `.env` actionable error、SessionStore 先于 route、loopback bind、Host/Origin/CSRF/JSON/POST/CSP、static allowlist 与 browser-visible field allowlist。
    - **验收：** 普通 assert 全部通过；不启动长驻 server；不读取真实 secrets；证明安全门失败不 mutation。
    - _Requirements: 10.1, 10.2, 10.4, 10.6, 10.8, 10.10, 10.12, 12.3, 12.4, 12.18_

  - [ ] 17.6 创建并执行离线 end-to-end script
    - 用 fake worker/transport 从 session、乱序 worker completion、IPC、HTML/plain extraction、双 hash/Paragraph_ID、index、retrieval、context、selection 到 Markdown 走通，并覆盖全部 failure、empty result、empty/stale selection。
    - success IPC 场景必须覆盖完整 source exact allowlist、final body read+Content-Encoding decode 完成时的 27 ASCII `fetched_at_utc`、1..6 redirect endpoint consistency、byte schema/dynamic limits 和 RequestContext equality；验证 worker 不能提供 `source_id`，主进程只在完整验证后派生。
    - **验收：** 重复运行产生相同 ID、ranking、score 和除 timestamp 外相同 Markdown；每个 SourceRecord 必需字段均可追溯到 RequestContext、verified IPC 或 main-derived 三类之一，任一必需字段缺失/冲突/未验证时零部分记录发布；无模型、数据库、Docker、vector service、API key、session persistence 或上游修改；使用普通脚本而非 pytest。
    - _Requirements: 1.7, 3.21, 3.27, 3.28, 3.29, 3.30, 3.31, 3.32, 3.33, 3.34, 4.14, 4.16, 4.17, 4.18, 5.20, 7.1, 7.8, 8.8, 9.6, 9.9, 11.5, 11.7, 11.8, 12.5, 12.7, 12.8, 12.9, 12.10, 12.11_

  - [ ] 17.7 再次执行最终全量 compatibility 回归
    - 完整 M0 接入后，重新运行 task 17.1 的同一 gate，仍覆盖 BM25-only、deterministic vector/RRF 和 encode-failure latch，而非只比较 BM25。
    - **验收：** 精确环境一致时三次完整比较通过；环境不一致返回 `environment_mismatch` 并阻塞结论；失败不更新 golden。
    - _Requirements: 5.9, 5.12, 5.13, 5.14, 5.15, 5.17, 5.18, 5.21_

- [ ] 18. Final checkpoint - Ensure all tests pass
  - 必要 compatibility、Fixed Chinese、Security_Acceptance_Suite、streaming/crypto、configuration/Web security 和 offline E2E 脚本必须已实际运行且通过；任一未运行、失败或 compatibility `environment_mismatch` 都阻塞相应完成声明。可选 Hypothesis 只有依赖已获单独批准且具体任务被选择后才阻塞。Ensure all tests pass, ask the user if questions arise.

- [x] 19. 实现与受保护 artifact 隔离的最小纵向切片
  - 本 lane 只用于尽早贯通一个单 URL 产品路径，不替代 Tasks 8–17 的正式安全、共享检索、中文质量、worker 隔离或完整 EvidencePackage 工作；不得据此宣称 Requirement 2 的 DNS/Peer_IP pinning、Requirement 5 的共享检索迁移或 Requirement 6 的中文 Recall@10 已满足。

  - [x] 19.1 准备纯标准库的 slice 目录与接口契约
    - 在独立的 `evidence_workbench/vertical_slice/` 下定义单 URL 输入、fetch request/outcome、source、paragraph、ranked evidence 和 Markdown DTO，以及 FetchAdapter、ExtractionAdapter、LegacyRetrievalWrapper 的窄接口；本任务不得 import `httpx` 或 `trafilatura`。
    - 接口只覆盖单个 Research_Question 和单个绝对 HTTP/HTTPS URL，并保留 original URL、final URL、title、paragraph ordinal/text 和检索 rank；不创建 fixture，不触碰 `shared_retrieval/`、中文 tokenizer、`demo系统/our_system.py` 或 LegacyBenchmarkAdapter。
    - **验收：** 目录和接口可只用 Python 3.14 标准库导入；没有抓取、Trafilatura 或 BM25 公式实现；该准备任务可独立完成，但不表示依赖已批准或切片可运行。
    - _Requirements: 1.1, 1.2, 1.3, 7.5, 7.6, 7.7, 12.1, 12.2, 12.12_

  - **Dependency Approval Gate（仅保护 vertical-slice lane，不是编码任务）**
    - 提议的精确运行依赖仅为 `httpx==0.28.1` 与 `trafilatura==2.4.0`。
    - 如用户明确批准，未来安装命令为：`py -3.14 -m pip install httpx==0.28.1 trafilatura==2.4.0`。
    - 本次任务图更新不声明依赖、不修改 `requirements.txt` 或其他依赖文档，也不执行安装命令。
    - 用户未明确批准这两个精确依赖及上述安装命令前，Tasks 19.2、19.3、19.5 和 19.6 必须保持 blocked；不得创建会 import Trafilatura 的代码，不得假装该 slice 可导入、运行或通过验收。
    - 该 gate 不阻塞 fixture lane；Human Approval A/B 也不代替此依赖批准。

  - [x] 19.2 实现 HTTPX 单 URL 抓取 adapter
    - **Gate dependency:** 只有 Dependency Approval Gate 已记录为 approved 后才允许开始。
    - 使用固定 `httpx==0.28.1`，显式 `httpx.Client(trust_env=False, follow_redirects=False)`；每个 3xx 由 adapter 手动解析 `Location`、规范化并重新校验 HTTP/HTTPS URL，最多跟随 5 跳，不允许 HTTPX 自动 redirect。
    - 使用 streaming API 分块读取并计数，达到 transfer/decoded 配置上限即停止；不得先把未知大小响应完整载入内存。adapter 接收外层单调时钟 total-deadline 接口，每跳和每次读取只使用剩余预算，预算耗尽返回 timeout outcome。
    - 只接收 2xx `text/html` 或 `text/plain`，发送固定 User-Agent，并返回 allowlisted status、original/final URL、media type、charset、title 候选和 admitted decoded bytes；异常详情不得向页面泄露 stack、环境或路径。
    - **验收：** fake transport 可观察到 `trust_env=False`、`follow_redirects=False`、手动逐跳处理、流式 limit/limit+1 决策和外层 deadline 传递；实现不得声称 HTTPX 路径已满足 DNS 全地址、固定 sockaddr 或 Peer_IP pinning，正式安全完成仍由 Tasks 9–10/17.3 负责。
    - _Requirements: 2.1, 2.2, 2.3, 2.9, 2.10, 2.11, 2.12, 3.1, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.10, 3.11_

  - [x] 19.3 实现 Trafilatura 正文提取 adapter 与段落切分
    - **Gate dependency:** 只有 Dependency Approval Gate 已记录为 approved 后才允许开始。
    - 使用固定 `trafilatura==2.4.0` 的纯提取调用处理 adapter 已取得的 HTML；Trafilatura adapter 不自行联网。plain text 走本地规范化路径。
    - 对提取文本执行 NFKC、换行规范化、空白行分段和段内空白折叠，删除空段并保持顺序；输出 Task 19.1 的 Paragraph DTO。提取为空时返回 `empty_content`。
    - **验收：** 同一 admitted content 重复提取得到相同有序段落；adapter 不执行 URL fetch、递归抓取、JavaScript、PDF 或 authenticated content；不创建或修改正式 tokenizer、fixture 或受 Approval B 保护的文件。
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.13, 12.12_

  - [x] 19.4 实现只读现有 `_hybrid_retrieve` wrapper
    - 通过只读加载现有 `demo系统/our_system.py` 并调用其 `_hybrid_retrieve`；不得修改该文件，不得复制 `_tokenize`、BM25 加权公式、RRF 公式或 `BM25Okapi` scoring。
    - 每次检索把有序 Paragraph 映射为现有 `_subject_body` 可接受的临时 rows，并创建全新的最小 agent/cache：`_emb_failed=True`、`_emb_model=None`、`_retr_cache=None`；每次调用必须新建 cache，禁止跨请求复用。trim 后空 query 在 wrapper 外直接返回空，不调用 `_hybrid_retrieve`。
    - wrapper 只把 `_hybrid_retrieve` 返回的 row 顺序映射回 paragraph ID/ordinal 和 rank；由于现有函数不返回 BM25 float，slice 不得复制公式或伪造 score，也不得宣称满足 Requirement 7.4。Human Approval B 前仅允许这种只读调用，不得创建 `shared_retrieval/`、中文 tokenizer 或 LegacyBenchmarkAdapter。
    - **验收：** spy 可证明每个非空 query 恰调用现有 `_hybrid_retrieve`、agent 始终禁用 embedding、每次 `_retr_cache` 初始为 `None`、空 query 零调用；代码中不存在第二套 BM25/RRF 公式或对受保护文件的写入。
    - _Requirements: 5.2, 5.6, 5.8, 5.20, 7.2, 7.3_

  - [x] 19.5 接通单 URL 本地 Web 输入与证据/来源展示
    - **Gate dependency:** 只有 Dependency Approval Gate 已记录为 approved，且 Tasks 19.1–19.4 完成后才允许开始。
    - 用原生 HTML/CSS/JavaScript 和本地 Python handler 接通单个 question/URL、抓取状态、提取段落、wrapper 排名以及最多 10 条 evidence；显示 rank、命中段落、source title、original URL、final URL 和 paragraph ordinal，并把动态值仅作为文本渲染。
    - 页面明确标注该 lane 是候选证据最小切片，未完成正式 SSRF pinning、中文检索质量和完整 provenance；不得加入多 URL、模型、数据库、浏览器自动化或其他产品能力。
    - **验收：** 单 URL 正常路径可从表单到 ranked evidence；blocked/timeout/http/media/size/empty/fetch error 有可读状态；页面不伪造 BM25 score，不把抓取文本作为 HTML 执行。
    - _Requirements: 1.1, 1.2, 1.5, 7.3, 7.5, 7.6, 7.7, 7.10, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 10.11, 10.13_

  - [x] 19.6 接通 slice Markdown 候选证据输出
    - **Gate dependency:** 只有 Dependency Approval Gate 已记录为 approved，且 Task 19.5 完成后才允许开始。
    - 将用户选择的 ranked paragraph 渲染为确定性 Markdown，包含 slice format version、Research Question、生成时间、rank、source title、original/final URL、paragraph ordinal、正文和“候选证据，需人工核验”声明；不伪造 BM25 score、Raw_Content_Hash、Document_Hash、Paragraph_ID 或正式 EvidencePackage 字段。
    - 前端复制失败时显示完整可选择 Markdown；本任务只结束最小纵向切片，不替代正式 Tasks 14–16。
    - **验收：** 相同选择和 timestamp 得到 byte-identical Markdown；空选择被拒绝；clipboard 失败不丢内容；产物明确使用独立 slice version，不能与 `evidence-package-v1` 混淆。
    - _Requirements: 9.1, 9.5, 9.8, 9.9, 9.10, 9.11, 9.12, 9.13_

## Notes

- `Human Approval Checkpoint A` 与 `Human Approval Checkpoint B` 是 fixture/full-foundation lane 的非编码执行门禁，不是可由代码代理自动完成的 task。执行器到达对应 lane-local 独占 wave 时必须停止、展示完整 review package 并等待用户输入；只有审阅后明确记录的人工批准状态才能放行该 lane 的下一 wave。两个 checkpoint 不阻塞独立 vertical-slice lane。
- Task 1.1、Checkpoint A、Task 1.2、Checkpoint B 在 fixture/full-foundation lane 内严格串行。complete、文件存在、validation 成功、report 文本或说明性措辞都不能推断批准。`Human_Approval_B = approved` 前，Task 2 及以后原有 foundation tasks 仍保持阻塞，并禁止任何 lane 创建或修改 `shared_retrieval/`、Chinese_Bigram_Tokenizer、`demo系统/our_system.py` 或 LegacyBenchmarkAdapter 实现 artifact；Task 19 仅可在独立目录工作并只读调用现有 `_hybrid_retrieve`。
- Task 19 是实现阶段的最小纵向切片，不扩展产品范围，不替代正式安全与检索迁移。Task 19.1 可在无新依赖时准备纯接口；Dependency Approval Gate 未获用户对 `httpx==0.28.1`、`trafilatura==2.4.0` 和指定安装命令的明确批准前，Tasks 19.2、19.3、19.5、19.6 均 blocked，且本计划不得被解释为已经声明或安装依赖。
- 标记 `*` 的子任务是可选 Hypothesis 属性测试或其依赖声明。只有用户单独批准依赖变更且具体任务被选择后才创建、执行并成为 checkpoint 门禁；未批准或未选择时保持未执行，不得标注通过。
- 最新 `design.md` 定义 30 个 Correctness Properties。Property 1–28 保留现有独立可选 property task；Property 29 的 SourceRecord authority 验收由 Tasks 2.1、9.2、11.3、17.3 和 17.6 明确覆盖；Property 30 由非编码 Approval A/B 门禁、dependency graph 和执行器停止等待规则强制，不把人工批准伪装为 coding task。可选 PBT 不能替代必要门禁。
- Frozen Benchmark Fixture 与 Fixed Chinese Fixture 必须在对应 tokenizer/core/profile 改动前冻结。benchmark version mismatch 只产生 `environment_mismatch`，不判回归、不更新 golden；中文 gold 修正必须有来源证据、理由、旧/新标签和新版本。
- 所有自动验证使用普通 Python/原生 JavaScript 脚本和 `assert`，不引入 pytest。未经实际运行不得声明 Recall@10、benchmark 兼容、安全验收或任何实验分数。
- `.env` 是唯一运行配置来源；`.env.example` 与 `docs/m0_quick_start.md` 是必要 M0 交付物，但本计划阶段不创建它们、不执行安装。
- 所有任务只修改本仓库。不得修改上游 `whale-ying-memory`，不得加入模型 API、数据库、Docker、dense vector、向量数据库、工作台 RRF 或第二套 BM25。
- 若 fixed-IP transport 无法满足 sockaddr pinning、peer/SNI/证书不变量，worker runner 无法提供有界 cleanup，或两个 fixture 无法可信冻结，应返回 requirements clarification；不得放宽安全边界、跳过 review package/明确人工批准门禁或重写 golden。

## Task Dependency Graph

```json
{
  "execution_model": "Wave IDs preserve incremental order within each lane. Gates are lane-scoped: an unresolved gate blocks only later tasks in the same lane. The Task 21 lane depends only on completed Task 19.",
  "waves": [
    { "id": 0, "tasks": ["1.1", "19.1"] },
    { "id": 1, "tasks": [], "lane_gates": { "fixture-and-full-foundation": "Human Approval Checkpoint A", "minimal-vertical-slice": "Dependency Approval Gate" } },
    { "id": 2, "tasks": ["1.2", "19.2"] },
    { "id": 3, "tasks": ["19.3"], "lane_gates": { "fixture-and-full-foundation": "Human Approval Checkpoint B" } },
    { "id": 4, "tasks": ["1.3", "19.4"] },
    { "id": 5, "tasks": ["1.4", "19.5"] },
    { "id": 6, "tasks": ["2.1", "19.6"] },
    { "id": 7, "tasks": ["2.2", "21.1"] },
    { "id": 8, "tasks": ["3.1", "21.2"] },
    { "id": 9, "tasks": ["3.2", "21.3"] },
    { "id": 10, "tasks": ["4.1", "21.4"] },
    { "id": 11, "tasks": ["4.2"] },
    { "id": 12, "tasks": ["4.3"] },
    { "id": 13, "tasks": ["5.1"] },
    { "id": 14, "tasks": ["5.2"] },
    { "id": 15, "tasks": ["5.3"] },
    { "id": 16, "tasks": ["6.1"] },
    { "id": 17, "tasks": ["6.2"] },
    { "id": 18, "tasks": ["6.3"] },
    { "id": 19, "tasks": ["6.4"] },
    { "id": 20, "tasks": ["6.5"] },
    { "id": 21, "tasks": ["7"] },
    { "id": 22, "tasks": ["8.1"] },
    { "id": 23, "tasks": ["8.2"] },
    { "id": 24, "tasks": ["8.3"] },
    { "id": 25, "tasks": ["8.4"] },
    { "id": 26, "tasks": ["8.5"] },
    { "id": 27, "tasks": ["8.6"] },
    { "id": 28, "tasks": ["8.7"] },
    { "id": 29, "tasks": ["8.8"] },
    { "id": 30, "tasks": ["8.9"] },
    { "id": 31, "tasks": ["8.10"] },
    { "id": 32, "tasks": ["9.1"] },
    { "id": 33, "tasks": ["9.2"] },
    { "id": 34, "tasks": ["9.3"] },
    { "id": 35, "tasks": ["9.4"] },
    { "id": 36, "tasks": ["9.5"] },
    { "id": 37, "tasks": ["9.6"] },
    { "id": 38, "tasks": ["9.7"] },
    { "id": 39, "tasks": ["9.8"] },
    { "id": 40, "tasks": ["9.9"] },
    { "id": 41, "tasks": ["10.1"] },
    { "id": 42, "tasks": ["10.2"] },
    { "id": 43, "tasks": ["10.3"] },
    { "id": 44, "tasks": ["10.4"] },
    { "id": 45, "tasks": ["10.5"] },
    { "id": 46, "tasks": ["10.6"] },
    { "id": 47, "tasks": ["10.7"] },
    { "id": 48, "tasks": ["10.8"] },
    { "id": 49, "tasks": ["10.9"] },
    { "id": 50, "tasks": ["11.1"] },
    { "id": 51, "tasks": ["11.2"] },
    { "id": 52, "tasks": ["11.3"] },
    { "id": 53, "tasks": ["11.4"] },
    { "id": 54, "tasks": ["11.5"] },
    { "id": 55, "tasks": ["11.6"] },
    { "id": 56, "tasks": ["12.1"] },
    { "id": 57, "tasks": ["12.2"] },
    { "id": 58, "tasks": ["12.3"] },
    { "id": 59, "tasks": ["13.1"] },
    { "id": 60, "tasks": ["13.2"] },
    { "id": 61, "tasks": ["13.3"] },
    { "id": 62, "tasks": ["13.4"] },
    { "id": 63, "tasks": ["14.1"] },
    { "id": 64, "tasks": ["14.2"] },
    { "id": 65, "tasks": ["14.3"] },
    { "id": 66, "tasks": ["14.4"] },
    { "id": 67, "tasks": ["14.5"] },
    { "id": 68, "tasks": ["15.1"] },
    { "id": 69, "tasks": ["15.2"] },
    { "id": 70, "tasks": ["16.1"] },
    { "id": 71, "tasks": ["16.2"] },
    { "id": 72, "tasks": ["16.3"] },
    { "id": 73, "tasks": ["17.1"] },
    { "id": 74, "tasks": ["17.2"] },
    { "id": 75, "tasks": ["17.3"] },
    { "id": 76, "tasks": ["17.4"] },
    { "id": 77, "tasks": ["17.5"] },
    { "id": 78, "tasks": ["17.6"] },
    { "id": 79, "tasks": ["17.7"] },
    { "id": 80, "tasks": ["18"] }
  ],
  "lanes": {
    "fixture-and-full-foundation": {
      "sequence": ["1.1", "Human Approval Checkpoint A", "1.2", "Human Approval Checkpoint B", "existing Tasks 1.3-18"],
      "gate_scope": "lane-only"
    },
    "minimal-vertical-slice": {
      "sequence": ["19.1", "Dependency Approval Gate", "19.2", "19.3", "19.4", "19.5", "19.6"],
      "gate_scope": "lane-only",
      "blocked_by_human_approval_a_or_b": false
    },
    "vertical-slice-current-behavior": {
      "sequence": ["21.1", "21.2", "21.3", "21.4"],
      "depends_on_completed": ["19"],
      "gate_scope": "lane-only",
      "blocked_by_human_approval_a_or_b": false,
      "blocked_by_fixture_gates": false,
      "production_changes_allowed": false
    }
  },
  "cross_lane_dependencies": [
    { "from": "19", "to": "21.1" }
  ],
  "global_write_protection_until_human_approval_b": [
    "shared_retrieval/",
    "Chinese_Bigram_Tokenizer",
    "demo系统/our_system.py",
    "LegacyBenchmarkAdapter"
  ]
}
```

**Task 21 Addendum: Persist Current Vertical-Slice Behavior**

- [x] 21. 持久化当前 vertical slice 行为并复现 absolute-deadline 边界
  - 本任务是独立 regression/diagnostic lane，只记录当前 Task 19 vertical slice 的可重复行为。不得为使测试通过而修改生产实现，不得把本任务结果解释为正式 SSRF、worker、中文检索或完整 EvidencePackage 验收。

  - [ ] 21.1 检查现有测试入口并建立标准库行为锁定脚本
    - 先检查仓库现有测试目录、脚本入口、命名和报告惯例；在报告中记录检查到的框架与选择理由。使用 Python 3.14 标准库 `unittest` 或普通可重复脚本持久化当前行为，不引入 pytest、不安装依赖、不创建新的测试基础设施。
    - 覆盖 HTTPX adapter 的相对重定向、非法 redirect scheme、重定向上限、transfer limit+1、decoded limit+1、非 2xx HTTP 状态和不支持 media type；使用确定性 fake transport/response，不访问公网。
    - 覆盖 Trafilatura extraction 的空结果与异常映射、legacy BM25 wrapper 的 trim 后空 query 零调用、slice Markdown 在相同输入与 timestamp 下 byte-identical、空选择拒绝和未知 rank 拒绝。
    - 测试必须锁定当前公开 status/reason、调用次数、排序与 Markdown bytes，不复制 BM25/tokenizer/RRF 公式，不修改 `demo系统/our_system.py`，不创建 `shared_retrieval/` 或中文 tokenizer。
    - **验收：** 测试代码可由 `py -3.14` 单命令重复执行；不依赖 pytest、插件、安装步骤、公网或真实 DNS；每个指定行为至少有一个明确断言；仓库现有生产文件保持 byte-identical。
    - _Scope: current behavior of completed Tasks 19.2, 19.3, 19.4, 19.6 only; no new requirements claim_

  - [ ] 21.2 新增真实 loopback absolute-deadline 回归测试
    - 使用仅绑定 `127.0.0.1` 的一次性真实 HTTP server。handler 必须立即发送 response headers 与第一块 body、显式 flush，然后等待一个有界同步事件或有界时长；客户端使用短 absolute monotonic deadline。
    - 客户端路径必须调用生产 `HttpxFetchAdapter`，并实际经过 HTTPX、HTTPCore 和 OS socket；不得用 `MockTransport`、fake response、直接调用 `_read_body` 或 monkeypatch 网络读取替代该案例。不得连接公网。若当前 URL policy 需要默认 HTTP 端口，测试必须显式记录 loopback bind authority、端口占用/权限预检结果，并把无法建立规定真实路径报告为环境阻塞，不能静默换成 fake transport。
    - 案例必须以有界外层控制避免测试套件永久挂起，并记录：configured absolute deadline、开始/结束 monotonic 值、elapsed seconds、terminal status/reason、timeout exception 类别（如有）、`elapsed - deadline_budget` 超时偏差、允许偏差阈值、服务端是否观察到 response socket 释放、释放观察时刻、handler/server 线程是否在限定 join 时间内退出，以及是否触发外层控制。
    - 若当前实现不能在 absolute deadline 加允许偏差内终止，测试必须稳定暴露该事实：将案例保留为带明确原因的 expected known failure，或提供 `--case absolute_deadline_loopback` 单独复现入口；不得放宽断言、吞掉 timeout、改用 fake transport或修改生产代码来获得通过。
    - server cleanup 必须有界：无论 pass、failure、expected known failure 或异常，都释放等待事件、关闭 listening/accepted socket，并对线程执行限定时间 join；测试进程不得遗留 listener 或非 daemon 工作线程。
    - **验收：** 报告证明请求经过真实 loopback socket 路径，并包含全部 timing/socket/thread 字段；及时终止时断言 status 与偏差阈值，不能及时终止时得到稳定、可单独复现的 known-failure 记录；server response socket 已释放且 server 线程已退出，或相应清理失败被测试明确判为失败而非隐藏。
    - _Scope: diagnostic coverage for Task 19.2 only; this is not Tasks 9–10 or SSRF acceptance_

  - [ ] 21.3 执行行为锁定套件并生成可追溯报告
    - 在实现脚本中提供并保持以下统一执行入口：`py -3.14 -m evidence_workbench.vertical_slice.current_behavior_acceptance`。提供以下单例复现入口：`py -3.14 -m evidence_workbench.vertical_slice.current_behavior_acceptance --case absolute_deadline_loopback`。入口应自动把报告写为符合仓库命名规范的 `results/vertical_slice_current_behavior_<YYYY-MM-DD>_results.json`，重复执行时不得无提示覆盖已有不同结果。
    - 主套件执行全部 Task 21.1 案例及 Task 21.2 loopback 案例。报告至少包含：report schema version、UTC run timestamp、精确执行命令、Python patch version、平台、`httpx`/`httpcore`/`trafilatura` 精确版本、测试入口与源码 SHA-256、逐案例名称、逐案例 `pass`/`fail`/`expected_known_failure`/`environment_blocked` 状态、断言或 known-failure 原因、elapsed、absolute deadline budget、timeout deviation/tolerance、terminal status/reason、真实 socket 路径证据、response socket release 结果、server thread exit 结果、外层控制是否触发，以及总计数和整体结论。
    - 只有实际执行后才能写 pass/fail；expected known failure 与 environment blocked 不得标为 pass。报告不得包含抓取正文、系统环境变量、秘密、本机非 loopback 地址或无关文件路径。
    - **验收：** 两条命令在报告或控制台中可直接复制执行；相同代码与环境重复运行得到相同离散结论，timing 使用原始数值记录；报告能区分正常通过、已知 deadline failure、环境阻塞和其他回归；不安装任何包。
    - _Scope: repeatable execution and evidence for Task 21 only_

  - [ ] 21.4 在 deadline 案例失败后只做源码复核并记录机制比较
    - 仅当 Task 21.2 得到 fail 或 expected known failure 时，复核当前 `evidence_workbench/vertical_slice/httpx_fetch.py` 及已安装 HTTPX/HTTPCore 中与 response `NetworkStream` read timeout 传播有关的源码；记录文件、版本、符号和精确行范围。第三方源码只读，不复制或修改。
    - 在 Task 21 报告中比较两种机制：当前 NetworkStream 每次 read 接收/固定的 timeout 是否真正服从同一个 absolute deadline，以及正式 worker watchdog 如何由父进程独立计时、失效结果并执行有界 terminate/kill/reap。比较只能陈述实际源码和测试观测，不得把计划中的 watchdog 误报为已实现。
    - 失败后禁止实施修复、试验性 patch、生产代码改动或 deadline 放宽；若根因仍不确定，报告 `undetermined` 和缺失证据，不作推断。
    - **验收：** fail/expected-known-failure 报告包含源码位置、观测事实、NetworkStream absolute-deadline 判断、与 worker watchdog 的差异及 `no_fix_implemented: true`；通过时本节明确记为 `not_applicable`，不做无关改动。
    - _Scope: read-only source review; no implementation or design change_

**Task 21 Constraints**

- 只允许新增或修改 Task 21 自己的测试/诊断脚本及其实际运行后生成的日期化报告；执行 Task 21 时不得修改现有 vertical-slice 生产实现来适配测试。
- 严禁修改 `shared_retrieval/`、Chinese_Bigram_Tokenizer、`demo系统/our_system.py`、LegacyBenchmarkAdapter、Frozen Benchmark Fixture、Fixed Chinese Fixture、`requirements.md` 或 `design.md`。
- 严禁 `pip install`、pytest、新依赖、公网访问、真实外部 DNS、SSRF 功能扩展、中文召回改动、模型、数据库、Docker 或额外基础设施。
- 本 addendum 只规划任务；创建本任务时不得执行任何 Task 21 测试或生成结果报告。
