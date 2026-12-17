"""Đọc HOME, Max và loot đối thủ từ ROI và OCR TXT của Screen."""
import logging
from time import perf_counter

from vision.ocr_regions import read_builders, read_lab_builder

log = logging.getLogger("coc.SCREEN")
HOME_RESOURCE_ROIS = {
    "gold": (687, 17, 816, 42),
    "elixir": (687, 54, 816, 79),
    "dark": (695, 91, 816, 116),
}
STORAGE_ROWS = {"gold": (29, 580, 810), "elixir": (66, 580, 810), "dark": (103, 614, 843)}


def builder_status(screen):
    """Đọc bộ đếm thợ xây và nghiên cứu từ ảnh hiện có; chưa đọc Pet House."""
    return {"builder": read_builders(screen.ocr,screen.bgr),
            "lab": read_lab_builder(screen.ocr,screen.bgr,raw_count=True),
            "pet": None}  # No verified Pet House counter on the current HOME HUD.

def home_resources(screen):
    """Đọc ba thanh tài nguyên từ frame HOME hiện có; chữ không đọc được trả None."""
    values = {}
    for name, box in HOME_RESOURCE_ROIS.items():
        start = perf_counter()
        values[name] = screen._resource_number(box)
        log.debug("HOME OCR %s ms=%.3f", name, (perf_counter()-start)*1000)
    return values

def _resource_number(screen, box):
    """Chuẩn hóa số OCR trong ROI, giữ nguyên 0 và không suy đoán chữ số."""
    value = screen.ocr_text(box, "coc-ms")
    return int(value) if value.isascii() and value.isdigit() else None

def storage_popups(screen):
    """Nhận dạng loại cửa sổ dung lượng qua nhãn Max ở đúng hàng HUD."""
    return tuple(name for name,(y,left,_) in STORAGE_ROWS.items()
                 if screen.hit("storage_max", (left,y+18,left+43,y+37), .92))

def storage_capacity(screen, name):
    """Đọc dòng Max đã xác minh đúng loại; không dùng sức chứa để sửa OCR hiện tại."""
    if screen.storage_popups() != (name,):
        return None
    y,_,right = STORAGE_ROWS[name]
    value = screen._resource_number((685,y+15,right,y+36))
    return value if value is not None and value > 0 else None

def enemy_loot_rois(screen):
    """Cắt từng dòng theo ROI hẹp REKTBOT; nếu có ×2, dừng trước biểu tượng."""
    event = screen.locate("r4_loot_event", (44,48,156,69), .92) is not None
    rows = {}
    for name,y,right,model in (("gold",63,138,"coc-v-g"),("elixir",93,138,"coc-v-e"),
                                ("dark",123,123,"coc-v-de")):
        if event:
            badge = screen.locate("r4_loot_badge", (88,y+2,190,y+31), .92)
            right = badge[0] - screen.templates["r4_loot_badge"].shape[1]//2 if badge else 46
        rows[name] = ((46,y,right,y+26), model)
    return rows

def resources(screen, enemy=False):
    """Đọc loot hoặc tài nguyên làng; ROI chưa xác minh trả None, không dùng số cũ."""
    if screen.bgr is None:
        return {}
    if not enemy:
        return {**screen.home_resources(), "gems": screen._resource_number((758,128,816,153))}
    result = {}
    for name,((x,y,r,b),model) in screen.enemy_loot_rois().items():
        started=perf_counter()
        value=screen.ocr.read_loot(screen.bgr[y:b,x:r],model) if r>x else ""
        result[name]=int(value) if value.isascii() and value.isdigit() else None
        log.debug("Opponent OCR %s ms=%.3f", name,(perf_counter()-started)*1000)
    return result
