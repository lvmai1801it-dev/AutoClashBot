"""Vòng Battle thường: một thao tác đã xác minh trên mỗi khung hình."""
from collections.abc import Callable
from dataclasses import dataclass
import logging
from time import perf_counter_ns

import numpy as np

from system.clock import now
from vision.deployment import spread_spell_point

log = logging.getLogger("coc.ATTACK")
ARMY_BAR = (0, 619, 860, 727)
BATTLE_HUD = (0, 532, 860, 727)
FIELD = (0, 105, 860, 542)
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
    name: str
    frame_id: int
    sent_at: float
    sent_ns: int
    timeout: float
    verified: Callable[[str], bool]
    can_retry: Callable[[str], bool] | None = None

class Attack:
    def __init__(self, vision, controller=None, limit=None, clock=now, reward_currency=False, loot_min=None, zoom_out=None):
        self.vision, self.controller, self.limit, self.clock = vision, controller, limit, clock
        self.zoom_out, self.zoomed = zoom_out, False
        self.zoom_probe = None
        self.rage_used = []
        self.started = self.completed = self.partial = 0
        self.degraded = False
        self.skipped = 0
        self.consecutive_skips = 0
        self.rechecked_zone = False
        self.reward_currency = reward_currency
        self.loot_min = loot_min or {}
        self.loot_ok = not any(self.loot_min.values())
        self.loot_probe = self.loot_since = None
        self.reward_wait = None
        self.reward_unverified = False
        self.reward_troop = self.event_reward = self.reward_probe = None
        self.reward_bar = None
        self.active = False
        self.results = False
        self.screen = ""
        self.since = clock()
        self.pending = None
        self.menu_attempts = 0
        self.retry_card = None
        self.army_scanned = False
        self.rescans = 0
        self.verified_heroes = {}
        self.verified_hero_slots = set()
        self.unresolved_cards = set()
        self.hwnd = None
        self.deck = self.deck_probe = self.selected_card = None
        self.popup_absent = 0
        self.last_id = -1
        self.points = None
        self.card = self.drops = self.verified_troops = 0
        self.count_unread_since = None
        self.engaged_at = self.recovering_at = None

    def fresh(self):
        # Resume: giữ trận và thao tác đang đợi xác minh, nhưng bỏ dữ liệu vùng thả cũ.
        self.points = self.deck_probe = self.selected_card = None
        self.count_unread_since = None
        self.rechecked_zone = False
        self.since = self.clock()

    def _send(self, frame, cancelled, xy, name, verified, timeout, *, can_retry=None):
        # Ghi dấu trước I/O: timeout hoặc hủy có thể xảy ra sau khi DOWN đã đến.
        self.pending = Pending(name, frame.id, self.clock(), perf_counter_ns(), timeout, verified, can_retry)
        self.controller.click(*xy, cancelled=cancelled)
        log.info("%s | frame %d", name, frame.id)

    def _skip_card(self, reason):
        self.selected_card = None
        slot,role,name = self.deck[self.card]
        self.unresolved_cards.add((role,name))
        log.warning("Skipped army slot %d: %s",slot+1,reason)
        self.vision.save_army_sample(slot)
        self.card += 1
        self.count_unread_since = None

    def step(self, frame, cancelled=lambda:False):
        if frame.id <= self.last_id:
            return False
        self.last_id = frame.id
        if self.hwnd is not None and frame.hwnd != self.hwnd:
            self.fresh()
            self.verified_hero_slots.clear()
            log.info("Render HWND reacquired; checking fresh state before any new action.")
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
                return False
            if state == "HOME" and not self.results:
                # Find briefly shows HOME behind loading, but never confirms engagement.
                if tick-self.since < .5:
                    return False
                self.pending = self.reward_wait = self.reward_troop = None
                self.degraded = True
                log.warning("Verified HOME without a battle result; recording a partial battle.")
        if state == "POPUP":
            self.selected_card = None
            if self.active and self.deck is not None and self.vision.popup == "reward":
                if self.pending and self.pending.name in ("Chọn ô quân", "Thả quân"):
                    if self.pending.name == "Thả quân" and self.card < len(self.deck):
                        self.unresolved_cards.add(self.deck[self.card][1:])
                    self.pending = None
                self.card = len(self.deck)
                self.verified_hero_slots.clear()  # A reward can shift every slot.
                self.army_scanned = False
                self.deck_probe = None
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
                elapsed = tick-self.since
                # The recognized battle reward is timed; the bar can vanish before the overlay.
                if self.vision.popup == "reward":
                    if elapsed > 8 and not self.reward_unverified:
                        self.vision.save_reward_stall()
                        self.reward_unverified = self.degraded = True
                        log.warning("Timed reward not identified; waiting without clicking.")
                    if elapsed <= 24:
                        return False
                if elapsed > 8:
                    raise RuntimeError("Popup thưởng chưa có lựa chọn đã xác minh.")
                return False
            if target != self.reward_probe:
                self.reward_probe = target
                return False
            self.reward_probe = None
            xy, troop = target
            self.reward_troop = troop if self.vision.popup == "reward" else None
            self.vision.evidence(self.started, f"reward_{frame.id}", (90, 220, 775, 533))
            self.vision.evidence(self.started, f"reward_choice_{frame.id}", (90, 220, 775, 533), points=(xy,))
            self.reward_wait=tick
            self.reward_bar=self.vision.reward_progress()
            self.controller.click(*xy,cancelled=cancelled)
            log.info("Đã gửi lựa chọn thưởng tại %s, đang xác minh popup đóng.", xy)
            return False
        if self.reward_wait is not None:
            if state in ("UNKNOWN","LOADING","SEARCHING"):
                self.popup_absent = 0
                if tick-self.reward_wait > 24:
                    self.vision.save_reward_stall("reward-transition")
                    raise RuntimeError("Reward screen did not resolve; no retry.")
                return False
            self.popup_absent+=1
            if self.popup_absent < 2:return False
            self.vision.evidence(self.started, f"reward_after_{frame.id}",
                                 ARMY_BAR if state == "IN_BATTLE" else (365, 566, 497, 616))
            self.reward_wait=None
            self.reward_bar=None
            if self.reward_troop and self.active:
                self.event_reward = (self.reward_troop, tick + 2.5, ())
            self.reward_troop = None
            log.info("Popup thưởng đã đóng.")
            return False
        self.reward_probe = None
        self.reward_unverified = False
        if self.pending and self.pending.name == "Mở Battle thường" and (
            state == CHEST_WAIT_SKIP or state in HOME_ACTIONS
        ):
            # Return Home can briefly expose Battle before a queued chest appears.
            self.pending = None
            self.menu_attempts = 0
            return False
        if self.pending:
            p = self.pending
            if frame.id > p.frame_id and frame.started_ns >= p.sent_ns and p.verified(state):
                log.debug("Đã xác nhận %s trên frame %d", p.name, frame.id)
                self.pending = None
                return False
            card_action = p.name in ("Chọn ô quân", "Thả quân")
            if (card_action and state in ("OPPONENT_FOUND","IN_BATTLE","BATTLE_RESULT")
                    and (tick-p.sent_at > p.timeout or state == "BATTLE_RESULT")):
                self.pending = None
                if p.can_retry and p.can_retry(state):
                    log.warning("Drop did not decrement on fresh frames; trying one other verified troop point.")
                    return False
                self._skip_card(f"{p.name}: not verified; no retry")
                if state != "BATTLE_RESULT":
                    return False
            elif tick-p.sent_at > p.timeout:
                if p.name == "Mở Battle thường":
                    if state == "HOME" and tick-self.since >= .5 and self.menu_attempts == 1:
                        self.pending = None
                        log.warning("Battle menu not open; retrying one verified, free HOME tap.")
                        return False
                    if state in ("UNKNOWN","LOADING","HOME") and tick-p.sent_at <= p.timeout+4:
                        if state != "HOME" or tick-self.since < .5:
                            return False
                    self.vision.save_reward_stall("battle-menu")
                elif any(p.name == action[1] for action in HOME_ACTIONS.values()):
                    self.vision.save_reward_stall()
                raise RuntimeError(f"Không xác minh được {p.name}; không gửi lại.")
            else:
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
                self.card = self.drops = self.verified_troops = 0
                self.count_unread_since = None
                self.points = self.engaged_at = self.deck = self.deck_probe = self.selected_card = None
                self.rechecked_zone = False
                self.event_reward = self.retry_card = None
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
            self.degraded = False
            self.army_scanned = False
            self.rescans = 0
            self.verified_heroes.clear()
            self.verified_hero_slots.clear()
            self.unresolved_cards.clear()
            self.zoomed = False
            self.zoom_probe = None
            self.rage_used.clear()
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

    def _next(self, frame, cancelled, reason):
        if self.consecutive_skips >= 2 or (self.limit is not None and self.started >= self.limit):
            raise RuntimeError("Đã đạt giới hạn bỏ qua/tìm đối thủ; không mở thêm trận.")
        old=self.vision.scout_stamp()
        self.skipped += 1
        self.consecutive_skips += 1
        self.started += 1
        log.info("Search budget reserved: %d/%s (Next)", self.started, self.limit)
        self.degraded = False
        self.zoomed = False
        self.zoom_probe = None
        self.rage_used.clear()
        self.retry_card = None
        self.deck = self.points = self.engaged_at = self.selected_card = None
        self.loot_ok = not any(self.loot_min.values())
        self.loot_probe = self.loot_since = None
        self.rechecked_zone = False
        self.card = self.drops = self.verified_troops = 0
        self._send(frame,cancelled,(778,568),reason,
                   lambda s:s=="SEARCHING" or (s=="OPPONENT_FOUND" and
                       np.abs(self.vision.scout_stamp().astype(np.int16)-old).mean()>22),12)

    def _deploy(self, state, frame, cancelled):
        if state == "IN_BATTLE" and self.event_reward and self.deck is not None:
            name, deadline, previous = self.event_reward
            slots = self.vision.event_slots(name)
            if len(slots) == 1 and slots == previous:
                self.card = len(self.deck)
                self.deck_probe = None
                self.army_scanned = False
                self.rescans = 0
                self.event_reward = None
                log.info("Đã xác minh lính sự kiện %s ở ô %d sau popup.", name, slots[0]+1)
            elif self.clock() >= deadline:
                self.degraded = True
                self.event_reward = None
                log.info("Không thấy ô lính sự kiện %s đã xác minh; không thả.", name)
            else:
                self.event_reward = (name, deadline, slots)
            return
        if self.deck is not None and self.card >= len(self.deck):
            if state == "IN_BATTLE" and not self.army_scanned:
                self._scan_army()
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
        if self.zoom_out and not self.zoomed:
            stamp = self.vision.camera_stamp()
            tick = self.clock()
            if self.zoom_probe is None:
                if state != "OPPONENT_FOUND":
                    self.degraded = True
                    self.zoomed = True
                    log.warning("Camera not verified: battle began before zoom.")
                    return
                self.zoom_out(cancelled=cancelled)
                self.zoom_probe = stamp, None, self.clock() + .35
                log.info("Zoom out: waiting for a fresh scout frame.")
                return
            before, previous, settle = self.zoom_probe
            if tick < settle:
                return
            if previous is None or np.abs(stamp.astype(np.int16)-previous).mean() > 3:
                if tick < settle + 2:
                    self.zoom_probe = before, stamp, settle
                    return
                self.degraded = True
                log.warning("Camera still unstable after zoom; will not count as a full pass.")
            else:
                log.info("Camera stable after zoom (map change %.2f); validating ONNX geometry.",
                         np.abs(stamp.astype(np.int16)-before).mean())
            self.zoomed = True
        if self.points is None:
            self.points = self.vision.drop_points()
            if not self.points and not self.rechecked_zone:
                self.rechecked_zone = True
                self.points = None
                log.warning("No safe edge on first frame; retrying on a fresh frame.")
            if self.points:
                self.vision.evidence(self.started, "deployment_plan", FIELD, points=self.points)
            return
        if not self.points:
            raise RuntimeError("No verified ONNX deployment edge after two frames; no Next or drop.")
        self.consecutive_skips=0
        if self.deck is None:
            deck = self.vision.deck()
            # Scout can be visible before clouds uncover the rightmost cards.
            if deck != self.deck_probe:
                self.deck_probe = deck
                return
            self.deck, self.deck_probe = [], None
            for i,role,name in deck:
                if role == "unknown" or (role == "spells" and not self.vision.spell_points):
                    self.degraded = True
                    log.warning("Skipped army slot %d: unverified card or spell target",i+1)
                    if role == "unknown":
                        self.vision.save_army_sample(i)
                else:
                    self.deck.append((i,role,name))
            if not self.deck:
                self.degraded = True
                return
            self.vision.evidence(self.started, "army_before", ARMY_BAR)
            self.vision.evidence(self.started, "army_classified", ARMY_BAR,
                                 labels=[(i, name) for i,_,name in deck])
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
                    self._skip_card("unreadable quantity")
                return
            self.count_unread_since = None
            if count == 0:
                self.unresolved_cards.discard((role,name))
                self.card += 1
                return
        if role == "heroes" and self.vision.hero_health(i):
            return self._skip_card(f"{name}: ability already active; refused another tap")
        live = ("OPPONENT_FOUND","IN_BATTLE")
        if not self.vision.selected(i):
            xy = self.vision.select_position(i,role,name)
            if not xy:
                return self._skip_card(f"{name}: portrait not verified")
            def selected(s):
                if s not in live or not self.vision.selected(i):
                    return False
                self.selected_card = (i,role,name)
                return True
            return self._send(frame,cancelled,xy,"Chọn ô quân",selected,2.5)
        if self.selected_card != (i,role,name):
            if not self.vision.known(i,role,name):
                return self._skip_card(f"{name}: selected portrait not verified")
            self.selected_card = (i,role,name)
        points = self.vision.spell_points if role == "spells" else self.points
        if not points:
            raise RuntimeError("No verified spell targets inside the base.")
        if name == "rage":
            pt = spread_spell_point(points,self.rage_used)
            if pt is None:
                return self._skip_card("no unused verified Rage point")
            self.rage_used.append(pt)
        else:
            pt = points[self.drops%len(points)]
        old = count if counted else None
        health_frame = unchanged_frame = None
        stable_unchanged = False
        def deployed(s):
            nonlocal health_frame, unchanged_frame, stable_unchanged
            if s not in live:
                return False
            if counted:
                remaining = self.vision.troop_count(i)
                if remaining == old and s == "IN_BATTLE" and self.vision.selected(i):
                    stable_unchanged = unchanged_frame is not None and unchanged_frame < self.last_id
                    unchanged_frame = self.last_id
                else:
                    unchanged_frame = None
                    stable_unchanged = False
                if remaining == old-1:
                    self.retry_card = None
                    self.verified_troops += (role == "troops")
                    log.info("Verified %s slot=%d x%d -> x%d at %s", name,i+1,old,remaining,pt)
                    if remaining == 0:
                        self.unresolved_cards.discard((role,name))
                        self.card += 1
                    return True
                return False
            if s != "IN_BATTLE" or not self.vision.hero_health(i):
                health_frame = None
                return False
            if health_frame is None:
                health_frame = self.last_id
                return False
            if health_frame == self.last_id:
                return False
            self.card += 1
            self.vision.evidence(self.started, f"hero_{name}", ARMY_BAR)
            self.verified_heroes[name] = self.vision.deployed_portrait(i)
            self.verified_hero_slots.add(i)
            self.unresolved_cards.discard((role,name))
            log.info("Verified deployed hero health bar: %s slot=%d at %s",name,i+1,pt)
            return True
        def can_retry(state):
            key = (i, name, old)
            if (state != "IN_BATTLE" or not stable_unchanged or len(points)<2
                    or self.retry_card == key or self.selected_card!=(i,role,name)):
                return False
            self.retry_card = key
            return True

        self.drops += 1
        log.info("Thả %s từ ô %d tại %s", name,i+1,pt)
        self._send(frame,cancelled,pt,"Thả quân",deployed,3,
                   can_retry=can_retry if role=="troops" else None)

    def _scan_army(self):
        began = perf_counter_ns()
        cards = self.vision.remaining_cards(self.verified_heroes,self.verified_hero_slots)
        log.debug("Final Army Scan ms=%.2f: %s",(perf_counter_ns()-began)/1e6,cards)
        if cards != self.deck_probe:
            self.deck_probe = cards
            return
        self.deck_probe = self.selected_card = None
        self.unresolved_cards.difference_update((role,name) for _,role,name,count in cards if count == 0)
        left = [c for c in cards if c[3] != 0]
        retry = [c[:3] for c in left if c[3] is not None
                 and (c[1] != "spells" or self.vision.spell_points)]
        if retry and self.rescans < 2:
            self.rescans += 1
            self.deck, self.card = retry, 0
            self.vision.evidence(self.started, f"army_remaining_{self.last_id}", ARMY_BAR)
            log.info("Final Army Scan recovery %d: %s",self.rescans,left)
            return
        self.army_scanned = True
        log.info("Final Army verified: %s; unresolved=%s", cards, sorted(self.unresolved_cards))
        self.vision.evidence(self.started, f"final_army_{self.last_id}", ARMY_BAR)
        if self.rage_used:
            self.vision.evidence(self.started, "rage_distribution", FIELD, points=self.rage_used)
        if left:
            self.degraded = True
            log.warning("Final Army Scan found remaining or unreadable slots: %s",left)
            self.vision.save_reward_stall("remaining-army")
