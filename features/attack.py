"""Vòng Battle thường: một thao tác đã xác minh trên mỗi khung hình."""
from collections.abc import Callable
from dataclasses import dataclass
import logging
from time import perf_counter_ns

import numpy as np

from system.clock import now
from features.deploy import check_loot, deploy, skip_card
from features.reward import ARMY_BAR, handle_reward

log = logging.getLogger("coc.ATTACK")
BATTLE_HUD = (0, 532, 860, 727)
BATTLE_LIMIT = 225
CHEST_WAIT_SKIP = "CHEST_WAIT_SKIP"
HOME_ACTIONS = {
    "HOME_EVENT_DISMISS": ((430, 535), "Dismiss home event announcement", ("HOME",)),
    "STAR_BONUS_CLAIM": ((430, 540), "Nhận quà Star Bonus", (CHEST_WAIT_SKIP, "CHEST_OPENING", "CHEST_SKIP_CONFIRM")),
    "CHEST_OPENING": ((804, 560), "Bỏ qua hiệu ứng mở rương", ("CHEST_SKIP_CONFIRM", "HOME")),
    "CHEST_SKIP_CONFIRM": ((534, 443), "Xác nhận nhận quà rương", ("HOME",)),
}

@dataclass
class Pending:
    """Thao tác đã gửi kèm frame, thời hạn và điều kiện kiểm chứng trên frame sau."""
    name: str
    frame_id: int
    sent_at: float
    sent_ns: int
    timeout: float
    verified: Callable[[str], bool]
    can_retry: Callable[[str], bool] | None = None

