# Requirements Document

## Introduction

`m0-evidence-workbench` 是一个仅在本机运行的最小证据工作台。研究者输入一个研究问题和多个公开网页 URL，系统安全抓取网页、提取正文、按段落建立 BM25 索引，并展示可追溯的候选证据及相邻上下文。研究者可以复制一个版本化的 Markdown 候选证据包，供后续人工核验和写作使用。

M0 的目标是提供低成本、可复现、可验证的“抓取—检索—核验—复制”闭环。M0 不调用模型 API，不自动拆解问题或生成结论，不保存到数据库，也不修改上游 `whale-ying-memory`。

### Existing Retrieval Reuse Assessment

现有 `demo系统/our_system.py` 已包含 `_tokenize`、`_build_retrieval_cache` 和 `_hybrid_retrieve`。现状检查得到以下结论：

- `_tokenize` 的正则仅保留 ASCII `a-z0-9_-/.`，不能为中文原文生成汉字 token。
- `_build_retrieval_cache` 依赖四表结构的 `_subject_body` 和 agent 状态，并包含 M0 不需要的可选向量分支。
- `_hybrid_retrieve` 返回行下标排序，未提供 M0 所需的段落标识、来源、分数和命中类型。

因此，M0 不得复制粘贴出第二套 BM25。实现阶段应从现有能力中抽取或通过适配形成一个只负责 BM25 的共享词法检索组件，使现有基准路径和 M0 段落路径共同使用该组件；共享组件必须支持中英文分词、逐字段 BM25 原始分数、稳定排序和证据溯源。现有 benchmark 的 vector query encoding、RRF 融合、回退状态和排序仍留在 benchmark adapter，M0 不启用向量能力。抽取或适配时必须通过冻结 fixture 保留现有 benchmark 的 BM25-only 与确定性 vector/RRF 行为；fixture 记录的 `rank-bm25` 版本与运行环境不一致时必须先报告环境不匹配，不得把环境差异判为代码回归或据此更新 golden。

## Glossary

