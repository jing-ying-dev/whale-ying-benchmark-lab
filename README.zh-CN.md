# WhaleYing Benchmark Lab

[English](README.md) · [结果与评分规则](results/README.md) · [运行演示](demo系统/README.md) · [实验记录](docs/INDEX.md)

**同一个小模型，看到不同的证据，答案会变多少？** 在同一批 100 道多跳题上，给定拆题步骤后，Qwen2.5-Coder-3B 检索原文答对 4 题，检索全量四表答对 12 题，使用旧折叠四表答对 47 题。三组之间的差别包含检索方式和证据呈现，反映整套流程在这批题上的表现。

**每步输入上限相同，结果如何？** [3B 重新作答](results/3h/README.zh-CN.md)，每步最多 768 个输入 token。原文组仍答对 4/100，四表当前值组仍答对 47/100。四表组总输入多 1.88%，逐题累计用量相差不超过 5% 的只有 29/100 题。

**GPT-6.3 的表现如何？** 在[同一批百题的后续对照](results/3g/README.zh-CN.md)中，Codex GPT-6.3 检索原文答对 47 题，改用四表当前值后答对 51 题。改对 5 题、丢 1 题，95% 配对区间为 0 至 +9 个百分点。两个 47 分来自不同检索配置。四表组展示的证据字符数约为原文组的 5 倍。另一次在四表内部切换视图的对照中，GPT-6.3 两组均答对 49 题。详见[本轮 400 条终答](results/3g/finals.csv)。

[Lab v0.2.0 归档](https://zenodo.org/records/25657523) · [初版 v0.1.0 归档](https://zenodo.org/records/24511241) · [下载当前源码](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/archive/refs/heads/main.zip)

请解压 v0.2.0 归档或当前源码，在含 `README.md` 的目录打开终端。v0.1.0 归档保留了最初的研究内容。

## 离线核对结果

在仓库根目录用 Python 3.10 或更高版本运行。无需安装依赖、下载模型或配置密钥。

```sh
python -X utf8 scripts/replay_results.py
python -X utf8 scripts/compare_runs.py
```

第一条对同一批 100 题的 9 轮、共 900 条保存的回答重新评分。3B 三轮应显示 **47、47、47**。第二条按[逐题对错表](results/paired-outcomes.csv)复算新增与损失。表中只有历史首轮这一列附有公开答卷，其余七列可核算对错数量，无法仅凭表格检查原始回答。

要复算后续 3G 实验的终答并与早期对错表交叉核对，请使用含 `results/3g/` 的源码运行下面的命令。v0.2.0 归档早于这次更新。

```sh
python -X utf8 scripts/check_3g.py
```

要复算 3H 的 200 条终答与 508 次输入统计，请使用含 `results/3h/` 的源码。

```sh
python -X utf8 scripts/check_3h.py
```

## 3B 历史答卷与后续实验有何不同

| 证据来源 | 3B 答对题数，满分 100 | 能核对的内容 |
|---|---:|---|
| 历史 BM25 答卷 | 47、47、47 | 逐题比对保存的终答和金标 |
| 按早期演示流程重构，3D | 原文 4、全量四表 12、旧折叠四表 47 | 逐题核算新增与损失 |
| 每步输入上限对照，3H | 原文 4、四表当前值 47 | 重算终答并核对实际用量 |
| 短提示受控对照，3C | 全量四表 6、旧折叠四表 39 | 新增 37 题，损失 4 题 |

重构与历史首轮总分相同。重构中 q6 由对变错，q60 由错变对，q36 换了另一个错答。旧评测脚本尚未找回。短提示对照使用的索引正文和证据展示也有变化，**39 与 47 的差值无法单独归给某一项改动**。

全部数字采用 Lab 的归一化精确匹配，任务来自 MemoryAgentBench 的 262k 多跳冲突消解。详见[分组、GPT-4o-mini 对照及限制](results/README.md)。题目已经见过，步骤由实验提供，尚未测量模型会不会主动发起检索。

## 看一道题的检索过程

```sh
python -X utf8 demo系统/demo.py --help
```

[交互演示](demo系统/README.md)使用当前的 P2 视图，证据窗口可以同时出现冲突值。指南介绍本地 Ollama、可选付费服务、实时拆题和模板配置。运行推理前请先确认所用服务和费用。

## 测试与相关仓库

评分测试只依赖标准库。运行演示测试前，请在独立环境中安装[演示依赖](demo系统/README.md)。

```sh
python -X utf8 -m unittest discover -s scripts -v
python -X utf8 -m unittest discover -s demo系统/tests -v
```

[WhaleYing Memory](https://github.com/jing-ying-dev/whale-ying-memory) 包含四表抽取器和检索插件。该仓库历史答卷采用的子串匹配与这里的评分规则不同。[早期消融报告](ablation-final-en.md)和[旧版首页](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/blob/4fa3d6dc6f5efc23582ca0864d73603745825a2b/README.md)保留了当时的实验背景。

DeepSeek 参与了代码实现和文档编写。2026 年 12 月 24 日至 26 日，ChatGPT 与 Codex 协助完成对照实验设计、评分工具和演示测试。

[变更说明](CHANGELOG.md) · [贡献者](CONTRIBUTORS.md) · [第三方声明](THIRD_PARTY_NOTICES.md) · [Apache-2.0](LICENSE)
