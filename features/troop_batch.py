"""Thả quân thường theo nhóm ngắn; đọc OCR sau nhóm, không thả mù qua popup."""
from dataclasses import dataclass
from math import dist
import logging
from time import perf_counter_ns

log = logging.getLogger("coc.ATTACK")
GROUP_SIZE = 4


@dataclass
class TroopGroup:
    """Giữ một kế hoạch của đúng ô; sent đếm tap đã gửi hoặc chưa rõ giao nhận."""
    card: tuple[int, str, str]
    before: int
    plan: tuple[tuple[int, int], ...]
    sent: int = 0
    verify_by: float = 0.
    probe: int | None = None
    interrupted: bool = False


def troop_points(battle, name):
    """Dùng dãy điểm ONNX cũ; lính sự kiện bắt đầu từ đầu kia."""
    points = battle.points or ()
    return points[::-1] if name.startswith("event_") else points


def drop_plan(points, count):
    """Phủ dọc cạnh từ nhóm đầu; dùng hết điểm rồi mới lặp."""
    if count <= 0 or not points:
        return ()
    if count == 1:
        return (points[len(points)//2],)
    spread, pending = [points[0]], list(points[1:])
    while pending:
        i = max(range(len(pending)), key=lambda j: min(dist(pending[j], p) for p in spread))
        spread.append(pending.pop(i))
    return tuple(spread[i % len(spread)] for i in range(count))


def troop_step(battle, frame, cancelled):
    """Gửi tối đa một tap trên frame rõ; True yêu cầu quét lại ô chưa xác minh."""
    group = battle.troop_group
    i, role, name = group.card
    vision = battle.vision
    if cancelled():
        return False
    tick = battle.clock()
    selected = vision.selected(i)
    known = vision.known(i, role, name)
    if not selected or not known:
        group.interrupted = True  # Không tiếp tục gửi, kể cả ô nổi viền lại sau đó.
    if group.interrupted and not group.sent:
        battle.troop_group = None
        return False
    planned = min(GROUP_SIZE, len(group.plan))
    if not group.interrupted and group.sent < planned:
        point = group.plan[group.sent]
        group.sent += 1  # Ghi trước I/O vì Android có thể đã nhận tap khi Pause.
        battle.drops += 1
        group.verify_by = tick + 2.5
        began = perf_counter_ns()
        battle.controller.click(*point, cancelled=cancelled)
        log.debug("[BATCH] Tap %s frame=%d index=%d point=%s memuc_ms=%.3f",
                  name, frame.id, group.sent, point, (perf_counter_ns()-began)/1e6)
        return False

    return verify_group(battle, group, frame, tick, planned, known)


def verify_group(battle, group, frame, tick, planned, known):
    """Đối chiếu số giảm thực tế; chờ mẫu ổn định nếu nhóm chỉ thành công một phần."""
    i, role, name = group.card
    vision = battle.vision
    began = perf_counter_ns()
    remaining = vision.troop_count(i) if known else None
    log.debug("[BATCH] OCR %s frame=%d before=%d now=%s ms=%.3f",
              name, frame.id, group.before, remaining, (perf_counter_ns()-began)/1e6)
    stable = remaining is not None and remaining == group.probe
    group.probe = remaining
    decrease = group.before - remaining if remaining is not None else -1
    if decrease == group.sent or (0 < decrease < group.sent and stable
                                  and tick >= group.verify_by - 2.1):
        log.info("[BATCH] %s slot=%d planned=%d sent=%d before=%d after=%d verified=%d",
                 name, i+1, planned, group.sent, group.before, remaining, decrease)
        battle.mark_deployed()
        battle.verified_troops += decrease
        battle.retry_card = None
        battle.troop_group = None
        if not remaining:
            battle.unresolved_cards.discard((role, name))
            battle.card += 1
        elif not group.interrupted and battle.points:
            # Khi xác minh nhóm thiếu hoặc vừa thử một tap riêng, tính lại từ số thực tế.
            left = group.plan[group.sent:]
            plan = left if len(left) == remaining else drop_plan(troop_points(battle, name), remaining)
            battle.troop_group = TroopGroup(group.card, remaining, plan)
        return False

    if tick < group.verify_by:
        return False
    battle.troop_group = None
    key = (i, name, group.before)
    shots = troop_points(battle, name)
    vision.evidence(battle.started, f"troop_group_unverified_{frame.id}", (0, 619, 860, 727))
    log.warning("[BATCH] %s slot=%d unresolved sent=%d before=%d after=%s interrupted=%s",
                name, i+1, group.sent, group.before,
                remaining if remaining is not None else "N/A", group.interrupted)
    if (not group.interrupted and stable and decrease == 0 and battle.screen == "IN_BATTLE"
            and len(shots) > 1 and battle.retry_card != key):
        # Chỉ thử một điểm khác khi hai frame vẫn cho thấy đúng số ban đầu.
        point = next((p for p in reversed(shots) if p != group.plan[group.sent - 1]), None)
        if point:
            battle.retry_card = key
            battle.troop_group = TroopGroup(group.card, group.before, (point,))
            return False
    return True
