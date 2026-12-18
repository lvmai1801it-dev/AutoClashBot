"""Thả quân theo wave và batch MEMUC; chỉ chốt kết quả sau OCR trên frame mới."""
from dataclasses import dataclass, field
import logging
from time import perf_counter_ns

from features.all_troops import plan_wave
from vision.army import classify

log = logging.getLogger("coc.ATTACK")
BATCH_SIZE = 8
TAP_GAP_MS = 20
VERIFY_DELAY = .15
VERIFY_TIMEOUT = 2.5
STABLE_WAIT = .45
MAX_REPLANS = 2
TRANSITION_WAIT = 1.5
ARMY_BAR = (0, 619, 860, 727)


@dataclass
class TroopGroup:
    """Trạng thái một wave quân: kế hoạch, batch đã gửi, mốc thời gian và kết quả OCR."""
    card: tuple[int, str, str]
    before: int
    plan: tuple[tuple[int, int], ...]
    entries: tuple[int, ...] = ()
    edges: tuple = ()
    slots: int = 0
    cursor: int = 0
    batch_sent: int = 0
    sent: int = 0
    sent_total: int = 0
    verified_total: int = 0
    sent_frame: int = 0
    sent_at: float = 0.0
    verify_at: float = 0.0
    verify_frame_ns: int = 0
    verify_done_ns: int = 0
    probe: int | None = None
    probe_since: float = 0.0
    unreadable_since: float | None = None
    replans: int = 0
    status: str = "ready"
    batch_size: int = field(default=BATCH_SIZE)
    last_indices: tuple[int, ...] = ()
    scout: bool = False
    before_bar: object = None
    unverified_batch: int = 0
    verify_ms: float = 0.0


def register_entries(battle, card, points, kind=None):
    """Ghi các điểm kế hoạch vào nhật ký bằng chứng và trả chỉ số để cập nhật trạng thái."""
    slot, role, name = card
    kind = kind or classify(role, name)
    start = len(battle.plan_entries)
    for point in points:
        battle.plan_entries.append({"slot": slot, "role": role, "name": name, "kind": kind,
                                    "point": tuple(point), "status": "planned"})
    return tuple(range(start, len(battle.plan_entries)))


def record_wave(battle, card, plan, count, entries):
    """Lưu wave vào danh sách bằng chứng để vẽ hướng thả và chú giải kế hoạch."""
    slot, role, name = card
    battle.wave_meta.append({"slot": slot, "role": role, "name": name, "kind": classify(role, name),
                             "count": count, "edges": plan.edges, "slots": plan.slots,
                             "direction": plan.direction, "points": tuple(plan.points),
                             "entries": tuple(entries), "status": "planned",
                             "order": len(battle.wave_meta) + 1})


def _last_wave(battle, card):
    """Trả wave gần nhất của thẻ (theo vai trò/tên) để cập nhật trạng thái bằng chứng."""
    _, role, name = card
    for wave in reversed(battle.wave_meta):
        if wave["role"] == role and wave["name"] == name:
            return wave
    return None


def _mark_wave(battle, card, status):
    """Cập nhật trạng thái kế hoạch của wave gần nhất nếu có."""
    wave = _last_wave(battle, card)
    if wave:
        wave["status"] = status


def new_group(battle, card, count, plan, entries):
    """Tạo wave quân đã chọn ô và sẵn sàng gửi batch đầu tiên."""
    slot, role, name = card
    group = TroopGroup(card=(slot, role, name), before=count, plan=plan.points,
                       entries=tuple(entries), edges=plan.edges, slots=plan.slots,
                       batch_size=battle.batch_size)
    battle.troop_group = group
    battle.unresolved_cards.add((role, name))
    log.info("[WAVE] %s slot=%d count=%d kind=%s edges=%s slots=%d direction=%s points=%s",
             name, slot + 1, count, classify(role, name),
             plan.edges, plan.slots, plan.direction, plan.points)
    return group


def _set_entries(battle, indices, status):
    """Cập nhật trạng thái planned/sent/uncertain/failed cho đúng các điểm của batch."""
    for index in indices:
        if 0 <= index < len(battle.plan_entries):
            battle.plan_entries[index]["status"] = status


