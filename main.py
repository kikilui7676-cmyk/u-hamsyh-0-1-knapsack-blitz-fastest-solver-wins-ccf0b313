"""Exact 0/1 knapsack solver, optimised for CPU time.

Reads the batch from the single /input/<id>.in file and writes one answer
per case to /output/<id>.out. Standard library only.

Method, chosen per case (every case of the competition meets at least one
of the four bounds in the rules, so one of these is always cheap):

* all usable items fit -> their total value (O(n));
* tiny total value with many items -> DP over values;
* huge n with a small capacity -> per-weight top-k pruning, then the
  branch-and-bound below (for a fixed weight only the best floor(W/w)
  items can ever be taken);
* otherwise -> branch and bound over items sorted by value density,
  with an exact integer fractional-knapsack bound (prefix sums +
  bisect), a node budget, and an exact fallback (DP over capacities,
  DP over values capped by the fractional upper bound, meet in the
  middle for n <= 30, Pareto frontier as a last resort).

The branch and bound is what makes the random cases fast: the
fractional bound is tight there, so the tree stays at a few hundred
nodes while a textbook DP would touch ~1e6 cells.
"""

import os
import sys
from bisect import bisect_right
from heapq import nlargest

BB_BUDGET = 5000


def dp_cap(items, W):
    """Max value; dp[c] = best value with capacity exactly c (<= W)."""
    dp = [0] * (W + 1)
    for wi, vi in items:
        # zip stops at the shorter list: pairs (dp[wi+k], dp[k]).
        dp[wi:] = [a if a >= b + vi else b + vi
                   for a, b in zip(dp[wi:], dp)]
    return dp[W]


def dp_val(items, W, tot):
    """Max value; dp[v] = min weight achieving exactly value v (v <= tot)."""
    INF = 10 ** 30
    dp = [INF] * (tot + 1)
    dp[0] = 0
    for wi, vi in items:
        if vi > tot:
            continue
        dp[vi:] = [a if a <= b + wi else b + wi
                   for a, b in zip(dp[vi:], dp)]
    for v in range(tot, -1, -1):
        if dp[v] <= W:
            return v
    return 0


def mitm(items, W):
    """Meet in the middle, n <= 30: enumerate both halves, combine."""
    n = len(items)
    half = n // 2

    def enum(part):
        pts = [(0, 0)]
        for wi, vi in part:
            pts = pts + [(w + wi, v + vi) for (w, v) in pts
                         if w + wi <= W]
        return pts

    right = enum(items[half:])
    right.sort()
    rw = []
    rv = []
    best_v = -1
    for w, v in right:
        if v > best_v:
            rw.append(w)
            rv.append(v)
            best_v = v
    ans = 0
    for w, v in enum(items[:half]):
        if w > W:
            continue
        k = bisect_right(rw, W - w) - 1
        if k >= 0 and v + rv[k] > ans:
            ans = v + rv[k]
    return ans


def pareto(items, W):
    """Nondominated (weight, value) frontier, built item by item."""
    fw = [0]
    fv = [0]
    for wi, vi in items:
        nw = []
        nv = []
        a = 0
        b = 0
        na = len(fw)
        while a < na or b < na:
            sw = fw[b] + wi if b < na else None
            if sw is not None and sw > W:
                b = na
                sw = None
            if a < na and (sw is None or fw[a] <= sw):
                w = fw[a]
                v = fv[a]
                a += 1
            elif sw is not None:
                w = sw
                v = fv[b] + vi
                b += 1
            else:
                break
            if not nv or v > nv[-1]:
                if nw and w == nw[-1]:
                    nv[-1] = v
                else:
                    nw.append(w)
                    nv.append(v)
        fw = nw
        fv = nv
    return fv[-1]


