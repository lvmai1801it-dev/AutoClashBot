"""Nhận frame BGRX, quản lý ảnh hiện tại và nhận diện trạng thái UI 860×732."""
from pathlib import Path
import logging
import cv2
import numpy as np

from vision.OCR_Clash_Bot import AutoItOcr, default_samples_dir

log = logging.getLogger("coc.SCREEN")
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "templates"
IMGXML_BAR = ASSETS.parent / "imgxml" / "Attack" / "Home Village" / "AttackBar"
IMGXML_CARDS = (
    ("troops","dragon","Drag_100_92.png"),
    ("troops","balloon","Ball_100_92.png"),
    ("heroes","barbarian_king","King_100_92.png"),
    ("heroes","minion_prince","Prince_100_92.png"),
    ("heroes","warden","Warden_100_92.png"),
    ("heroes","duke","Duke_100_92.png"),
    ("heroes","queen","Queen_100_91.png"),
    ("heroes","rc","Champion_100_92.png"),
    ("troops","event_ice_wizard","IceWiz_100_92.png"),
    ("cc","clan_castle","Castle_100_97.png"),
    ("siege","wall_wrecker","WallW_100_92.png"),
    ("siege","battle_blimp","BattleB_100_91.png"),
    ("siege","stone_slammer","StoneS_100_89.png"),
    ("siege","siege_barracks","SiegeB_100_90.png"),
    ("siege","log_launcher","LogL_100_93.png"),
    ("siege","flame_flinger","FlameF_100_91.png"),
    ("siege","battle_drill","BattleD_100_92.png"),
    ("siege","troop_launcher","TroopL_100_92.png"),
)

# Mỗi template là một crop UI, không chứa tên, số tài nguyên hay ảnh làng.
MARKS = {
    "home": (21, 695, 89, 719), "build": (759, 695, 834, 722),
    "menu": (10, 21, 160, 61), "find": (54, 465, 239, 526),
    "army": (159, 179, 233, 201), "confirm": (661, 520, 795, 551),
    "search": (258, 379, 602, 405), "loading": (377, 636, 457, 654),
    "next": (706, 548, 846, 589), "scout": (372, 9, 487, 28),
    "battle": (380, 9, 486, 28),
    "battle_timer_compact": (385, 10, 475, 27), "battle_damage": (720, 565, 846, 590),
    "battle_surrender": (13, 537, 126, 606),
    "return": (365, 566, 497, 616), "result": (382, 123, 482, 142),
    "star_bonus_title": (239, 174, 625, 208), "star_bonus_claim": (352, 512, 508, 568),
    "ruong": (310, 205, 550, 393), "chest_continue": (350, 507, 494, 566),
}
POPUPS = ("reward", "reward_end", "connection", "inactivity")


