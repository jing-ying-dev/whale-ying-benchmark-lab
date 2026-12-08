# Wiring and Extraction-Quality Metrics (v3, 2026-12-05)

**English alias.** The canonical document is maintained in Chinese and prevails in case
of any discrepancy: [`接线与抽取质量指标-20261205.md`](接线与抽取质量指标-20261205.md).

This page defines what "extraction quality" means for the memory plugin, and separates it
from adjacent metrics that are often mistaken for it:

- **Three wiring steps**: corpus ingestion (chunk text and 4-table rows in the same
  store), extractor integration, and answering.
- **Reconstruction-consistency rate is not extraction quality.** The stored offset is
  derived from the extractor's own quote lookup, so it can only demonstrate that a row
  can be rebuilt from the source text; it is a consistency check, not an independent
  measurement of extraction accuracy.
- **Which measurements do bear on extraction quality**, and how they are computed, so
  that a metric is not substituted for the property it was meant to describe.

The page also records the folding-policy change and the resulting row counts.
