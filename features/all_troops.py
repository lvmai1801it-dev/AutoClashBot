"""Bản rút gọn algorithm_AllTroops: thứ tự MyBot, SlotsPerEdge, cạnh ONNX và hướng thả."""
from dataclasses import dataclass
from math import floor
from statistics import median

from vision.geometry import EDGE_AXIS, ranked_edges, vector_points

# Thứ tự listInfoDeploy mặc định trong MyBot PHMOD v17.6 algorithm_AllTroops.au3.
TROOP_ORDER = (
    "barb", "sbarb", "arch", "sarch", "gobl", "sgobl", "barcher", "mini", "smini",
    "icemini", "fire", "debt", "kicker", "gthrow", "momma", "royalg", "wall", "swall",
    "giant", "sgiant", "ggiant", "gole", "iceg", "meteorg", "yeti", "syeti", "etitan",
    "rootr", "giants", "sbarrel", "erider", "lava", "iceh", "hogs", "shogs", "hogwiz",
    "ramr", "pbarb", "valk", "svalk", "bowl", "sbowl", "mine", "smine", "thrower", "hunt",
    "pekk", "wiza", "swiza", "partywiz", "icewiz", "witc", "switc", "witchg", "babyd",
    "infernod", "drag", "sdrag", "edrag", "rdrag", "gdrag", "adrag", "ball", "rball",
    "lavaloon", "tthrow", "heal", "appward", "druid", "furn", "ruinw", "kane", "disarmer",
    "yeet", "yunder", "broom", "mecha", "bashb", "fyeti", "cookie",
)
ALIASES = {
    "barbarian": "barb", "archer": "arch", "goblin": "gobl", "minion": "mini",
    "wallbreaker": "wall", "giant": "giant", "golem": "gole", "icegolem": "iceg",
    "yeti": "yeti", "valkyrie": "valk", "miner": "mine", "pekka": "pekk",
    "wizard": "wiza", "witch": "witc", "dragon": "drag", "edragon": "edrag",
    "balloon": "ball", "hog_rider": "hogs", "healer": "heal",
    "event_ice_minion": "icemini", "event_ice_hound": "iceh",
    "event_icegolem": "iceg", "event_yeti": "yeti", "event_yeti__frost": "fyeti",
    "event_ramrider": "ramr", "event_elephantrider": "erider", "event_cookie": "cookie",
    "event_ice_wizard": "icewiz",
}
# SlotsPerEdge mặc định từ listInfoDeploy; 0 nghĩa tự tính theo số lượng và số cạnh.
SLOTS = {
    "wall": 1, "swall": 1, "gole": 2, "iceg": 2, "meteorg": 2, "yeti": 2, "syeti": 2,
    "lava": 2, "iceh": 2, "hogs": 1, "shogs": 1, "pekk": 1, "witc": 1, "switc": 1,
    "heal": 1,
}
GIANT_KEYS = ("giant", "sgiant", "ggiant")
RANGED = {"arch", "sarch", "wiza", "swiza", "mini", "smini", "barb", "sbarb"}
HERO_ORDER = ("barbarian_king", "queen", "minion_prince", "warden", "rc", "duke")
ROLE_RANK = {"troops": 0, "heroes": 1, "cc": 2, "siege": 3, "spells": 4, "unknown": 5}
SIDE_MODES = {"single": 1, "two": 2, "three": 3, "all": 4}


@dataclass
class TroopPlan:
    """Kế hoạch thả một ô quân trên cạnh ONNX đã chọn (Standard dùng một wave mỗi ô)."""
    card: tuple
    edges: tuple
    slots: int
    points: tuple
    direction: str


def canonical(name):
    """Đổi tên quân Python sang khóa tương ứng trong bảng thứ tự MyBot."""
    return ALIASES.get(name, name)


def is_ranged(name):
    """Quân tầm xa dùng điểm Further như GetPixelDropTroop nếu ONNX có điểm đó."""
    return canonical(name) in RANGED


def giant_slots(count, sides):
    """Số điểm Giant động theo số lượng Giant và số cạnh MyBot."""
    if count <= 10:
        return 2
    return 4 if sides <= 2 else 0


