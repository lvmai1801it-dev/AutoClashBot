"""Thả quân theo wave và batch MEMUC; chỉ chốt kết quả sau OCR trên frame mới."""
from dataclasses import dataclass, field
import logging
from time import perf_counter_ns

from features.all_troops import plan_wave
from vision.army import classify

log = logging.getLogger("coc.ATTACK")
BATCH_SIZE = 8
TAP_GAP_MS = 40
VERIFY_DELAY = .35
VERIFY_TIMEOUT = 2.5
STABLE_WAIT = .45
MAX_REPLANS = 2


@dataclass
class TroopGroup:
    """Trạng thái một wave quân: kế hoạch, batch đã gửi và kết quả OCR đã xác minh."""
    card: tuple[int, str, str]
    before: int
    plan: tuple[tuple[int, int], ...]
    entries: tuple[int, ...] = ()
    direction: str = ""
    edges: tuple = ()
    slots: int = 0
    cursor: int = 0
    batch: tuple[tuple[int, int], ...] = ()
    batch_sent: int = 0
    sent: int = 0
    sent_total: int = 0
    verified_total: int = 0
    sent_frame: int = 0
    verify_at: float = 0.0
    probe: int | None = None
    probe_since: float = 0.0
    unreadable_since: float | None = None
    replans: int = 0
    status: str = "ready"
    interrupted: bool = False
    batch_size: int = field(default=BATCH_SIZE)
    last_indices: tuple[int, ...] = ()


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
                             "wave_number": plan.wave_number, "max_waves": plan.max_waves,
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


def new_group(battle, card, count, plan, entries):
    """Tạo wave quân đã chọn ô và sẵn sàng gửi batch đầu tiên."""
    slot, role, name = card
    group = TroopGroup(card=(slot, role, name), before=count, plan=plan.points,
                       entries=tuple(entries), direction=plan.direction, edges=plan.edges,
                       slots=plan.slots, batch_size=battle.batch_size)
    battle.troop_group = group
    battle.unresolved_cards.add((role, name))
    battle.metrics["waves"] += 1
    log.info("[WAVE] %s slot=%d wave=%d/%d count=%d kind=%s edges=%s slots=%d direction=%s points=%s",
             name, slot + 1, plan.wave_number, plan.max_waves, count, classify(role, name),
             plan.edges, plan.slots, plan.direction, plan.points)
    return group


def _set_entries(battle, indices, status):
    """Cập nhật trạng thái planned/sent/verified cho đúng các điểm của batch."""
    for index in indices:
        if 0 <= index < len(battle.plan_entries):
            battle.plan_entries[index]["status"] = status


def _find_slot(vision, role, name):
    """Tìm lại đúng ô sau khi thanh quân dịch; chỉ nhận khi có duy nhất một ô khớp."""
    try:
        cards = vision.deck(allow_empty=True)
    except (RuntimeError, AttributeError):
        return None
    matches = [slot for slot, card_role, card_name in cards if card_role == role and card_name == name]
    return matches[0] if len(matches) == 1 else None


def _finish_unverified(battle, group, frame, reason, remaining=None):
    """Không chốt thành công khi thiếu bằng chứng; lưu ảnh và để Final Army Scan xử lý."""
    i, role, name = group.card
    group.status = "failed"
    _set_entries(battle, getattr(group, "last_indices", ()), "uncertain")
    wave = _last_wave(battle, group.card)
    if wave:
        wave["status"] = "failed"
    battle.vision.evidence(battle.started, "10_army_remaining", (0, 619, 860, 727),
                           labels=[(i, f"{name} sent={group.sent_total} {reason}")])
    if remaining not in (None, 0):
        battle.vision.save_army_sample(i)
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
    group.replans += 1
    group.plan, group.cursor = plan.points, 0
    group.entries = register_entries(battle, (i, role, name), plan.points)
    record_wave(battle, (i, role, name), plan, remaining, group.entries)
    group.before = remaining
    group.direction, group.edges, group.slots = plan.direction, plan.edges, plan.slots
    group.probe = None
    group.batch = ()
    group.verify_at = 0.0
    group.unreadable_since = None
    group.status = "ready"
    wave = _last_wave(battle, group.card)
    if wave:
        wave["status"] = "partial"
    log.info("[BATCH] %s slot=%d bổ sung #%d remaining=%d edges=%s slots=%d direction=%s",
             name, i + 1, group.replans, remaining, plan.edges, plan.slots, plan.direction)
    battle.save_plan_evidence()
    return False


