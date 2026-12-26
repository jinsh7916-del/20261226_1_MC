"""Probability of closing a pearl deficit with independent completed barters."""


def chance(ingots: int, needed: int, rule: dict) -> float:
    if ingots < 0 or needed < 0:
        raise ValueError("金锭数量与珍珠缺口应为非负整数")
    if needed == 0:
        return 1.0
    lo, hi = rule["min_count"], rule["max_count"]
    p = rule["weight"] / rule["total_weight"]
    if lo <= 0 or lo > hi or not 0 < p < 1:
        raise ValueError("交易参数不合法")
    if needed > ingots * hi:
        return 0.0
    if needed <= lo:
        return 1 - (1 - p) ** ingots

    # State k counts pearls received so far. Reaching the goal is absorbing.
    q = p / (hi - lo + 1)
    mass = [1.0] + [0.0] * needed
    for _ in range(ingots):
        after = [0.0] * needed + [mass[needed]]
        for k, prob in enumerate(mass[:-1]):
            after[k] += prob * (1 - p)
            for amount in range(lo, hi + 1):
                after[min(k + amount, needed)] += prob * q
        mass = after
    return min(1.0, mass[needed])
