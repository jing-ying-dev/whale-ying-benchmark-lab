# Plugin Boundary Specification (v13, 2026-12-05)

**English alias.** The canonical document is maintained in Chinese and prevails in case
of any discrepancy: [`规格-插件边界-20261205.md`](规格-插件边界-20261205.md).

This specification states the architectural constraints that the plugin repositories are
required to satisfy. It exists because implementations written without a written boundary
tend to pick the simplest available option rather than the specified one. Its structure:

- **Judgment rules and a prohibition list**, where the prohibitions are enforced as
  mechanical checks shipped with the plugin (`check_spec.py`, run in CI) rather than as
  prose.
- **Measurement discipline**: only whole-system deltas are reported, and no component is
  credited before the difference has been decomposed; small samples are reported as
  directional, not as point conclusions.
- **Scope**: what the memory and web-retrieval plugins must and must not do, including
  the retrieval, folding and citation boundaries that the benchmark lab relies on.

A note at the top records that the folding policy was subsequently changed to verbatim
deduplication (2026-12-06); line counts quoted from the earlier policy are flagged there.