- **Evidence_Workbench**：M0 本地 Web 应用整体，包括 Python 后端和原生 HTML/CSS/JavaScript 前端。
- **Research_Question**：研究者输入并用于词法检索的自然语言问题。
- **Submitted_URL**：研究者提交、等待安全校验和抓取的绝对 HTTP 或 HTTPS URL。
- **Fetch_Guard**：负责 URL 校验、名称解析、连接校验、重定向校验、响应限制和超时处理的后端安全边界。
- **Public_IP**：不属于环回、私有、链路本地、组播、保留、未指定、文档示例或其他非公网地址范围的 IPv4 或 IPv6 地址。
- **Approved_IP_Set**：Fetch_Guard 在一次请求跳转发起前通过 DNS 获得且全部通过 Public_IP 校验的地址集合。
- **Peer_IP**：网络连接实际建立后由套接字报告的远端 IP 地址。
- **Redirect_Hop**：从一个 HTTP 响应的 `Location` 到下一个 URL 的单次跳转。
- **Transfer_Bytes**：从网络读取的压缩或未压缩响应字节数，不含协议头。
- **Decoded_Bytes**：对 Content-Encoding 完成解码后、charset 解码前的响应字节数。
- **Raw_Content_Hash**：对 Source_Document 的 Decoded_Bytes 计算得到的小写十六进制 SHA-256 值。
- **Source_Document**：一个成功抓取并通过内容类型校验的网页响应及其来源元数据。
- **Document_Hash**：对 Extraction_Version 与全部有序规范化 Paragraph 文本执行长度前缀 framing 后计算得到的小写十六进制 SHA-256 值。
- **Length_Prefixed_Framing**：按字段顺序写入固定宽度字节长度与字段 UTF-8 字节、用于消除字段边界歧义的确定性编码。
- **Extraction_Version**：标识 charset 解码、正文提取、规范化和段落切分规则版本的字符串。
- **Paragraph**：正文提取后保持文档顺序的非空文本单元。
- **Paragraph_ID**：由 Paragraph_ID_Version、Document_Hash、段落序号和规范化段落文本通过 Length_Prefixed_Framing 确定性生成的稳定标识。
- **Paragraph_ID_Version**：标识 Paragraph_ID framing 与哈希输入规则版本的字符串。
- **EvidenceRecord**：可追溯的证据记录，至少包含 `raw_content_hash`、`document_hash`、`paragraph_id`、`extraction_version`、来源 URL、文档标题、段落序号和段落文本。
- **Hit_Paragraph**：BM25 针对 Research_Question 直接评分并进入展示结果的 Paragraph。
- **Supplemental_Context**：为帮助理解 Hit_Paragraph 而附带的前一段或后一段；Supplemental_Context 不属于检索命中。
- **Retrieval_Result**：一个带排名、BM25 分数、Hit_Paragraph、Supplemental_Context 和来源元数据的检索结果。
- **BM25**：基于查询 token 与文档 token 统计计算词法相关性的 Okapi BM25 排序方法。
- **Shared_Lexical_Retriever**：从现有检索能力抽取或适配出的共享分词与 BM25 组件，供现有基准路径和 Evidence_Workbench 使用；Shared_Lexical_Retriever 不负责 vector query encoding 或 RRF。
- **Legacy_Benchmark_Adapter**：把现有四表 benchmark 数据映射到 Shared_Lexical_Retriever，并保留 vector query encoding、RRF 融合和失败回退状态的适配层。
- **Reciprocal_Rank_Fusion**：现有 benchmark adapter 使用固定 RRF 常数合并 BM25 排名与向量排名的确定性排序过程。
- **Chinese_Bigram_Tokenizer**：将连续中文汉字序列切分为相邻双字 token，并对单个剩余汉字保留单字 token 的确定性分词规则。
- **Fixed_Chinese_Fixture**：在 Chinese_Bigram_Tokenizer 实现前冻结并纳入版本控制的中文检索样本，包含不少于 10 个查询、候选段落、gold Paragraph_ID 集合、fixture 版本和标签证据记录。
- **Frozen_Benchmark_Fixture**：在共享 BM25 改造前冻结的 benchmark 兼容样本及 golden，包含输入字段、查询、BM25 与确定性 vector/RRF 观测、Python 版本和精确 `rank-bm25` 版本。
- **Fixture_File_Checksum**：对一个 fixture 交付文件的完整字节计算得到的小写十六进制 SHA-256 值，并与仓库相对路径一同展示。
- **Benchmark_Fixture_Review_Package**：Task 1.1 独立执行完成后供人工审核的完整输出，包含 Frozen_Benchmark_Fixture、Python 版本、精确 `rank-bm25` 版本、检索配置版本、fixture 版本、每个交付文件的 Fixture_File_Checksum 和完整验证报告。
- **Chinese_Fixture_Review_Package**：Task 1.2 独立执行完成后供人工审核的完整输出，包含每个固定 query、全部 Paragraph_ID、每个 gold 标签的来源证据、fixture 版本、每个交付文件的 Fixture_File_Checksum 和完整验证报告。
- **Human_Approval_A**：人工审阅 Benchmark_Fixture_Review_Package 后作出的明确批准执行状态；说明性文字、任务完成状态、文件存在或验证通过均不构成 Human_Approval_A。
- **Human_Approval_B**：人工审阅 Chinese_Fixture_Review_Package 后作出的明确批准执行状态；说明性文字、任务完成状态、文件存在或验证通过均不构成 Human_Approval_B。
- **Spec_Execution_Workflow**：读取本规格并执行 `tasks.md` 的工作流状态机；Spec_Execution_Workflow 负责强制执行 Task 1.1、Human_Approval_A、Task 1.2、Human_Approval_B 和后续任务之间的顺序准入。
- **Subsequent_Foundation_Task**：`tasks.md` 中除 Task 1.1 和 Task 1.2 以外的任何基础或后续任务。
- **Environment_Mismatch**：当前 `rank-bm25` 版本与 Frozen_Benchmark_Fixture 元数据不一致时产生的前置门禁结果；Environment_Mismatch 不属于代码回归结论。
- **Compatibility_Gate**：在允许 benchmark adapter 迁移继续前，对 Frozen_Benchmark_Fixture 的 BM25-only、deterministic vector/RRF 和失败回退行为执行完整比较的离线门禁。
- **Recall_at_10**：每个查询前 10 个结果覆盖的 gold Paragraph_ID 数量除以该查询全部 gold Paragraph_ID 数量后，在 Fixed_Chinese_Fixture 全部查询上的宏平均值。
- **EvidencePackage**：由用户选择的 Hit_Paragraph 及其 Supplemental_Context 组成、可复制为 Markdown 的候选证据集合。
- **EvidencePackage_Version**：独立于 Extraction_Version 和应用版本的 EvidencePackage 格式版本。
- **Fetch_Status**：每个 Submitted_URL 的抓取处理状态及可读原因码。
- **Terminal_Fetch_Status**：`success`、`blocked`、`timeout`、`redirect_error`、`http_error`、`unsupported_content_type`、`transfer_too_large`、`decoded_too_large`、`empty_content` 或 `fetch_error` 中的一个最终 Fetch_Status。
- **Same_Origin**：协议、主机和端口均与 Evidence_Workbench 页面一致的来源。
- **CSRF_Token**：由后端生成、绑定当前本地会话并用于验证状态变更请求的不可预测值。
- **Mutating_Request**：创建抓取任务、执行检索或生成 EvidencePackage 的 HTTP 请求。
- **Normalized_Query**：对 Research_Question 执行 Unicode NFKC 规范化并折叠空白后的字符串。
- **Stable_Order**：BM25 分数相同时依次按 Submitted_URL 输入顺序和 Paragraph 段落顺序升序排列的确定性顺序。
- **Fetch_Worker**：每个 Submitted_URL 独占的短生命周期抓取子进程，负责 DNS、连接、TLS、逐跳重定向、读取、Content-Encoding 解码和正文提取。
- **FetchWorkerRunner**：主进程中启动、监控、超时终止、强制杀死、回收 Fetch_Worker 并验证 IPC_Result 的窄接口。
- **IPC_Result**：Fetch_Worker 向主进程返回的版本化结果消息，只包含严格 schema 允许的来源元数据、状态和规范化段落数据。
- **Request_Context**：主进程为单个 Fetch_Worker 建立的可信请求上下文，包含原始 Submitted_URL、规范化 Submitted_URL、输入顺序、deadline 和当前请求配置上限。
- **Normalized_Submitted_URL**：Submitted_URL 经 URL 规范化后得到并记录在 Request_Context 中的绝对 URL。
- **Redirect_Chain**：从初始 Normalized_Submitted_URL 到最终响应 URL 的有序 URL 序列，包含首尾 URL；未发生重定向时只包含一个 URL。
- **Fetch_Completed_At_UTC**：最终响应正文读取和 Content-Encoding 解压完成时的 UTC 时间，不表示主进程收到或验证 IPC_Result 的时间。
- **SourceRecord**：主进程在 IPC_Result 通过验证后创建的来源记录；每个字段的权威值来自 Request_Context、经验证的 worker IPC 或主进程派生值三类来源之一。
- **Worker_Output_Limit**：单个 Fetch_Worker 的 IPC_Result 经规定序列化后的最大允许字节数。
- **Resolver**：将规范化 hostname 和端口解析为候选 socket 地址、可由离线 fake 替换的窄接口。
- **Clock**：提供单调时间和剩余 deadline 计算、可由离线 fake 替换的窄接口。
- **SocketFactory**：按指定 family、socktype 和 protocol 创建未连接 socket、可由离线 fake 替换的窄接口。
- **TLSFactory**：使用原 hostname 执行 SNI、证书链和主机名验证并包装已连接 socket、可由离线 fake 替换的窄接口。
- **ResponseLike**：提供状态、响应头和有界分块读取、可由离线 fake 替换的窄响应接口。
- **Security_Acceptance_Suite**：使用受控 fake 实现验证安全必要验收、无需真实 DNS、socket、TLS、公网或真实子进程的确定性离线脚本集合。
- **M0_Quick_Start**：仓库中说明创建 `.env`、使用 `py -3.14` 启动 Evidence_Workbench 和完成首次本地操作的最短运行文档。

## Requirements

### Requirement 1: Local Research Session Input

**User Story:** As a researcher, I want to submit one question and multiple web sources, so that I can inspect evidence from a bounded source set.

#### Acceptance Criteria

1. THE Evidence_Workbench SHALL provide a local Web interface implemented with native HTML, CSS, and JavaScript.
2. THE Evidence_Workbench SHALL accept one Research_Question containing between 1 and 2,000 Unicode characters after trimming surrounding whitespace.
3. THE Evidence_Workbench SHALL accept between 1 and 20 Submitted_URL values in one research session.
4. WHEN a user submits duplicate Submitted_URL values after URL normalization, THE Evidence_Workbench SHALL retain one fetch entry for the first occurrence.
5. IF the Research_Question is empty after trimming, THEN THE Evidence_Workbench SHALL reject the submission with a field-specific validation message.
6. IF the number of Submitted_URL values is outside the allowed range, THEN THE Evidence_Workbench SHALL reject the submission with a field-specific validation message.
7. WHILE a research session is active, THE Evidence_Workbench SHALL keep fetched documents, indexes, selections, and CSRF_Token values in process memory only.

