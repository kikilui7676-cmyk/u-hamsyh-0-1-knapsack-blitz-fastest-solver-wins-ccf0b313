#!/usr/bin/env python3
"""0/1 knapsack blitz solver.

Exact solver for a batch of knapsack cases. Reads /input/<id>.in, writes
/output/<id>.out (argv[1]/argv[2] override the paths for local testing).

Per case the solver picks the cheapest exact method for the bound the case
meets: all-items-fit, DP over capacities, DP over values, meet in the
middle (n <= 30), or branch & bound with an exact integer fractional bound
and a node budget, falling back to the cheapest exact method when the
budget runs out. A Pareto-frontier solver is the last-resort exact
fallback. Standard library only.
"""

import os
import sys
from bisect import bisect_right

CAP_CELL_LIMIT = 2_000_000
BB_NODE_BUDGET = 5000
BB_MIN_DP_COST = 300_000
BB_MAX_N = 2000


def dp_capacity(items, W):
    """Max value with capacity W. items are (weight, value), weight <= W."""
    dp = [0] * (W + 1)
    for w, v in items:
        # New dp[c] = max(dp[c], dp[c - w] + v); the comprehension reads the
        # old list only, so each item is used at most once.
        dp[w:] = [a if a >= b + v else b + v for a, b in zip(dp[w:], dp)]
    return dp[W]


def dp_value(items, total_v, W):
    """Max value with capacity W via min-weight-per-value DP."""
    INF = 1 << 62
    dp = [INF] * (total_v + 1)
    dp[0] = 0
    for w, v in items:
        dp[v:] = [a if a <= b + w else b + w for a, b in zip(dp[v:], dp)]
    for value in range(total_v, -1, -1):
        if dp[value] <= W:
            return value
    return 0


def meet_in_middle(items, W):
    """Exact meet in the middle for n <= 30."""
    n = len(items)
    half = n // 2

    def enumerate_half(part):
        pairs = [(0, 0)]
        for w, v in part:
            pairs += [(cw + w, cv + v) for cw, cv in pairs if cw + w <= W]
        pairs.sort()
        pruned = []
        best = -1
        for cw, cv in pairs:
            if cv > best:
                pruned.append((cw, cv))
                best = cv
        return pruned

    left = enumerate_half(items[:half])
    right = enumerate_half(items[half:])
    r_weights = [p[0] for p in right]
    r_values = [p[1] for p in right]
    best = 0
    for cw, cv in left:
        j = bisect_right(r_weights, W - cw) - 1
        if j >= 0:
            total = cv + r_values[j]
            if total > best:
                best = total
    return best


def pareto_frontier(items, W):
    """Exact fallback: keep the nondominated (weight, value) frontier."""
    frontier = [(0, 0)]
    for w, v in items:
        cand = [(cw + w, cv + v) for cw, cv in frontier if cw + w <= W]
        merged = sorted(frontier + cand)
        new = []
        best = -1
        for cw, cv in merged:
            if cv > best:
                new.append((cw, cv))
                best = cv
        frontier = new
    return frontier[-1][1] if frontier else 0


