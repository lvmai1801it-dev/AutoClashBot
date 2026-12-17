"""Nhận diện UI 860x732 từ BGRX và tính vùng thả quân một lần mỗi trận."""
from pathlib import Path
import logging
from tempfile import gettempdir
from time import perf_counter
from uuid import uuid4
from vision.deployment import plan_deployment
import cv2
import numpy as np

from vision.OCR_Clash_Bot import AutoItOcr, default_samples_dir
from vision.ocr_regions import read_builders, read_lab_builder, read_region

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
    ("heroes","archer_queen","Queen_100_91.png"),
    ("heroes","rc","Champion_100_92.png"),
    ("troops","event_ice_wizard","IceWiz_100_92.png"),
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
    "chest_taps": (377, 511, 494, 544), "chest_skip": (783, 550, 824, 570),
    "chest_tap": (387, 210, 442, 235),
    "chest_title": (282, 245, 578, 284), "chest_yes": (505, 425, 562, 459),
}
POPUPS = ("reward", "reward_end", "connection", "inactivity")
# Vị trí HUD và dòng Max đã đối chiếu trên làng chính 860×732.
HOME_RESOURCE_ROIS = {
    "gold": (687, 17, 816, 42),
    "elixir": (687, 54, 816, 79),
    "dark": (695, 91, 816, 116),
}
STORAGE_ROWS = {"gold": (29, 580, 810), "elixir": (66, 580, 810), "dark": (103, 614, 843)}
CARD_X = (64, 143, 218, 287, 365, 437, 508, 580, 650, 726, 797)

