"""Từ mask ONNX, dựng vùng hợp lệ/cấm, bốn cạnh TL/TR/BR/BL, điểm xa và điểm phép trên bản đồ."""
from dataclasses import dataclass
import logging
from itertools import combinations
from math import dist, floor, hypot
from time import perf_counter

import cv2
import numpy as np

from vision.geometry import EDGE_AXIS, choose_edge, find_closer, segment_sides

log = logging.getLogger("coc.SCREEN")
FIELD = (0, 105, 860, 542)


@dataclass
class FieldGeometry:
    """Dữ liệu hình học ONNX của một trận: mask, bốn cạnh, cạnh đã chọn và điểm phép."""
    valid: np.ndarray
    forbidden: np.ndarray
    center: tuple[int, int]
    sides: dict
    further: dict
    edge: str | None
    points: list
    collectors: list
    near_points: list
    spell_points: list
    rage_points: list
    timings: dict


def choose_side(points, cx, cy, collectors):
    """Chia các điểm quanh tâm theo phía; chọn nhóm gần kho và lấy mẫu phủ đều mép."""
    sides = {}
    for x, y in points:
        sides.setdefault((x >= cx, y >= cy), []).append((x, y))
    candidates = [side for side in sides.values() if len(side) >= 3]
    if not candidates:
        return []

    def score(side):
        """Chấm điểm phía theo khoảng cách tới kho, trọng số mẫu và số điểm khả dụng."""
        near = sum(
            (1-confidence) * max(0, 1-min(hypot(x-u, y-v) for x, y in side)/185)
            for confidence, u, v, _ in collectors
        )
        return near, len(side)

    side = sorted(max(candidates, key=score))
    return side


def inner_points(safe, points, cx, cy):
    """Lấy ứng viên phép bên trong vùng an toàn, dọc theo hướng thả và ngoài phần HUD."""
    out = []
    for x,y in points:
        # Project along each troop lane into the base, outside the HUD.
        for t in (.28,.34,.42,.50,.58,.66,.74):
            a,b = round(x+(cx-x)*t),round(y+(cy-y)*t)
            if 86 <= a < 811 and 160 <= b < 535 and safe[b,a]:
                if all((a-u)**2+(b-v)**2 >= 22**2 for u,v in out):
                    out.append((a,b))
    # Stay in the approach lanes, but sample an interior band rather than only each centerline.
    lanes = np.zeros_like(safe)
    for x,y in points:
        a = tuple(round(v+(c-v)*.12) for v,c in ((x,cx),(y,cy)))
        b = tuple(round(v+(c-v)*.86) for v,c in ((x,cx),(y,cy)))
        cv2.line(lanes, a, b, 1, 115)
    return list(dict.fromkeys(out + [(x,y) for y in range(160,535,24) for x in range(86,811,24)
                                    if lanes[y,x] and safe[y,x]]))


def rage_line(safe, troop_points, cx, cy):
    """Tạo hàng điểm Rage song song với mép thả và dịch vào trong vùng làng đã xác minh."""
    if len(troop_points) < 2:
        return []
    start, end = max(combinations(troop_points, 2), key=lambda pair: dist(*pair))
    dx, dy = end[0]-start[0], end[1]-start[1]
    steps = max(1, round(dist(start,end) / 18))
    mid_x, mid_y = (start[0]+end[0])/2, (start[1]+end[1])/2
    inward_x, inward_y = cx-mid_x, cy-mid_y
    best = []
    for depth in (.24, .40, .56, .72, .88):
        row = []
        for i in range(-1, steps+2):
            x = round(start[0] + dx*i/steps + inward_x*depth)
            y = round(start[1] + dy*i/steps + inward_y*depth)
            if 86 <= x < 811 and 160 <= y < 535 and safe[y,x]:
                row.append((x,y))
        if len(row) > len(best):
            best = row
    return best