### Requirement 2: URL Admission and Network Boundary

**User Story:** As an operator, I want outbound fetching restricted to public web destinations, so that a submitted URL cannot reach local or private services.

#### Acceptance Criteria

1. WHEN a Submitted_URL is received, THE Fetch_Guard SHALL accept only an absolute URL whose scheme is `http` or `https`.
2. IF a Submitted_URL contains user information, THEN THE Fetch_Guard SHALL return the `blocked` Fetch_Status.
3. IF a Submitted_URL specifies a port other than 80 for HTTP or 443 for HTTPS, THEN THE Fetch_Guard SHALL return the `blocked` Fetch_Status.
4. WHEN a Submitted_URL hostname is resolved, THE Fetch_Guard SHALL inspect every returned IPv4 and IPv6 address before opening a connection.
5. IF any resolved address is not a Public_IP, THEN THE Fetch_Guard SHALL return the `blocked` Fetch_Status without opening a connection.
6. WHEN a connection is established, THE Fetch_Guard SHALL verify that the Peer_IP belongs to the Approved_IP_Set for the current Redirect_Hop.
7. IF the Peer_IP is not a Public_IP, THEN THE Fetch_Guard SHALL terminate the connection and return the `blocked` Fetch_Status.
8. IF the Peer_IP is absent from the Approved_IP_Set, THEN THE Fetch_Guard SHALL terminate the connection and return the `blocked` Fetch_Status.
9. WHEN a response requests a Redirect_Hop, THE Fetch_Guard SHALL repeat URL, DNS, Approved_IP_Set, and Peer_IP validation before following the Redirect_Hop.
10. IF a redirect chain exceeds five Redirect_Hop values, THEN THE Fetch_Guard SHALL return the `redirect_error` Fetch_Status.
11. IF a Redirect_Hop changes to a disallowed scheme or port, THEN THE Fetch_Guard SHALL return the `redirect_error` Fetch_Status.
12. THE Fetch_Guard SHALL perform outbound fetches without using proxy settings inherited from the process environment.
13. WHEN a Redirect_Hop starts a connection attempt, THE Fetch_Guard SHALL create a new socket by calling `socket(family, socktype, protocol).connect(sockaddr)` with an address from the current Approved_IP_Set.
14. THE Fetch_Guard SHALL establish outbound connections without invoking `super().connect`, `socket.create_connection`, or another API that resolves a hostname during connection establishment.
15. WHEN an HTTP Redirect_Hop connection is established, THE Fetch_Guard SHALL verify Peer_IP before sending the HTTP request and after receiving the response connection peer.
16. WHEN an HTTPS Redirect_Hop connection is established, THE Fetch_Guard SHALL verify Peer_IP before TLS wrapping and after TLS wrapping.
17. WHEN TLSFactory wraps an HTTPS socket, THE Fetch_Guard SHALL supply the original normalized hostname for SNI and certificate hostname verification.
18. WHEN a Redirect_Hop is followed, THE Fetch_Guard SHALL close the prior connection and create a new pinned connection for the next Redirect_Hop.

### Requirement 3: Fetch Limits and Content Admission

**User Story:** As an operator, I want bounded network and decoding work, so that malformed or oversized responses cannot exhaust the local application.

#### Acceptance Criteria

