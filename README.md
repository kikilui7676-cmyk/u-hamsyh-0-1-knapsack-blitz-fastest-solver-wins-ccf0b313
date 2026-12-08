# 0/1 Knapsack Blitz — exact solver (v2)

`main.py` is a Python 3.13 exact 0/1 knapsack solver, standard library only.
It reads the batch from the single file in `/input/` and writes one optimal
total value per case to `/output/<id>.out` (for local runs: `python3 main.py
<input> <output>`).

## Method

Per case, unusable items (`weight > W`) and zero-value items are dropped,
and the answer is the sum of values when everything fits. Otherwise the
solver picks the cheapest exact method for the instance:

- **Branch and bound** (the workhorse): items sorted by value density, an
  exact integer fractional-knapsack bound from prefix sums, a greedy +
  one-swap lower bound, and the break index carried through the search
  instead of a bisect per node. A 5,000-node budget caps the worst case.
- **DP over values** when the total value is tiny and there are many items
  (the case where branch and bound explodes on near-ties), capped by the
  fractional upper bound.
- **Per-weight top-k pruning** when `n` is huge and `W` is small: for a
  fixed weight only the best `floor(W/w)` items can ever be taken.
- **Exact fallbacks** when the node budget runs out: DP over capacities,
  DP over values, meet in the middle (`n <= 30`), Pareto frontier as a
  last resort. No heuristics anywhere — every answer is the exact optimum.

## Verification

- Kit public examples: 4/4 pass (`ex1-brief`, `ex2-brief`, `ex3-edges`,
  `p1-practice`).
- 300 random small instances vs brute force: 0 mismatches; 120 instances
  across all four bound families vs independent references: 0 mismatches.
- Fallback paths forced (node budget 0) on 150 instances: 0 mismatches;
  `mitm` vs brute force (60) and `pareto` vs DP (60): 0 mismatches.
- Double runs byte-identical.

## Speed (local, 1 CPU, Python 3.12)

All four public examples, in-process, median 5.6 ms total (p1-practice
solve alone ~4.3 ms, ~0.21 ms per case) — about 2.7x faster than the v1
entry's ~14.9 ms dev equivalent. Synthetic hidden-suite shapes all pass
their caps comfortably (slowest: value-DP cases ~37 ms, capacity-DP
case ~59 ms, vs 1.5–1.6 s caps).