def slots_per_edge(name, count, sides=1, giant_count=None):
    """Tính SlotsPerEdge: bảng MyBot, Giant động, 0 tự suy từ Floor(number/nbSides)."""
    if count <= 0:
        return 0
    key = canonical(name)
    sides = max(1, sides)
    value = SLOTS.get(key, 0)
    if key in GIANT_KEYS:
        value = giant_slots(count if giant_count is None else giant_count, sides)
    if value == 0 or count < value:
        value = floor(count / sides)
    return max(1, min(count, value))


def ordered(cards):
    """Sắp thẻ theo listInfoDeploy (không theo thứ tự ô); chỉ giữ thẻ đang có."""
    def key(item):
        """Khóa sắp xếp: loại vai trò, thứ tự quân/tướng MyBot và ô gốc khi chưa rõ."""
        index, role, name = item[:3]
        rank = ROLE_RANK.get(role, 5)
        if role == "troops":
            key = canonical(name)
            order = TROOP_ORDER.index(key) if key in TROOP_ORDER else len(TROOP_ORDER)
        elif role == "heroes":
            order = HERO_ORDER.index(name) if name in HERO_ORDER else len(HERO_ORDER)
        else:
            order = 0
        return rank, order, index

    return sorted(cards, key=key)


def drop_sequence(points, count, reverse=False):
    """Phân phối đúng count tap lên các điểm như MyBot DropOnPixel: dồn theo từng điểm, dư rải đều.

    count >= số điểm: mỗi điểm nhận Floor(count/điểm), phần dư chọn theo bước offset của MyBot.
    count < số điểm: chọn các điểm rải đều theo bước số điểm/count; một quân ưu tiên điểm giữa.
    """
    if count <= 0 or not points:
        return ()
    pts = tuple(reversed(points)) if reverse else tuple(points)
    n = len(pts)
    if count == 1:
        return (pts[n // 2],)
    if count >= n:
        base, extra = divmod(count, n)
        extra_at = {min(n - 1, floor(k * n / extra + 0.5)) for k in range(extra)}
        return tuple(point for index, point in enumerate(pts)
                     for _ in range(base + (index in extra_at)))
    indices = [min(n - 1, floor(k * n / count + 0.5)) for k in range(count)]
    return tuple(pts[index] for index in indices)


def plan_wave(geometry, card, count, sides_mode="single", *, giant_count=None, avoid=()):
    """Lập wave từ hình học ONNX: chọn cạnh, SlotsPerEdge, điểm và hướng Event đảo ngược."""
    _, role, name = card
    if role != "troops" or count <= 0 or geometry is None:
        return None
    ranked = ranked_edges(geometry.sides, geometry.collectors)
    wanted = SIDE_MODES.get(sides_mode, 1)
    if wanted == 1:
        edges = [geometry.edge] if geometry.edge else ranked[:1]
    else:
        edges = ranked[:wanted]
    if not edges:
        return None
    slots = slots_per_edge(name, count, len(edges), giant_count)
    counts = [count // len(edges) + (1 if i < count % len(edges) else 0) for i in range(len(edges))]
    reverse = name.startswith("event_")
    points = []
    used_edges = []
    for edge, edge_count in zip(edges, counts):
        if edge_count <= 0:
            continue
        base = geometry.further.get(edge) if is_ranged(name) else None
        base = base or geometry.sides.get(edge) or ()
        if avoid:
            fresh = [p for p in base if p not in avoid]
            if fresh:
                base = fresh
        chosen = vector_points(base, EDGE_AXIS[edge], min(slots, edge_count))
        if not chosen:
            continue
        points.extend(drop_sequence(chosen, edge_count, reverse))
        used_edges.append(edge)
    if len(points) != count:
        return None
    direction = ("P5->P1" if reverse else "P1->P5") + "|" + ",".join(used_edges)
    return TroopPlan(tuple(card), tuple(used_edges), slots, tuple(points), direction)


def hero_anchor(geometry, plans):
    """Lưu tâm đội hình quân thường gần trung điểm để thả Hero/CC, kẹp trong vùng an toàn."""
    coords = [p for plan in plans for p in plan.points]
    if coords:
        mx, my = median(x for x, _ in coords), median(y for _, y in coords)
        point = min(coords, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
    elif geometry is not None and geometry.points:
        point = geometry.points[len(geometry.points) // 2]
    else:
        return None
    x, y = point
    return min(808, max(88, int(x))), min(555, max(162, int(y)))