def _add_verify(battle, group, began_ns):
    """Cộng thời gian OCR xác minh của batch vào số liệu trận."""
    elapsed = (perf_counter_ns() - began_ns) / 1e6
    group.verify_ms += elapsed
    battle.metrics["verify_ms"] += elapsed
    if classify(group.card[1], group.card[2]) == "Event":
        battle.metrics["event_deploy_ms"] += elapsed


def _ocr_failure_evidence(battle, group, stage):
    """Lưu crop chẩn đoán OCR khi bật DebugLogImg; không làm gì khi tắt ảnh."""
    vision = battle.vision
    if getattr(vision, "evidence_dir", None) is None:
        return
    i, _, name = group.card
    vision.ocr_failure_evidence(battle.started, i, name, stage, group.before_bar)


def _finish_unverified(battle, group, frame, reason, remaining=None):
    """Không chốt thành công khi thiếu bằng chứng; lưu ảnh và để Final Army Scan xử lý."""
    i, role, name = group.card
    group.status = "unresolved"
    _set_entries(battle, group.last_indices, "uncertain")
    _mark_wave(battle, group.card, "failed")
    if group.unverified_batch:
        battle.metrics["uncertain_taps"] += group.unverified_batch
        group.unverified_batch = 0
    battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                           labels=[(i, f"{name} sent={group.sent_total} {reason}")])
    if remaining not in (None, 0):
        battle.vision.save_army_sample(i)
    if battle.screen == "OPPONENT_FOUND":
        battle.scout_drop_failed = True
    _ocr_failure_evidence(battle, group, "batch_unverified")
    log.warning("[BATCH] %s slot=%d unverified: %s sent=%d before=%d after=%s",
                name, i + 1, reason, group.sent_total, group.before,
                "N/A" if remaining is None else remaining)
    battle.degraded = True
    battle.unresolved_cards.add((role, name))
    battle.troop_group = None
    battle.save_plan_evidence()
    return True


def _replan(battle, group, remaining, tick, reason):
    """Bổ sung quân còn lại bằng tọa độ hợp lệ mới, tránh lặp lại kế hoạch vừa thất bại."""
    i, role, name = group.card
    if group.replans >= MAX_REPLANS:
        return _finish_unverified(battle, group, None, f"{reason}; hết lượt bổ sung", remaining)
    geometry = getattr(battle.vision, "geometry", None)
    avoid = set()
    for entry in battle.plan_entries:
        if ((entry["slot"], entry["role"], entry["name"]) == (i, role, name)
                and entry["status"] in ("sent", "verified", "partial", "failed", "uncertain")):
            avoid.add(tuple(entry["point"]))
    plan = plan_wave(geometry, (i, role, name), remaining, battle.sides_mode,
                     giant_count=battle.giant_count(name), avoid=avoid)
    if plan is None:
        return _finish_unverified(battle, group, None, f"{reason}; không có tọa độ mới", remaining)
    _mark_wave(battle, group.card, "partial")
    group.replans += 1
    group.plan, group.cursor = plan.points, 0
    group.entries = register_entries(battle, (i, role, name), plan.points)
    record_wave(battle, (i, role, name), plan, remaining, group.entries)
    group.before = remaining
    group.edges, group.slots = plan.edges, plan.slots
    group.probe, group.batch_sent = None, 0
    group.unverified_batch = 0
    group.sent_at = group.verify_at = 0.0
    group.sent_frame = 0
    group.unreadable_since = None
    group.last_indices = ()
    group.status = "ready"
    log.info("[BATCH] %s slot=%d bổ sung #%d remaining=%d edges=%s slots=%d direction=%s",
             name, i + 1, group.replans, remaining, plan.edges, plan.slots, plan.direction)
    battle.save_plan_evidence()
    return False


