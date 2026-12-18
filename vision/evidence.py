"""Lưu ảnh bằng chứng theo yêu cầu; không chụp thêm frame hoặc tạo OCR riêng."""
import logging
from uuid import uuid4

import cv2
import numpy as np

from system.config import LOG_DIR
from vision.army import CARD_X
from vision.resources import HOME_RESOURCE_ROIS, STORAGE_ROWS

log = logging.getLogger("coc.SCREEN")
FIELD = (0, 105, 860, 542)
EDGE_COLORS = {"TL": (0, 220, 255), "TR": (255, 200, 0), "BR": (0, 180, 80), "BL": (220, 80, 220)}
STATUS_COLORS = {
    "planned": (0, 220, 255), "sent": (255, 180, 0), "verified": (60, 220, 60),
    "partial": (0, 140, 255), "failed": (0, 0, 230), "uncertain": (220, 80, 220),
}


def _unique_path(screen, battle, name):
    """Trả đường dẫn chưa tồn tại để ảnh sau không ghi đè ảnh trước."""
    folder = screen.evidence_dir / f"battle_{battle:02d}"
    path = folder / f"{name}.png"
    if not path.exists():
        return path
    index = 2
    while (candidate := folder / f"{name}_{index:02d}.png").exists():
        index += 1
    return candidate


def evidence(screen, battle, name, box, *, points=(), labels=()):
    """Lưu crop bằng chứng khi bật debug; chỉ sao chép ảnh nếu cần vẽ điểm hoặc nhãn."""
    if screen.evidence_dir is None:
        return
    x1, y1, x2, y2 = box
    crop = screen.bgr[y1:y2, x1:x2].copy() if points or labels else screen.bgr[y1:y2, x1:x2]
    try:
        for number, (x, y) in enumerate(points, 1):
            pt = int(x) - x1, int(y) - y1
            cv2.circle(crop, pt, 9, (0, 255, 255), 2)
            cv2.putText(crop, str(number), (pt[0] + 9, pt[1]), 0, .5, (0, 255, 255), 1)
        for slot, label in labels:
            cv2.putText(crop, label[:13], (max(0, CARD_X[slot] - 36), 92), 0, .34, (0, 255, 255), 1)
    except cv2.error as error:
        log.warning("Debug image annotation unavailable: %s", error)
        return
    if screen._save_crop(_unique_path(screen, battle, name), crop):
        screen.evidence_images = getattr(screen, "evidence_images", 0) + 1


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
        if screen._save_crop(_unique_path(screen, battle, "02_onnx_mask"), image[y1:y2, x1:x2]):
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
        if screen._save_crop(_unique_path(screen, battle, name), crop):
            screen.evidence_images = getattr(screen, "evidence_images", 0) + 1
    except cv2.error as error:
        log.warning("Debug map annotation unavailable: %s", error)


def field_evidence(screen, battle, geo, saved):
    """Lưu 01_map, 02_onnx_mask, 03_all_edges, 04_selected_edge đúng một lần cho trận."""
    if screen.evidence_dir is None or geo is None or not hasattr(geo, "sides") or "01_map" in saved:
        return
    saved.add("01_map")
    map_evidence(screen, battle, "01_map", sides=geo.sides, boundary=geo.valid,
                 texts=[(f"center={geo.center} edge={geo.edge} valid={len(geo.points)}", (255, 255, 255))])
    mask_evidence(screen, battle, geo)
    map_evidence(screen, battle, "03_all_edges", sides=geo.sides,
                 texts=[(" ".join(f"{k}={len(v)}" for k, v in geo.sides.items()), (255, 255, 255))])
    selected = (geo.edge, geo.sides.get(geo.edge, ())) if geo.edge else None
    map_evidence(screen, battle, "04_selected_edge",
                 sides={geo.edge: geo.sides.get(geo.edge, ())} if geo.edge else None,
                 selected=selected,
                 texts=[(f"selected={geo.edge} points={len(geo.sides.get(geo.edge, ()))}", (255, 255, 255))])


