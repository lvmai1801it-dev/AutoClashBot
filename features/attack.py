"""Vòng Battle thường: một thao tác đã xác minh trên mỗi khung hình."""
from collections.abc import Callable
from dataclasses import dataclass
import logging
from time import perf_counter_ns

import numpy as np

from system.clock import now
from vision.screen import CARD_X

log = logging.getLogger("coc.ATTACK")
CHEST_WAIT_SKIP = "CHEST_WAIT_SKIP"
CHEST_ACTIONS = {
    "STAR_BONUS_CLAIM": ((430, 540), "Nhận quà Star Bonus", (CHEST_WAIT_SKIP, "CHEST_OPENING", "CHEST_SKIP_CONFIRM")),
    "CHEST_OPENING": ((804, 560), "Bỏ qua hiệu ứng mở rương", ("CHEST_SKIP_CONFIRM", "HOME")),
    "CHEST_SKIP_CONFIRM": ((534, 443), "Xác nhận nhận quà rương", ("HOME",)),
}

@dataclass
class Pending:
    name: str
    frame_id: int
    sent_at: float
    sent_ns: int
    timeout: float
    verified: Callable[[str], bool]

class Attack:
    def __init__(self, vision, controller=None, limit=None, clock=now, reward_currency=False):
        self.vision, self.controller, self.limit, self.clock = vision, controller, limit, clock
        self.started = self.completed = 0
        self.skipped = 0
        self.consecutive_skips = 0
        self.rechecked_zone = False
        self.reward_currency = reward_currency
        self.reward_wait = None
        self.reward_bar = None
        self.active = False
        self.results = False
        self.screen = ""
        self.since = clock()
        self.pending = None
        self.hwnd = None
        self.deck = None
        self.popup_absent = 0
        self.last_id = -1
        self.points = None
        self.card = self.drops = 0
        self.engaged_at = None

    def fresh(self):
        # Resume: giữ trận và thao tác đang đợi xác minh, nhưng bỏ dữ liệu vùng thả cũ.
        self.points = None
        self.rechecked_zone = False
        self.since = self.clock()

    def _send(self, frame, cancelled, xy, name, verified, timeout):
        # Ghi dấu trước I/O: timeout hoặc hủy có thể xảy ra sau khi DOWN đã đến.
        self.pending = Pending(name, frame.id, self.clock(), perf_counter_ns(), timeout, verified)
        self.controller.click(*xy, cancelled=cancelled)
        log.info("%s | frame %d", name, frame.id)

    def step(self, frame, cancelled=lambda:False):
        if frame.id <= self.last_id:
            return False
        self.last_id = frame.id
        if self.hwnd is not None and frame.hwnd != self.hwnd:
            self.fresh()
            if self.controller and self.active:
                raise RuntimeError("Render HWND đã đổi trong trận; dừng để xác minh lại, không gửi thao tác cũ.")
        self.hwnd = frame.hwnd
        state = self.vision.read(frame)
        tick = self.clock()
        if self.screen != state:
            self.screen, self.since = state, tick
            log.info("Màn hình: %s", state)
        if not self.controller or cancelled():
            return False
        if state == "POPUP":
            if self.vision.popup not in ("reward","reward_end"):
                raise RuntimeError("Mất kết nối hoặc cần tải lại; dừng an toàn, không tự đăng nhập.")
            self.popup_absent=0
            if self.reward_wait is not None:
                width=self.vision.reward_progress()
                if width is not None and (self.reward_bar is None or abs(width-self.reward_bar)>=5):
                    log.debug("Đếm ngược popup thưởng: %d px; không phát lại click",width)
                    self.reward_bar=width
                # Một số bộ chọn chỉ đóng khi hết countdown. Chờ frame mới, không chặn phím hay click lại.
                if tick-self.reward_wait>24:
                    self.vision.save_reward_stall()
                    raise RuntimeError("Popup thưởng chưa đóng sau hết thời hạn chờ; không nhận lại.")
                return False
            target = self.vision.reward_target() if self.reward_currency else None
            if not target:
                if tick-self.since > 8:
                    raise RuntimeError("Popup thưởng chưa có lựa chọn đã xác minh.")
                return False
            self.reward_wait=tick
            self.reward_bar=self.vision.reward_progress()
            self.controller.click(*target,cancelled=cancelled)
            log.info("Đã gửi lựa chọn thưởng tại %s, đang xác minh popup đóng.", target)
            return False
        if self.reward_wait is not None:
            self.popup_absent+=1
            if self.popup_absent < 2:return False
            self.reward_wait=None
            self.reward_bar=None
            log.info("Popup thưởng đã đóng.")
            return False
        if self.pending:
            p = self.pending
            if frame.id > p.frame_id and frame.started_ns >= p.sent_ns and p.verified(state):
                log.debug("Đã xác nhận %s trên frame %d", p.name, frame.id)
                self.pending = None
                return False
            if tick-p.sent_at > p.timeout:
                if any(p.name == action[1] for action in CHEST_ACTIONS.values()):
                    self.vision.save_reward_stall()
                raise RuntimeError(f"Không xác minh được {p.name}; không gửi lại.")
            elif state != "BATTLE_RESULT":
                return False
            elif p.name not in ("Chọn ô quân", "Thả quân"):
                return False
            else:
                # Trận kết thúc là tín hiệu UI mới có thể đến ngay giữa lúc xác minh quân.
                self.pending = None
        if state == CHEST_WAIT_SKIP and (not self.active or self.results):
            if self.reward_currency and tick-self.since > 75:
                self.vision.save_reward_stall()
                raise RuntimeError("Nút Skip của rương chưa xuất hiện; không bấm khi chưa xác minh.")
            return False
        if state in CHEST_ACTIONS and (not self.active or self.results):
            if self.reward_currency:
                xy, name, next_states = CHEST_ACTIONS[state]
                self._send(frame, cancelled, xy, name, lambda s: s in next_states,
                           30 if state == "STAR_BONUS_CLAIM" else 12)
            return False
        if state == "HOME":
            if self.active:
                if not self.results:
                    raise RuntimeError("Trở về HOME mà chưa thấy kết quả; không tính trận thành công.")
                self.completed += 1
                self.active = self.results = False
                self.card = self.drops = 0
                self.points = self.engaged_at = self.deck = None
                self.rechecked_zone = False
                log.info("Hoàn thành trận số %d", self.completed)
            if self.limit is not None and self.started >= self.limit:
                return True
            self._send(frame,cancelled,(64,675),"Mở Battle thường",lambda s:s=="ATTACK_MENU",5)
        elif state == "ATTACK_MENU" and not self.active:
            self._send(frame,cancelled,(146,494),"Tìm trận Battle thường",lambda s:s=="ARMY_CONFIRM",6)
        elif state == "ARMY_CONFIRM" and not self.active:
            if self.limit is not None and self.started >= self.limit:
                return True
            self.started += 1
            self.active = True
            self._send(frame,cancelled,(725,535),f"Xác nhận tìm trận số {self.started}",
                       lambda s:s in ("SEARCHING","OPPONENT_FOUND","IN_BATTLE"),15)
        elif state in ("OPPONENT_FOUND","IN_BATTLE") and self.active:
            if self.engaged_at is None:
                self.engaged_at = tick
            self._deploy(state,frame,cancelled)
        elif state == "BATTLE_RESULT" and self.active:
            self.results = True
            self._send(frame,cancelled,self.vision.return_button,"Trở về làng",lambda s:s=="HOME" or s == CHEST_WAIT_SKIP or s in CHEST_ACTIONS,18)
        elif state in ("SEARCHING","LOADING","UNKNOWN"):
            if tick-self.since > {"SEARCHING":60,"LOADING":20,"UNKNOWN":8}[state]:
                raise RuntimeError(f"{state} quá thời hạn; không bấm khi chưa xác minh màn hình.")
        else:
            raise RuntimeError(f"Không khớp tiến trình: {state}; chỉ bắt đầu ở HOME.")
        if self.engaged_at is not None and tick-self.engaged_at > 225:
            raise RuntimeError("Không nhận được kết quả trận trong thời hạn.")
        return False

    def _deploy(self, state, frame, cancelled):
        if self.deck is None:
            self.deck=self.vision.deck()
            log.info("Thanh quân: %s", ", ".join(name for _,_,name in self.deck))
        if self.card >= len(self.deck):
            return
        if self.points is None:
            self.points = self.vision.drop_points()
            if not self.points and state=="OPPONENT_FOUND" and not self.rechecked_zone:
                # The scout label may appear one frame before the map is fully visible.
                self.rechecked_zone = True
                self.points = None
                log.info("Chưa đủ dấu hiệu collector; đối chiếu thêm một frame mới.")
            return  # Lấy frame mới sau suy luận trước khi quyết định bấm bất kỳ nút nào.
        if not self.points:
            if state != "OPPONENT_FOUND" or self.drops:
                raise RuntimeError("Không có điểm phía collector và không còn ở màn trinh sát; không thao tác.")
            if self.consecutive_skips >= 2 or (self.limit is not None and self.started >= self.limit):
                raise RuntimeError("Đã đạt giới hạn bỏ qua/tìm đối thủ; không mở thêm trận.")
            old=self.vision.scout_stamp()
            self.skipped += 1
            self.consecutive_skips += 1
            self.started += 1
            self.deck = self.points = self.engaged_at = None
            self.rechecked_zone = False
            self.card = self.drops = 0
            self._send(frame,cancelled,(778,568),"Bỏ qua đối thủ thiếu cụm collector",
                       lambda s:s=="SEARCHING" or (s=="OPPONENT_FOUND" and
                           np.abs(self.vision.scout_stamp().astype(np.int16)-old).mean()>22),12)
            return
        self.consecutive_skips=0
        i,role,name=self.deck[self.card]
        troop=role=="troops"
        if troop and not self.vision.remaining(i):
            self.card += 1
            return
        if not self.vision.known(i,role,name):
            raise RuntimeError(f"Không xác minh được ô {name}.")
        live = ("OPPONENT_FOUND","IN_BATTLE")
        if not self.vision.selected(i):
            return self._send(frame,cancelled,(CARD_X[i],690),"Chọn ô quân",
                              lambda s:s in live and self.vision.selected(i),2.5)
        if self.drops >= 60:
            raise RuntimeError("Đã chạm giới hạn thao tác trong trận, không tiếp tục thả.")
        pt = self.points[self.drops%len(self.points)]
        old = self.vision.troop_count_mark(i) if troop else self.vision.hero_mark(i)
        def deployed(s):
            if s not in live:
                return False
            if troop:
                changed = np.count_nonzero(self.vision.troop_count_mark(i) != old) >= 15
                return not self.vision.remaining(i) or changed
            return np.abs(self.vision.hero_mark(i).astype(np.int16)-old).mean() >= 13
        self.drops += 1
        if not troop:
            self.card += 1
        log.info("Thả %s từ ô %d tại %s", name,i+1,pt)
        self._send(frame,cancelled,pt,"Thả quân",deployed,3)