class Screen:
    """Nhận diện và OCR trên frame gần nhất; không tự chụp ảnh hay gửi lệnh điều khiển."""
    def __init__(self, zone=None):
        """Nạp mẫu UI, chân dung, profile OCR và bộ dự đoán vùng thả nếu có."""
        def load(path):
            """Đọc mẫu xám từ file ảnh; từ chối mẫu không đọc được hoặc gần như đồng màu."""
            t = cv2.imread(str(path),cv2.IMREAD_GRAYSCALE)
            if t is None or t.std() < 7:
                raise RuntimeError(f"Template không hợp lệ: {path.name}")
            return t
        self.templates = {p.stem:load(p) for cat in ("ui","popups") for p in (ASSETS/cat).glob("*.png")}
        self.catalog = {(cat,p.stem):load(p) for cat in ("troops","heroes","spells") for p in (ASSETS/cat).glob("*.png")}
        for role,name,file in IMGXML_CARDS:
            if (path := IMGXML_BAR / file).is_file():
                self.catalog[role,name+"__imgxml"] = load(path)
            elif zone is not None:
                log.warning("Missing optional ImgXML portrait: %s; using tracked portrait fallback.", file)

        self.collector_patterns = []
        self.spell_points = []
        self.rage_points = []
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
        # The Skip label can still be visible behind its confirmation dialog.
        if self.hit("chest_title", threshold=.92) and self.hit("chest_yes", threshold=.92):
            return "CHEST_SKIP_CONFIRM"
        if (self.gray[550:570,783:824].max() > 220 and self.hit("chest_skip", threshold=.92)
            and self.hit("chest_taps", threshold=.92)):
            return "CHEST_OPENING"
        if self.hit("chest_tap", threshold=.93) and self.hit("chest_taps", threshold=.92):
            return "CHEST_WAIT_SKIP"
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

    def evidence(self, battle, name, box, *, points=(), labels=()):
        """Lưu crop bằng chứng khi bật debug; chỉ sao chép ảnh nếu cần vẽ điểm hoặc nhãn."""
        if self.evidence_dir is None:
            return
        path = self.evidence_dir / f"battle_{battle:02d}" / f"{name}.png"
        x1,y1,x2,y2 = box
        crop = self.bgr[y1:y2,x1:x2].copy() if points or labels else self.bgr[y1:y2,x1:x2]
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
        self._save_crop(path, crop)

    @staticmethod
    def _save_crop(path, image):
        """Mã hóa crop thành PNG; trả False và ghi cảnh báo nếu không lưu được."""
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            ok, png = cv2.imencode(".png", image)
            if not ok:
                raise OSError("PNG encoding failed")
            path.write_bytes(png.tobytes())
        except (OSError, cv2.error) as error:
            log.warning("Debug image unavailable: %s", error)
            return False
        return True

    def save_reward_stall(self, reason="reward-stall"):
        """Giữ ảnh chẩn đoán riêng trong thư mục tạm nếu đã bật debug ảnh."""
        if self.evidence_dir is None:
            return
        path = Path(gettempdir()) / f"AutoClashBot-{reason}-{uuid4().hex[:12]}.png"
        if self._save_crop(path, self.bgr):
            log.info("Đã lưu ảnh màn thưởng: %s", path)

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

    def hero_health(self, i):
        # MyBot-style verification: a new green health bar above the portrait,
        # not just changed portrait pixels (selection and glow also change them).
        """Kiểm tra vạch xanh trên chân dung trong thanh triển khai để nhận biết tướng đã thả."""
        x = CARD_X[i]
        b,g,r = cv2.split(self.bgr[619:632, x-26:x+26])
        green = (g > 125) & (r < 115) & (b < 100)
        return bool((green.sum(axis=1) >= 22).sum() >= 2)

    def camera_stamp(self):
        """Thu nhỏ vùng bản đồ để so sánh độ ổn định giữa các frame sau thao tác zoom."""
        return cv2.resize(self.gray[160:535,86:811], (90,46), interpolation=cv2.INTER_AREA)

    def _portrait_hit(self, i, art):
        """Tìm mẫu chân dung trong ô quân và trả điểm khớp cùng tọa độ dự kiến chọn ô."""
        left = CARD_X[i]-36
        r = self.gray[643:716,left:left+72]
        h,w = art.shape
        if h>r.shape[0] or w>r.shape[1]:
            return -1., None
        _,score,_,(x,y) = cv2.minMaxLoc(cv2.matchTemplate(r,art,cv2.TM_CCOEFF_NORMED))
        return score, (left+x+w//2, min(681,max(654,643+y+h//2)))

    def _portrait(self, i, art):
        """Trả riêng điểm khớp mẫu chân dung trong ô quân."""
        return self._portrait_hit(i,art)[0]

    @staticmethod
    def _unit_name(stem):
        # Variant filenames such as warden_live or dragon__winter are not unit IDs.
        """Bỏ hậu tố biến thể của mẫu để lấy cùng một tên quân hoặc tướng."""
        return stem.split("__",1)[0].removesuffix("_live")

    def _unit_art(self, role, name):
        """Duyệt các mẫu cùng tên và vai trò; không trộn quân với tướng hoặc phép."""
        return ((stem,art) for (r,stem),art in self.catalog.items()
                if r == role and self._unit_name(stem) == name)

    def select_position(self, i, role, name):
        """Chọn tọa độ của mẫu chân dung khớp nhất trong ô, hoặc None nếu chưa đủ tin cậy."""
        candidates = []
        for stem,art in self._unit_art(role,name):
            score,point = self._portrait_hit(i,art)
            if stem.endswith("__imgxml"):
                if score >= .84:
                    candidates.append((score,(CARD_X[i],670)))
            elif score >= .72:
                candidates.append((score,point))
        return max(candidates,key=lambda hit:hit[0],default=(-1.,None))[1]

    def save_army_sample(self, i):
        """Lưu crop chân dung của ô còn hiện màu khi debug ảnh được bật."""
        if self.evidence_dir is None or not self.remaining(i):
            return
        x = CARD_X[i]
        folder = Path(gettempdir()) / "AutoClashBot-army-live"
        path = folder / f"slot_{i+1:02d}.png"
        if self._save_crop(path, self.bgr[653:702,x-31:x+31]):
            log.info("Saved live portrait crop: %s",path.name)

    def scout_stamp(self):
        """Sao chép một vùng trinh sát để đối chiếu frame sau khi tìm lại đối thủ."""
        return self.gray[6:42,47:195].copy()

    def empty_slot(self, x):
        # The translucent placeholder has regularly spaced dashes on both horizontal sides.
        # Map colors can imitate a card, but not the dashed frame on two edges.
        """Kiểm tra đường viền nét đứt ở hai cạnh ngang của ô trống trên thanh triển khai."""
        if self.gray is None:
            return False
        def dashed(rows):
            """Kiểm tra các nét sáng có độ dài và khoảng cách đều trong các hàng pixel của viền."""
            for y in rows:
                band = self.gray[y-2:y+3, x-26:x+26].astype(np.int16)
                high = 2*band[2]-band[0]-band[4] > 18
                edges = np.diff(np.r_[False, high, False].astype(np.int8))
                starts = [a for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)) if 3<=b-a<=8]
                if len(starts)>=4 and sum(8<=b-a<=14 for a,b in zip(starts,starts[1:]))>=3:
                    return True
            return False
        return dashed(range(636,642)) and dashed(range(718,725))

    def deck(self, *, allow_empty=False):
        """Nhận diện các ô triển khai; đánh dấu ô có quân nhưng mơ hồ thay vì đoán danh tính."""
        began = perf_counter()
        cards=[]
        for i,x in enumerate(CARD_X):
            if self.empty_slot(x):
                continue
            # Một thẻ có viền màu tối và nền sáng ở sát đầu; canvas trống vẫn thấy bản đồ.
            upper = self.bgr[638:656,x-18:x+18].astype(np.int16)
            saturated = (upper.max(2)-upper.min(2)>45) & (upper.max(2)>128)
            filled = any(saturated[j:j+6].mean()>.62 for j in (0,3,6,9,12))
            depleted = allow_empty and not filled and self._zero_badge(i)
            scores = {}
            counted = None
            for (role,stem),art in self.catalog.items():
                key = role,self._unit_name(stem)
                score = self._portrait(i,art)
                if stem.endswith("__imgxml"):
                    if score < .84:
                        continue
                    if not filled:
                        if role not in ("troops","spells"):
                            continue
                        # Ice Wizard's pale card top fails the color gate even at x17.
                        # A strong portrait and readable positive badge establish a live card.
                        if not depleted:
                            if counted is None:
                                counted = (self.troop_count(i) or 0) > 0
                            if not counted:
                                continue
                scores[key] = max(scores.get(key,-1.),score)
            scored = sorted(((score,role,name) for (role,name),score in scores.items()),reverse=True)
            if not scored or scored[0][0]<.79:
                if filled or counted:
                    cards.append((i,"unknown",f"slot {i+1}"))
                continue
            best,role,name = scored[0]
            other = scored[1][0] if len(scored)>1 else -1.
            if best-other<.025:
                if filled or counted:
                    cards.append((i,"unknown",f"slot {i+1}"))
                continue
            cards.append((i,role,name))
        if not cards and not allow_empty:
            raise RuntimeError("Chưa nhận ra quân trong thanh triển khai.")
        log.info("AttackBar ms=%.2f", (perf_counter()-began)*1000)
        return sorted(cards,key=lambda c:("troops","heroes","spells","unknown").index(c[1]))

    def deployed_portrait(self, i):
        """Sao chép vùng chân dung để đối chiếu tướng đã xác minh khi ô dịch vị trí."""
        x = CARD_X[i]
        return self.gray[651:700, x-25:x+25].copy()

    def remaining_cards(self, verified_heroes, verified_hero_slots=()):
        """Quét lại thanh quân sau khi thả hoặc nhận thưởng; giữ số lượng chưa đọc được là None."""
        deck = self.deck(allow_empty=True)
        recognized = {name for _,role,name in deck if role == "heroes"}
        unknown = [i for i,role,_ in deck if role == "unknown" and i not in verified_hero_slots]
        # The health bar disappears when the Hero dies. Rematch the portrait
        # verified earlier in this battle only if the identity and slot are unique.
        matches = [i for hero,art in verified_heroes.items() if art is not None and hero not in recognized
                   if len(hits := [i for i in unknown if self._portrait(i,art) >= .85]) == 1
                   for i in hits]
        cards = []
        for i,role,name in deck:
            if role == "unknown":
                # Reward insertion can move an already-deployed portrait.
                # Require both its live health bar and previously verified identity.
                if i in verified_hero_slots or matches.count(i) == 1 or (self.hero_health(i) and any(
                    self._portrait(i,art) >= .79 for hero in verified_heroes
                    for _,art in self._unit_art("heroes",hero)
                )):
                    continue
            if role == "heroes":
                if name in verified_heroes or not self.remaining(i):
                    continue
                count = None if self.hero_health(i) else 1
            else:
                count = self.troop_count(i) if role != "unknown" else None
            cards.append((i,role,name,count))
        return cards

    def known(self,i,role,name):
        """Kiểm chứng tên quân, tướng hoặc phép bằng các mẫu chân dung phù hợp vai trò."""
        return any(self._portrait(i,art)>=(.84 if stem.endswith("__imgxml") else .72)
                   for stem,art in self._unit_art(role,name))

    def reward_target(self):
        # Chỉ bấm vùng thân thẻ đã đối chiếu từ UI compact, không bấm nhãn ở chân thẻ.
        """Trả điểm chọn trên thân thẻ thưởng và tên quân sự kiện nếu có; bỏ qua thẻ đầy hoặc không rõ."""
        slots = [(left,right) for left,right in ((95,291),(325,540),(550,775))
                 if not self.locate("full",(left,228,right,321),.86)]
        troops = [(name, name.removeprefix("battle_reward_troop_"))
                  for name in sorted(self.templates) if name.startswith("battle_reward_troop_")]
        for left,right in slots:
            for name, troop in troops:
                troop = "event_yeti" if troop == "frost_yeti" else "event_" + troop
                if any(self._unit_art("troops",troop)) and (hit := self.locate(name,(left,402,right,530),.87)):
                    return (hit[0],hit[1]-100), troop
        for left,right in slots:
            box = left,412,right,515
            hit = self.locate("currency",box,.86) or self.locate("currency_compact",box,.89)
            if hit:
                return (hit[0],hit[1]-55), None
        # Match the full Dark Elixir label before its Elixir suffix, in any card.
        for resource in ("dark_elixir","elixir","gold"):
            for left,right in slots:
                hit = self.locate("battle_reward_"+resource,(left,402,right,530),.94)
                if hit:
                    return (hit[0],hit[1]-95), None
        return None

    def event_slots(self, name):
        """Tìm các ô còn màu có chân dung quân sự kiện đủ rõ và tách biệt với mọi mẫu khác."""
        arts = tuple(self._unit_art("troops", name))
        other_arts = [art for (role,stem),art in self.catalog.items()
                      if role != "troops" or self._unit_name(stem) != name]
        matches = []
        for i in range(len(CARD_X)):
            if not self.remaining(i):
                continue
            score = max((self._portrait(i,art) for _,art in arts), default=-1.)
            if score >= .84 and all(self._portrait(i,art) <= score-.025 for art in other_arts):
                matches.append(i)
        return tuple(matches)

    def selected(self, i):
        """Kiểm tra viền trắng liên tục phía trên và bên trái để biết ô đã được chọn."""
        x = CARD_X[i]
        # Khi chọn, viền trắng liên tục xuất hiện ở cạnh trên và cạnh dọc.
        top = self.bgr[632:641,x-18:x+18].min(axis=2)
        side = self.bgr[668:708,x-48:x-22].min(axis=2)
        return (top > 215).mean(axis=1).max() > .85 and (side > 215).mean(axis=0).max() > .80

    def ocr_text(self, box, profile):
        """Đọc chuỗi từ đúng ROI và profile đã truyền; trả chuỗi rỗng nếu thiếu ảnh hoặc vùng lỗi."""
        x1,y1,x2,y2 = box
        if self.bgr is None or not (0 <= x1 < x2 <= 860 and 0 <= y1 < y2 <= 732):
            return ""
        return self.ocr.read(self.bgr[y1:y2,x1:x2], profile, remove_space=True)

    def ocr_region(self, name):
        """Đọc vùng có tên qua cấu hình ROI và profile trong ocr_regions."""
        return read_region(self.ocr, self.bgr, name)

    def builder_status(self):
        """Đọc bộ đếm thợ xây và nghiên cứu từ ảnh hiện có; chưa đọc Pet House."""
        return {"builder": read_builders(self.ocr,self.bgr),
                "lab": read_lab_builder(self.ocr,self.bgr,raw_count=True),
                "pet": None}  # No verified Pet House counter on the current HOME HUD.

    def home_resources(self):
        """Đọc ba thanh tài nguyên từ frame HOME hiện có; chữ không đọc được trả None."""
        values = {}
        for name, box in HOME_RESOURCE_ROIS.items():
            start = perf_counter()
            values[name] = self._resource_number(box)
            log.debug("HOME OCR %s ms=%.3f", name, (perf_counter()-start)*1000)
        return values

    def _resource_number(self, box):
        """Chuẩn hóa số OCR trong ROI, giữ nguyên 0 và không suy đoán chữ số."""
        value = self.ocr_text(box, "coc-ms")
        return int(value) if value.isascii() and value.isdigit() else None

    def storage_popups(self):
        """Nhận dạng loại cửa sổ dung lượng qua nhãn Max ở đúng hàng HUD."""
        return tuple(name for name,(y,left,_) in STORAGE_ROWS.items()
                     if self.hit("storage_max", (left,y+18,left+43,y+37), .92))

    def storage_capacity(self, name):
        """Đọc dòng Max đã xác minh đúng loại; không dùng sức chứa để sửa OCR hiện tại."""
        if self.storage_popups() != (name,):
            return None
        y,_,right = STORAGE_ROWS[name]
        value = self._resource_number((685,y+15,right,y+36))
        return value if value is not None and value > 0 else None

    def resource_evidence(self, frame_id, values, name=None):
        """Lưu crop HUD và ROI khi DebugLogImg bật, không ghi ảnh toàn làng hay Gems."""
        if self.evidence_dir is None:
            return
        path = self.evidence_dir / f"storage_{frame_id}"
        if name:
            y,left,right = STORAGE_ROWS[name]
            self._save_crop(path / f"{name}_capacity.png", self.bgr[y+12:y+39,left-36:right+4])
            return
        x0,y0,x1,y1 = 575,12,849,118
        hud = self.bgr[y0:y1,x0:x1]
        self._save_crop(path / "home_resources.png", hud)
        overlay = hud.copy()
        for key,(a,b,c,d) in HOME_RESOURCE_ROIS.items():
            self._save_crop(path / f"{key}_roi.png", self.bgr[b:d,a:c])
            cv2.rectangle(overlay,(a-x0,b-y0),(c-x0-1,d-y0-1),(0,255,255),1)
            label = f"{key}: {values[key]}" if values[key] is not None else f"{key}: N/A"
            cv2.putText(overlay,label,(2,b-y0+15),0,.36,(255,255,255),1,cv2.LINE_AA)
        self._save_crop(path / "home_resources_debug.png", overlay)

    def scout_buttons(self):
        """Chỉ trả cặp nút Next/End Battle khi cả hai mẫu trinh sát hiện rõ."""
        end = self.locate("r412_end", (18,578,119,613), .94)
        next_button = self.locate("r4_next", (756,548,836,581), .92)
        if end and next_button:
            return next_button, end
        return None

    def scout_next_cost_is_gold(self, point):
        """Xác minh màu đồng vàng dưới chữ Next, không bấm nếu phí không rõ."""
        x,y = point
        b,g,r = self.bgr[y+15:min(y+65,732),max(0,x-25):min(x+72,860)].astype(np.int16).transpose(2,0,1)
        return np.count_nonzero((r>220)&(g>155)&(g<233)&(b<77)&(g-b>100)) >= 25

    def scout_clear(self):
        """Xác minh icon vàng/tím/dầu không bị mây làm bạc màu trên HUD 860×732."""
        for i,y in enumerate((63,93,123)):
            b,g,r = self.bgr[y+12:y+19,29:36].astype(np.int16).transpose(2,0,1)
            masks = ((r>=200)&(g>=140)&(r-b>=130), (b>=175)&(r>=145)&(b-g>=115),
                     (b<135)&(g<90)&(r<135))
            if np.count_nonzero(masks[i]) < 25:
                return False
        return True

    def enemy_loot_rois(self):
        """Cắt từng dòng theo ROI hẹp REKTBOT; nếu có ×2, dừng trước biểu tượng."""
        event = self.locate("r4_loot_event", (44,48,156,69), .92) is not None
        rows = {}
        for name,y,right,model in (("gold",63,138,"coc-v-g"),("elixir",93,138,"coc-v-e"),
                                    ("dark",123,123,"coc-v-de")):
            if event:
                badge = self.locate("r4_loot_badge", (88,y+2,190,y+31), .92)
                right = badge[0] - self.templates["r4_loot_badge"].shape[1]//2 if badge else 46
            rows[name] = ((46,y,right,y+26), model)
        return rows

    def scout_evidence(self, number, loot, duration):
        """Ghi frame quyết định đã che HUD danh tính, cùng ảnh loot và các ROI số."""
        if self.evidence_dir is None:
            return
        # Dòng cuối dừng ở y149, trước tên/cúp. Vùng x200 không chứa tên người chơi.
        path = self.evidence_dir / f"opponent_{number:02d}"
        crop = self.bgr[48:149,14:200]
        game = self.bgr.copy()
        game[:48, :] = 0
        game[149:258, :530] = 0  # Tên, clan và định danh HUD đối thủ.
        game[:155, 650:] = 0  # Không lưu HUD tài khoản nếu có.
        self._save_crop(path/"decision.png", game)
        self._save_crop(path/"resources.png", crop)
        canvas = cv2.copyMakeBorder(crop,0,18,0,160,cv2.BORDER_CONSTANT)
        for name,((x,y,r,b),_) in self.enemy_loot_rois().items():
            if r>x:
                self._save_crop(path/f"{name}_roi.png", self.bgr[y:b,x:r])
                cv2.rectangle(canvas,(x-14,y-48),(r-15,b-49),(0,230,240),1)
            cv2.putText(canvas,f"{name}: {loot[name]}",(191,y-31),0,.45,(255,255,255),1)
        cv2.putText(canvas,f"OCR {duration:.1f} ms",(191,112),0,.4,(230,230,230),1)
        self._save_crop(path/"resources_debug.png", canvas)

    def resources(self, enemy=False):
        """Đọc loot hoặc tài nguyên làng; ROI chưa xác minh trả None, không dùng số cũ."""
        if self.bgr is None:
            return {}
        if not enemy:
            return {**self.home_resources(), "gems": self._resource_number((758,128,816,153))}
        result = {}
        for name,((x,y,r,b),model) in self.enemy_loot_rois().items():
            started=perf_counter()
            value=self.ocr.read_loot(self.bgr[y:b,x:r],model) if r>x else ""
            result[name]=int(value) if value.isascii() and value.isdigit() else None
            log.debug("Opponent OCR %s ms=%.3f", name,(perf_counter()-started)*1000)
        return result

    def _zero_badge(self, i):
        """Xác minh nhãn x0 gọn của ô không còn hiện màu, không suy ra 0 chỉ vì ô tối."""
        x = CARD_X[i]
        return self.gray is not None and not self.remaining(i) and self.locate(
            "troop_xzero_compact",(x-15,633,min(860,x+33),659),.96) is not None

    def troop_count(self, i):
        """Đọc số lượng quân hoặc phép, loại phần viền chọn ô; trả None nếu chưa xác minh được."""
        x = CARD_X[i]
        right = min(860,x+35)
        if self.selected(i):
            # The white selected edge can be misread as an extra "1".
            edge = self.bgr[668:708,x+15:min(860,x+46)].min(axis=2)
            white = np.flatnonzero((edge > 215).mean(axis=0) >= .85)
            if white.size:
                right = min(right, x+15+int(white[0]))
        # Leave the left edge of the quantity badge out of positive-count OCR.
        roi = (max(0,x-5),632,right,655)
        if not self.remaining(i):
            zero = self.ocr_text(roi,"coc-autoclash-empty")
            if zero == "0" or self._zero_badge(i) or (self.gray is not None and self.locate(
                    "troop_xzero_gray",(x-9,632,min(860,x+35),657),.95)):
                return 0
            return None
        a = self.ocr_text(roi,"coc-t-b")
        b = self.ocr_text(roi,"coc-t-s")
        if a != b:
            c = self.ocr_text(roi,"coc-troopcount").replace("-","")
            a = c if c in (a,b) else ""
        if a.isascii() and a.isdigit() and 1 <= int(a) <= 999:
            return int(a)
        return None

    def remaining(self,i):
        """Dùng độ bão hòa chân dung để phân biệt ô còn hiện màu, không phải kết quả đếm quân."""
        x=CARD_X[i]
        b=self.bgr[661:702,x-18:x+18].astype(np.int16)
        return bool((b.max(2)-b.min(2)).mean()>24)

    def resource_hits(self, cls):
        """Tìm cụm máy khai thác bằng mẫu có mask, lọc theo vùng làng và loại điểm cô lập."""
        roi=cv2.resize(self.bgr,(430,366),interpolation=cv2.INTER_AREA)[72:268,42:406]
        centers=[]
        for name,patch,mask in self.collector_patterns:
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

    def drop_points(self):
        """Dùng frame và ONNX để lập điểm thả quân, giữ riêng các điểm phép thường và Rage."""
        if self.zone is None:
            raise RuntimeError("Thiếu deploy_zone.onnx; không suy đoán tọa độ thả quân.")
        points, self.spell_points, self.rage_points = plan_deployment(self.zone, self.bgr, self.resource_hits)
        return points
