"""OCR bộ đếm Builder và Lab trên frame đã chụp, theo getBuilderCount của MyBot.

Các vùng OCR không còn caller đã bỏ; ROI loot, HOME và thanh quân nằm ở nhóm
nhận diện tương ứng. Không tải OCR hoặc chụp frame riêng ở đây.
"""
import re


def _ocr_box(x, y, w, h):
    """Đổi tọa độ (x, y, rộng, cao) của AutoIt thành hai góc cho lát cắt NumPy."""
    return (x, y, x + w, y + h)


OCR_DEFAULT_HEIGHT = 780
OCR_BOTTOM_OFFSET_Y = OCR_DEFAULT_HEIGHT - 720
OCR_BUILDERS = _ocr_box(750, 540 + OCR_BOTTOM_OFFSET_Y, 45, 24)
OCR_BUILDERS_BB = _ocr_box(750, 540 + OCR_BOTTOM_OFFSET_Y, 45, 18)
OCR_LAB_BUILDER = _ocr_box(800, 540 + OCR_BOTTOM_OFFSET_Y, 45, 18)
OCR_BUILDERS_OFFSETS_MAIN = (0, -3, 3, -6, 6)
OCR_BUILDERS_OFFSETS_BB = (0, -1, 1)
OCR_BUILDERS_OFFSETS_LAB = (0, -1, 1)
BUILDERS_MODEL = "coc-Builders"
BUILDERS_MODEL_BB = "coc-BBAttackAvail"
BUILDERS_MODEL_FALLBACK = "coc-t-b"


def normalize_builder_count(raw: str) -> str:
    """Chuyển bộ đếm dạng 3/5 hoặc 3#5 sang dạng 3#5 và bỏ khoảng trắng.

    Mỗi vế phải có một chữ số; chấp nhận 0 thợ rảnh nếu tổng lớn hơn 0.
    Trả chuỗi rỗng khi không hợp lệ hoặc số thợ rảnh lớn hơn tổng.
    """
    if not raw:
        return ""
    s = re.sub(r"\s+", "", (raw or "").replace("/", "#"))
    m = re.fullmatch(r"(\d)#(\d)", s)
    if not m:
        return ""
    free, total = int(m.group(1)), int(m.group(2))
    if total > 0 and free <= total:
        return f"{free}#{total}"
    return ""

def _read_builders_raw(ocr, screen, box, offsets, wide, bb):
    """Vòng lặp đọc thợ xây như getBuilderCount — thử lần lượt các độ lệch dọc.

    Trả về (raw_text, normalized) của lần đọc hợp lệ đầu tiên, hoặc ("","").
    """
    x, y, r, b = box
    w = (45 if wide else 40)
    h = (18 if bb else (24 if wide else 20))
    x2 = min(screen.shape[1], x + w)
    sh = screen.shape[0]

    for off in offsets:
        y1 = y + off
        y2 = min(sh, y1 + h)
        if y1 < 0 or y1 >= y2:
            continue
        crop = screen[y1:y2, x:x2]
        if crop.size == 0:
            continue

        # getBuilders: thử coc-Builders, rồi coc-BBAttackAvail (BB), rồi coc-t-b
        candidates = [BUILDERS_MODEL]
        if bb:
            candidates.append(BUILDERS_MODEL_BB)
        candidates.append(BUILDERS_MODEL_FALLBACK)

        for model in candidates:
            text = ocr.read(crop, model, remove_space=True)
            norm = normalize_builder_count(text)
            if norm:
                return text, norm
    return "", ""

def read_builders(ocr, screen, builder_base=False):
    """Đọc số thợ xây free/total — port getBuilderCount.au3:17.

    builder_base=False: làng chính, offsets [0,-3,3,-6,6], crop 45x24
    builder_base=True : làng phụ,  offsets [0,-1,1],     crop 45x18

    Trả về (free, total) hoặc None nếu không đọc được.
    """
    if ocr is None or screen is None:
        return None
    if builder_base:
        box, offsets, wide, bb = OCR_BUILDERS_BB, OCR_BUILDERS_OFFSETS_BB, True, True
    else:
        box, offsets, wide, bb = OCR_BUILDERS, OCR_BUILDERS_OFFSETS_MAIN, True, False

    _raw, norm = _read_builders_raw(ocr, screen, box, offsets, wide, bb)
    if not norm:
        return None
    free, total = norm.split("#")
    return int(free), int(total)

def read_lab_builder(ocr, screen, raw_count=False):
    """Đọc bộ đếm phòng thí nghiệm từ ảnh HUD bằng các độ lệch dọc đã định.

    Trả (rảnh, tổng), hoặc None khi không đọc được. raw_count=True giữ số
    OCR; nếu không, quy 0/2 về 0/1 và 2/2 về 1/1 theo cách đọc của MyBot.
    """
    if ocr is None or screen is None:
        return None
    _raw, norm = _read_builders_raw(
        ocr, screen, OCR_LAB_BUILDER, OCR_BUILDERS_OFFSETS_LAB, True, False)
    if not re.fullmatch(r"[0-2]#[12]", norm or ""):
        return None

    free_s, total_s = norm.split("#")
    free, total = int(free_s), int(total_s)
    if raw_count:
        return free, total

    if total != 1:
        # total = 2: 0/2 hoặc 2/2 được quy về dạng 0/1 hoặc 1/1
        if free == 0:
            return 0, 1
        if free == 2:
            return 1, 1
        return free, total
    return free, total