1. WHEN Fetch_Guard opens a network connection, THE Fetch_Guard SHALL apply a 5-second connection timeout.
2. WHEN processing begins for a Submitted_URL, THE FetchWorkerRunner SHALL start the 20-second total response deadline before the first DNS resolution and include process startup, DNS, every connection, TLS, all Redirect_Hop values, body reading, Content-Encoding decoding, body extraction, IPC_Result serialization, IPC transport, and IPC_Result validation in that deadline.
3. WHILE Fetch_Guard reads a response body, THE Fetch_Guard SHALL stop after 5 MiB of Transfer_Bytes.
4. IF Transfer_Bytes exceed 5 MiB, THEN THE Fetch_Guard SHALL return the `transfer_too_large` Fetch_Status.
5. WHILE Fetch_Guard decodes a response body, THE Fetch_Guard SHALL stop after 20 MiB of Decoded_Bytes.
6. IF Decoded_Bytes exceed 20 MiB, THEN THE Fetch_Guard SHALL return the `decoded_too_large` Fetch_Status.
7. WHEN a final response is received, THE Fetch_Guard SHALL admit only `text/html` or `text/plain` media types after case-insensitive parsing of the `Content-Type` header.
8. IF a final response has another media type, THEN THE Fetch_Guard SHALL return the `unsupported_content_type` Fetch_Status.
9. IF a Submitted_URL reaches the total response deadline, THEN THE FetchWorkerRunner SHALL enforce timeout without waiting for a Fetch_Guard response.
10. IF a final response has an HTTP status outside 200 through 299, THEN THE Fetch_Guard SHALL return the `http_error` Fetch_Status with the HTTP status code.
11. THE Fetch_Guard SHALL send a fixed application User-Agent that identifies WhaleYing Evidence Workbench and its version.
12. WHEN a Submitted_URL is admitted for processing, THE FetchWorkerRunner SHALL execute that Submitted_URL in one dedicated short-lived Fetch_Worker.
13. THE Fetch_Worker SHALL perform DNS, connection, TLS, every Redirect_Hop, response reading, Content-Encoding decoding, and body extraction inside the dedicated worker process.
14. WHILE Fetch_Worker values are active, THE FetchWorkerRunner SHALL limit the main process to at most four concurrent Fetch_Worker processes.
15. THE Fetch_Worker SHALL complete processing without creating a child process.
16. WHEN the 20-second total response deadline expires, THE FetchWorkerRunner SHALL discard any available or later IPC_Result and assign the `timeout` Fetch_Status to the Submitted_URL.
17. WHEN the 20-second total response deadline expires, THE FetchWorkerRunner SHALL issue process termination, allow no more than one second for exit, issue forced process kill if the Fetch_Worker remains alive, allow no more than one additional second for exit, and perform process-resource join and reap without extending either wait bound.
18. IF operating-system scheduling or process control delays deadline handling, THEN THE FetchWorkerRunner SHALL finish the terminate, kill, join, and reap sequence without entering an unbounded wait.
19. WHEN a Fetch_Worker exits before the deadline, THE FetchWorkerRunner SHALL accept output only through one `fetch-worker-result-v1` IPC_Result message.
20. THE IPC_Result SHALL require top-level `protocol_version`, `status`, `reason_code`, and `http_status` fields and reject every top-level field outside `protocol_version`, `status`, `reason_code`, `http_status`, `source`, and `paragraphs`.
21. WHEN an IPC_Result has `success` status, THE IPC_Result SHALL contain one `source` object whose strict allowlist is exactly `submitted_url`, `normalized_submitted_url`, `final_url`, `title`, `media_type`, `charset`, `input_order`, `raw_content_hash`, `document_hash`, `extraction_version`, `fetched_at_utc`, `redirect_chain`, `transfer_bytes`, and `decoded_bytes_count`.
22. WHEN an IPC_Result has `success` status, THE IPC_Result SHALL contain only `ordinal`, `paragraph_id`, and `text` in each ordered `paragraphs` item.
23. IF an IPC_Result has a status other than `success`, THEN THE FetchWorkerRunner SHALL reject any `source` or `paragraphs` field as a success-only field violation.
24. THE IPC_Result SHALL encode every version and reason field with at most 128 ASCII characters.
25. WHEN an IPC_Result has `success` status, THE IPC_Result SHALL encode `submitted_url`, `normalized_submitted_url`, `final_url`, and every `redirect_chain` item with at most 8,192 Unicode characters each.
26. WHEN an IPC_Result has `success` status, THE IPC_Result SHALL encode `title` with at most 2,000 Unicode characters; hash fields as exactly 64 lowercase hexadecimal characters; at most 10,000 Paragraph values; each Paragraph text with at most 1 MiB of UTF-8 data; and all Paragraph text with at most 24 MiB of UTF-8 data.
27. WHEN an IPC_Result has `success` status, THE IPC_Result SHALL contain a `redirect_chain` with between 1 and 6 URL values whose first value equals `normalized_submitted_url` and whose last value equals `final_url`.
28. WHEN an IPC_Result has `success` status, THE IPC_Result SHALL encode `fetched_at_utc` as a valid UTC calendar timestamp in the exact `YYYY-MM-DDTHH:MM:SS.ffffffZ` format of exactly 27 ASCII characters.
29. WHEN Fetch_Worker completes final response body reading and Content-Encoding decoding, THE Fetch_Worker SHALL record that completion time as `fetched_at_utc` rather than the IPC_Result receipt or validation time.
30. WHEN an IPC_Result has `success` status, THE IPC_Result SHALL encode `transfer_bytes` as an integer from 0 through 5 MiB and `decoded_bytes_count` as an integer from 0 through 20 MiB.
31. WHEN the FetchWorkerRunner validates a successful IPC_Result, THE FetchWorkerRunner SHALL require `submitted_url`, `normalized_submitted_url`, and `input_order` to equal the corresponding Request_Context values.
32. WHEN the FetchWorkerRunner validates a successful IPC_Result, THE FetchWorkerRunner SHALL require the `redirect_chain` first and last values to equal `normalized_submitted_url` and `final_url`, respectively.
33. WHEN the FetchWorkerRunner validates a successful IPC_Result, THE FetchWorkerRunner SHALL require `transfer_bytes` and `decoded_bytes_count` to remain within both the schema maxima and the current Request_Context configuration limits.
34. IF a worker IPC `source` object contains `source_id`, THEN THE FetchWorkerRunner SHALL reject the complete IPC_Result as an unknown-field violation.
35. THE Worker_Output_Limit SHALL remain 32 MiB for the complete length-prefixed binary serialization of one IPC_Result.
36. IF an IPC_Result violates its strict allowlist, status-dependent presence rules, field limit, Redirect_Chain rule, timestamp rule, Request_Context consistency rule, Paragraph limit, Worker_Output_Limit, message count, or declared length, THEN THE FetchWorkerRunner SHALL discard the complete IPC_Result, terminate, kill, join, and reap any active Fetch_Worker with the bounds in criterion 17, and return the `fetch_error` Fetch_Status with reason code `worker_output_invalid` or `worker_output_too_large`.
37. THE Fetch_Worker SHALL exchange IPC_Result data without writing response bytes, extracted text, metadata, or IPC payloads to a temporary file.
38. WHEN a research session is replaced or a Submitted_URL reaches `timeout`, THE FetchWorkerRunner SHALL prevent every late worker result and callback from mutating that research session.
39. WHILE a Fetch_Worker is active, THE FetchWorkerRunner SHALL monitor process state and IPC readiness with no individual blocking wait longer than 100 milliseconds.

### Requirement 4: Body Extraction and Paragraph Identity

**User Story:** As a researcher, I want clean, stable paragraphs with provenance, so that I can inspect and cite the original material.

#### Acceptance Criteria

1. WHEN an admitted HTML Source_Document is processed, THE Evidence_Workbench SHALL exclude script, style, navigation, form, and other non-content elements from extracted text.
2. WHEN an admitted plain-text Source_Document is processed, THE Evidence_Workbench SHALL preserve non-empty text blocks in source order.
3. WHEN text is extracted, THE Evidence_Workbench SHALL normalize Unicode with NFKC and normalize line endings before paragraph segmentation.
4. WHEN paragraphs are segmented, THE Evidence_Workbench SHALL preserve the Source_Document order of every Paragraph.
5. WHEN a Source_Document is admitted, THE Evidence_Workbench SHALL calculate Raw_Content_Hash as SHA-256 of the exact Decoded_Bytes admitted for charset decoding.
6. WHEN body extraction completes, THE Evidence_Workbench SHALL calculate Document_Hash as SHA-256 of Length_Prefixed_Framing over Extraction_Version followed by every normalized Paragraph text in source order.
7. WHEN a Paragraph is created, THE Evidence_Workbench SHALL assign a deterministic Paragraph_ID as SHA-256 of Length_Prefixed_Framing over Paragraph_ID_Version, Document_Hash, paragraph ordinal, and normalized paragraph text.
8. THE Evidence_Workbench SHALL record Extraction_Version on every EvidenceRecord.
9. THE Evidence_Workbench SHALL record `raw_content_hash` on every EvidenceRecord.
10. THE Evidence_Workbench SHALL record `document_hash` on every EvidenceRecord.
11. THE Evidence_Workbench SHALL record `paragraph_id` on every EvidenceRecord.
12. THE Evidence_Workbench SHALL record the final response URL and the originally Submitted_URL on every EvidenceRecord.
13. IF extraction produces no non-whitespace Paragraph, THEN THE Evidence_Workbench SHALL return the `empty_content` Fetch_Status.
14. WHEN identical Decoded_Bytes are processed with the same Extraction_Version, THE Evidence_Workbench SHALL produce identical Raw_Content_Hash, Document_Hash, Paragraph text, order, and Paragraph_ID values.
15. WHEN equal ordered normalized Paragraph sequences are produced with the same Extraction_Version, THE Evidence_Workbench SHALL produce the same Document_Hash independently of Raw_Content_Hash.
16. WHEN the Evidence_Workbench creates a SourceRecord, THE Evidence_Workbench SHALL populate `submitted_url`, `normalized_submitted_url`, and `input_order` from the trusted Request_Context.
17. WHEN the Evidence_Workbench creates a SourceRecord, THE Evidence_Workbench SHALL populate `final_url`, `title`, `media_type`, `charset`, `raw_content_hash`, `document_hash`, `extraction_version`, `fetched_at_utc`, `redirect_chain`, `transfer_bytes`, and `decoded_bytes_count` from the validated worker IPC `source` object.
18. WHEN the Evidence_Workbench creates a SourceRecord, THE Evidence_Workbench SHALL derive `source_id` in the main process from the trusted Request_Context after worker IPC validation.

