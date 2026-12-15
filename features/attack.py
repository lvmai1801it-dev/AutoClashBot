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
    def __init__(self, vision, controller=None, limit=None, clock=now, reward_currency=False, loot_min=None):
        self.vision, self.controller, self.limit, self.clock = vision, controller, limit, clock
        self.started = self.completed = 0
        self.skipped = 0
        self.consecutive_skips = 0
        self.rechecked_zone = False
        self.reward_currency = reward_currency
        self.loot_min = loot_min or {}
        self.loot_ok = not any(self.loot_min.values())
        self.loot_probe = self.loot_since = None
        self.reward_wait = None
        self.reward_troop = self.event_reward = self.reward_probe = None
        self.reward_bar = None
        self.active = False
        self.results = False
        self.screen = ""
        self.since = clock()
        self.pending = None
        self.hwnd = None
        self.deck = self.deck_probe = None
        self.popup_absent = 0
        self.last_id = -1
        self.points = None
        self.card = self.drops = 0
        self.count_unread_since = None
        self.engaged_at = None

    def fresh(self):
        # Resume: giữ trận và thao tác đang đợi xác minh, nhưng bỏ dữ liệu vùng thả cũ.
        self.points = self.deck_probe = None
        self.count_unread_since = None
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
            if state == "HOME":
                log.info("OCR tài nguyên làng: %s", self.vision.resources())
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
            # The title arrives before the cards finish sliding into their hitboxes.
            if tick-self.since < 1.6:
                return False
            target = self.vision.reward_target() if self.reward_currency else None
            if not target:
                self.reward_probe = None
                if tick-self.since > 8:
                    raise RuntimeError("Popup thưởng chưa có lựa chọn đã xác minh.")
                return False
            if target != self.reward_probe:
                self.reward_probe = target
                return False
            self.reward_probe = None
            xy, self.reward_troop = target
            self.reward_wait=tick
            self.reward_bar=self.vision.reward_progress()
            self.controller.click(*xy,cancelled=cancelled)
            log.info("Đã gửi lựa chọn thưởng tại %s, đang xác minh popup đóng.", xy)
            return False
        if self.reward_wait is not None:
            self.popup_absent+=1
            if self.popup_absent < 2:return False
            self.reward_wait=None
            self.reward_bar=None
            if self.reward_troop and self.active:
                self.event_reward = (self.reward_troop, tick + 2.5, ())
            self.reward_troop = None
            log.info("Popup thưởng đã đóng.")
            return False
        self.reward_probe = None
        if self.pending and self.pending.name == "Mở Battle thường" and (
            state == CHEST_WAIT_SKIP or state in CHEST_ACTIONS
        ):
            # Return Home can briefly expose Battle before a queued chest appears.
            self.pending = None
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
                self.count_unread_since = None
                self.points = self.engaged_at = self.deck = self.deck_probe = None
                self.rechecked_zone = False
                self.event_reward = None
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
            self.loot_ok = not any(self.loot_min.values())
            self.loot_probe = self.loot_since = None
            self.active = True
            self._send(frame,cancelled,(725,535),f"Xác nhận tìm trận số {self.started}",
                       lambda s:s in ("SEARCHING","OPPONENT_FOUND","IN_BATTLE"),60)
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

    def _next(self, frame, cancelled, reason):
        if self.consecutive_skips >= 2 or (self.limit is not None and self.started >= self.limit):
            raise RuntimeError("Đã đạt giới hạn bỏ qua/tìm đối thủ; không mở thêm trận.")
        old=self.vision.scout_stamp()
        self.skipped += 1
        self.consecutive_skips += 1
        self.started += 1
        self.deck = self.points = self.engaged_at = None
        self.loot_ok = not any(self.loot_min.values())
        self.loot_probe = self.loot_since = None
        self.rechecked_zone = False
        self.card = self.drops = 0
        self._send(frame,cancelled,(778,568),reason,
                   lambda s:s=="SEARCHING" or (s=="OPPONENT_FOUND" and
                       np.abs(self.vision.scout_stamp().astype(np.int16)-old).mean()>22),12)

    def _deploy(self, state, frame, cancelled):
        if state == "IN_BATTLE" and self.event_reward and self.deck is not None:
            name, deadline, previous = self.event_reward
            slots = self.vision.event_slots(name)
            if len(slots) == 1 and slots == previous:
                card = (slots[0], "troops", name)
                if card not in self.deck[self.card:]:
                    self.deck.append(card)
                self.event_reward = None
                log.info("Đã xác minh lính sự kiện %s ở ô %d sau popup.", name, slots[0]+1)
            elif self.clock() >= deadline:
                self.event_reward = None
                log.info("Không thấy ô lính sự kiện %s đã xác minh; không thả.", name)
            else:
                self.event_reward = (name, deadline, slots)
            return
        if self.deck is not None and self.card >= len(self.deck):
            return
        if not self.loot_ok:
            if state != "OPPONENT_FOUND":
                raise RuntimeError("Đã vào trận trước khi xác minh OCR loot; không thả quân.")
            now = self.clock()
            if self.loot_since is None:
                self.loot_since = now
            loot = self.vision.resources(enemy=True)
            readable = all(loot.get(key) is not None for key,minimum in self.loot_min.items() if minimum)
            if readable and loot == self.loot_probe:
                self.loot_ok = all(loot.get(key, 0) >= minimum for key,minimum in self.loot_min.items() if minimum)
                log.info("OCR loot=%s | ngưỡng=%s | %s",loot,self.loot_min,
                         "ĐẠT" if self.loot_ok else "KHÔNG ĐẠT")
                if not self.loot_ok:
                    self._next(frame,cancelled,"Bỏ qua đối thủ không đạt ngưỡng loot")
                return
            self.loot_probe = loot if readable else None
            if now-self.loot_since > 4:
                self._next(frame,cancelled,"Bỏ qua đối thủ chưa xác minh được OCR loot")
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
            self._next(frame,cancelled,"Bỏ qua đối thủ thiếu cụm collector")
            return
        self.consecutive_skips=0
        if self.deck is None:
            deck = self.vision.deck()
            # Scout can be visible before clouds uncover the rightmost cards.
            if deck != self.deck_probe:
                self.deck_probe = deck
                return
            self.deck, self.deck_probe = deck, None
            if any(role == "spells" for _,role,_ in self.deck) and not self.vision.spell_points:
                raise RuntimeError("No verified spell targets inside the base.")
            log.info("Thanh quân: %s", ", ".join(name for _,_,name in self.deck))
            log.info("OCR tài nguyên đối thủ: %s", self.vision.resources(enemy=True))
        i,role,name=self.deck[self.card]
        counted=role in ("troops","spells")
        if counted:
            count = self.vision.troop_count(i)
            if count is None:
                tick = self.clock()
                if self.count_unread_since is None:
                    self.count_unread_since = tick
                elif tick-self.count_unread_since > 2.5:
                    raise RuntimeError(f"OCR không xác minh được số quân ô {i+1}; không thả.")
                return
            self.count_unread_since = None
            if count == 0:
                self.card += 1
                return
        if not self.vision.known(i,role,name):
            raise RuntimeError(f"Không xác minh được ô {name}.")
        live = ("OPPONENT_FOUND","IN_BATTLE")
        if not self.vision.selected(i):
            xy = (CARD_X[i]-9,666) if name in ("warden","warden_live") else (CARD_X[i],690)
            return self._send(frame,cancelled,xy,"Chọn ô quân",
                              lambda s:s in live and self.vision.selected(i),2.5)
        if self.drops >= 60:
            raise RuntimeError("Đã chạm giới hạn thao tác trong trận, không tiếp tục thả.")
        points = self.vision.spell_points if role == "spells" else self.points
        if not points:
            raise RuntimeError("No verified spell targets inside the base.")
        pt = points[self.drops%len(points)]
        old = count if counted else self.vision.hero_mark(i)
        def deployed(s):
            if s not in live:
                return False
            if counted:
                remaining = self.vision.troop_count(i)
                if remaining == old-1:
                    if role == "spells":
                        log.info("Verified %s: x%d -> x%d", name, old, remaining)
                    return True
                return False
            return np.abs(self.vision.hero_mark(i).astype(np.int16)-old).mean() >= 13
        self.drops += 1
        if not counted:
            self.card += 1
        log.info("Thả %s từ ô %d tại %s", name,i+1,pt)
        self._send(frame,cancelled,pt,"Thả quân",deployed,3)