class Screen:
    """Một chủ sở hữu frame, template và OCR; các nhóm nhận diện dùng chung dữ liệu đó."""

    # Gắn các hàm theo nhóm nghiệp vụ để giữ API Screen, không tạo instance hoặc bản sao ảnh mới.
    from vision.army import (classify, _threshold, hero_health, _portrait_hit, _portrait, _unit_name,
                             _unit_art, select_position, empty_slot, deck, deployed_portrait,
                             remaining_cards, known, reward_target, event_slots, selected,
                             _zero_badge, find_slot, quantity_roi, troop_count, remaining)
    from vision.deployment import resource_hits, drop_points
    from vision.evidence import (evidence, _save_crop, save_reward_stall, save_army_sample,
                                 resource_evidence, scout_evidence, mask_evidence, map_evidence,
                                 field_evidence, plan_evidence, positions_evidence, ocr_failure_evidence)
    from vision.resources import (builder_status, home_resources, _resource_number, storage_popups,
                                  storage_capacity, enemy_loot_rois, resources)
    from vision.scout import camera_stamp, scout_buttons, scout_next_cost_is_gold, scout_clear

    _unit_name = staticmethod(_unit_name)
    _threshold = staticmethod(_threshold)
    _save_crop = staticmethod(_save_crop)

    def __init__(self, zone=None):
        """Nạp mẫu UI, chân dung, profile OCR và bộ dự đoán vùng thả nếu có."""
        def load(path, min_std=7):
            """Đọc mẫu xám từ file ảnh; từ chối mẫu không đọc được hoặc gần như đồng màu."""
            t = cv2.imread(str(path),cv2.IMREAD_GRAYSCALE)
            if t is None or t.std() < min_std:
                raise RuntimeError(f"Template không hợp lệ: {path.name}")
            return t
        self.templates = {p.stem:load(p) for cat in ("ui","popups") for p in (ASSETS/cat).glob("*.png")}
        # Reuse the 6x6 "x" from the existing x0 badge (same match as ImgXML AmountX).
        self.templates["troop_amount_x"] = self.templates["troop_xzero_compact"][5:11, 5:11].copy()
        self.catalog = {(cat,p.stem):load(p) for cat in ("troops","heroes","spells") for p in (ASSETS/cat).glob("*.png")}
        for role,name,file in IMGXML_CARDS:
            if (path := IMGXML_BAR / file).is_file():
                self.catalog[role,name+"__imgxml"] = load(path, 4 if role == "cc" else 7)
            elif zone is not None:
                log.warning("Missing optional ImgXML portrait: %s; using tracked portrait fallback.", file)

        self.collector_patterns = []
        self.spell_points = []
        self.rage_points = []
        self.geometry = None
        self.ocr_calls = 0
        self.evidence_images = 0
        self.zone = None
        if zone is not None:
            for path in (ASSETS / "collectors").glob("*.png"):
                patch = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
                for scale in (.28, .34, .40, .47, .54, .62):
                    scaled = cv2.resize(patch, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                    mask = cv2.erode((scaled[:,:,3] > 200).astype(np.uint8), np.ones((3,3),np.uint8))
                    if mask.sum() >= 40:
                        self.collector_patterns.append((path.stem, scaled[:,:,:3].copy(), mask))
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            self.zone = ort.InferenceSession(str(zone), sess_options=opts, providers=["CPUExecutionProvider"])
        self.ocr = AutoItOcr(default_samples_dir())
        self.gray = self.bgr = None
        self.evidence_dir = None
        self.return_button = (430, 592)
        self.popup = None
        self.popup_anchor = None
        self.chest_button = None

    def _chest_state(self):
        """Nhận diện rương theo ruong.png hoặc nút Continue."""
        self.chest_button = None
        if (point := self.locate("chest_continue", MARKS["chest_continue"], .94)):
            x, y = point
            b, g, r = cv2.split(self.bgr[y-11:y+11, x-40:x+40].astype(np.int16))
            if ((g-r > 25) & (g-b > 55)).mean() >= .28:
                self.chest_button = point
                return "CHEST_CONTINUE"
        if point := self.locate("ruong", MARKS["ruong"], .85):
            self.chest_button = (point[0], point[1]+53)
            return "CHEST_TAP"
        return None

    def read(self, frame):
        """Cập nhật ảnh BGR và xám từ BGRX 860×732, rồi trả nhãn màn hình, kể cả UNKNOWN."""
        if (frame.width, frame.height, frame.stride) != (860, 732, 3440):
            raise RuntimeError("Khung hình không đúng BGRX 860x732.")
        bgra = np.frombuffer(frame.pixels, np.uint8).reshape(732, 860, 4)
        self.bgr = cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR)
        self.gray = cv2.cvtColor(self.bgr, cv2.COLOR_BGR2GRAY)
        self.popup,self.popup_anchor = next(((name,pt) for name in POPUPS
            if (pt:=self.locate(name,(215,78,650,490))) is not None), (None,None))
        if not self.popup and (anchor := self.locate("inactivity_android", (166, 287, 380, 345), .94)):
            self.popup, self.popup_anchor = "inactivity", anchor
        if self.popup:
            return "POPUP"
        return_home = self.locate("return",(356,560,504,621),.94)
        if return_home and (self.hit("result") or self.locate("r5_victory",(357,208,508,255),.88)):
            self.return_button = return_home
            return "BATTLE_RESULT"
        if self.hit("army") and self.hit("confirm"):
            return "ARMY_CONFIRM"
        if self.hit("menu") and self.hit("find"):
            return "ATTACK_MENU"
        if self.hit("search"):
            return "SEARCHING"
        if ((self.hit("scout") and self.hit("next"))
                or (self.locate("r4_next",(756,548,836,581),.92)
                    and (self.locate("r412_end",(18,578,119,613),.94)
                         or self.locate("r4_scout",(369,6,490,31),.92)))):
            return "OPPONENT_FOUND"
        if self.hit("battle") or (
            (self.hit("battle_timer_compact", threshold=.93)
             or self.hit("battle_surrender", threshold=.93))
            and self.hit("battle_damage", threshold=.92)
        ):
            return "IN_BATTLE"
        chest = self._chest_state()
        if chest:
            return chest
        if (self.hit("home_welcome_title", (273,151,590,194), .94)
                and self.hit("home_welcome_okay", (385,514,494,570), .94)):
            return "HOME_WELCOME"
        # This shop announcement also leaves the HOME buttons visible underneath.
        if (self.hit("home_event_title", (225,410,635,470), .94)
                and self.hit("home_event_dismiss", (355,510,506,560), .94)):
            return "HOME_EVENT_DISMISS"
        # Star Bonus leaves both HOME anchors visible under its overlay.
        if self.hit("star_bonus_title", threshold=.92) and self.hit("star_bonus_claim", threshold=.92):
            return "STAR_BONUS_CLAIM"
        if self.hit("home") and self.hit("build"):
            return "HOME"
        if self.hit("loading"):
            return "LOADING"
        return "UNKNOWN"

    def hit(self, name, box=None, threshold=.84):
        """Kiểm tra mẫu UI trong vùng tên sẵn hoặc vùng được truyền, có nới mép để bắt sai lệch nhỏ."""
        t = self.templates.get(name)
        if t is None:
            return False
        x1,y1,x2,y2 = MARKS[name] if box is None else box
        if not (x2 > x1 and y2 > y1):
            return False
        r = self.gray[max(0,y1-5):min(732,y2+5),max(0,x1-8):min(860,x2+8)]
        return r.shape[0] >= t.shape[0] and r.shape[1] >= t.shape[1] and (
            cv2.matchTemplate(r,t,cv2.TM_CCOEFF_NORMED).max() >= threshold)

    def locate(self, name, box, threshold=.89):
        """Trả tọa độ tâm mẫu khớp duy nhất trong ROI; trả None nếu thiếu mẫu hoặc còn nhập nhằng."""
        t = self.templates.get(name)
        if t is None:
            return None
        x,y,x2,y2 = box
        roi = self.gray[y:y2,x:x2]
        if any(a < b for a,b in zip(roi.shape,t.shape)):
            return None
        m = cv2.matchTemplate(roi,t,cv2.TM_CCOEFF_NORMED)
        _,score,_,(u,v) = cv2.minMaxLoc(m)
        if score < threshold:
            return None
        m[max(0,v-t.shape[0]//2):v+t.shape[0]//2+1,max(0,u-t.shape[1]//2):u+t.shape[1]//2+1] = -1
        if m.max() >= threshold:
            return None
        return x+u+t.shape[1]//2,y+v+t.shape[0]//2

    def ocr_text(self, box, profile):
        """Đọc chuỗi từ đúng ROI và profile đã truyền; trả chuỗi rỗng nếu thiếu ảnh hoặc vùng lỗi."""
        x1,y1,x2,y2 = box
        if self.bgr is None or not (0 <= x1 < x2 <= 860 and 0 <= y1 < y2 <= 732):
            return ""
        self.ocr_calls += 1
        return self.ocr.read(self.bgr[y1:y2,x1:x2], profile, remove_space=True)