### Requirement 5: Shared BM25 Retrieval

**User Story:** As a maintainer, I want one reusable lexical retrieval implementation, so that the workbench and benchmark paths do not drift into parallel BM25 systems.

#### Acceptance Criteria

1. THE Evidence_Workbench SHALL use Shared_Lexical_Retriever for tokenization, BM25 indexing, scoring, and Stable_Order.
2. THE Shared_Lexical_Retriever SHALL be extracted from or adapted around the existing `_tokenize`, `_build_retrieval_cache`, and `_hybrid_retrieve` capabilities in `demo系统/our_system.py`.
3. THE Shared_Lexical_Retriever SHALL expose document identifiers, each field's unweighted BM25 score, and the configured weighted BM25 score without depending on the four-table row schema.
4. THE Shared_Lexical_Retriever SHALL allow the existing benchmark path to supply the existing subject-to-body weighting behavior.
5. THE Shared_Lexical_Retriever SHALL allow Evidence_Workbench to index Paragraph text without constructing four-table rows or an agent object.
6. THE Shared_Lexical_Retriever SHALL operate without a dense-vector model or vector database.
7. WHEN equal inputs and equal retrieval configuration are supplied, THE Shared_Lexical_Retriever SHALL return identical scores and Stable_Order across repeated runs in the supported Python environment.
8. IF implementation work would introduce a second independent BM25 scoring pipeline, THEN THE Evidence_Workbench SHALL reject that implementation approach in favor of shared extraction or adaptation.
9. WHEN the existing benchmark retrieval configuration is routed through Shared_Lexical_Retriever, THE Legacy_Benchmark_Adapter SHALL preserve the pre-refactor behavior recorded in Frozen_Benchmark_Fixture.
10. THE Frozen_Benchmark_Fixture SHALL be frozen before Shared_Lexical_Retriever or Legacy_Benchmark_Adapter changes are made.
11. THE Frozen_Benchmark_Fixture SHALL record subject tokens, body tokens, subject-empty-to-body fallback, body-empty-to-subject fallback, each field's original BM25 float score, the 3:1 weighted complete float score, each score's hexadecimal float representation, complete ranking, original-order tie breaking, empty-query behavior, and zero-overlap behavior.
12. WHEN BM25 compatibility is evaluated, THE Compatibility_Gate SHALL compare every Frozen_Benchmark_Fixture field, complete score, hexadecimal float representation, and complete ranked sequence.
13. WHEN the installed `rank-bm25` version equals the exact Frozen_Benchmark_Fixture version metadata, THE Compatibility_Gate SHALL evaluate BM25 behavior against the frozen golden values.
14. IF the installed `rank-bm25` version differs from Frozen_Benchmark_Fixture version metadata, THEN THE Compatibility_Gate SHALL return Environment_Mismatch before evaluating code regression.
15. IF the Compatibility_Gate returns Environment_Mismatch, THEN THE Compatibility_Gate SHALL preserve the frozen golden values without classifying a code regression.
16. THE Frozen_Benchmark_Fixture SHALL record the deterministic vector ranking inputs, Reciprocal_Rank_Fusion constant, fused complete scores, hexadecimal float representations, complete fused ranking, and original-order tie behavior used by the pre-refactor benchmark path.
17. WHEN Legacy_Benchmark_Adapter is evaluated with Frozen_Benchmark_Fixture deterministic vector inputs, THE Legacy_Benchmark_Adapter SHALL preserve the recorded Reciprocal_Rank_Fusion constant, complete fused scores, hexadecimal float representations, and complete fused ranking.
18. IF vector query encoding fails for a benchmark request, THEN THE Legacy_Benchmark_Adapter SHALL use BM25-only retrieval for the current request and every subsequent request in the same adapter lifetime.
19. THE Shared_Lexical_Retriever SHALL leave vector query encoding, Reciprocal_Rank_Fusion, and vector-failure state management to Legacy_Benchmark_Adapter.
20. THE Evidence_Workbench SHALL use Shared_Lexical_Retriever without enabling vector query encoding or Reciprocal_Rank_Fusion.
21. THE Compatibility_Gate SHALL execute BM25-only comparison, deterministic vector and Reciprocal_Rank_Fusion comparison, and vector query encoding failure-state comparison offline from Frozen_Benchmark_Fixture inputs.

### Requirement 6: English and Chinese Tokenization Quality

**User Story:** As a bilingual researcher, I want useful English and Chinese lexical retrieval, so that Chinese evidence is not silently excluded.

#### Acceptance Criteria

