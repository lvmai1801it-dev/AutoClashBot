"""Choose one map edge from points already validated by the ONNX mask."""
import logging
from math import hypot
from time import perf_counter

import cv2
import numpy as np

log = logging.getLogger("coc.SCREEN")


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


def inner_points(cls, points, cx, cy):
    safe = cv2.erode((cls == 1).astype(np.uint8), np.ones((29,29),np.uint8))
    out = []
    for x,y in points:
        # Project along each troop lane into the base, outside the HUD.
        for t in (.28,.34,.42,.50,.58,.66,.74):
            a,b = round(x+(cx-x)*t),round(y+(cy-y)*t)
            if 86 <= a < 811 and 160 <= b < 535 and safe[b,a]:
                if all((a-u)**2+(b-v)**2 >= 22**2 for u,v in out):
                    out.append((a,b))
    placed = []
    for _ in range(4):
        p = spread_spell_point(out, placed)
        if p is None or any(hypot(p[0]-x,p[1]-y)<55 for x,y in placed):
            break
        placed.append(p)
    if len(placed) == 4:
        return out
    # Stay in the approach lanes, but sample an interior band rather than only each centerline.
    lanes = np.zeros_like(safe)
    for x,y in points:
        a = tuple(round(v+(c-v)*.12) for v,c in ((x,cx),(y,cy)))
        b = tuple(round(v+(c-v)*.86) for v,c in ((x,cx),(y,cy)))
        cv2.line(lanes, a, b, 1, 115)
    return list(dict.fromkeys(out + [(x,y) for y in range(160,535,24) for x in range(86,811,24)
                                    if lanes[y,x] and safe[y,x]]))


def plan_deployment(zone, bgr, resource_hits):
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
    morphed = perf_counter()
    n,_labels,stats,centres = cv2.connectedComponentsWithStats((cls==1).astype(np.uint8))
    if n < 2:
        raise RuntimeError("Không tìm được vùng cấm thả.")
    cx,cy = centres[1+int(stats[1:,cv2.CC_STAT_AREA].argmax())]
    component = perf_counter()
    pts = []
    for a in np.linspace(0,2*np.pi,48,endpoint=False):
        dx,dy = np.cos(a),np.sin(a)
        crossed = False
        for d in range(0,710,5):
            x,y = round(cx+d*dx),round(cy+d*dy)
            if not (0 <= x < 860 and 0 <= y < 732):
                break
            crossed = crossed or cls[y,x] == 1
            if crossed and not bad[y,x]:
                if all((x-u)**2+(y-v)**2>18**2 for u,v in pts):
                    pts.append((x,y))
                break
    candidates = perf_counter()
    stores = resource_hits(cls, "collectors")
    matched = perf_counter()
    points = choose_side(pts, cx, cy, stores)
    sided = perf_counter()
    spells = inner_points(cls, points, cx, cy)
    done = perf_counter()
    times = (start, started, inferred, argmax, morphed, component, candidates, matched, sided, done)
    log.info("Planning ms prep=%.2f ONNX=%.2f argmax=%.2f mask=%.2f components=%.2f candidates=%.2f collectors=%.2f side=%.2f spell=%.2f total=%.2f",
             *((b-a)*1000 for a,b in zip(times,times[1:])), (done-start)*1000)
    log.info("Deployment collectors=%s troop_points=%s spell_points=%s",
             [(name,x,y) for _,x,y,name in stores], points, spells)
    return points, spells


def spread_spell_point(points, placed):
    """Use the most separated remaining safe point, including both ends of the lane."""
    if not placed:
        return max(points, key=lambda p: max(hypot(p[0]-x,p[1]-y) for x,y in points), default=None)
    return max((p for p in points if p not in placed),
               key=lambda p: min(hypot(p[0]-x,p[1]-y) for x,y in placed), default=None)
