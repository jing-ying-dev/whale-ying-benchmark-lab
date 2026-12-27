# Changelog

## Unreleased

- The demo now matches deletion markers against individual card content
  fields. Names, table labels and metadata no longer hide unrelated cards.
  See [Memory #3](https://github.com/jing-ying-dev/whale-ying-memory/issues/3).
  The bundled evaluation store has no deletion markers.

## 0.2.0

- The interactive demo stops with exit code 1 if an answer request fails after
  retries or returns blank text. It omits the batch score for an incomplete run.
  A nonempty incorrect answer still counts as a miss. Archived scores are unchanged.

- Added English and Chinese project and demo guides. The
  [results guide](results/README.md) separates archived predictions, a local
  reconstruction and a controlled prompt comparison.
- Added standard-library scoring and paired counts with offline tests.
  [Derived flags](results/paired-outcomes.csv) contain only question IDs and
  correctness. The historical answer files and demo stores are unchanged.
- Fixed stale retrieval indexes after equal-size store changes, row reordering
  and edits. Checking the ordered searchable fields adds a linear pass.
- Removed unused private candidate routines, their prompt and unused cache
  slots. See the [prior adapter](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/blob/4fa3d6dc6f5efc23582ca0864d73603745825a2b/demo系统/our_system.py) for the original.
  The demo still uses BM25 with the P2 view.
- Made help available before importing model dependencies. The runner now
  validates question IDs and template paths before inference. Invalid or
  duplicate IDs and missing requested templates cause an error. The optional
  live decomposition path reports fallback to saved steps.
- Retained dated research notes, prior benchmark reports and contributor
  attribution. The [previous project overview](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/blob/4fa3d6dc6f5efc23582ca0864d73603745825a2b/README.md) and
  [previous demo guide](https://github.com/jing-ying-dev/whale-ying-benchmark-lab/blob/4fa3d6dc6f5efc23582ca0864d73603745825a2b/demo系统/README.md) document the earlier interfaces.

The comparison tools use archived results. Rescoring does not call a model.