1. WHEN Latin-script text is tokenized, THE Shared_Lexical_Retriever SHALL lowercase tokens and apply the existing benchmark stop-word and minimum-length policy when that policy is selected.
2. WHEN a continuous Chinese character sequence contains at least two characters, THE Chinese_Bigram_Tokenizer SHALL emit every overlapping adjacent two-character token in source order.
3. WHEN a continuous Chinese character sequence contains one character, THE Chinese_Bigram_Tokenizer SHALL emit that character as one token.
4. WHEN mixed Chinese and Latin-script text is tokenized, THE Shared_Lexical_Retriever SHALL retain tokens from both scripts.
5. THE Fixed_Chinese_Fixture SHALL be frozen and committed before Chinese_Bigram_Tokenizer or evidence bilingual retrieval profile implementation begins.
6. THE Fixed_Chinese_Fixture SHALL contain at least 10 fixed queries with explicit non-empty gold Paragraph_ID sets, candidate Paragraph values, fixture version, and label provenance.
7. WHEN Shared_Lexical_Retriever is evaluated on Fixed_Chinese_Fixture, THE Shared_Lexical_Retriever SHALL achieve Recall_at_10 greater than or equal to 0.90.
8. WHEN Fixed_Chinese_Fixture is evaluated repeatedly without fixture or configuration changes, THE Shared_Lexical_Retriever SHALL produce the same Recall_at_10 value and ranked Paragraph_ID sequences.
9. THE Fixed_Chinese_Fixture SHALL preserve frozen gold Paragraph_ID values independently of retrieval outcomes and the Recall_at_10 threshold.
10. WHEN a gold label correction is accepted, THE Fixed_Chinese_Fixture SHALL record the supporting source evidence, correction rationale, prior label, corrected label, and new fixture version in version control.
11. IF a proposed gold label correction lacks supporting evidence or a fixture version record, THEN THE Fixed_Chinese_Fixture SHALL retain the prior gold label.

### Requirement 7: Search Results and Provenance Display

**User Story:** As a researcher, I want ranked hits with visible source information, so that I can judge relevance and trace every claim.

#### Acceptance Criteria

1. WHEN at least one Source_Document is successfully extracted, THE Evidence_Workbench SHALL index every Paragraph from every successful Source_Document in the research session.
2. WHEN the user runs retrieval, THE Evidence_Workbench SHALL use Normalized_Query as the Shared_Lexical_Retriever query.
3. WHEN retrieval completes, THE Evidence_Workbench SHALL display up to 10 Retrieval_Result values in ranked order.
4. THE Evidence_Workbench SHALL display the BM25 rank and score for each Retrieval_Result.
5. THE Evidence_Workbench SHALL display the Hit_Paragraph text for each Retrieval_Result.
6. THE Evidence_Workbench SHALL display the Source_Document title, final response URL, and Paragraph_ID for each Retrieval_Result.
7. THE Evidence_Workbench SHALL provide a link from each Retrieval_Result to the final response URL.
8. WHEN a Hit_Paragraph has a preceding Paragraph in the same Source_Document, THE Evidence_Workbench SHALL display that preceding Paragraph as Supplemental_Context.
9. WHEN a Hit_Paragraph has a following Paragraph in the same Source_Document, THE Evidence_Workbench SHALL display that following Paragraph as Supplemental_Context.
10. THE Evidence_Workbench SHALL label Hit_Paragraph text as `命中段落`.
11. THE Evidence_Workbench SHALL label preceding and following Supplemental_Context as `补充上下文（非命中）`.
12. THE Evidence_Workbench SHALL exclude Supplemental_Context from BM25 rank and score calculation.
13. WHEN adjacent Hit_Paragraph values share the same Supplemental_Context, THE Evidence_Workbench SHALL retain the hit identity of each Hit_Paragraph while marking the repeated paragraph only as Supplemental_Context where applicable.
14. IF no Paragraph matches a non-empty Normalized_Query, THEN THE Evidence_Workbench SHALL display an empty-result message without promoting Supplemental_Context to Hit_Paragraph.

### Requirement 8: Fetch Status Reporting

**User Story:** As a researcher, I want an explicit outcome for every source, so that missing evidence cannot be mistaken for a successful search.

#### Acceptance Criteria

1. WHEN processing begins for a Submitted_URL, THE Evidence_Workbench SHALL display a non-terminal `pending` or `fetching` Fetch_Status for that URL.
2. WHEN processing ends for a Submitted_URL, THE Evidence_Workbench SHALL display exactly one Terminal_Fetch_Status for that URL.
3. WHEN a URL succeeds, THE Evidence_Workbench SHALL display the `success` Fetch_Status with Paragraph count and final response URL.
4. WHEN a URL is blocked, THE Evidence_Workbench SHALL display the `blocked` Fetch_Status with a reason code that does not reveal local network details.
5. WHEN a URL times out, THE Evidence_Workbench SHALL display the `timeout` Fetch_Status.
6. WHEN extraction yields no Paragraph, THE Evidence_Workbench SHALL display the `empty_content` Fetch_Status.
7. WHEN a fetch fails for an unclassified network or decoding reason, THE Evidence_Workbench SHALL display the `fetch_error` Fetch_Status with a user-readable category.
8. IF one Submitted_URL reaches a failure Terminal_Fetch_Status, THEN THE Evidence_Workbench SHALL continue processing the remaining Submitted_URL values.
9. THE Evidence_Workbench SHALL exclude exception stack traces, environment values, filesystem paths, and Peer_IP values from browser-visible status details.
10. WHEN all Submitted_URL values fail, THE Evidence_Workbench SHALL disable retrieval and explain that no searchable Paragraph is available.

### Requirement 9: Evidence Selection and Versioned Markdown Package

**User Story:** As a researcher, I want to copy selected candidate evidence as Markdown, so that I can move traceable material into a review or writing workflow.

#### Acceptance Criteria

1. WHEN Retrieval_Result values are displayed, THE Evidence_Workbench SHALL allow the user to select individual Hit_Paragraph values for EvidencePackage inclusion.
2. WHERE a selected Hit_Paragraph has Supplemental_Context, THE Evidence_Workbench SHALL allow the user to include or exclude each Supplemental_Context paragraph independently.
3. WHEN EvidencePackage is generated, THE Evidence_Workbench SHALL include EvidencePackage_Version as an explicit metadata field.
4. THE Evidence_Workbench SHALL version EvidencePackage independently from Extraction_Version.
5. WHEN EvidencePackage is generated, THE Evidence_Workbench SHALL include Research_Question and generation timestamp.
6. WHEN EvidencePackage is generated, THE Evidence_Workbench SHALL include each selected Hit_Paragraph with rank, BM25 score, source title, original Submitted_URL, final response URL, Raw_Content_Hash, Document_Hash, Paragraph_ID, and Extraction_Version.
7. WHEN Supplemental_Context is included in EvidencePackage, THE Evidence_Workbench SHALL mark the paragraph as `Supplemental Context — Not a Retrieval Hit`.
8. WHEN Hit_Paragraph text is included in EvidencePackage, THE Evidence_Workbench SHALL mark the paragraph as `Retrieval Hit`.
9. WHEN EvidencePackage is rendered, THE Evidence_Workbench SHALL produce deterministic Markdown for equal package content apart from generation timestamp.
10. WHEN the user activates copy, THE Evidence_Workbench SHALL copy the rendered Markdown EvidencePackage to the system clipboard.
11. IF browser clipboard access fails, THEN THE Evidence_Workbench SHALL display the complete Markdown in a selectable text area and report the copy failure.
12. IF no Hit_Paragraph is selected, THEN THE Evidence_Workbench SHALL reject EvidencePackage generation with a selection message.
13. THE Evidence_Workbench SHALL describe EvidencePackage as candidate evidence requiring human verification rather than as a verified conclusion.

