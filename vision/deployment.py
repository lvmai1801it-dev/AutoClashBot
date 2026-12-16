"""Choose one map edge from points already validated by the ONNX mask."""
from math import hypot


def choose_side(points, cx, cy, collectors):
    sides = {}
    for x, y in points:
        sides.setdefault((x >= cx, y >= cy), []).append((x, y))
    candidates = [side for side in sides.values() if len(side) >= 3]
    if not candidates:
        return []

    def score(side):
        near = sum(
            (1-confidence) * max(0, 1-min(hypot(x-u, y-v) for x, y in side)/185)
            for confidence, u, v, _ in collectors
        )
        return near, len(side)

    side = sorted(max(candidates, key=score))
    size = min(len(side), 8)
    return [side[round(i*(len(side)-1)/(size-1))] for i in range(size)]