class Attack:
    """Điều phối Battle thường từ làng đến về làng, giữ hạn mức và kết quả đã xác minh."""
    def __init__(self, vision, controller=None, limit=None, clock=now, reward_currency=False, loot_min=None, zoom_out=None, storage=None, search_only=False, loot_mode="and"):
        """Khởi tạo trạng thái phiên, giới hạn tìm trận và cách nhận thưởng, điều kiện tài nguyên và bộ đếm OCR trinh sát."""
        self.vision, self.controller, self.limit, self.clock = vision, controller, limit, clock
        self.zoom_out, self.storage = zoom_out, storage
        self.search_only = search_only
        self.scout_maps = []
        self.scout_retries = self.ocr_verified = 0
        self.scout_exit = False
        self.search_sent = 0.
        self.started = self.completed = self.partial = 0
        self.reward_currency = reward_currency
        self.loot_min, self.loot_mode = loot_min or {}, loot_mode
        self.reward_wait = self.reward_troop = self.reward_probe = None
        self.reward_unverified = False
        self.popup_absent = self.menu_attempts = 0
        self.active = self.results = False
        self.screen = ""
        self.since = clock()
        self.pending = self.hwnd = None
        self.last_id = -1
        self.verified_heroes = {}
        self.verified_hero_slots = set()
        self.unresolved_cards = set()
        self.rage_attempted = []
        self.rage_used = []
        self._reset_battle()

    def fresh(self):
        # Resume: giữ trận và thao tác đang đợi xác minh, nhưng bỏ dữ liệu vùng thả cũ.
        """Bỏ mẫu OCR/nhận diện tạm khi tiếp tục, giữ trận và lệnh đang chờ kiểm chứng."""
        self.points = self.deck_probe = self.selected_card = None
        self.count_unread_since = self.loot_probe = self.loot_since = None
        self.rechecked_zone = False
        self.since = self.clock()
        if self.storage:
            self.storage.fresh()

    def _send(self, frame, cancelled, xy, name, verified, timeout, *, can_retry=None):
        # Ghi dấu trước I/O: timeout hoặc hủy có thể xảy ra sau khi DOWN đã đến.
        """Ghi thao tác đang chờ trước khi gửi; dùng frame và điều kiện đã truyền để xác minh sau."""
        self.pending = Pending(name, frame.id, self.clock(), perf_counter_ns(), timeout, verified, can_retry)
        self.controller.click(*xy, cancelled=cancelled)
        log.info("%s | frame %d", name, frame.id)

    def step(self, frame, cancelled=lambda:False):
        """Xử lý theo màn hình của frame mới; trả True khi đã đến lúc dừng phiên đánh."""
        if frame.id <= self.last_id:
            return False
        self.last_id = frame.id
        if self.hwnd is not None and frame.hwnd != self.hwnd:
            self.fresh()
            self.verified_hero_slots.clear()
            if self.storage:
                self.storage.invalidate()
            log.info("Render HWND reacquired; checking fresh state before any new action.")
        self.hwnd = frame.hwnd
        started = perf_counter_ns()
        state = self.vision.read(frame)
        if self.search_only:
            log.debug("Search frame=%d state=%s capture_ms=%.3f detection_ms=%.3f",
                      frame.id,state,frame.duration_ns/1e6,(perf_counter_ns()-started)/1e6)
        tick = self.clock()
        if self.screen != state:
            self.screen, self.since = state, tick
            log.info("Màn hình: %s", state)
            if self.storage:
                if state in ("ATTACK_MENU", "BATTLE_RESULT"):
                    self.storage.left_home()
                elif not self.active and state == "LOADING":
                    self.storage.invalidate()
                elif state != "HOME":
                    self.storage.suspend_ocr()
        if not self.controller or cancelled():
            return False
        # Giới hạn 0 không cho phép bất kỳ thao tác Battle nào, kể cả ở ARMY_CONFIRM.
        if self.limit == 0 and state != "HOME":
            return False
        if self.active and (self.search_only or not self.loot_ok):
            return self._search(frame, state, tick, cancelled)
        if self._wait_for_battle_screen(state, frame, tick):
            return False
        if handle_reward(self, state, frame, tick, cancelled):
            return False
        if self._wait_for_action(state, frame, tick):
            return False
        if self.recovering_at is not None and state in ("IN_BATTLE", "BATTLE_RESULT", "HOME"):
            log.info("Battle recovery verified %s in %.3f s.", state, tick-self.recovering_at)
            self.vision.evidence(self.started, f"recovery_after_{frame.id}",
                                 BATTLE_HUD if state == "IN_BATTLE" else (365, 566, 497, 616)
                                 if state == "BATTLE_RESULT" else (21, 695, 89, 719))
            self.recovering_at = None
            if state == "IN_BATTLE" and self.deck is not None:
                self.card = len(self.deck)
                self.deck_probe = self.selected_card = None
                self.verified_hero_slots.clear()
                self.army_scanned = False
        if state == CHEST_WAIT_SKIP and (not self.active or self.results):
            if self.reward_currency and tick-self.since > 75:
                self.vision.save_reward_stall()
                raise RuntimeError("Nút Skip của rương chưa xuất hiện; không bấm khi chưa xác minh.")
            return False
        if state in HOME_ACTIONS and (not self.active or self.results):
            if self.reward_currency or state == "HOME_EVENT_DISMISS":
                xy, name, next_states = HOME_ACTIONS[state]
                self._send(frame, cancelled, xy, name, lambda s: s in next_states,
                           30 if state == "STAR_BONUS_CLAIM" else 12)
            return False
        if state == "HOME":
            if self.active:
                self.degraded |= not self.results
                self.vision.evidence(self.started, "home_verified", (21, 695, 89, 719))
                if self.degraded:
                    self.partial += 1
                    log.warning("Returned home after partial battle; not counted as passed (%d).",self.partial)
                else:
                    self.completed += 1
                    log.info("Hoàn thành trận số %d", self.completed)
                self.active = self.results = False
                self._reset_battle()
            if self.storage and not self.storage.step(frame, cancelled, home_verified=True):
                return False
            if self.limit == 0:
                return False
            if self.limit is not None and self.started >= self.limit:
                return True
            if self.started and tick-self.since < .5:
                return False
            self.menu_attempts += 1
            self._send(frame,cancelled,(64,675),"Mở Battle thường",lambda s:s=="ATTACK_MENU",5)
        elif state == "ATTACK_MENU" and not self.active:
            self.menu_attempts = 0
            self._send(frame,cancelled,(146,494),"Tìm trận Battle thường",lambda s:s=="ARMY_CONFIRM",6)
        elif state == "ARMY_CONFIRM" and not self.active:
            if self.limit is not None and self.started >= self.limit:
                return True
            self.started += 1
            log.info("Search budget reserved: %d/%s (Find)", self.started, self.limit)
            self._reset_battle()
            self.active = True
            self.search_sent = tick
            self._send(frame,cancelled,(725,535),f"Xác nhận tìm trận số {self.started}",
                       lambda s:s in ("SEARCHING","OPPONENT_FOUND","IN_BATTLE"),60)
        elif state in ("OPPONENT_FOUND","IN_BATTLE") and self.active:
            if self.engaged_at is None:
                self.engaged_at = tick
            deploy(self, state, frame, cancelled)
        elif state == "BATTLE_RESULT" and self.active:
            if (self.event_reward or not self.army_scanned or not self.verified_troops
                    or self.unresolved_cards or self.card < len(self.deck or ())):
                self.degraded = True
                log.warning("Incomplete deployment: verified troops=%d, slots=%d/%d, pending event=%s",
                            self.verified_troops,self.card,len(self.deck or ()),bool(self.event_reward))
                log.warning("Final army scan complete=%s; unresolved=%s",
                            self.army_scanned,sorted(self.unresolved_cards))
            self.vision.evidence(self.started, "battle_result", (365, 566, 497, 616))
            self.results = True
            self._send(frame,cancelled,self.vision.return_button,"Trở về làng",lambda s:s=="HOME" or s == CHEST_WAIT_SKIP or s in HOME_ACTIONS,18)
        elif state in ("SEARCHING","LOADING","UNKNOWN"):
            if tick-self.since > {"SEARCHING":60,"LOADING":20,"UNKNOWN":8}[state]:
                raise RuntimeError(f"{state} quá thời hạn; không bấm khi chưa xác minh màn hình.")
        else:
            raise RuntimeError(f"Không khớp tiến trình: {state}; chỉ bắt đầu ở HOME.")
        if self.engaged_at is not None and tick-self.engaged_at > BATTLE_LIMIT:
            raise RuntimeError("Không nhận được kết quả trận trong thời hạn.")
        return False

    def _search(self, frame, state, tick, cancelled):
        """Xác minh loot trước khi cho đánh; chỉ Next hoặc thoát ngay trong nhánh trinh sát."""
        if self._wait_for_action(state, frame, tick):
            return False
        if state == "HOME" and self.scout_exit:
            if self.storage and not self.storage.step(frame, cancelled, home_verified=True):
                return False
            seen = len(self.scout_maps)
            log.info("[SEARCH] HOME searches_started=%d opponents_seen=%d "
                     "ocr_verified=%d ocr_unreadable=%d deployment=0 ocr_result=%s",
                     self.started, seen, self.ocr_verified, seen - self.ocr_verified,
                     "VERIFIED" if self.ocr_verified == self.started == self.limit else "PARTIAL")
            return True
        if state == "BATTLE_RESULT" and self.scout_exit:
            self._send(frame,cancelled,self.vision.return_button,"Search Return Home",lambda s:s=="HOME",18)
            return False
        if state == "IN_BATTLE" and not self.scout_exit:
            # Nếu hết đồng hồ trinh sát, chỉ bấm nút thoát xác minh từ UI; không chạm thanh quân.
            end=self.vision.locate("battle_surrender", (13,537,126,609), .93)
            if end:
                self.scout_exit = True
                self._send(frame,cancelled,end,"Search exit unexpected battle",
                           lambda s:s in ("BATTLE_RESULT","HOME"),12)
                return False
        if state in ("POPUP","IN_BATTLE") or tick-self.search_sent > 60:
            self.vision.save_reward_stall("search-state")
            raise RuntimeError(f"Trinh sát: không xác minh được tiến trình ({state}); không triển khai quân.")
        if self.scout_exit or state != "OPPONENT_FOUND":
            self.loot_probe = None
            return False
        buttons = self.vision.scout_buttons()
        if not buttons or not self.vision.scout_clear():
            self.loot_probe = None
            return False
        stamp = self.vision.camera_stamp().astype(np.int16)
        if any(np.abs(stamp-old).mean() < 12 for old in self.scout_maps):
            self.loot_probe = None
            return False
        if self.loot_since is None:
            self.loot_since = tick
        began = perf_counter_ns()
        loot = self.vision.resources(enemy=True)
        duration = (perf_counter_ns()-began)/1e6
        verified = {key: value if self.loot_probe and self.loot_probe.get(key) == value else None
                    for key, value in loot.items()}
        self.loot_probe = loot
        decision = check_loot(verified, self.loot_min, self.loot_mode)
        stable = all(value is not None for value in verified.values())
        # Search Only giữ số ở các ô lọc để đối chiếu cả AND và OR; ô tắt không chặn quyết định.
        enabled = [key for key, minimum in self.loot_min.items() if minimum]
        missing_sample = self.search_only and any(verified.get(key) is None for key in (enabled or loot))
        if (decision == "UNREADABLE" or missing_sample) and tick-self.loot_since < 4:
            self.scout_retries += 1
            return False
        number = len(self.scout_maps) + 1
        self.vision.scout_evidence(number, verified, duration)
        if cancelled():
            return False
        self.scout_maps.append(stamp)
        self.ocr_verified += int(stable)
        log.info("[SEARCH] Opponent %02d/%d frame=%d loot=%s ocr_ms=%.3f load_ms=%.1f retries=%d "
                 "status=%s decision=%s mode=%s min=%s",
                 number,self.limit,frame.id,verified,duration,(self.loot_since-self.search_sent)*1000,
                 self.scout_retries,"VERIFIED" if stable else "UNREADABLE",
                 decision,self.loot_mode,self.loot_min)
        if decision == "ACCEPT" and not self.search_only:
            self.loot_ok = True
        elif self.started < self.limit and self.vision.scout_next_cost_is_gold(buttons[0]):
            self._next(frame,cancelled,tick,buttons[0])
        else:
            if self.started < self.limit:
                log.warning("Search Next không xác minh được phí Gold; chỉ thoát, không tìm thêm.")
            self.scout_exit = True
            self.search_sent = tick
            self._send(frame,cancelled,buttons[1],"Search End Battle",
                       lambda s:s in ("BATTLE_RESULT","HOME"),12)
        return False

    def _next(self, frame, cancelled, tick, point):
        """Gửi một Next đã xác minh UI; đợi bản đồ mới đã rõ trước khi đọc OCR."""
        if self.pending or self.started >= self.limit:
            return
        self.started += 1
        self.search_sent = tick
        self.scout_retries = 0
        log.info("Search budget reserved: %d/%s (Next)", self.started, self.limit)
        self._reset_battle()
        self._send(frame,cancelled,point,"Search Next",
                   lambda s:s=="OPPONENT_FOUND" and self.vision.scout_buttons() and self.vision.scout_clear()
                   and np.abs(self.vision.camera_stamp().astype(np.int16)-self.scout_maps[-1]).mean()>=12,12)

    def _reset_battle(self):
        """Xóa trạng thái triển khai của một trận mà không đặt lại số lượt của phiên."""
        self.degraded = self.army_scanned = self.zoomed = self.rechecked_zone = False
        self.card = self.drops = self.verified_troops = self.rescans = 0
        self.points = self.deck = self.deck_probe = self.selected_card = None
        self.zoom_probe = self.retry_card = self.count_unread_since = None
        self.engaged_at = self.recovering_at = self.event_reward = None
        self.loot_ok = not any(self.loot_min.values())
        self.loot_probe = self.loot_since = None
        self.rage_used.clear()
        self.rage_attempted.clear()
        self.verified_heroes.clear()
        self.verified_hero_slots.clear()
        self.unresolved_cards.clear()

    def _wait_for_action(self, state, frame, tick):
        """Kiểm chứng lệnh trên frame mới; chặn thao tác mới khi còn đợi hoặc đã quá hạn."""
        if self.pending and self.pending.name == "Mở Battle thường" and (
            state == CHEST_WAIT_SKIP or state in HOME_ACTIONS
        ):
            # Return Home can briefly expose Battle before a queued chest appears.
            self.pending = None
            self.menu_attempts = 0
            return True
        if self.pending:
            p = self.pending
            if frame.id > p.frame_id and frame.started_ns >= p.sent_ns and p.verified(state):
                log.debug("Đã xác nhận %s trên frame %d", p.name, frame.id)
                self.pending = None
                return True
            card_action = p.name in ("Chọn ô quân", "Thả quân")
            if (card_action and state in ("OPPONENT_FOUND","IN_BATTLE","BATTLE_RESULT")
                    and (tick-p.sent_at > p.timeout or state == "BATTLE_RESULT")):
                self.pending = None
                if p.can_retry and p.can_retry(state):
                    log.warning("Drop did not decrement on fresh frames; trying one other verified troop point.")
                    return True
                skip_card(self, f"{p.name}: not verified; no retry")
                if state != "BATTLE_RESULT":
                    return True
            elif tick-p.sent_at > p.timeout:
                if p.name == "Mở Battle thường":
                    if state == "HOME" and tick-self.since >= .5 and self.menu_attempts == 1:
                        self.pending = None
                        log.warning("Battle menu not open; retrying one verified, free HOME tap.")
                        return True
                    if state in ("UNKNOWN","LOADING","HOME") and tick-p.sent_at <= p.timeout+4:
                        if state != "HOME" or tick-self.since < .5:
                            return True
                    self.vision.save_reward_stall("battle-menu")
                elif p.name == "Search Next":
                    self.vision.save_reward_stall("search-next")
                elif any(p.name == action[1] for action in HOME_ACTIONS.values()):
                    self.vision.save_reward_stall()
                raise RuntimeError(f"Không xác minh được {p.name}; không gửi lại.")
            else:
                return True
        return False

    def _wait_for_battle_screen(self, state, frame, tick):
        """Đợi màn hình trận thật sau chuyển cảnh và đánh dấu trận dở nếu chỉ thấy làng."""
        if self.engaged_at is not None:
            if state in ("UNKNOWN", "LOADING", "SEARCHING"):
                if self.pending:
                    self.pending.can_retry = None
                if self.recovering_at is None and tick-self.since >= .75:
                    self.recovering_at = self.since
                    self.vision.evidence(self.started, f"recovery_before_{frame.id}", BATTLE_HUD)
                    log.info("Battle recovery: passively waiting for a verified screen.")
                if tick-self.engaged_at >= BATTLE_LIMIT:
                    self.vision.save_reward_stall("unknown-battle")
                    raise RuntimeError("Battle recovery deadline expired; no input retry.")
                return True
            if state == "HOME" and not self.results:
                # Find briefly shows HOME behind loading, but never confirms engagement.
                if tick-self.since < .5:
                    return True
                self.pending = self.reward_wait = self.reward_troop = None
                self.degraded = True
                log.warning("Verified HOME without a battle result; recording a partial battle.")
        return False