def branch_and_bound(items, W, budget=BB_NODE_BUDGET):
    """Exact branch & bound, density order, integer fractional bound.

    Returns the optimum, or None when the node budget runs out (caller then
    falls back to a cheaper exact method).
    """
    order = sorted(items, key=lambda it: it[1] / it[0], reverse=True)
    n = len(order)
    ws = [it[0] for it in order]
    vs = [it[1] for it in order]
    pref_w = [0] * (n + 1)
    pref_v = [0] * (n + 1)
    for i in range(n):
        pref_w[i + 1] = pref_w[i] + ws[i]
        pref_v[i + 1] = pref_v[i] + vs[i]

    # Greedy incumbent, density order.
    best = 0
    used_w = 0
    taken = [False] * n
    for i in range(n):
        if used_w + ws[i] <= W:
            used_w += ws[i]
            best += vs[i]
            taken[i] = True

    # One-swap improvement while it pays (small n only).
    if n <= 400:
        for _ in range(3):
            slack = W - used_w
            best_gain = 0
            swap = None
            for j in range(n):
                if taken[j]:
                    continue
                for i in range(n):
                    if not taken[i]:
                        continue
                    if ws[j] <= ws[i] + slack and vs[j] > vs[i]:
                        gain = vs[j] - vs[i]
                        if gain > best_gain:
                            best_gain = gain
                            swap = (i, j)
            if swap is None:
                break
            i, j = swap
            taken[i] = False
            taken[j] = True
            used_w += ws[j] - ws[i]
            best += vs[j] - vs[i]

    def upper_bound(i, rem, cur):
        # Fractional bound, floored to an integer: whole items that fit in
        # density order plus a fraction of the next one. A valid upper bound
        # on any completion of this node.
        base = pref_w[i]
        j = bisect_right(pref_w, base + rem, i, n + 1) - 1
        val = pref_v[j] - pref_v[i]
        if j < n:
            val += (rem - (pref_w[j] - base)) * vs[j] // ws[j]
        return cur + val

    # If the greedy incumbent already meets the fractional bound at the
    # root, it is provably optimal and no search is needed.
    if upper_bound(0, W, 0) <= best:
        return best

    nodes = 0
    stack = [(0, W, 0)]
    while stack:
        i, rem, cur = stack.pop()
        nodes += 1
        if nodes > budget:
            return None
        if i == n:
            if cur > best:
                best = cur
            continue
        if upper_bound(i, rem, cur) <= best:
            continue
        w = ws[i]
        v = vs[i]
        stack.append((i + 1, rem, cur))
        if w <= rem:
            stack.append((i + 1, rem - w, cur + v))
    return best


def solve_case(items, W):
    """Exact optimum for one case. items are raw (weight, value) pairs."""
    usable = [(w, v) for w, v in items if w <= W and v > 0]
    n = len(usable)
    if n == 0:
        return 0
    total_w = 0
    total_v = 0
    for w, v in usable:
        total_w += w
        total_v += v
    if total_w <= W:
        return total_v

    # Only methods whose work is bounded get considered exact-cheap; the
    # rules guarantee every graded case meets a bound, so the fallbacks
    # below are defensive only.
    cap_cost = n * W if n * W <= 4_000_000 else None
    val_cost = n * total_v if n * total_v <= 4_000_000 else None

    def cheapest_exact():
        options = []
        if cap_cost is not None:
            options.append((cap_cost, "cap"))
        if val_cost is not None:
            options.append((val_cost, "val"))
        if n <= 30:
            options.append((n * (1 << (n // 2 + 1)), "mitm"))
        if not options:
            return pareto_frontier(usable, W)
        options.sort()
        kind = options[0][1]
        if kind == "cap":
            return dp_capacity(usable, W)
        if kind == "val":
            return dp_value(usable, total_v, W)
        return meet_in_middle(usable, W)

    # Branch & bound first when the cheapest exact method is pricey and the
    # case is small enough for the search to pay off.
    feasible = [c for c in (cap_cost, val_cost) if c is not None]
    if n <= 30:
        feasible.append(n * (1 << (n // 2 + 1)))
    cheapest_cost = min(feasible) if feasible else None
    if (cheapest_cost is not None and cheapest_cost > BB_MIN_DP_COST
            and 30 < n <= BB_MAX_N):
        result = branch_and_bound(usable, W)
        if result is not None:
            return result
    return cheapest_exact()


def main():
    if len(sys.argv) >= 3:
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        in_dir = "/input"
        out_dir = "/output"
        names = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
        in_path = os.path.join(in_dir, names[0])
        out_path = os.path.join(out_dir, names[0][:-3] + ".out")
        os.makedirs(out_dir, exist_ok=True)

    with open(in_path, "rb") as fh:
        nums = list(map(int, fh.read().split()))
    pos = 0
    t = nums[pos]
    pos += 1
    answers = []
    for _ in range(t):
        n_items, W = nums[pos], nums[pos + 1]
        pos += 2
        items = []
        for _ in range(n_items):
            items.append((nums[pos], nums[pos + 1]))
            pos += 2
        answers.append(str(solve_case(items, W)))

    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w") as fh:
        fh.write("\n".join(answers) + "\n")


if __name__ == "__main__":
    main()