def topk(items, W):
    """Keep, per weight w, only the best floor(W/w) items of that weight.

    Safe: in an optimal solution the taken items of one weight are the
    highest-valued ones, and at most floor(W/w) of them fit.
    """
    buckets = [[] for _ in range(W + 1)]
    for w, v in items:
        buckets[w].append(v)
    out = []
    for w in range(1, W + 1):
        b = buckets[w]
        if not b:
            continue
        k = W // w
        if len(b) > k:
            if k == 1:
                b = [max(b)]
            elif len(b) > 3 * k:
                b = nlargest(k, b)
            else:
                b.sort(reverse=True)
                b = b[:k]
        out.extend((w, v) for v in b)
    return out


def branch_and_bound(items, W):
    """Exact branch and bound. Returns (answer or None, frac_upper_bound).

    None means the node budget ran out; the caller must fall back to an
    exact method. The upper bound is the ceiling of the fractional
    (LP) optimum at the root, a valid cap for the DP-over-values.
    """
    items.sort(key=lambda p: p[1] / p[0], reverse=True)
    n = len(items)
    # Repair any adjacent density inversion exactly. Float division can
    # misorder densities that agree to ~1 ULP; the fractional bound is
    # only valid under an exact density order, so fix it with exact
    # cross-multiplication. Insertion repair, work-capped.
    steps = 0
    limit = 30 * n
    for i in range(1, n):
        j = i
        while j > 0 and steps < limit:
            steps += 1
            w1, v1 = items[j - 1]
            w2, v2 = items[j]
            if v1 * w2 < v2 * w1:
                items[j - 1], items[j] = items[j], items[j - 1]
                j -= 1
            else:
                break
    ws = [0] * (n + 1)
    vs = [0] * (n + 1)
    for i, (w, v) in enumerate(items):
        ws[i + 1] = ws[i] + w
        vs[i + 1] = vs[i] + v
    # Greedy lower bound (density-greedy, then a one-swap repair, then
    # the best single item). The repair: the first skipped item s fits
    # if one taken item t with w_t >= w_s - r is dropped; the cheapest
    # such t gives a feasible solution worth best - v_t + v_s.
    best = 0
    cap = W
    maxv = 0
    taken = bytearray(n)
    taken_w = 0
    for idx, (w, v) in enumerate(items):
        if v > maxv:
            maxv = v
        if w <= cap:
            cap -= w
            best += v
            taken[idx] = 1
            taken_w += w
    r = W - taken_w
    for s_idx in range(n):
        if not taken[s_idx]:
            break
    else:
        s_idx = -1
    if s_idx >= 0:
        sw, sv = items[s_idx]
        need = sw - r
        if need > 0:
            drop_v = None
            for t_idx in range(n):
                if taken[t_idx]:
                    tw, tv = items[t_idx]
                    if tw >= need and (drop_v is None or tv < drop_v):
                        drop_v = tv
            if drop_v is not None and best - drop_v + sv > best:
                best = best - drop_v + sv
    if maxv > best:
        best = maxv
    # Fractional upper bound at the root (ceiling, exact integers).
    j = bisect_right(ws, W, 0, n + 1) - 1
    if j >= n:
        ub = vs[n]
    else:
        wj, vj = items[j]
        ub = (vs[j] * wj + (W - ws[j]) * vj + wj - 1) // wj
    # DFS, tracking the break index j alongside (i, cw, cv). At a node,
    # j is the largest index with ws[j] <= ws[i] + (W - cw): the items
    # i..j-1 fit in the remaining capacity, j is the break item. The
    # take-child keeps the same j (its threshold ws[i]+r is unchanged);
    # the skip-child advances j while more prefix weight fits. This
    # replaces a bisect per node with an amortised O(1) advance.
    nodes = 0
    stack = []
    push = stack.append
    pop = stack.pop
    i, cw, cv = 0, 0, 0
    while True:
        nodes += 1
        if nodes > BB_BUDGET:
            return None, ub
        if i == n or cw == W:
            if not stack:
                break
            i, cw, cv, j = pop()
            continue
        r = W - cw
        if j >= n:
            # Every remaining item fits: this branch is solved.
            t = cv + vs[n] - vs[i]
            if t > best:
                best = t
            if not stack:
                break
            i, cw, cv, j = pop()
            continue
        wj, vj = items[j]
        # Fractional bound <= best (exact integer comparison)? Prune.
        if ((cv + vs[j] - vs[i]) * wj
                + (r - (ws[j] - ws[i])) * vj <= best * wj):
            if not stack:
                break
            i, cw, cv, j = pop()
            continue
        w, v = items[i]
        # Break index of the skip-child (i+1, same r): advance j while
        # the prefix weight still fits in ws[i] + r + w.
        thresh = ws[i] + r + w
        j_skip = j
        while j_skip + 1 <= n and ws[j_skip + 1] <= thresh:
            j_skip += 1
        if cw + w <= W:
            # Take branch first (descend inline, j unchanged); the skip
            # branch, with its advanced j, goes on the stack.
            push((i + 1, cw, cv, j_skip))
            cv += v
            if cv > best:
                best = cv
            cw += w
            i += 1
        else:
            i += 1
            j = j_skip
    return best, ub