def _commit_send(battle, group, indices, count, began_ns):
    """Chốt batch sau khi lệnh MEMUC hoàn tất: chỉ lúc này mới đếm tap đã gửi thành công."""
    elapsed = (perf_counter_ns() - began_ns) / 1e6
    group.cursor += count
    group.sent += count
    group.sent_total += count
    group.status = "sent"
    _set_entries(battle, indices, "sent")
    battle.drops += count
    battle.metrics["requested_taps"] += count
    battle.metrics["confirmed_command_taps"] += count
    battle.metrics["batch_count"] += 1
    battle.metrics["batch_exec_ms"] += elapsed
    if classify(group.card[1], group.card[2]) == "Event":
        battle.metrics["event_deploy_ms"] += elapsed
    _mark_wave(battle, group.card, "sent")
    battle.save_plan_evidence()
    return elapsed


def _dispatch_batch(battle, group, batch, indices, began, cancelled, first_tap):
    """Chạy một lệnh batch và chỉ chốt bộ đếm sau kết quả; mơ hồ thì không phát lại."""
    i, role, name = group.card
    try:
        battle.controller.click_batch(batch, gap_ms=battle.tap_gap_ms, cancelled=cancelled)
    except InterruptedError as error:
        if not getattr(error, "completed", False):
            _set_entries(battle, indices, "planned")
            group.status = "ready"
            group.unverified_batch = 0
            if first_tap:
                battle.metrics["first_tap_at"] = None
            return False
        _commit_send(battle, group, indices, len(batch), began)
        group.sent_at = battle.clock()
        group.verify_at = group.sent_at + VERIFY_DELAY
        log.warning("[BATCH] %s slot=%d batch finished before cancel; verify on next frame.",
                    name, i + 1)
        return False
    except TimeoutError:
        elapsed = (perf_counter_ns() - began) / 1e6
        battle.metrics["requested_taps"] += len(batch)
        battle.metrics["batch_count"] += 1
        battle.metrics["batch_exec_ms"] += elapsed
        group.status = "sent"
        group.sent_at = battle.clock()
        group.verify_at = group.sent_at + VERIFY_DELAY
        log.warning("[BATCH] %s slot=%d timeout; delivery uncertain; verifying actual count.",
                    name, i + 1)
        return False
    except Exception:
        battle.metrics["requested_taps"] += len(batch)
        battle.metrics["uncertain_taps"] += len(batch)
        battle.metrics["batch_count"] += 1
        group.unverified_batch = 0
        raise
    elapsed = _commit_send(battle, group, indices, len(batch), began)
    group.sent_at = battle.clock()
    group.verify_at = group.sent_at + VERIFY_DELAY
    log.info("[BATCH] %s slot=%d send=%d total_sent=%d/plan=%d edges=%s slots=%d batch_ms=%.1f gap=%d",
             name, i + 1, len(batch), group.cursor, len(group.plan), group.edges,
             group.slots, elapsed, battle.tap_gap_ms)
    return False


def _send_batch(battle, group, frame, cancelled):
    """Gửi một batch trong đúng một lệnh MEMUC; ghi uncertain trước I/O và không phát lại mù."""
    i, role, name = group.card
    if battle.screen not in ("OPPONENT_FOUND", "IN_BATTLE") or cancelled():
        return False
    if battle.scout_drop_failed and battle.screen == "OPPONENT_FOUND":
        return False
    start = group.cursor
    batch = group.plan[start:start + group.batch_size]
    if not batch:
        return _replan(battle, group, group.before, battle.clock(), "hết wave")
    indices = group.entries[start:start + len(batch)]
    group.batch_sent, group.last_indices = len(batch), indices
    group.unverified_batch = len(batch)
    group.sent_frame = frame.id
    group.scout = battle.screen == "OPPONENT_FOUND"
    group.status = "sending"
    group.probe = group.unreadable_since = None
    _set_entries(battle, indices, "uncertain")
    if getattr(battle.vision, "evidence_dir", None) is not None:
        group.before_bar = battle.vision.bgr[619:727].copy()
    first_tap = battle.metrics["first_tap_at"] is None
    if first_tap:
        battle.metrics["first_tap_at"] = perf_counter_ns()
    return _dispatch_batch(battle, group, batch, indices, perf_counter_ns(), cancelled, first_tap)


