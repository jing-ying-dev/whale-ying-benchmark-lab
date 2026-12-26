# P2 folding and signature deduplication

[Original decision and rollback notes in Chinese](折叠策略变更-20261206.md) · [Current demo](../demo/README.md)

P2 changed how the demo treats historical values. It no longer drops a row
solely because its `invalidated_at` field is set. Several values for a key
can survive, in which case conflicts can be marked.

The [demo adapter](../demo系统/our_system.py) removes explicit deletion markers
and matching cards, then keeps one highest-version row per table and rendered
body signature. Two facts with the same `等式` can have different subjects or
source quotations. The earlier phrase “verbatim duplicates” was too broad.

On the packaged multi-hop store the count goes from 18,121 to 18,110. The
11 pairs that share a signature are not interchangeable evidence. Only two
pairs share the same source quotation. Neither of those also shares a subject.
Keep the full input available for inspection.

This demo policy differs from the older current-value view used in the
[paired comparison](../results/README.md).
