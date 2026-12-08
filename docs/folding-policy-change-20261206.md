# Folding Policy Change: Verbatim Deduplication (2026-12-06)

**English alias.** The canonical document is maintained in Chinese and prevails in case
of any discrepancy: [`折叠策略变更-20261206.md`](折叠策略变更-20261206.md).

This page is the single authoritative description of the folding-semantics change
adopted on 2026-12-06 (policy "P2"). Historical documents were not rewritten; they carry a
pointer to this page instead.

| | Previous policy | P2 (from 2026-12-06) |
|---|---|---|
| Multiple values for the same key (`facts`/`metrics`) | keep the latest by `valid_from`/`time_norm`; keep all if undecidable | **keep all rows**, mark `conflict = true` |
| Row whose `invalidated_at` is set | **discarded** | **never discarded**; the field is retained as history |
| Verbatim duplicate rows | kept | only the latest `_version` is kept |
| `deleted` table | cards not excluded (plugin-side omission) | both sides exclude them consistently |

The document records why the change was made, which counts moved (18,121 → 18,110 rows
under the current corpus), and how to roll it back.
