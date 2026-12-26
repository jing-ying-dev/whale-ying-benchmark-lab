# Configuration and Numbers (2026-12-07, updated 2026-12-08)

> **Historical record.** The [current score guide](../results/README.md) identifies the available predictions and reconstruction limits. The P2 demo uses different settings.

**English alias.** The canonical document is maintained in Chinese and prevails in case
of any discrepancy: [`评测配置与数字-20261207.md`](评测配置与数字-20261207.md).

This page records the calibration actually used for the reported numbers, together with
the numbers themselves, so that a reproduction can state exactly which configuration it
follows. It covers:

- **The query template as a prerequisite.** The benchmark's own query template
  (754 characters; "larger serial = newer fact") is part of the measurement, not an
  optional prompt improvement. Without it, accuracy on the 262k task collapses to
  20–24%.
- **Two configurations.** Pre-extraction (4-table extraction plus folding) versus
  zero-extraction (raw text retrieval), compared on the same store with the same scoring.
- **Reported figures (v0.2.0 calibration: verbatim-dedup folding, BM25-only retrieval,
  `deepseek-chat`).** 262k single-hop 91/100 and multi-hop 48/100 for pre-extraction;
  77/100 and 33/100 for zero-extraction. LoCoMo (n=1,986): token-F1 0.4906 vs 0.4781;
  conservative LLM judge (v2, ours) 0.6576 vs 0.6732; **judge v1 — the DeferMem B.4.3
  anchor, `gpt-4o-mini` @ 0 — 0.8711 vs 0.8751** on the same answers, ~20 pp apart, so
  the judge has to be named whenever a LoCoMo number is quoted.
- **Both judges are published**, with their exact prompts and a one-command reproduction:
  [judge-config-locomo.md](judge-config-locomo.md).
- **LoCoMo under its official answer model (`gpt-4o-mini`, n=1,986)**: token-F1 0.4433
  (raw turns) / 0.4424 (pre-extraction); judge v1 0.8998 / 0.8787; judge v2 0.6360 / 0.6098.
  The raw arm leads on all three by a margin inside sampling noise.
- **§5–§7:** how the zero-extraction configuration is archived, the measured results and
  the failure mechanism behind them (superseded-version selection, not retrieval
  failure), and the LoCoMo re-measurement with its reproduction commands.

Numbers are point estimates from finite samples and are reported as such.