def _ensure_selection(battle, group, frame, cancelled):
    """Chọn lại đúng ô trước khi gửi batch nếu Pause/Resume làm mất viền chọn."""
    i, role, name = group.card
    if battle.vision.selected(i) and not battle.vision.known(i, role, name):
        return _finish_unverified(battle, group, frame, "portrait changed before batch")
    xy = battle.vision.select_position(i, role, name)
    if not xy:
        return _finish_unverified(battle, group, frame, "portrait not verified")
    card = group.card

    def selected(s):
        """Xác minh đúng ô quân đã chọn lại trên frame mới trước khi gửi batch."""
        if s not in ("OPPONENT_FOUND", "IN_BATTLE"):
            return False
        if not battle.vision.selected(i) or not battle.vision.known(i, role, name):
            return False
        battle.selected_card = card
        return True

    battle._send(frame, cancelled, xy, "Chọn ô quân", selected, 2.5)
    return False


def troop_step(battle, frame, cancelled):
    """Một bước của wave: chọn lại ô nếu cần, gửi batch kế tiếp hoặc xác minh batch trước."""
    group = battle.troop_group
    if group is None or cancelled():
        return False
    i, role, name = group.card
    if group.status == "ready":
        if not (battle.vision.selected(i) and battle.vision.known(i, role, name)):
            return _ensure_selection(battle, group, frame, cancelled)
        return _send_batch(battle, group, frame, cancelled)
    if group.status not in ("sent", "verifying"):
        return False
    tick = battle.clock()
    if frame.id <= group.sent_frame or tick < group.verify_at:
        return False
    return _verify(battle, group, frame, tick)


def _retry_unreadable(battle, group, frame, tick, reason, remaining):
    """Giữ batch chưa chốt và thử lại trên frame mới; quá thời hạn thì đánh dấu unresolved."""
    if group.unreadable_since is None:
        group.unreadable_since = tick
        _ocr_failure_evidence(battle, group, "unreadable")
    if tick - group.unreadable_since < VERIFY_TIMEOUT:
        group.status = "sent"
        group.verify_at = tick + .20
        return False
    return _finish_unverified(battle, group, frame, reason, remaining)


def _wait_stable(battle, group, frame, tick, remaining, reason, outcome):
    """Chờ số OCR ổn định trên các frame mới rồi chốt theo loại kết quả đã chọn."""
    if group.probe != remaining:
        group.probe, group.probe_since = remaining, tick
    elif tick - group.probe_since >= STABLE_WAIT:
        if outcome == "replan":
            log.warning("[BATCH] %s slot=%d %s sau %d tap (before=%d); thử tọa độ khác.",
                        group.card[2], group.card[0] + 1, reason, group.batch_sent, group.before)
            _set_entries(battle, group.last_indices, "failed")
            return _replan(battle, group, remaining, tick, reason)
        if outcome == "partial":
            log.warning("[BATCH] %s slot=%d chỉ giảm %d/%d; xác minh phần thực tế.",
                        group.card[2], group.card[0] + 1, group.before - remaining, group.batch_sent)
            return _accept_decrease(battle, group, frame, tick, remaining, group.before - remaining)
        battle.degraded = True
        return _finish_unverified(battle, group, frame, reason, remaining)
    group.status = "sent"
    group.verify_at = tick + .15
    return False


