"""Exact 0/1 knapsack solver (Python 3.13, standard library only).

Reads one batch of cases and writes one optimal value per case.

Grading mode (make.fun): /input holds exactly one <id>.in file; the
answers go to /output/<id>.out.  Local mode: read stdin, write stdout.

Per case the solver picks the cheapest exact method for the instance:
  * all items fit            -> sum of values
  * meet-in-the-middle       -> n <= 30
  * DP over capacities       -> n * W small
  * DP over total value      -> n * sum(values) small
  * Pareto-frontier DP       -> fallback (exact, always terminates)
"""

import os
import sys
from bisect import bisect_right

INF = 1 << 62


def dp_weight(items, W):
    """Max value with capacity W; dp[c] = best value using weight <= c.

    In-place descending loop: one pass per item, no allocation, roughly
    twice as fast as the map/max slice version on the same cell count.
    """
    dp = [0] * (W + 1)
    for w, v in items:
        d = dp
        for c in range(W, w - 1, -1):
            nv = d[c - w] + v
            if nv > d[c]:
                d[c] = nv
    return dp[W]


def dp_value(items, W, total_v):
    """dp[v] = min weight achieving value v; answer = max v with dp[v] <= W."""
    dp = [INF] * (total_v + 1)
    dp[0] = 0
    for w, v in items:
        d = dp
        for c in range(total_v, v - 1, -1):
            nw = d[c - v] + w
            if nw < d[c]:
                d[c] = nw
    for c in range(total_v, -1, -1):
        if dp[c] <= W:
            return c
    return 0


def _subsets(items, W):
    """All (weight, value) pairs of subsets fitting in W."""
    subs = [(0, 0)]
    for w, v in items:
        subs += [(sw + w, sv + v) for sw, sv in subs if sw + w <= W]
    return subs


def mitm(items, W):
    """Meet in the middle; exact for small n."""
    n = len(items)
    half = n // 2
    left = _subsets(items[:half], W)
    right = _subsets(items[half:], W)
    right.sort()
    # Keep only Pareto-optimal (weight, value): strictly increasing value.
    rw = []
    rv = []
    best = -1
    for w, v in right:
        if v > best:
            best = v
            rw.append(w)
            rv.append(v)
    ans = 0
    for w, v in left:
        i = bisect_right(rw, W - w) - 1
        if i >= 0:
            tot = v + rv[i]
            if tot > ans:
                ans = tot
    return ans


def frontier(items, W):
    """Sparse Pareto DP; exact fallback for any instance."""
    states = [(0, 0)]  # (weight, value), weight ascending, value strictly increasing
    for w, v in items:
        merged = []
        i = j = 0
        add = [(sw + w, sv + v) for sw, sv in states if sw + w <= W]
        # merge two sorted-by-weight lists, keep max value per weight
        n1, n2 = len(states), len(add)
        while i < n1 or j < n2:
            if j >= n2 or (i < n1 and states[i][0] <= add[j][0]):
                cand = states[i]
                i += 1
            else:
                cand = add[j]
                j += 1
            if merged and merged[-1][0] == cand[0]:
                if cand[1] > merged[-1][1]:
                    merged[-1] = cand
            else:
                merged.append(cand)
        # prune dominated: value must strictly increase with weight
        pruned = []
        best = -1
        for sw, sv in merged:
            if sv > best:
                best = sv
                pruned.append((sw, sv))
        states = pruned
    return states[-1][1] if states else 0


def solve_case(items, W):
    """items: list of (weight, value) with weight >= 1, value >= 0."""
    # Drop unusable and worthless items; they never change the optimum.
    usable = [(w, v) for w, v in items if w <= W and v > 0]
    if not usable or W <= 0:
        return 0
    total_w = 0
    total_v = 0
    for w, v in usable:
        total_w += w
        total_v += v
    if total_w <= W:
        return total_v
    n = len(usable)
    # Estimated work in units of one DP loop iteration (~90 ns).
    # Meet-in-the-middle is capped at n <= 30: its worst case (every
    # subset fits) costs ~0.7 us per subset, i.e. ~8 loop units each,
    # so at n = 34..36 it can lose to a bounded DP; the rules guarantee
    # a DP bound applies whenever n > 30.
    cost_w = n * W if W <= 2000000 else INF
    cost_v = n * total_v if total_v <= 2000000 else INF
    cost_m = (1 << (n // 2 + 1)) * 8 if n <= 30 else INF
    if cost_m <= cost_w and cost_m <= cost_v:
        return mitm(usable, W)
    if cost_w <= cost_v:
        return dp_weight(usable, W)
    if cost_v < INF:
        return dp_value(usable, W, total_v)
    return frontier(usable, W)


def main():
    in_path = None
    out_path = None
    try:
        names = [nm for nm in os.listdir("/input")
                 if os.path.isfile(os.path.join("/input", nm))]
        if len(names) == 1:
            in_path = os.path.join("/input", names[0])
            stem = names[0].rsplit(".", 1)[0]
            out_path = os.path.join("/output", stem + ".out")
    except OSError:
        pass
    if in_path is not None:
        with open(in_path, "rb") as f:
            data = f.read()
    else:
        data = sys.stdin.buffer.read()
    nums = list(map(int, data.split()))
    if not nums:
        out = ""
    else:
        t = nums[0]
        pos = 1
        res = []
        for _ in range(t):
            n = nums[pos]
            W = nums[pos + 1]
            pos += 2
            items = []
            for _ in range(n):
                items.append((nums[pos], nums[pos + 1]))
                pos += 2
            res.append(str(solve_case(items, W)))
        out = "\n".join(res) + "\n"
    if out_path is not None:
        os.makedirs("/output", exist_ok=True)
        with open(out_path, "w") as f:
            f.write(out)
    else:
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