def _boundary_points(valid, base):
    """Sinh thêm điểm sát đường biên vùng thả ONNX khi 48 tia quá thưa cho SlotsPerEdge."""
    # valid cách base 14px (dilate 29); dải 39px chồng lên mép ngoài của vùng thả quanh làng.
    adjacent = cv2.dilate(base.astype(np.uint8), np.ones((39, 39), np.uint8)) > 0
    edge_mask = valid & adjacent
    edge_mask[:162, :] = False
    edge_mask[533:, :] = False
    edge_mask[:, :88] = False
    edge_mask[:, 808:] = False
    ys, xs = np.nonzero(edge_mask)
    points, cells = [], set()
    for x, y in zip(xs.tolist(), ys.tolist()):
        cell = (x // 12, y // 12)
        if cell in cells:
            continue
        cells.add(cell)
        points.append((x, y))
    return points


def _further_points(sides, valid, cx, cy, offset=26):
    """Dời điểm biên ra xa làng một đoạn ngắn nhưng chỉ giữ tọa độ mask ONNX cho phép."""
    out = {}
    h, w = valid.shape
    for edge, points in sides.items():
        moved = []
        for x, y in points:
            dx, dy = x - cx, y - cy
            length = hypot(dx, dy) or 1.
            ux, uy = round(x + dx / length * offset), round(y + dy / length * offset)
            if 88 <= ux < 808 and 162 <= uy < 533 and valid[uy, ux]:
                moved.append((ux, uy))
            elif 0 <= x < w and 0 <= y < h:
                moved.append((x, y))
        out[edge] = sorted(set(moved), key=lambda p: (p[EDGE_AXIS[edge]], p[1 - EDGE_AXIS[edge]]))
    return out


def analyze(zone, bgr, resource_hits):
    """Chạy ONNX một lần cho frame trận: mask hợp lệ/cấm, bốn cạnh, điểm xa, phép và Rage."""
    start = perf_counter()
    image = bgr[:,:,::-1].astype(np.float32) / 255
    mean = np.array([.485,.456,.406], np.float32)
    std = np.array([.229,.224,.225], np.float32)
    tensor = np.zeros((1,3,736,864), np.float32)
    tensor[0,:,:732,:860] = ((image-mean)/std).transpose(2,0,1)
    started = perf_counter()
    score = zone.run(None,{zone.get_inputs()[0].name:tensor})[0]
    if score.shape != (1,3,736,864) or not np.isfinite(score).all():
        raise RuntimeError("Model vùng thả trả dữ liệu không hợp lệ.")
    inferred = perf_counter()
    cls = score[0].argmax(0)[:732,:860]
    argmax = perf_counter()
    if (cls==1).sum() < 6000 or (cls==2).sum() < 3000:
        raise RuntimeError("Không xác minh được làng và UI trong model vùng thả.")
    bad = cv2.dilate((cls!=0).astype(np.uint8), np.ones((29,29),np.uint8))
    # Chỉ bản đồ, ngoài HUD, thanh quân, timer và các nút góc; không dùng điểm cố định nếu model loại.
    bad[:160,:] = 1
    bad[535:,:] = 1
    bad[:,:86] = 1
    bad[:,811:] = 1
    valid = bad == 0
    morphed = perf_counter()
    n,_labels,stats,centres = cv2.connectedComponentsWithStats((cls==1).astype(np.uint8))
    if n < 2:
        raise RuntimeError("Không tìm được vùng cấm thả.")
    cx,cy = centres[1+int(stats[1:,cv2.CC_STAT_AREA].argmax())]
    cx, cy = int(round(cx)), int(round(cy))
    component = perf_counter()
    rays, raw_cells = [], set()
    for a in np.linspace(0,2*np.pi,48,endpoint=False):
        dx,dy = np.cos(a),np.sin(a)
        crossed = False
        for d in range(0,710,5):
            x,y = round(cx+d*dx),round(cy+d*dy)
            if not (0 <= x < 860 and 0 <= y < 732):
                break
            crossed = crossed or cls[y,x] == 1
            if crossed and not bad[y,x]:
                cell = (x // 18, y // 18)
                if cell not in raw_cells:
                    raw_cells.add(cell)
                    rays.append((x, y))
                break
    boundary = _boundary_points(valid, cls == 1)
    points_all = rays + boundary
    sides = segment_sides(points_all, cx, cy)
    candidates = perf_counter()
    stores = resource_hits(cls)
    matched = perf_counter()
    edge = choose_edge(sides, stores)
    points = sides[edge] if edge else []
    further = _further_points(sides, valid, cx, cy)
    safe = cv2.erode((cls == 1).astype(np.uint8), np.ones((29,29),np.uint8))
    spells = inner_points(safe, points, cx, cy)
    rage = rage_line(safe, points, cx, cy)
    near = []
    for _, u, v, _ in stores:
        pick = find_closer(points, (u, v), 1)
        if pick and pick[0] not in near:
            near.append(pick[0])
    done = perf_counter()
    times = (start, started, inferred, argmax, morphed, component, candidates, matched, done)
    timings = {
        "prep": times[1]-times[0], "onnx": times[2]-times[1], "argmax": times[3]-times[2],
        "mask": times[4]-times[3], "components": times[5]-times[4],
        "candidates": times[6]-times[5], "collectors": times[7]-times[6], "spell": times[8]-times[7],
        "total": done-start,
    }
    log.info("Planning ms prep=%.2f ONNX=%.2f argmax=%.2f mask=%.2f components=%.2f candidates=%.2f collectors=%.2f spell=%.2f total=%.2f",
             *((b-a)*1000 for a,b in zip(times,times[1:])), (done-start)*1000)
    log.info("Deployment edge=%s edges=%s collectors=%s troop_points=%s spell_points=%d rage_points=%d",
             edge, {k: len(v) for k, v in sides.items()},
             [(name,x,y) for _,x,y,name in stores], points[:12], len(spells), len(rage))
    return FieldGeometry(valid=valid, forbidden=~valid, center=(cx, cy), sides=sides,
                         further=further, edge=edge, points=points, collectors=stores,
                         near_points=near, spell_points=spells, rage_points=rage, timings=timings)


def plan_deployment(zone, bgr, resource_hits):
    """Chạy ONNX trên frame BGR, kiểm mask rồi trả các điểm quân, phép và Rage."""
    geo = analyze(zone, bgr, resource_hits)
    return geo.points, geo.spell_points, geo.rage_points


def spread_spell_point(points, placed):
    """Chọn điểm phép chưa dùng cách xa nhất các điểm đã thả để tránh dồn cùng chỗ."""
    if not placed:
        return max(points, key=lambda p: max(hypot(p[0]-x,p[1]-y) for x,y in points), default=None)
    return max((p for p in points if p not in placed),
               key=lambda p: min(hypot(p[0]-x,p[1]-y) for x,y in placed), default=None)


def resource_hits(screen, cls):
    """Tìm cụm máy khai thác bằng mẫu có mask, lọc theo vùng làng và loại điểm cô lập."""
    roi=cv2.resize(screen.bgr,(430,366),interpolation=cv2.INTER_AREA)[72:268,42:406]
    centers=[]
    for name,patch,mask in screen.collector_patterns:
        h,w=patch.shape[:2]
        costs=cv2.matchTemplate(roi,patch,cv2.TM_SQDIFF_NORMED,mask=mask)
        costs[~np.isfinite(costs)]=4
        for _ in range(3):
            score,_,(x,y),_=cv2.minMaxLoc(costs)
            if score > .090:
                break
            px,py=round((42+x+w/2)*2),round((72+y+h/2)*2)
            costs[max(0,y-10):y+11,max(0,x-10):x+11]=4
            if (cls[py-8:py+9,px-8:px+9]==1).mean()> .61:
                centers.append((score,px,py,name))
    kept=[]
    for item in sorted(centers):
        _,x,y,_=item
        if all((x-u)**2+(y-v)**2>26**2 for _,u,v,_ in kept):
            kept.append(item)
    # Một match cô lập không đủ tin cậy để đổi hướng toàn bộ quân.
    return [a for a in kept if any(25**2<(a[1]-b[1])**2+(a[2]-b[2])**2<180**2 for b in kept)]

def drop_points(screen):
    """Dùng frame và ONNX để dựng hình học thả quân, giữ điểm phép thường và Rage."""
    if screen.zone is None:
        raise RuntimeError("Thiếu deploy_zone.onnx; không suy đoán tọa độ thả quân.")
    screen.geometry = analyze(screen.zone, screen.bgr, screen.resource_hits)
    screen.spell_points = screen.geometry.spell_points
    screen.rage_points = screen.geometry.rage_points
    return screen.geometry.points