def _send_batch(battle, group, frame, cancelled):
    """Gửi một batch trong đúng một lệnh MEMUC; ghi trạng thái trước I/O để không phát lại mù."""
    i, role, name = group.card
    if group.interrupted:
        return _finish_unverified(battle, group, frame, "recovery interrupted")
    if battle.screen != "IN_BATTLE":
        return False
    if not battle.vision.selected(i):
        group.interrupted = True
        return _finish_unverified(battle, group, frame, "selection changed")
    start = group.cursor
    batch = group.plan[start:start + group.batch_size]
    if not batch:
        return _replan(battle, group, group.before, battle.clock(), "hết wave")
    group.batch, group.batch_sent, group.cursor = batch, len(batch), start + len(batch)
    group.sent += len(batch)
    group.sent_total += len(batch)
    group.sent_frame = frame.id
    group.verify_at = battle.clock() + VERIFY_DELAY
    group.status = "verify"
    group.probe = None
    group.unreadable_since = None
    indices = group.entries[start:start + len(batch)]
    _set_entries(battle, indices, "sent")
    group.last_indices = indices
    wave = _last_wave(battle, group.card)
    if wave:
        wave["status"] = "sent"
    battle.drops += len(batch)
    battle.metrics["batches"] += 1
    battle.metrics["taps_sent"] += len(batch)
    began = perf_counter_ns()
    try:
        battle.controller.click_batch(batch, gap_ms=battle.tap_gap_ms, cancelled=cancelled)
    except InterruptedError:
        _set_entries(battle, indices, "uncertain")
        log.warning("[BATCH] %s interrupted mid-batch; delivery uncertain; no replay.", name)
        raise
    except Exception:
        _set_entries(battle, indices, "uncertain")
        raise
    elapsed = (perf_counter_ns() - began) / 1e6
    battle.metrics["batch_exec_ms"] += elapsed
    log.info("[BATCH] %s slot=%d send=%d total_sent=%d/plan=%d edges=%s slots=%d batch_ms=%.1f gap=%d",
             name, i + 1, len(batch), group.cursor, len(group.plan), group.edges,
             group.slots, elapsed, battle.tap_gap_ms)
    return False


def troop_step(battle, frame, cancelled):
    """Một bước của wave: gửi batch kế tiếp hoặc OCR xác minh batch trước trên frame mới."""
    group = battle.troop_group
    if group is None or cancelled():
        return False
    if group.status == "ready":
        return _send_batch(battle, group, frame, cancelled)
    tick = battle.clock()
    if frame.id <= group.sent_frame or tick < group.verify_at:
        return False
    return _verify(battle, group, frame, tick)