### Requirement 10: Local Web Security

**User Story:** As an operator, I want the local Web boundary protected, so that a malicious page or DNS response cannot invoke privileged local actions.

#### Acceptance Criteria

1. THE Evidence_Workbench SHALL bind its HTTP listener only to loopback interfaces by default.
2. WHEN an HTTP request is received, THE Evidence_Workbench SHALL accept only a `Host` header matching the configured localhost host and listening port.
3. IF the `Host` header is absent or does not match the configured localhost host and listening port, THEN THE Evidence_Workbench SHALL reject the request before application processing.
4. WHEN a Mutating_Request is received, THE Evidence_Workbench SHALL require an `Origin` header that exactly matches Same_Origin.
5. IF a Mutating_Request has an absent, opaque, or non-Same_Origin `Origin` header, THEN THE Evidence_Workbench SHALL reject the request.
6. WHEN a Mutating_Request is received, THE Evidence_Workbench SHALL require a valid CSRF_Token bound to the current local session.
7. IF a Mutating_Request contains an absent or invalid CSRF_Token, THEN THE Evidence_Workbench SHALL reject the request.
8. WHEN a Mutating_Request body is received, THE Evidence_Workbench SHALL require the `application/json` media type.
9. IF a Mutating_Request uses another media type, THEN THE Evidence_Workbench SHALL return HTTP status 415.
10. THE Evidence_Workbench SHALL accept Mutating_Request operations only through POST.
11. WHEN untrusted Source_Document text is rendered, THE Evidence_Workbench SHALL render the text as escaped text content rather than executable markup.
12. THE Evidence_Workbench SHALL send a Content Security Policy that disallows inline scripts, remote scripts, plugins, and framing by other origins.
13. THE Evidence_Workbench SHALL avoid placing Submitted_URL values, Research_Question text, or fetched content into executable HTML, CSS, or JavaScript contexts.

### Requirement 11: Reproducibility and Auditability

**User Story:** As a benchmark maintainer, I want deterministic artifacts and recorded versions, so that retrieval observations can be reproduced.

#### Acceptance Criteria

1. WHEN a Retrieval_Result is produced, THE Evidence_Workbench SHALL retain the Shared_Lexical_Retriever configuration identifier used for the result.
2. WHEN EvidencePackage is generated, THE Evidence_Workbench SHALL include the Shared_Lexical_Retriever configuration identifier.
3. WHEN EvidencePackage is generated, THE Evidence_Workbench SHALL include EvidencePackage_Version, Extraction_Version, and application version as separate fields.
4. WHEN two Source_Document values contain identical Decoded_Bytes, THE Evidence_Workbench SHALL assign the same Raw_Content_Hash.
5. WHEN two Source_Document values produce equal ordered normalized Paragraph sequences under the same Extraction_Version, THE Evidence_Workbench SHALL assign the same Document_Hash.
6. WHEN retrieval inputs, Paragraph values, and retrieval configuration are unchanged, THE Evidence_Workbench SHALL return identical Paragraph_ID rankings and BM25 scores.
7. THE Evidence_Workbench SHALL make every displayed Hit_Paragraph traceable to one EvidenceRecord.
8. THE Evidence_Workbench SHALL make every exported Hit_Paragraph and Supplemental_Context traceable to one EvidenceRecord.

### Requirement 12: M0 Constraints and Non-Goals

**User Story:** As a project owner, I want a deliberately narrow first release, so that M0 remains low-cost and testable.

#### Acceptance Criteria

1. THE Evidence_Workbench SHALL use Python for the backend.
2. THE Evidence_Workbench SHALL use native HTML, CSS, and JavaScript for the frontend.
3. THE Evidence_Workbench SHALL read runtime configuration and secrets exclusively from the repository `.env` file through explicit override loading.
4. IF the repository `.env` file is absent, THEN THE Evidence_Workbench SHALL avoid falling back to process environment values for secret configuration.
5. THE Evidence_Workbench SHALL operate without calling any local or remote model API.
6. THE Evidence_Workbench SHALL leave Research_Question decomposition to the user.
7. THE Evidence_Workbench SHALL operate without a database.
8. THE Evidence_Workbench SHALL operate without Docker.
9. THE Evidence_Workbench SHALL operate without a vector database.
10. THE Evidence_Workbench SHALL operate without dense-vector retrieval.
11. THE Evidence_Workbench SHALL leave upstream `whale-ying-memory` files unchanged.
12. THE Evidence_Workbench SHALL treat automatic claim generation, automatic truth verification, automatic citation formatting, authenticated-site fetching, browser automation, JavaScript page execution, PDF extraction, and recursive crawling as outside M0 scope.
13. THE Evidence_Workbench SHALL use only dependencies declared in the repository dependency documentation.
14. THE Evidence_Workbench SHALL avoid requiring dependency installation during requirements, design, or task planning.
15. THE Evidence_Workbench SHALL include a version-controlled `.env.example` that contains every supported M0 configuration key and contains no credential, API key, token, or other secret value.
16. THE Evidence_Workbench SHALL include M0_Quick_Start as a required M0 deliverable.
17. WHEN a user follows M0_Quick_Start, THE M0_Quick_Start SHALL instruct the user to create repository `.env` from `.env.example` before starting the application with `py -3.14`.
18. IF the repository `.env` file is absent at startup, THEN THE Evidence_Workbench SHALL stop before reading process-environment configuration and display an actionable first-run message that identifies `.env.example` as the template.

### Requirement 13: Offline Security Test Injection Boundaries

**User Story:** As a maintainer, I want narrow injectable system boundaries, so that every security-critical fetch behavior can be verified offline without weakening production checks.

#### Acceptance Criteria

