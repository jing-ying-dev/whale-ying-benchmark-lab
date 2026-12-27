# 多跳问答演示

[English guide](../demo/README.md) · [实验室首页](../README.zh-CN.md) · [Lab overview](../README.md) · [历史答卷与评分](../results/README.md)

以下命令都从**仓库根目录**运行。[问答入口](demo.py)、[检索代码](our_system.py)、[数据](data/) 和 [测试](tests/) 都在 `demo系统/` 下。

## 离线核对历史分数

两条命令仅需 Python 标准库，无需密钥、模型服务或网络。

```shell
python -X utf8 demo系统/demo.py --help
python -X utf8 scripts/replay_results.py
```

第二条命令用存档终答和金标重新判分。**历史 3B 三轮各 47/100** 来自这些答卷。演示入口使用当前的 P2 策略和自己的提示配置。重新运行演示不能证明复现了当时的完整配置。

## 在本机回答一道题

先在当前 Python 环境中安装核心依赖。访问本地 Ollama 也用 OpenAI SDK。演示无需向量模型或图像库。

```shell
python -m pip install "openai>=1.0.0" "rank-bm25>=0.2.2" "python-dotenv>=1.0.0"
```

请先启动 Ollama，确保 `http://127.0.0.1:11434/v1` 能提供 `qwen2.5-coder:3b`。以下两条命令任选其一，都会实际调用模型。

```shell
python -X utf8 demo系统/demo.py 0
python -X utf8 demo系统/demo.py 3b 1 20
```

第一条只跑题号 0。第二条等同于无参运行。模型名可省略，指定时写在题号之前。内置题号从 0 到 99。只要有题号重复或不存在，程序就会在推理前拒绝整批任务。

演示读取一次预制库。P2 按表名和内容签名去重，处理删除记录并标注冲突。即使存在失效标记，不同签名的多个版本也可以同时保留。内置库经处理从 18,121 行变为 18,110 行。签名一致的记录可能有不同的原文引句。

折叠时，程序将 `deleted` 标记中的对象与卡片内容逐项匹配。参与匹配的是 `agent`、`action`、`target`、`result`、`time_raw`、`text`、`verbatim`、字符串形式的 `quote`，以及结构化引文中的 `原文`、`归一化`。例如，`table` 可以命中引文里的同名单词。字段名、表名和编号不参与匹配。原始库保持不变。

默认沿用已存的拆题步骤，每跳用 BM25 检索最多十条证据，打印其中最多三条，再把当步回答填入下一跳。最终使用 Lab 的归一化精确匹配判分。终答和金标分别转为小写，仅保留 `a-z`、`0-9` 和半角空格，去掉首尾空格后比较，内部空格仍参与判分。

## 如何判断本轮是否完成

如果作答请求重试后仍失败，或返回空内容、纯空白，演示会立即停止，不继续后续跳次或题目。标准错误输出会标出题号和跳次，程序以状态码 1 退出，不公布整批得分。此前已完成的答案可能仍显示在屏幕上。请检查模型服务后重新运行所选题目。`UNKNOWN` 等非空错误终答仍按普通错答计分。

## 模型和可选参数

| 参数 | 配置中的模型 | 温度 / 输出上限 | 运行条件 |
|---|---|---|---|
| `3b` | `qwen2.5-coder:3b` | 0 / 10 token | 本地 Ollama |
| `gpt` | `gpt-4o-mini` | 0.7 / 100 token | `OPENAI_API_KEY` |
| `deepseek` | `deepseek-flash` | 0.7 / 100 token | `DEEPSEEK_API_KEY` |

**远程调用可能产生费用。** 远程作答模型会收到检索出的证据。请在本地配置密钥。已有环境变量优先，其次是 `demo系统/.env` 和根目录的 `.env`。请勿提交密钥。

- `--live` 会把原题发给 DeepSeek 的 `deepseek-chat` 现场拆题，即使选了 `3b` 也会调用远程服务。缺少 `DEEPSEEK_API_KEY` 时程序会停止。现场拆题抛出异常时会发出警告并回退到已有步骤。无法解析的拆题链计错。
- 默认提示包含题目卡。启用 `--template` 后改用 MemoryAgentBench 查询模板。`--mab` 只能搭配 `--template`，请指向可信的本地仓库。没有指定路径时，程序使用 `MAB_HOME` 或可导入的 `utils.templates` 模块。路径无效、模板缺失或不含 `{question}` 占位符都会在请求前报错。

```shell
python -X utf8 demo系统/demo.py 3b 0 --template --mab "/path/to/MemoryAgentBench"
```
