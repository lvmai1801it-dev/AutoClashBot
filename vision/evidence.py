"""Lưu ảnh bằng chứng theo yêu cầu; không chụp thêm frame hoặc tạo OCR riêng."""
import logging
from uuid import uuid4

import cv2
import numpy as np

from system.config import LOG_DIR
from vision.army import CARD_X
from vision.resources import HOME_RESOURCE_ROIS, STORAGE_ROWS

log = logging.getLogger("coc.SCREEN")


def evidence(screen, battle, name, box, *, points=(), labels=()):
    """Lưu crop bằng chứng khi bật debug; chỉ sao chép ảnh nếu cần vẽ điểm hoặc nhãn."""
    if screen.evidence_dir is None:
        return
    path = screen.evidence_dir / f"battle_{battle:02d}" / f"{name}.png"
    x1,y1,x2,y2 = box
    crop = screen.bgr[y1:y2,x1:x2].copy() if points or labels else screen.bgr[y1:y2,x1:x2]
    try:
        for number,(x,y) in enumerate(points,1):
            pt = int(x)-x1, int(y)-y1
            cv2.circle(crop, pt, 9, (0, 255, 255), 2)
            cv2.putText(crop, str(number), (pt[0]+9,pt[1]), 0, .5, (0,255,255), 1)
        for slot,name in labels:
            cv2.putText(crop, name[:13], (max(0,CARD_X[slot]-36),92), 0, .34, (0,255,255), 1)
    except cv2.error as error:
        log.warning("Debug image annotation unavailable: %s", error)
        return
    if screen._save_crop(path, crop):
        screen.evidence_images = getattr(screen, "evidence_images", 0) + 1

FIELD = (0, 105, 860, 542)
EDGE_COLORS = {"TL": (0, 220, 255), "TR": (255, 200, 0), "BR": (0, 180, 80), "BL": (220, 80, 220)}


def mask_evidence(screen, battle, geo):
    """Lưu 02_onnx_mask.png: tô vùng cấm đỏ, vùng thả được xanh lá từ mask ONNX."""
    if screen.evidence_dir is None:
        return
    try:
        tint = screen.bgr.copy()
        tint[geo.forbidden] = (40, 40, 180)
        tint[geo.valid] = (60, 170, 60)
        image = cv2.addWeighted(screen.bgr, .55, tint, .45, 0)
        x1, y1, x2, y2 = FIELD
        path = screen.evidence_dir / f"battle_{battle:02d}" / "02_onnx_mask.png"
        if screen._save_crop(path, image[y1:y2, x1:x2]):
            screen.evidence_images = getattr(screen, "evidence_images", 0) + 1
    except (cv2.error, OSError) as error:
        log.warning("Debug mask image unavailable: %s", error)