1. THE Fetch_Guard SHALL receive DNS operations only through Resolver.
2. THE Fetch_Guard SHALL receive monotonic time operations only through Clock.
3. THE Fetch_Guard SHALL receive outbound socket creation only through SocketFactory.
4. THE Fetch_Guard SHALL receive TLS wrapping and TLS peer inspection only through TLSFactory.
5. THE Fetch_Guard SHALL consume HTTP responses only through ResponseLike.
6. THE Evidence_Workbench SHALL receive Fetch_Worker process lifecycle operations only through FetchWorkerRunner.
7. WHEN a production implementation or controlled fake is supplied for Resolver, Clock, SocketFactory, TLSFactory, ResponseLike, or FetchWorkerRunner, THE Evidence_Workbench SHALL apply the same admission, deadline, limit, state-transition, and result-validation logic after the injected boundary.
8. THE Security_Acceptance_Suite SHALL run without real DNS resolution, real outbound sockets, real TLS handshakes, public Web availability, or real Fetch_Worker child processes.
9. THE Security_Acceptance_Suite SHALL verify all-address DNS rejection, fixed-address connection calls, Peer_IP checks before and after TLS, original-hostname SNI and certificate verification, per-hop new connections, and absence of secondary hostname resolution.
10. THE Security_Acceptance_Suite SHALL verify deadline start before first DNS, bounded main-process monitoring, terminate-to-kill escalation, bounded join and reap, worker concurrency of at most four, and rejection of late results.
11. THE Security_Acceptance_Suite SHALL verify Transfer_Bytes and Decoded_Bytes boundaries, Content-Encoding streaming limits, IPC_Result schema and field limits, Worker_Output_Limit enforcement, one-message enforcement, and fail-closed malformed output handling.
12. WHERE optional property-based testing is unavailable or not approved, THE Evidence_Workbench SHALL use the required deterministic offline Security_Acceptance_Suite as the implementation gate.
13. THE Evidence_Workbench SHALL treat optional property-based tests as supplementary evidence rather than a prerequisite for required security acceptance.

### Requirement 14: Sequential Fixture Approval Execution Gates

**User Story:** As a benchmark maintainer, I want fixture tasks separated by explicit human approval states, so that immutable evidence is reviewed before any dependent implementation can begin.

#### Acceptance Criteria

1. THE Spec_Execution_Workflow SHALL represent Human_Approval_A and Human_Approval_B as explicit execution states used in task permission decisions.
2. THE Spec_Execution_Workflow SHALL enforce the serial sequence Task 1.1 → Human_Approval_A → Task 1.2 → Human_Approval_B → Subsequent_Foundation_Task.
3. WHEN the Spec_Execution_Workflow starts Task 1.1, THE Spec_Execution_Workflow SHALL execute Task 1.1 independently while preventing Task 1.2 and every Subsequent_Foundation_Task from executing concurrently.
4. WHEN Task 1.1 completes, THE Spec_Execution_Workflow SHALL stop task execution and display the complete Benchmark_Fixture_Review_Package before requesting Human_Approval_A.
5. WHILE Human_Approval_A is absent, THE Spec_Execution_Workflow SHALL block Task 1.2 and every Subsequent_Foundation_Task.
6. WHEN a human explicitly records Human_Approval_A after reviewing the Benchmark_Fixture_Review_Package, THE Spec_Execution_Workflow SHALL transition the Human_Approval_A execution state to approved and permit only Task 1.2 as the next task.
7. IF Task 1.1 completion, file existence, validation success, report text, or explanatory approval wording occurs without explicit Human_Approval_A, THEN THE Spec_Execution_Workflow SHALL keep Task 1.2 blocked.
8. WHEN the Spec_Execution_Workflow starts Task 1.2, THE Spec_Execution_Workflow SHALL execute Task 1.2 independently while preventing every Subsequent_Foundation_Task from executing concurrently.
9. WHEN Task 1.2 completes, THE Spec_Execution_Workflow SHALL stop task execution and display the complete Chinese_Fixture_Review_Package before requesting Human_Approval_B.
10. WHILE Human_Approval_B is absent, THE Spec_Execution_Workflow SHALL block every Subsequent_Foundation_Task.
11. WHILE Human_Approval_B is absent, THE Spec_Execution_Workflow SHALL prevent creation or modification of Shared_Lexical_Retriever, Chinese_Bigram_Tokenizer, `demo系统/our_system.py`, and Legacy_Benchmark_Adapter implementation artifacts.
12. WHEN a human explicitly records Human_Approval_B after reviewing the Chinese_Fixture_Review_Package, THE Spec_Execution_Workflow SHALL transition the Human_Approval_B execution state to approved and permit Subsequent_Foundation_Task execution according to the remaining task dependencies.
13. IF Task 1.2 completion, file existence, validation success, report text, or explanatory approval wording occurs without explicit Human_Approval_B, THEN THE Spec_Execution_Workflow SHALL keep every Subsequent_Foundation_Task blocked.
14. WHEN the Spec_Execution_Workflow evaluates permission for Task 1.2 or a Subsequent_Foundation_Task, THE Spec_Execution_Workflow SHALL grant permission only from the corresponding recorded Human_Approval_A or Human_Approval_B execution state.

## Non-Goals

The following capabilities are explicitly outside M0 and are captured by Requirement 12:

- Model-assisted query decomposition, automatic card generation, answer generation, summarization, or adjudication.
- Database-backed persistence, user accounts, shared sessions, deployment containers, or remote hosting.
- Dense embeddings, vector indexes, vector databases, or hybrid fusion.
- Modification of the upstream `whale-ying-memory` project.
- Authenticated content, JavaScript-rendered pages, PDFs, file uploads, recursive site crawling, or robots-bypass behavior.
- Automatic conversion of candidate evidence into a verified factual claim.

## Constraints

- This update is limited to `requirements.md`; it does not execute tasks, write production code, create tests, run evaluations, install or upgrade dependencies, modify design or task plans, or modify any upstream repository.
- Future implementation runs on a general-purpose operating system and therefore cannot promise hard real-time scheduling; the configured monitor and process-control waits remain bounded, and the main process may not wait indefinitely for a Fetch_Worker.
- Future implementation must use Python 3.14 via `py -3.14` and follow the repository `.env` loading and dependency declaration conventions.
- Future implementation must preserve the distinction between Raw_Content_Hash, Document_Hash, and Paragraph_ID and must use their specified versioned framing inputs.
- Future implementation must preserve the distinction between Hit_Paragraph and Supplemental_Context in the API, user interface, and EvidencePackage schema.
- Future implementation must freeze Fixed_Chinese_Fixture before tokenizer implementation and validate the Chinese retrieval threshold by actually running the fixture; the presence of Chinese tokens alone does not satisfy Requirement 6.
- Future implementation must freeze Frozen_Benchmark_Fixture before shared retrieval changes and must pass Compatibility_Gate with the fixture-recorded `rank-bm25` version before claiming behavior preservation.
- An Environment_Mismatch must stop compatibility judgment without changing frozen golden values.
- Required security acceptance must run offline through the defined injection boundaries; optional property-based testing does not block required acceptance.
