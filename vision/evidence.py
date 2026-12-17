"""Lưu ảnh bằng chứng theo yêu cầu; không chụp thêm frame hoặc tạo OCR riêng."""
import logging
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

import cv2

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
    screen._save_crop(path, crop)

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
    """Giữ ảnh chẩn đoán riêng trong thư mục tạm nếu đã bật debug ảnh."""
    if screen.evidence_dir is None:
        return
    path = Path(gettempdir()) / f"AutoClashBot-{reason}-{uuid4().hex[:12]}.png"
    if screen._save_crop(path, screen.bgr):
        log.info("Đã lưu ảnh màn thưởng: %s", path)

def save_army_sample(screen, i):
    """Lưu crop chân dung của ô còn hiện màu khi debug ảnh được bật."""
    if screen.evidence_dir is None or not screen.remaining(i):
        return
    x = CARD_X[i]
    folder = Path(gettempdir()) / "AutoClashBot-army-live"
    path = folder / f"slot_{i+1:02d}.png"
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