def map_evidence(screen, battle, name, *, sides=None, selected=None, boundary=None,
                 marks=(), arrows=(), texts=()):
    """Lưu ảnh bản đồ có biên ONNX, cạnh thả, mũi tên hướng và chú giải trạng thái."""
    if screen.evidence_dir is None:
        return
    x1, y1, x2, y2 = FIELD
    crop = screen.bgr[y1:y2, x1:x2].copy()
    try:
        if boundary is not None:
            mask = (boundary[y1:y2, x1:x2].astype(np.uint8)) * 255
            contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(crop, contours, -1, (0, 255, 0), 1)
        if sides:
            for edge, points in sides.items():
                for x, y in points:
                    cv2.circle(crop, (int(x) - x1, int(y) - y1), 2, EDGE_COLORS.get(edge, (200, 200, 200)), -1)
        if selected:
            edge, points = selected
            pts = [(int(x) - x1, int(y) - y1) for x, y in points]
            if len(pts) > 1:
                cv2.polylines(crop, [np.array(pts, "int32")], False,
                              EDGE_COLORS.get(edge, (255, 255, 255)), 2)
            step = 1 if len(pts) <= 24 else max(1, len(pts) // 12)
            for number, pt in enumerate(pts, 1):
                cv2.circle(crop, pt, 3 if len(pts) > 24 else 5,
                           EDGE_COLORS.get(edge, (255, 255, 255)), 1 if len(pts) > 24 else 2)
                if number % step == 0 or number in (1, len(pts)):
                    cv2.putText(crop, str(number), (pt[0] + 5, pt[1] - 4), 0, .35, (255, 255, 255), 1)
        stacked = {}
        for x, y, color, label in marks:
            pt = int(x) - x1, int(y) - y1
            key = (pt[0] // 8, pt[1] // 8)
            row = stacked.get(key, 0)
            stacked[key] = row + 1
            cv2.circle(crop, pt, 6, color, 2)
            if label:
                cv2.putText(crop, str(label)[:24], (pt[0] + 7, pt[1] + 3 + row * 11), 0, .33, color, 1)
        for xa, ya, xb, yb, color, label in arrows:
            a, b = (int(xa) - x1, int(ya) - y1), (int(xb) - x1, int(yb) - y1)
            cv2.arrowedLine(crop, a, b, color, 1, tipLength=.18)
            if label:
                cv2.putText(crop, str(label)[:18], b, 0, .33, color, 1)
        y = 12
        for text, color in texts:
            cv2.putText(crop, str(text)[:120], (6, y), 0, .38, color, 1)
            y += 13
        path = screen.evidence_dir / f"battle_{battle:02d}" / f"{name}.png"
        if screen._save_crop(path, crop):
            screen.evidence_images = getattr(screen, "evidence_images", 0) + 1
    except cv2.error as error:
        log.warning("Debug map annotation unavailable: %s", error)


STATUS_COLORS = {
    "planned": (0, 220, 255), "sent": (255, 180, 0), "verified": (60, 220, 60),
    "partial": (0, 140, 255), "failed": (0, 0, 230), "uncertain": (220, 80, 220),
}


def plan_layers(entries, waves=(), heroes=(), spells=(), rage=()):
    """Dựng lớp chú giải kế hoạch: điểm theo trạng thái, mũi tên hướng và vị trí tướng/phép."""
    marks, arrows, texts = [], [], []
    for number, entry in enumerate(entries, 1):
        status = entry.get("status", "planned")
        color = STATUS_COLORS.get(status, (255, 255, 255))
        x, y = entry["point"]
        label = f"{number} {entry.get('kind', '')[:4]} {entry.get('name', '')[:10]} {status}"
        marks.append((x, y, color, label))
    for wave in waves:
        points = wave.get("points") or ()
        if len(points) < 2:
            continue
        start = points[0]
        end = points[-1] if points[-1] != start else points[1]
        color = STATUS_COLORS.get(wave.get("status", "planned"), (255, 255, 255))
        arrows.append((*start, *end, color, f"{wave.get('name', '')[:10]} {wave.get('direction', '')}"))
    for x, y, name in heroes:
        marks.append((x, y, (255, 0, 255), f"Hero {name[:12]}"))
    for x, y, name in spells:
        marks.append((x, y, (0, 255, 255), f"Spell {name[:12]}"))
    for x, y in rage:
        marks.append((x, y, (0, 128, 255), "Rage"))
    for wave in waves[:6]:
        texts.append((f"#{wave.get('order', '')} {wave.get('name', '')[:12]} x{wave.get('count', 0)} "
                      f"slots={wave.get('slots', 0)} {wave.get('direction', '')}", (255, 255, 255)))
    texts.append((f"points={len(entries)} waves={len(waves)} heroes={len(heroes)} "
                  f"spells={len(spells)} rage={len(rage)}", (230, 230, 230)))
    return marks, arrows, texts


def _save_crop(path, image):
    """Mã hóa crop thành PNG; trả False và ghi cảnh báo nếu không lưu được."""
    try:
        if path.resolve().is_relative_to(LOG_DIR.resolve()):
            raise OSError("logs chỉ dành cho log chữ, không lưu PNG")
        path.parent.mkdir(parents=True, exist_ok=True)
        ok, png = cv2.imencode(".png", image)
        if not ok:
            raise OSError("PNG encoding failed")
        path.write_bytes(png.tobytes())
    except (OSError, RuntimeError, cv2.error) as error:
        log.warning("Debug image unavailable: %s", error)
        return False
    return True

def save_reward_stall(screen, reason="reward-stall"):
    """Giữ ảnh chẩn đoán riêng trong đúng thư mục phiên nếu đã bật debug ảnh."""
    if screen.evidence_dir is None:
        return
    path = screen.evidence_dir / "diagnostics" / f"{reason}-{uuid4().hex[:12]}.png"
    if screen._save_crop(path, screen.bgr):
        log.info("Đã lưu ảnh màn thưởng: %s", path)

def save_army_sample(screen, i):
    """Lưu crop chân dung của ô còn hiện màu khi debug ảnh được bật."""
    if screen.evidence_dir is None or not screen.remaining(i):
        return
    x = CARD_X[i]
    folder = screen.evidence_dir / "diagnostics"
    path = folder / f"slot_{i+1:02d}-{uuid4().hex[:12]}.png"
    if screen._save_crop(path, screen.bgr[653:702,x-31:x+31]):
        log.info("Saved live portrait crop: %s",path.name)

def resource_evidence(screen, frame_id, values, name=None):
    """Lưu crop HUD và ROI khi DebugLogImg bật, không ghi ảnh toàn làng hay Gems."""
    if screen.evidence_dir is None:
        return
    path = screen.evidence_dir / f"storage_{frame_id}"
    if name:
        y,left,right = STORAGE_ROWS[name]
        screen._save_crop(path / f"{name}_capacity.png", screen.bgr[y+12:y+39,left-36:right+4])
        return
    x0,y0,x1,y1 = 575,12,849,118
    hud = screen.bgr[y0:y1,x0:x1]
    screen._save_crop(path / "home_resources.png", hud)
    overlay = hud.copy()
    for key,(a,b,c,d) in HOME_RESOURCE_ROIS.items():
        screen._save_crop(path / f"{key}_roi.png", screen.bgr[b:d,a:c])
        cv2.rectangle(overlay,(a-x0,b-y0),(c-x0-1,d-y0-1),(0,255,255),1)
        label = f"{key}: {values[key]}" if values[key] is not None else f"{key}: N/A"
        cv2.putText(overlay,label,(2,b-y0+15),0,.36,(255,255,255),1,cv2.LINE_AA)
    screen._save_crop(path / "home_resources_debug.png", overlay)

def scout_evidence(screen, number, loot, duration):
    """Ghi frame quyết định đã che HUD danh tính, cùng ảnh loot và các ROI số."""
    if screen.evidence_dir is None:
        return
    # Dòng cuối dừng ở y149, trước tên/cúp. Vùng x200 không chứa tên người chơi.
    path = screen.evidence_dir / f"opponent_{number:02d}"
    crop = screen.bgr[48:149,14:200]
    game = screen.bgr.copy()
    game[:48, :] = 0
    game[149:258, :530] = 0  # Tên, clan và định danh HUD đối thủ.
    game[:155, 650:] = 0  # Không lưu HUD tài khoản nếu có.
    screen._save_crop(path/"decision.png", game)
    screen._save_crop(path/"resources.png", crop)
    canvas = cv2.copyMakeBorder(crop,0,18,0,160,cv2.BORDER_CONSTANT)
    for name,((x,y,r,b),_) in screen.enemy_loot_rois().items():
        if r>x:
            screen._save_crop(path/f"{name}_roi.png", screen.bgr[y:b,x:r])
            cv2.rectangle(canvas,(x-14,y-48),(r-15,b-49),(0,230,240),1)
        cv2.putText(canvas,f"{name}: {loot[name]}",(191,y-31),0,.45,(255,255,255),1)
    cv2.putText(canvas,f"OCR {duration:.1f} ms",(191,112),0,.4,(230,230,230),1)
    screen._save_crop(path/"resources_debug.png", canvas)