def solve_case(items, W):
    """items: list of (weight, value); returns the exact optimum."""
    if W == 0 or not items:
        return 0
    usable = []
    tw = 0
    tv = 0
    ap = usable.append
    for w, v in items:
        if w <= W and v:
            ap((w, v))
            tw += w
            tv += v
    if not usable:
        return 0
    if tw <= W:
        return tv
    n = len(usable)
    if n == 1:
        return usable[0][1]
    # Tiny total value, many items: B&B explodes on near-ties, and the
    # DP over values is cheap here, so go straight to it.
    if n >= 40 and n * tv <= 100000:
        return dp_val(usable, W, tv)
    # Huge n, small capacity: prune each weight class to its top-k.
    if n > 5 * W and W <= 2000:
        usable = topk(usable, W)
        n = len(usable)
        if n == 1:
            return usable[0][1]
        tv = 0
        for _, v in usable:
            tv += v
    ans, ub = branch_and_bound(usable, W)
    if ans is not None:
        return ans
    # Exact fallback, cheapest first.
    cap_cost = n * W
    val_cost = n * (tv if tv < ub else ub)
    if n <= 30 and cap_cost > 300000 and val_cost > 300000:
        return mitm(usable, W)
    if cap_cost <= val_cost:
        if W > 5000000:
            return pareto(usable, W)
        return dp_cap(usable, W)
    tot = tv if tv < ub else ub
    if tot > 5000000:
        return pareto(usable, W)
    return dp_val(usable, W, tot)


def main():
    if len(sys.argv) > 1:
        in_path = sys.argv[1]
        out_path = sys.argv[2] if len(sys.argv) > 2 else None
    else:
        names = os.listdir('/input')
        name = None
        for x in names:
            if x.endswith('.in'):
                name = x
                break
        if name is None:
            name = names[0]
        in_path = '/input/' + name
        out_path = '/output/' + name[:-3] + '.out'
    with open(in_path, 'rb') as f:
        data = list(map(int, f.read().split()))
    out_lines = []
    if data:
        t = data[0]
        idx = 1
        for _ in range(t):
            n = data[idx]
            W = data[idx + 1]
            idx += 2
            if n == 0 or W == 0:
                idx += 2 * n
                out_lines.append('0')
                continue
            w_slice = data[idx:idx + 2 * n:2]
            v_slice = data[idx + 1:idx + 2 * n:2]
            idx += 2 * n
            # Fast path (large cases only): every item fits.
            if n >= 500 and sum(w_slice) <= W:
                out_lines.append(str(sum(v_slice)))
                continue
            out_lines.append(str(solve_case(list(zip(w_slice, v_slice)), W)))
    if out_path is not None:
        d = os.path.dirname(out_path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(out_path, 'w') as f:
            f.write('\n'.join(out_lines))
            if out_lines:
                f.write('\n')


if __name__ == '__main__':
    main()
