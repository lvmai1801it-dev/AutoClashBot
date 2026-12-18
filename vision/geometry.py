"""Hình học điểm thả kiểu MyBot: chọn điểm gần nhất, chia đều theo trục và xếp cạnh ONNX."""
from math import floor, hypot

EDGE_AXIS = {"TL": 0, "TR": 1, "BR": 0, "BL": 1}  # TL/BR chạy theo X, BL/TR theo Y
EDGE_ORDER = ("TL", "TR", "BR", "BL")


def find_closer(points, target, count=1, used=()):
    """Lấy tối đa count điểm gần nhất theo L1; tọa độ -1 nghĩa chỉ so trục còn lại."""
    picks, taken = [], set(used)
    for _ in range(max(0, count)):
        best = best_dist = None
        for point in points:
            if point in taken:
                continue
            if target[0] == -1:
                distance = abs(point[1] - target[1])
            elif target[1] == -1:
                distance = abs(point[0] - target[0])
            else:
                distance = abs(point[0] - target[0]) + abs(point[1] - target[1])
            if best is None or distance < best_dist:
                best, best_dist = point, distance
        if best is None:
            break
        picks.append(best)
        taken.add(best)
    return picks


def _chord(points, axis):
    """Chọn hai đầu xa nhất của cạnh, hướng theo trục MyBot để thứ tự P1→P5 liền mạch."""
    a, b = max(((p, q) for i, p in enumerate(points) for q in points[i + 1:]),
               key=lambda pq: hypot(pq[0][0] - pq[1][0], pq[0][1] - pq[1][1]))
    if (a[axis], a[1 - axis]) > (b[axis], b[1 - axis]):
        a, b = b, a
    return a, b


def _along(point, a, b):
    """Độ chiếu của điểm lên dây cung cạnh; đơn điệu theo mép cong ONNX."""
    return (point[0] - a[0]) * (b[0] - a[0]) + (point[1] - a[1]) * (b[1] - a[1])


def vector_points(points, axis, slots):
    """MyBot GetVectorPixelOnEachSide2: chia đều slots dọc trục, lấy điểm ONNX gần nhất không trùng."""
    if slots <= 0 or not points:
        return []
    ordered = sorted(points, key=lambda p: (p[axis], p[1 - axis]))
    low, high = ordered[0][axis], ordered[-1][axis]
    if high <= low:
        return [ordered[0]]
    step = max(1, floor((high - low) / slots))
    min_sep = max(5., min(11., step * .9))
    out, used = [], set()
    for i in range(slots):
        value = low + floor(step * (i + 1) - step / 2)
        target = (value, -1) if axis == 0 else (-1, value)
        # Bỏ điểm sát nhau từ ô biên 12px để tap không dồn cụm khi SlotsPerEdge lớn.
        spaced = [p for p in ordered if p not in used
                  and all(hypot(p[0] - q[0], p[1] - q[1]) >= min_sep for q in out)]
        pick = find_closer(spaced or ordered, target, 1, used)
        if not pick:
            break
        out.append(pick[0])
        used.add(pick[0])
    if len(out) > 1:
        # Mép cong quanh góc làng có nhiều y cho cùng x; sắp theo dây cung để hướng thả liền mạch.
        a, b = _chord(ordered, axis)
        out.sort(key=lambda p: _along(p, a, b))
    return out


def segment_sides(points, cx, cy):
    """Chia điểm biên ONNX thành bốn góc TL/TR/BR/BL, sắp xếp theo trục của cạnh."""
    sides = {edge: set() for edge in EDGE_ORDER}
    for x, y in points:
        edge = ("T" if y < cy else "B") + ("L" if x < cx else "R")
        sides[edge].add((int(x), int(y)))
    return {edge: sorted(pts, key=lambda p: (p[EDGE_AXIS[edge]], p[1 - EDGE_AXIS[edge]]))
            for edge, pts in sides.items()}


def edge_score(points, collectors):
    """Chấm cạnh theo độ gần cụm kho và số điểm hợp lệ (không đổi sang cạnh đối diện khi ít kho)."""
    near = sum(
        (1 - confidence) * max(0., 1 - min((hypot(x - u, y - v) for x, y in points), default=999) / 185)
        for confidence, u, v, _ in collectors
    )
    return near, len(points)


def ranked_edges(sides, collectors):
    """Trả thứ tự cạnh theo điểm gần kho rồi độ dài; dùng cho Single/Two/Three/All."""
    return sorted((edge for edge in EDGE_ORDER if sides.get(edge)),
                  key=lambda edge: (edge_score(sides[edge], collectors), -EDGE_ORDER.index(edge)),
                  reverse=True)


def choose_edge(sides, collectors):
    """Chọn đúng một cạnh hợp lệ cho chế độ Single Side mặc định."""
    ranked = ranked_edges(sides, collectors)
    return ranked[0] if ranked else None