def plan_layers(entries, waves=(), heroes=(), spells=(), rage=()):
    """Dựng lớp chú giải kế hoạch: gộp số quân tại từng điểm, trạng thái nhóm và vị trí đặc biệt."""
    marks, arrows, texts = [], [], []
    grouped, order_infos = {}, []
    for entry in entries:
        key = (entry.get("slot"), entry.get("role"), entry.get("name"), tuple(entry.get("point", ())))
        if key not in grouped:
            grouped[key] = {"count": 0, "statuses": [], "kind": entry.get("kind", "")}
            order_infos.append(key)
        grouped[key]["count"] += 1
        grouped[key]["statuses"].append(entry.get("status", "planned"))
    per_card = {}
    for key in order_infos:
        slot, role, name, (x, y) = key
        info = grouped[key]
        statuses = info["statuses"]
        if all(s == "failed" for s in statuses):
            status = "failed"
        elif any(s == "uncertain" for s in statuses):
            status = "uncertain"
        elif all(s in ("sent", "verified", "partial") for s in statuses):
            status = "sent"
        else:
            status = statuses[0]
        number = per_card.get((slot, role, name), 0) + 1
        per_card[(slot, role, name)] = number
        color = STATUS_COLORS.get(status, (255, 255, 255))
        marks.append((x, y, color,
                      f"{number} x{info['count']} {name[:10]} {status.upper()}"))
    for wave in waves:
        points = tuple(dict.fromkeys(wave.get("points") or ()))
        if len(points) >= 2:
            color = STATUS_COLORS.get(wave.get("status", "planned"), (255, 255, 255))
            arrows.append((*points[0], *points[-1], color,
                           f"{wave.get('name', '')[:10]} {wave.get('direction', '')} "
                           f"{str(wave.get('status', 'planned')).upper()}"))
    for x, y, name in heroes:
        marks.append((x, y, (255, 0, 255), f"Hero {name[:12]}"))
    for x, y, name in spells:
        marks.append((x, y, (0, 255, 255), f"Spell {name[:12]}"))
    for x, y in rage:
        marks.append((x, y, (0, 128, 255), "Rage"))
    for wave in waves[:6]:
        texts.append((f"#{wave.get('order', '')} {wave.get('name', '')[:12]} x{wave.get('count', 0)} "
                      f"slots={wave.get('slots', 0)} {wave.get('direction', '')} "
                      f"{str(wave.get('status', 'planned')).upper()}", (255, 255, 255)))
    texts.append((f"points={len(entries)} groups={len(order_infos)} planners={len(waves)} "
                  f"heroes={len(heroes)} spells={len(spells)} rage={len(rage)}", (230, 230, 230)))
    return marks, arrows, texts


def plan_evidence(screen, battle, name, entries, waves, heroes, spells, rage):
    """Lưu ảnh kế hoạch/tiến độ thả quân kèm biên vùng cấm, cạnh chọn và vị trí đặc biệt."""
    if screen.evidence_dir is None:
        return
    geo = getattr(screen, "geometry", None)
    sides = geo.sides if geo is not None and hasattr(geo, "sides") else None
    boundary = geo.valid if geo is not None and hasattr(geo, "valid") else None
    selected = (geo.edge, geo.sides.get(geo.edge, ())) if geo is not None and geo.edge else None
    marks, arrows, texts = plan_layers(entries, waves, heroes, spells, rage)
    map_evidence(screen, battle, name, sides=sides, selected=selected, boundary=boundary,
                 marks=marks, arrows=arrows, texts=texts)


def positions_evidence(screen, battle, kind, heroes, spells, rage):
    """Lưu 08_hero_positions hoặc 09_spell_positions từ các lần thả đã xác minh."""
    if screen.evidence_dir is None:
        return
    geo = getattr(screen, "geometry", None)
    marks = []
    if kind == "hero":
        for x, y, unit in heroes:
            marks.append((x, y, (255, 0, 255), f"Hero/CC {unit[:12]}"))
        name, detail = "08_hero_positions", ", ".join(unit for _, _, unit in heroes)
    else:
        for x, y, unit in spells:
            marks.append((x, y, (0, 255, 255), f"Spell {unit[:12]}"))
        for x, y in rage:
            marks.append((x, y, (0, 128, 255), "Rage cast"))
        name = "09_spell_positions"
        detail = ", ".join(unit for _, unit in spells)
        if rage:
            detail = f"{detail} | rage={len(rage)}"
    map_evidence(screen, battle, name, sides=geo.sides if geo else None, marks=marks,
                 texts=[(f"{kind}s={len(heroes) if kind == 'hero' else len(spells)} "
                         f"rage={len(rage)}", (255, 255, 255)), (detail[:110], (255, 255, 255))])


