# -*- coding: utf-8 -*-
"""Rounding helpers shared by the tip pool models."""

SPLIT_METHODS = [
    ('hours', 'Hours Worked'),
    ('points', 'Role Points'),
    ('points_hours', 'Role Points x Hours'),
    ('equal', 'Equal Shares'),
]


def split_weight(method, hours, points):
    """Weight of one person for a sharing rule."""
    if method == 'hours':
        return hours
    if method == 'points':
        return points
    if method == 'points_hours':
        return points * hours
    return 1.0


def split_amount(amount, weights, currency):
    """Split ``amount`` in proportion to ``weights``.

    Every part is a whole number of the currency's smallest unit and the parts
    add up to ``amount`` exactly: the units left over by rounding down go one
    by one to the largest remainders (ties to the first weight).
    Weights that are not positive get nothing. Returns a list of amounts in the
    order of ``weights``; all zeros when no weight is positive.
    """
    parts = [0.0] * len(weights)
    positive = [(index, weight) for index, weight in enumerate(weights) if weight > 0]
    units = round(currency.round(amount) / currency.rounding)
    if not positive or not units:
        return parts
    sign = -1 if units < 0 else 1
    units = abs(units)
    total = sum(weight for _index, weight in positive)
    raw = [(index, units * weight / total) for index, weight in positive]
    floors = {index: int(value) for index, value in raw}
    left = units - sum(floors.values())
    for index, value in sorted(raw, key=lambda item: (floors[item[0]] - item[1], item[0]))[:left]:
        floors[index] += 1
    for index, count in floors.items():
        parts[index] = currency.round(sign * count * currency.rounding)
    return parts
