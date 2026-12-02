"""Past orders, kept for the monthly report."""
from collections import defaultdict

ROUNDS = 90  # mixing rounds per order, so neighbouring orders are not correlated


def build(count=2_000_000, seed=7):
    """Generate the archive of past orders as (month, total) pairs, deterministically."""
    orders, state = [], seed
    for _ in range(count):
        for _ in range(ROUNDS):
            state = (state * 1103515245 + 12345) % 2**31
        orders.append(((state >> 16) % 12 + 1, (state >> 8) % 500))
    return orders


def monthly(orders):
    """Sum of order totals per month, for the months that have orders."""
    sums = defaultdict(int)
    for month, total in orders:
        sums[month] += total
    return dict(sorted(sums.items()))