def ocr_failure_evidence(screen, battle, slot, name, stage, before_bar=None):
    """Lưu đủ ảnh trước/sau batch, chân dung, ROI số lượng, viền chọn và kết quả từng profile OCR."""
    if screen.evidence_dir is None or screen.bgr is None:
        return
    x = CARD_X[slot]
    selected, roi, positive_roi = screen.quantity_roi(slot)
    box = positive_roi or roi
    profiles = {p: screen.ocr_text(box, p) for p in
                ("coc-t-b", "coc-t-s", "coc-troopcount", "coc-ms", "coc-autoclash-empty")}
    folder = screen.evidence_dir / f"battle_{battle:02d}" / "diagnostics"
    prefix = f"{name}_{stage}"
    index = 2
    while (folder / f"{prefix}_08_ocr_profiles.txt").exists():
        prefix = f"{name}_{stage}_{index:02d}"
        index += 1
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if before_bar is not None:
            screen._save_crop(folder / f"{prefix}_01_before_batch.png", before_bar)
        screen._save_crop(folder / f"{prefix}_02_after_batch.png", screen.bgr[619:727].copy())
        screen._save_crop(folder / f"{prefix}_03_portrait.png", screen.bgr[645:716, x - 36:min(860, x + 36)].copy())
        screen._save_crop(folder / f"{prefix}_04_quantity_roi.png",
                          screen.bgr[roi[1]:roi[3], roi[0]:roi[2]].copy())
        if positive_roi:
            screen._save_crop(folder / f"{prefix}_05_positive_roi.png",
                              screen.bgr[positive_roi[1]:positive_roi[3],
                                         positive_roi[0]:positive_roi[2]].copy())
        screen._save_crop(folder / f"{prefix}_06_selected_border.png",
                          screen.bgr[630:716, max(0, x - 50):min(860, x + 50)].copy())
        screen._save_crop(folder / f"{prefix}_07_final_scan_frame.png", screen.bgr.copy())
        lines = [
            f"slot={slot + 1} unit={name} stage={stage}",
            f"selected={bool(selected)} remaining={bool(screen.remaining(slot))} "
            f"roi={roi} positive_roi={positive_roi}",
            *[f"{profile}={value!r}" for profile, value in profiles.items()],
        ]
        (folder / f"{prefix}_08_ocr_profiles.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except (OSError, cv2.error, RuntimeError) as error:
        log.warning("Debug OCR evidence unavailable: %s", error)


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
    path = folder / f"slot_{i + 1:02d}-{uuid4().hex[:12]}.png"
    if screen._save_crop(path, screen.bgr[653:702, x - 31:x + 31]):
        log.info("Saved live portrait crop: %s", path.name)


def resource_evidence(screen, frame_id, values, name=None):
    """Lưu crop HUD và ROI khi DebugLogImg bật, không ghi ảnh toàn làng hay Gems."""
    if screen.evidence_dir is None:
        return
    path = screen.evidence_dir / f"storage_{frame_id}"
    if name:
        y, left, right = STORAGE_ROWS[name]
        screen._save_crop(path / f"{name}_capacity.png", screen.bgr[y + 12:y + 39, left - 36:right + 4])
        return
    x0, y0, x1, y1 = 575, 12, 849, 118
    hud = screen.bgr[y0:y1, x0:x1]
    screen._save_crop(path / "home_resources.png", hud)
    overlay = hud.copy()
    for key, (a, b, c, d) in HOME_RESOURCE_ROIS.items():
        screen._save_crop(path / f"{key}_roi.png", screen.bgr[b:d, a:c])
        cv2.rectangle(overlay, (a - x0, b - y0), (c - x0 - 1, d - y0 - 1), (0, 255, 255), 1)
        label = f"{key}: {values[key]}" if values[key] is not None else f"{key}: N/A"
        cv2.putText(overlay, label, (2, b - y0 + 15), 0, .36, (255, 255, 255), 1, cv2.LINE_AA)
    screen._save_crop(path / "home_resources_debug.png", overlay)


def scout_evidence(screen, number, loot, duration):
    """Ghi frame quyết định đã che HUD danh tính, cùng ảnh loot và các ROI số."""
    if screen.evidence_dir is None:
        return
    path = screen.evidence_dir / f"opponent_{number:02d}"
    crop = screen.bgr[48:149, 14:200]
    game = screen.bgr.copy()
    game[:48, :] = 0
    game[149:258, :530] = 0
    game[:155, 650:] = 0
    screen._save_crop(path / "decision.png", game)
    screen._save_crop(path / "resources.png", crop)
    canvas = cv2.copyMakeBorder(crop, 0, 18, 0, 160, cv2.BORDER_CONSTANT)
    for name, ((x, y, r, b), _) in screen.enemy_loot_rois().items():
        if r > x:
            screen._save_crop(path / f"{name}_roi.png", screen.bgr[y:b, x:r])
            cv2.rectangle(canvas, (x - 14, y - 48), (r - 15, b - 49), (0, 230, 240), 1)
        cv2.putText(canvas, f"{name}: {loot[name]}", (191, y - 31), 0, .45, (255, 255, 255), 1)
    cv2.putText(canvas, f"OCR {duration:.1f} ms", (191, 112), 0, .4, (230, 230, 230), 1)
    screen._save_crop(path / "resources_debug.png", canvas)
