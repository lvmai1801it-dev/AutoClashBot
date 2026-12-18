"""Vòng Battle thường: một thao tác đã xác minh trên mỗi khung hình."""
from collections.abc import Callable
from dataclasses import dataclass
import logging
from time import perf_counter_ns

from state.session import Session
from system.clock import now, wall_now
from features.all_troops import canonical
from features.deploy import deploy, skip_card
from features.search import search_step
from features.reward import ARMY_BAR, CHEST_STATES, handle_chest, handle_reward
from features.troop_batch import BATCH_SIZE, TAP_GAP_MS

log = logging.getLogger("coc.ATTACK")
BATTLE_HUD = (0, 532, 860, 727)
RESULT_BOX = (160, 115, 700, 625)
BATTLE_LIMIT = 225
HOME_ACTIONS = {
    "HOME_WELCOME": ((440, 540), "Dismiss welcome back notice", ("HOME",)),
    "HOME_EVENT_DISMISS": ((430, 535), "Dismiss home event announcement", ("HOME",)),
    "STAR_BONUS_CLAIM": ((430, 540), "Nhận quà Star Bonus", CHEST_STATES),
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

class Attack:
    """Điều phối Battle thường từ làng đến về làng, giữ hạn mức và kết quả đã xác minh."""
    def __init__(self, vision, controller=None, limit=None, clock=now, reward_currency=False, loot_min=None, zoom_out=None, storage=None, search_only=False, loot_mode="and", *, session=None, repeat_search=False, total_search_limit=None,
                 ignore_reached=True, stop_when_reached=True, sides_mode="single",
                 batch_size=BATCH_SIZE, tap_gap_ms=TAP_GAP_MS):
        """Khởi tạo trạng thái phiên, giới hạn tìm trận, cách nhận thưởng/AllTroops và bộ đếm OCR."""
        self.vision, self.controller, self.limit, self.clock = vision, controller, limit, clock
        self.sides_mode = sides_mode if sides_mode in ("single", "two", "three", "all") else "single"
        self.batch_size = max(1, min(16, int(batch_size)))
        self.tap_gap_ms = max(0, min(100, int(tap_gap_ms)))
        self.zoom_out, self.storage = zoom_out, storage
        self.search_only = search_only
        self.repeat_search = repeat_search and not search_only
        self.batch_start = 0
        self.total_search_limit = total_search_limit
        self.scout_maps = []
        self.ocr_verified = 0
        self.scout_exit = False
        self.search_sent = 0.
        self.session = session if session is not None else Session(wall_now())
        self.stats = self.session.stats
        self.reward_currency = reward_currency
        self.loot_min, self.loot_mode = loot_min or {}, loot_mode
        self.effective_loot = self.loot_min
        self.farm_targets = storage.farm_targets if storage else {}
        self.ignore_reached, self.stop_when_reached = ignore_reached, stop_when_reached
        self.home_admitted = False
        self.stop_reason = None
        self.reward_wait = self.reward_troop = self.reward_probe = None
        self.reward_unverified = False
        self.popup_absent = self.menu_attempts = self.chest_taps_sent = 0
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

    @property
    def started(self):
        """Tổng lượt Find và Next đã giữ trong ngân sách."""
        return self.stats["find"] + self.stats["next"]

    @property
    def batch_searches(self):
        """Số lượt Find + Next đã dùng trong đợt hiện tại."""
        return self.started - self.batch_start

    @property
    def total_search_exhausted(self):
        """Chặn lượt mới khi chạm trần toàn phiên của bài kiểm thử."""
        return self.total_search_limit is not None and self.started >= self.total_search_limit

    @property
    def search_exhausted(self):
        """Kiểm tra cả giới hạn đợt lẫn trần toàn phiên, nếu có."""
        return self.total_search_exhausted or (self.limit is not None and self.batch_searches >= self.limit)

    def _reset_search_batch_at_home(self):
        """Chỉ gọi sau khi đã xác minh về làng và dùng hết lượt của đợt."""
        log.info("Đã dùng %d/%d lượt tìm, đã về làng: bắt đầu đợt mới từ 0/%d.",
                 self.batch_searches, self.limit, self.limit)
        log.info("[SEARCH] Batch end used=%d ocr_verified=%d opponents=%d total=%d",
                 self.batch_searches, self.ocr_verified, len(self.scout_maps), self.started)
        self.batch_start = self.started
        self.scout_maps.clear()
        self.ocr_verified = 0
        self.active = self.results = self.scout_exit = False
        self.menu_attempts = 0
        self._reset_battle()

    @property
    def completed(self):
        """Số trận hoàn thành và đã xác minh về làng."""
        return self.stats["completed"]

    @property
    def partial(self):
        """Số trận được chốt dở, không phải trận hoàn thành."""
        return self.stats["partial"]

    def reserve_search(self, action, tick):
        """Giữ một lượt trước khi gửi Find/Next và đặt lại dữ liệu đối thủ cũ."""
        self.stats[action] += 1
        log.info("Search budget reserved: %d/%s (%s)", self.batch_searches, self.limit,
                 "Find" if action == "find" else "Next")
        self.search_sent = tick
        self._reset_battle()

    def observe_opponent(self):
        """Đếm một đối thủ mới khi UI đã được xác minh, kể cả lúc đang chờ OCR."""
        if self.opponent_seen:
            return False
        self.opponent_seen = True
        self.stats["seen"] += 1
        return True

    def mark_deployed(self):
        """Đếm trận kể từ hành động thả đầu tiên đã được xác minh."""
        if not self.deployment_verified:
            self.deployment_verified = True
            self.stats["deployed"] += 1

    def giant_count(self, name):
        """Lấy số lượng Giant ban đầu trong snapshot PrepareAttack cho SlotsPerEdge động."""
        key = canonical(name)
        for item in self.army_snapshot:
            if item["role"] == "troops" and canonical(item["name"]) == key and item["count"]:
                return item["count"]
        return None

    def save_plan_evidence(self, name="07_troop_deployment"):
        """Vẽ kế hoạch/tiến độ thả quân, hướng đi, điểm Hero/CC/phép/Rage theo trạng thái."""
        if getattr(self.vision, "evidence_dir", None) is None:
            return
        self.vision.plan_evidence(self.started, name, self.plan_entries, self.wave_meta,
                                  self.hero_drops, self.spell_drops, self.rage_used)

    def finish_initial_deploy(self):
        """Chốt thời gian triển khai đội quân ban đầu, không tính thời gian chờ popup sự kiện."""
        m = self.metrics
        if m.get("initial_army_deploy_done_ns") is not None or m.get("first_tap_at") is None:
            return
        m["initial_army_deploy_done_ns"] = perf_counter_ns()
        raw_ms = (m["initial_army_deploy_done_ns"] - m["first_tap_at"]) / 1e6
        m["initial_army_deploy_ms"] = max(0.0, raw_ms - m.get("event_wait_ms", 0.0))

    def maybe_initial_done(self):
        """Chốt mốc đội quân ban đầu khi không còn ô quân thường nào chưa xử lý."""
        if self.metrics.get("initial_army_deploy_done_ns") is not None:
            return
        rest = self.deck[self.card:] if self.deck else ()
        if any(role == "troops" and not name.startswith("event_") for _, role, name in rest):
            return
        self.finish_initial_deploy()

    def _log_bench(self, frame_id):
        """Ghi số liệu hiệu năng thực đo của trận theo từng nghiệp vụ và bộ đếm xác minh."""
        m = self.metrics
        now_ns = perf_counter_ns()
        accept = m.get("opponent_accepted_at")

        def since(key):
            """Đổi mốc thời gian nano giây thành ms kể từ lúc đối thủ được chấp nhận."""
            stamp = m.get(key)
            return (stamp - accept) / 1e6 if accept is not None and stamp is not None else None

        def text(value, digits=2):
            """Định dạng số đo; giữ N/A khi chưa quan sát thay vì biến thành số 0."""
            return "N/A" if value is None else f"{value:.{digits}f}"

        first_drop = (m["first_tap_at"] - accept) / 1e6 if accept is not None and m.get("first_tap_at") else None
        initial_ms = m.get("initial_army_deploy_ms") if m.get("initial_army_deploy_done_ns") is not None else None
        initial_troops = m.get("verified_initial_troops", 0)
        initial_speed = initial_troops / (initial_ms / 1000) if initial_ms else (0.0 if initial_ms == 0 else None)
        battle_total = (now_ns - accept) / 1e6 if accept is not None else None
        m["battle_total_ms"] = battle_total or 0.0
        calls = getattr(self.controller, "memuc_calls", None) if self.controller else None
        memuc = calls - m["memuc_start"] if isinstance(calls, int) and isinstance(m.get("memuc_start"), int) else None
        ocr_end = getattr(self.vision, "ocr_calls", None)
        ocr = (ocr_end - m["ocr_start"] if isinstance(ocr_end, int)
               and isinstance(m.get("ocr_start"), int) else None)
        remaining = m.get("remaining_troops")
        log.info("[BENCH] battle=%d frame=%d opponent_accepted_at=%s camera_ready_ms=%s "
                 "army_ready_ms=%s first_tap_ms=%s battle_started_ms=%s first_drop_ms=%s "
                 "onnx_ms=%.2f geometry_ms=%.2f prepare_ms=%.2f planning_ms=%.2f "
                 "selection_ms=%.2f batch_exec_ms=%.2f verify_ms=%.2f event_wait_ms=%.2f "
                 "event_deploy_ms=%.2f hero_deploy_ms=%.2f spell_deploy_ms=%.2f "
                 "special_deploy_ms=%.2f final_scan_ms=%.2f initial_army_deploy_ms=%s "
                 "battle_total_ms=%s verified_troops=%d verified_initial_troops=%d "
                 "initial_troops_per_s=%s requested_taps=%d confirmed_command_taps=%d "
                 "uncertain_taps=%d batch_count=%d memuc_processes=%s frame_count=%d "
                 "ocr_calls=%s remaining_troops=%s unreadable_slots=%d reward_interrupts=%d",
                 self.started, frame_id, "N/A" if accept is None else accept,
                 text(since("camera_ready_at")), text(since("army_ready_at")),
                 text(since("first_tap_at")), text(since("battle_started_at")),
                 text(first_drop), m["onnx_ms"], m["geometry_ms"], m["prepare_ms"],
                 m["planning_ms"], m["selection_ms"], m["batch_exec_ms"], m["verify_ms"],
                 m["event_wait_ms"], m["event_deploy_ms"], m["hero_deploy_ms"],
                 m["spell_deploy_ms"], m["special_deploy_ms"], m["final_scan_ms"],
                 text(initial_ms), text(battle_total), self.verified_troops, initial_troops,
                 text(initial_speed), m["requested_taps"], m["confirmed_command_taps"],
                 m["uncertain_taps"], m["batch_count"], "N/A" if memuc is None else memuc,
                 m["frame_count"], "N/A" if ocr is None else ocr,
                 "N/A" if remaining is None else remaining, m["unreadable_slots"],
                 m["reward_interrupts"])

    def log_summary(self):
        """Chốt trận đang đánh nếu phiên dừng sớm và ghi cùng số liệu mà GUI dùng."""
        if self.active and self.deployment_verified:
            self.session.mark_partial(self._partial_reason("SESSION_STOPPED"))
            self.active = False
        self.session.log_summary()

    def _partial_reason(self, fallback):
        """Ưu tiên lỗi quân cụ thể thay vì che bằng trạng thái kết thúc phiên."""
        if self.event_reward or self.event_issue or any(name.startswith("event_") for _, name in self.unresolved_cards):
            return "EVENT_TROOP_UNRESOLVED"
        if self.reward_unverified:
            return "REWARD_UNVERIFIED"
        if self.unresolved_cards:
            return "ARMY_UNRESOLVED"
        return fallback

    def fresh(self):
        """Bỏ mẫu OCR/nhận diện tạm khi tiếp tục; giữ batch đã gửi để xác minh lại, không phát lại."""
        if self.troop_group:
            group = self.troop_group
            group.probe = group.unreadable_since = None
            if group.status in ("sending", "verifying"):
                group.status = "sent"
            if group.status == "sent":
                group.verify_at = 0.0
        self.points = self.deck_probe = self.selected_card = None
        self.count_unread_since = self.loot_probe = self.loot_since = None
        self.rechecked_zone = False
        self.since = self.clock()
        if self.prepared and self.drops == 0 and self.troop_group is None:
            self.prepared = False
            self.deck = None
            self.deck_probe = None
            self.prepare_since = None
            self.planned_waves, self.planned_indices = {}, {}
            self.snapshot_counts = {}
            self.plan_entries, self.wave_meta = [], []
            self.hero_drops, self.spell_drops = [], []
            self.evidence_saved = set()
            self.prepared = False
        elif self.prepared:
            self.planned_waves, self.planned_indices = {}, {}
        if self.storage:
            self.storage.fresh()
        if self.screen == "HOME":
            self.home_admitted = False

    def _send(self, frame, cancelled, xy, name, verified, timeout):
        # Ghi dấu trước I/O: timeout hoặc hủy có thể xảy ra sau khi DOWN đã đến.
        """Ghi thao tác đang chờ trước khi gửi; dùng frame và điều kiện đã truyền để xác minh sau."""
        self.pending = Pending(name, frame.id, self.clock(), perf_counter_ns(), timeout, verified)
        try:
            self.controller.click(*xy, cancelled=cancelled)
        except InterruptedError as error:
            if getattr(error, "completed", False):
                log.warning("%s completed before cancel; verify on resume.", name)
                return False
            self.pending = None
            log.info("%s cancelled before input; no tap sent.", name)
            return False
        log.info("%s | frame %d", name, frame.id)
        return True

    def step(self, frame, cancelled=lambda:False):
        """Xử lý theo màn hình của frame mới; trả True khi đã đến lúc dừng phiên đánh."""
        if frame.id <= self.last_id:
            return False
        self.last_id = frame.id
        self.metrics["frame_count"] += 1
        if self.hwnd is not None and frame.hwnd != self.hwnd:
            self.fresh()
            self.verified_hero_slots.clear()
            if self.storage:
                self.storage.invalidate()
            self.home_admitted = False
            log.info("Render HWND reacquired; checking fresh state before any new action.")
        self.hwnd = frame.hwnd
        started = perf_counter_ns()
        state = self.vision.read(frame)
        if self.search_only or (state == "OPPONENT_FOUND" and not self.loot_ok):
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
                    self.home_admitted = False
                elif self.farm_targets and state == "HOME":
                    self.home_admitted = False
                    if self.storage.phase == "done":
                        self.storage.left_home()
                elif state != "HOME":
                    self.storage.suspend_ocr()
        if not self.controller or cancelled():
            return False
        if (self.active and state in ("OPPONENT_FOUND", "IN_BATTLE")
                and self.metrics["deploy_started_ns"] is None):
            self.metrics["deploy_started_ns"] = perf_counter_ns()
            ocr_now = getattr(self.vision, "ocr_calls", None)
            self.metrics["ocr_start"] = ocr_now if isinstance(ocr_now, int) else None
            calls = getattr(self.controller, "memuc_calls", None)
            self.metrics["memuc_start"] = calls if isinstance(calls, int) else None
        # Giới hạn 0 không cho phép bất kỳ thao tác Battle nào, kể cả ở ARMY_CONFIRM.
        if self.limit == 0 and state not in ("HOME", "HOME_WELCOME"):
            return False
        if self.active and (self.search_only or not self.loot_ok):
            return search_step(self, frame, state, tick, cancelled)
        if self._wait_for_battle_screen(state, frame, tick):
            return False
        if handle_reward(self, state, frame, tick, cancelled):
            return False
        if self._wait_for_action(state, frame, tick):
            return False
        if self.recovering_at is not None and state in ("IN_BATTLE", "BATTLE_RESULT", "HOME"):
            log.info("Battle recovery verified %s in %.3f s.", state, tick-self.recovering_at)
            self.vision.evidence(self.started, f"recovery_after_{frame.id}",
                                 BATTLE_HUD if state == "IN_BATTLE" else RESULT_BOX
                                 if state == "BATTLE_RESULT" else (21, 695, 89, 719))
            self.recovering_at = None
            if state == "IN_BATTLE" and self.deck is not None:
                self._resume_deployment()
        if handle_chest(self, state, frame, cancelled):
            return False
        if state in HOME_ACTIONS and (not self.active or self.results):
            if self.reward_currency or state in ("HOME_EVENT_DISMISS", "HOME_WELCOME"):
                xy, name, next_states = HOME_ACTIONS[state]
                self._send(frame, cancelled, xy, name, lambda s: s in next_states,
                           30 if state == "STAR_BONUS_CLAIM" else 12)
            return False
        if state == "HOME":
            self.chest_taps_sent = 0
            return self._home(frame, tick, cancelled)
        elif state == "ATTACK_MENU" and not self.active:
            if self.farm_targets and not self.home_admitted:
                raise RuntimeError("Smart Farm cần đọc kho tại HOME trước khi tìm trận.")
            self.menu_attempts = 0
            self._send(frame,cancelled,(146,494),"Tìm trận Battle thường",lambda s:s=="ARMY_CONFIRM",6)
        elif state == "ARMY_CONFIRM" and not self.active:
            if self.farm_targets and not self.home_admitted:
                raise RuntimeError("Smart Farm cần đọc kho tại HOME trước khi tìm trận.")
            if self.search_exhausted:
                return True
            self.reserve_search("find", tick)
            self.active = True
            self._send(frame,cancelled,(725,535),f"Xác nhận tìm trận số {self.started}",
                       lambda s:s in ("SEARCHING","OPPONENT_FOUND","IN_BATTLE"),60)
        elif state in ("OPPONENT_FOUND","IN_BATTLE") and self.active:
            # Khi mọi ngưỡng bằng 0, không bắt buộc chạy OCR trước khi thả quân.
            if state == "OPPONENT_FOUND" and self.observe_opponent():
                self.stats["accept"] += 1
            if self.metrics["opponent_accepted_at"] is None:
                self.metrics["opponent_accepted_at"] = perf_counter_ns()
            if state == "IN_BATTLE" and self.metrics["battle_started_at"] is None:
                self.metrics["battle_started_at"] = perf_counter_ns()
            if self.engaged_at is None:
                self.engaged_at = tick
            deploy(self, state, frame, cancelled)
        elif state == "BATTLE_RESULT" and self.active:
            if (self.event_reward or not self.army_scanned or not self.verified_troops
                    or self.unresolved_cards or self.troop_group is not None
                    or self.card < len(self.deck or ())):
                self.degraded = True
                log.warning("Incomplete deployment: verified troops=%d, slots=%d/%d, pending event=%s",
                            self.verified_troops,self.card,len(self.deck or ()),bool(self.event_reward))
                log.warning("Final army scan complete=%s; unresolved=%s",
                            self.army_scanned,sorted(self.unresolved_cards))
            self.vision.evidence(self.started, "12_battle_result", RESULT_BOX)
            self._log_bench(frame.id)
            self.results = True
            if self.degraded:
                self.vision.evidence(self.started, f"partial_result_{frame.id}", RESULT_BOX)
            self._send(frame,cancelled,self.vision.return_button,"Trở về làng",lambda s:s=="HOME" or s in CHEST_STATES or s in HOME_ACTIONS,18)
        elif state in ("SEARCHING","LOADING","UNKNOWN"):
            if tick-self.since > {"SEARCHING":60,"LOADING":20,"UNKNOWN":8}[state]:
                raise RuntimeError(f"{state} quá thời hạn; không bấm khi chưa xác minh màn hình.")
        else:
            raise RuntimeError(f"Không khớp tiến trình: {state}; chỉ bắt đầu ở HOME.")
        if self.engaged_at is not None and tick-self.engaged_at > BATTLE_LIMIT:
            raise RuntimeError("Không nhận được kết quả trận trong thời hạn.")
        return False

    def _home(self, frame, tick, cancelled):
        """Ghi kết quả trận đã thoát, làm mới HOME rồi mở menu nếu còn lượt."""
        if self.active:
            self.degraded |= not self.results
            self.vision.evidence(self.started, "home_verified", (21, 695, 89, 719))
            if self.degraded:
                self.session.mark_partial(self._partial_reason(
                    "FINAL_SCAN_UNVERIFIED" if self.results else "RESULT_UNVERIFIED"))
                log.warning("Returned home after partial battle; not counted as passed (%d).",self.partial)
            else:
                self.stats["completed"] += 1
                log.info("Hoàn thành trận số %d", self.completed)
            self.active = self.results = False
            self._reset_battle()
        if not self.home_ready(frame, cancelled):
            return bool(self.stop_reason)
        if self.limit == 0:
            return False
        if self.search_exhausted:
            if not self.repeat_search or self.total_search_exhausted:
                return True
            self._reset_search_batch_at_home()
            return False
        if self.started and tick-self.since < .5:
            return False
        self.menu_attempts += 1
        self._send(frame,cancelled,(64,675),"Mở Battle thường",lambda s:s=="ATTACK_MENU",5)
        return False

    def home_ready(self, frame, cancelled):
        """Chỉ cho tìm/reset sau OCR HOME mới, rồi áp mục tiêu kho trước ngân sách."""
        if cancelled() or (self.storage and not self.storage.step(frame, cancelled, home_verified=True)):
            return False
        if not self.farm_targets or self.home_admitted:
            return True
        status = self.session.farm_status
        unknown = [key for key in self.farm_targets if status.get(key, "UNKNOWN") == "UNKNOWN"]
        needed = [key for key in self.farm_targets if status.get(key) == "FARMING"]
        if unknown:
            self.stop_reason = "Chưa xác minh kho: " + ", ".join(unknown)
        elif not needed and self.stop_when_reached:
            self.stop_reason = "Đã đạt mục tiêu farm."
        if self.stop_reason:
            log.info("[FARM] %s Dừng tại HOME trước Find.", self.stop_reason)
            return False
        self.effective_loot = ({key: value if key in needed else 0 for key, value in self.loot_min.items()}
                               if needed and self.ignore_reached else self.loot_min)
        log.info("[FARM] Active targets=%s | Effective loot=%s (%s)",
                 ", ".join(needed) or "--", self.effective_loot, self.loot_mode)
        self.home_admitted = True
        return True

    def _reset_battle(self):
        """Xóa trạng thái triển khai của một trận mà không đặt lại số lượt của phiên."""
        self.event_issue = self.reward_unverified = False
        self.degraded = self.army_scanned = self.zoomed = self.rechecked_zone = False
        self.troop_group = None
        self.card = self.drops = self.verified_troops = self.rescans = 0
        self.points = self.deck = self.deck_probe = self.selected_card = None
        self.zoom_probe = self.count_unread_since = None
        self.engaged_at = self.recovering_at = self.event_reward = None
        self.scout_drop_failed = False
        # Smart Farm ghi cả verdict OCR của đối thủ ngay cả khi không còn ngưỡng tối thiểu.
        self.loot_ok = not self.farm_targets and not any(self.effective_loot.values())
        self.loot_probe = self.loot_since = None
        self.scout_retries = 0
        self.opponent_seen = self.deployment_verified = False
        self.rage_used.clear()
        self.rage_attempted.clear()
        self.verified_heroes.clear()
        self.verified_hero_slots.clear()
        self.unresolved_cards.clear()
        self.plan_entries, self.wave_meta, self.hero_drops, self.spell_drops = [], [], [], []
        self.hero_anchor = self.event_spec = self.prepare_since = None
        self.army_snapshot, self.snapshot_counts = [], {}
        self.planned_waves, self.planned_indices = {}, {}
        self.prepared = False
        self.evidence_saved = set()
        self.metrics = {
            "onnx_ms": 0.0, "geometry_ms": 0.0, "prepare_ms": 0.0, "planning_ms": 0.0,
            "selection_ms": 0.0, "batch_exec_ms": 0.0, "verify_ms": 0.0,
            "event_wait_ms": 0.0, "event_deploy_ms": 0.0, "hero_deploy_ms": 0.0,
            "spell_deploy_ms": 0.0, "special_deploy_ms": 0.0, "final_scan_ms": 0.0,
            "initial_army_deploy_ms": 0.0, "battle_total_ms": 0.0,
            "opponent_accepted_at": None, "camera_ready_at": None, "army_ready_at": None,
            "first_tap_at": None, "battle_started_at": None,
            "initial_army_deploy_done_ns": None, "verified_initial_troops": 0,
            "deploy_started_ns": None, "event_wait_start_ns": None,
            "requested_taps": 0, "confirmed_command_taps": 0, "uncertain_taps": 0,
            "batch_count": 0, "frame_count": 0, "remaining_troops": None,
            "unreadable_slots": 0, "reward_interrupts": 0,
            "ocr_start": None, "memuc_start": None,
        }
        self.selection_started = perf_counter_ns()

    def _wait_for_action(self, state, frame, tick):
        """Kiểm chứng lệnh trên frame mới; chặn thao tác mới khi còn đợi hoặc đã quá hạn."""
        if self.pending and self.pending.name == "Mở Battle thường" and (
            state in CHEST_STATES or state in HOME_ACTIONS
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
                elif "rương" in p.name or any(p.name == action[1] for action in HOME_ACTIONS.values()):
                    self.vision.save_reward_stall()
                raise RuntimeError(f"Không xác minh được {p.name}; không gửi lại.")
            else:
                return True
        return False

    def _resume_deployment(self):
        """Giữ ô đang chọn nếu frame mới vẫn xác minh đúng quân và số còn lại."""
        self.deck_probe = None
        self.verified_hero_slots.clear()
        if self.troop_group:
            return  # Xác minh số đã gửi, không phát lại kế hoạch cũ.
        # Đã quét xong và không còn thao tác hay phần thưởng chưa xác minh: không hủy chứng cứ cũ.
        if self.army_scanned and not self.event_reward and not self.reward_wait:
            return  # A transient HUD loss does not renew the final scan budget.
        self.army_scanned = False
        if self.card < len(self.deck):
            slot, role, name = self.deck[self.card]
            if (self.selected_card == (slot, role, name) and role in ("troops", "spells")
                    and self.vision.selected(slot) and self.vision.known(slot, role, name)
                    and (self.vision.troop_count(slot) or 0) > 0):
                log.info("Battle recovery kept verified %s in selected slot %d.", name, slot+1)
                return
        self.card = len(self.deck)
        self.selected_card = None

    def _wait_for_battle_screen(self, state, frame, tick):
        """Đợi màn hình trận thật sau chuyển cảnh và đánh dấu trận dở nếu chỉ thấy làng."""
        if self.engaged_at is not None and not self.chest_taps_sent:
            if state in ("UNKNOWN", "LOADING", "SEARCHING"):
                if self.troop_group:
                    self.troop_group.probe = None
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