def _verify(battle, group, frame, tick):
    """Đối chiếu before/after sau batch: giảm đúng, giảm một phần, bằng, tăng hoặc không đọc được."""
    i, role, name = group.card
    vision = battle.vision
    if battle.screen != "IN_BATTLE":
        if group.scout and battle.screen == "OPPONENT_FOUND" and tick - group.sent_at < TRANSITION_WAIT:
            return False
        return _finish_unverified(battle, group, frame, f"screen={battle.screen}")
    group.status = "verifying"
    group.verify_frame_ns = getattr(frame, "started_ns", 0) or perf_counter_ns()
    began = perf_counter_ns()
    remaining = vision.troop_count(i)
    _add_verify(battle, group, began)
    identity_lost = not vision.selected(i) and not vision.known(i, role, name)
    if identity_lost and remaining != 0:
        slot = vision.find_slot(role, name)
        if slot is None:
            return _retry_unreadable(battle, group, frame, tick, "slot identity lost", remaining)
        log.warning("[BATCH] %s đổi ô %d -> %d sau khi thả; xác minh lại theo tên.",
                    name, i + 1, slot + 1)
        _replace_group_slot(battle, group, slot, role, name)
        i = slot
        began = perf_counter_ns()
        remaining = vision.troop_count(i)
        _add_verify(battle, group, began)
    group.verify_done_ns = perf_counter_ns()
    log.debug("[BATCH] OCR %s frame=%d before=%d now=%s", name, frame.id, group.before, remaining)
    if remaining is None:
        return _retry_unreadable(battle, group, frame, tick, "OCR unreadable", remaining)
    if remaining > group.before:
        return _retry_unreadable(battle, group, frame, tick,
                                 f"count increased {group.before}->{remaining}", remaining)
    sent = group.batch_sent
    decrease = group.before - remaining
    if decrease == sent:
        return _accept_decrease(battle, group, frame, tick, remaining, decrease)
    if remaining == 0:
        if decrease != sent:
            battle.degraded = True
            log.warning("[BATCH] %s slot=%d after=0 nhưng giảm %d khác %d tap đã gửi.",
                        name, i + 1, decrease, sent)
        return _accept_decrease(battle, group, frame, tick, remaining, min(decrease, sent))
    if decrease == 0:
        return _wait_stable(battle, group, frame, tick, remaining, "không giảm", "replan")
    if 0 < decrease < sent:
        return _wait_stable(battle, group, frame, tick, remaining, "giảm một phần", "partial")
    return _wait_stable(battle, group, frame, tick, remaining,
                        f"count decrease exceeds sent {decrease}>{sent}", "fail")


def _replace_group_slot(battle, group, slot, role, name):
    """Cập nhật ô mới khi thanh quân dịch chuyển sau thao tác."""
    group.card = (slot, role, name)
    if battle.card < len(battle.deck or ()):
        if battle.deck[battle.card][1:] == (role, name):
            battle.deck[battle.card] = (slot, role, name)


def _accept_decrease(battle, group, frame, tick, remaining, decrease):
    """Ghi nhận phần quân giảm đã xác minh; tiếp tục kế hoạch hoặc bổ sung tọa độ mới."""
    i, role, name = group.card
    sent = group.batch_sent
    partial = decrease != sent
    group.unverified_batch = 0
    _set_entries(battle, group.last_indices, "uncertain" if partial else "sent")
    battle.mark_deployed()
    battle.verified_troops += decrease
    if classify(role, name) == "Regular":
        battle.metrics["verified_initial_troops"] += decrease
    group.verified_total += decrease
    log.info("[BATCH] OCR-verified %s slot=%d sent=%d before=%d after=%d verified=%d "
             "partial=%s verify_ms=%.1f frame_ns=%d done_ns=%d",
             name, i + 1, sent, group.before, remaining, decrease, partial,
             group.verify_ms, group.verify_frame_ns, group.verify_done_ns)
    battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                           labels=[(i, f"{name} x{remaining} verified={decrease}/{sent}")])
    if remaining == 0:
        group.status = "partial" if partial else "verified"
        _mark_wave(battle, group.card, "partial" if partial else "verified")
        battle.unresolved_cards.discard((role, name))
        battle.card += 1
        battle.selected_card = None
        battle.troop_group = None
        battle.maybe_initial_done()
        log.info("[BATCH] %s slot=%d hoàn tất x%d đã xác minh.", name, i + 1, group.verified_total)
        battle.save_plan_evidence()
        return False
    planned_left = len(group.plan) - group.cursor
    group.before = remaining
    group.probe = None
    group.unreadable_since = None
    if not partial and planned_left == remaining:
        group.status = "ready"
        group.verify_at = 0.0
        battle.save_plan_evidence()
        return False
    group.status = "partial" if partial else "ready"
    reason = "một phần" if partial else "còn quân sau wave"
    return _replan(battle, group, remaining, tick, reason)