def _verify(battle, group, frame, tick):
    """Đối chiếu before/after sau batch: giảm đúng, giảm một phần, bằng, tăng hoặc không đọc được."""
    i, role, name = group.card
    vision = battle.vision
    if battle.screen != "IN_BATTLE":
        if tick - group.verify_at < 1.0 and battle.screen == "OPPONENT_FOUND":
            group.verify_at = tick + .15
            return False
        return _finish_unverified(battle, group, frame, f"screen={battle.screen}")
    began = perf_counter_ns()
    remaining = vision.troop_count(i)
    battle.metrics["verify_ocr_ms"] += (perf_counter_ns() - began) / 1e6
    # Ô đang được chọn vẫn còn viền chọn; ô đã về x0 có thể mất mẫu màu và chân dung xám.
    identity_lost = not vision.selected(i) and not vision.known(i, role, name)
    if identity_lost and remaining != 0:
        slot = _find_slot(vision, role, name)
        if slot is None:
            if group.unreadable_since is None:
                group.unreadable_since = tick
            if tick - group.unreadable_since < VERIFY_TIMEOUT:
                group.verify_at = tick + .20
                return False
            return _finish_unverified(battle, group, frame, "slot identity lost", remaining)
        log.warning("[BATCH] %s đổi ô %d -> %d sau khi thả; xác minh lại theo tên.", name, i + 1, slot + 1)
        group.card = (slot, role, name)
        i = slot
        if battle.card < len(battle.deck or ()):
            if battle.deck[battle.card][1:] == (role, name):
                battle.deck[battle.card] = (slot, role, name)
        began = perf_counter_ns()
        remaining = vision.troop_count(i)
        battle.metrics["verify_ocr_ms"] += (perf_counter_ns() - began) / 1e6
    log.debug("[BATCH] OCR %s frame=%d before=%d now=%s", name, frame.id, group.before, remaining)
    if remaining is None or remaining > group.before:
        reason = "OCR unreadable" if remaining is None else f"count increased {group.before}->{remaining}"
        if group.unreadable_since is None:
            group.unreadable_since = tick
            vision.evidence(battle.started, "10_army_remaining", (0, 619, 860, 727),
                            labels=[(i, f"{name} {reason}")])
        if tick - group.unreadable_since < VERIFY_TIMEOUT:
            group.verify_at = tick + .20
            return False
        return _finish_unverified(battle, group, frame, reason, remaining)
    decrease = group.before - remaining
    sent = group.batch_sent
    if decrease == sent:
        return _accept_decrease(battle, group, frame, tick, remaining, decrease)
    if remaining == 0:
        # Hết sạch trên thanh quân vẫn chấp nhận nhưng đánh dấu lệch số tap đã gửi.
        if decrease != sent:
            battle.degraded = True
            log.warning("[BATCH] %s slot=%d after=0 nhưng giảm %d khác %d tap đã gửi.",
                        name, i + 1, decrease, sent)
        return _accept_decrease(battle, group, frame, tick, remaining, min(decrease, sent))
    if decrease == 0:
        if group.probe != remaining:
            group.probe, group.probe_since = remaining, tick
        elif tick - group.probe_since >= STABLE_WAIT:
            log.warning("[BATCH] %s slot=%d không giảm sau %d tap (before=%d); thử tọa độ khác.",
                        name, i + 1, sent, group.before)
            _set_entries(battle, group.last_indices, "failed")
            return _replan(battle, group, remaining, tick, "không giảm")
        group.verify_at = tick + .15
        return False
    if 0 < decrease < sent:
        if group.probe != remaining:
            group.probe, group.probe_since = remaining, tick
        elif tick - group.probe_since >= STABLE_WAIT:
            log.warning("[BATCH] %s slot=%d chỉ giảm %d/%d; xác minh phần thực tế.",
                        name, i + 1, decrease, sent)
            return _accept_decrease(battle, group, frame, tick, remaining, decrease)
        group.verify_at = tick + .15
        return False
    if group.probe != remaining:
        group.probe, group.probe_since = remaining, tick
    elif tick - group.probe_since >= STABLE_WAIT:
        log.warning("[BATCH] %s slot=%d giảm vượt số tap %d>%d; đánh dấu lỗi OCR.",
                    name, i + 1, decrease, sent)
        battle.degraded = True
        return _finish_unverified(battle, group, frame, "count decrease exceeds sent", remaining)
    group.verify_at = tick + .15
    return False


def _accept_decrease(battle, group, frame, tick, remaining, decrease):
    """Ghi nhận phần quân giảm đã xác minh; tiếp tục kế hoạch hoặc bổ sung tọa độ mới."""
    i, role, name = group.card
    sent = group.batch_sent
    partial = decrease != sent
    _set_entries(battle, group.last_indices, "partial" if partial else "verified")
    battle.mark_deployed()
    battle.verified_troops += decrease
    group.verified_total += decrease
    battle.metrics["verified_batches"] += 1
    log.info("[BATCH] OCR-verified %s slot=%d sent=%d before=%d after=%d verified=%d partial=%s",
             name, i + 1, sent, group.before, remaining, decrease, partial)
    battle.vision.evidence(battle.started, "10_army_remaining", (0, 619, 860, 727),
                           labels=[(i, f"{name} x{remaining} verified={decrease}/{sent}")])
    if remaining == 0:
        wave = _last_wave(battle, group.card)
        if wave:
            wave["status"] = "verified" if not partial else "partial"
        battle.unresolved_cards.discard((role, name))
        battle.card += 1
        battle.selected_card = None
        battle.troop_group = None
        log.info("[BATCH] %s slot=%d hoàn tất x%d đã xác minh.", name, i + 1, group.verified_total)
        battle.save_plan_evidence()
        return False
    planned_left = len(group.plan) - group.cursor
    group.before = remaining
    group.probe = None
    group.unreadable_since = None
    if not partial and planned_left == remaining:
        group.status = "ready"
        group.batch = ()
        group.verify_at = 0.0
        battle.save_plan_evidence()
        return False
    reason = "một phần" if partial else "còn quân sau wave"
    return _replan(battle, group, remaining, tick, reason)
