"""Thao tác triển khai từng thẻ quân, tướng, CC/Siege, phép và xác minh trên frame mới."""
import logging
from time import perf_counter_ns

from features.all_troops import plan_wave
from features.reward import ARMY_BAR
from features.troop_batch import new_group, record_wave, register_entries, troop_step
from vision.army import CARD_X, classify
from vision.deployment import spread_spell_point

log = logging.getLogger("coc.ATTACK")
UNREADABLE_TIMEOUT = 2.5


def spell_targets(battle, name):
    """Lấy dãy mục tiêu Rage riêng hoặc các điểm phép thông thường trong vùng hợp lệ."""
    return battle.vision.rage_points if name == "rage" else battle.vision.spell_points


def drop_allowed(battle, state):
    """Chỉ cho thả khi màn hình xác minh, loot chấp nhận, camera ổn định, ONNX và thanh quân sẵn sàng."""
    if state == "IN_BATTLE":
        return True
    if state != "OPPONENT_FOUND" or battle.scout_drop_failed:
        return False
    camera_ok = battle.zoomed or not battle.zoom_out
    return bool(battle.loot_ok and camera_ok and battle.points and battle.prepared
                and battle.pending is None and battle.vision.popup is None)


def _mark_drop_tap(battle):
    """Ghi mốc tap thả đầu tiên của trận để đo first_drop_ms."""
    if battle.metrics["first_tap_at"] is None:
        battle.metrics["first_tap_at"] = perf_counter_ns()


def _next_entry(battle, card):
    """Chỉ số điểm kế hoạch kế tiếp của thẻ để đánh dấu trạng thái bằng chứng."""
    for index, entry in enumerate(battle.plan_entries):
        if (entry["slot"], entry["role"], entry["name"]) == card and entry["status"] == "planned":
            return index
    return None


def _set_entry(battle, index, status):
    """Cập nhật trạng thái một điểm kế hoạch nếu có."""
    if index is not None and 0 <= index < len(battle.plan_entries):
        battle.plan_entries[index]["status"] = status


def build_group(battle, card, count):
    """Tạo wave quân thực tế; dùng kế hoạch PrepareAttack nếu khớp, nếu không lập lại có avoid."""
    slot, role, name = card
    planned = battle.planned_waves.pop(card, None)
    if planned and len(planned[0].points) == count:
        plan, entries = planned
    else:
        if planned:
            for index in planned[1]:
                _set_entry(battle, index, "failed")
        avoid = {tuple(entry["point"]) for entry in battle.plan_entries
                 if (entry["slot"], entry["role"], entry["name"]) == card
                 and entry["status"] in ("sent", "verified", "partial", "failed", "uncertain")}
        began = perf_counter_ns()
        plan = plan_wave(getattr(battle.vision, "geometry", None), card, count, battle.sides_mode,
                         giant_count=battle.giant_count(name), avoid=avoid)
        battle.metrics["planning_ms"] += (perf_counter_ns() - began) / 1e6
        if plan is None:
            return None
        entries = register_entries(battle, card, plan.points, classify(role, name))
        record_wave(battle, card, plan, count, entries)
        battle.planned_indices[card] = entries
    group = new_group(battle, card, count, plan, entries)
    log.info("[ARMY OCR] phase=before slot=%d unit=%s count=%d (snapshot)", slot + 1, name, count)
    return group


def select_card(battle, frame, cancelled, card, role, name):
    """Chọn đúng ô quân và xác minh viền chọn + chân dung trên frame mới."""
    i = card[0]
    xy = battle.vision.select_position(i, role, name)
    if not xy:
        return skip_card(battle, f"{name}: portrait not verified")

    def selected(s):
        """Xác minh ô dự kiến đã nổi viền và đúng chân dung trên frame mới."""
        if s not in ("OPPONENT_FOUND", "IN_BATTLE"):
            return False
        if not battle.vision.selected(i) or not battle.vision.known(i, role, name):
            return False
        battle.metrics["selection_ms"] += (perf_counter_ns() - battle.selection_started) / 1e6
        battle.selected_card = card
        return True

    battle.selection_started = perf_counter_ns()
    battle._send(frame, cancelled, xy, "Chọn ô quân", selected, 2.5)
    return False


def ensure_selected(battle, frame, cancelled, card):
    """Bảo đảm ô đúng đang được chọn và khớp chân dung; trả False khi còn chờ hoặc đã bỏ ô."""
    i, role, name = card
    vision = battle.vision
    if not vision.selected(i):
        select_card(battle, frame, cancelled, card, role, name)
        return False
    if battle.selected_card != card:
        if not vision.known(i, role, name):
            skip_card(battle, f"{name}: selected portrait not verified")
            return False
        battle.selected_card = card
    return True


def _move_card(battle, old_card, new_slot, role, name):
    """Cập nhật vị trí ô của thẻ trong deck/snapshot khi thanh quân dịch chuyển."""
    if battle.card < len(battle.deck or ()) and battle.deck[battle.card] == old_card:
        battle.deck[battle.card] = (new_slot, role, name)
    old_count = battle.snapshot_counts.pop(old_card, None)
    if old_count is not None:
        battle.snapshot_counts[(new_slot, role, name)] = old_count
    for item in battle.army_snapshot:
        if item["slot"] == old_card[0] and item["role"] == role and item["name"] == name:
            item["slot"] = new_slot
            item["position"] = (CARD_X[new_slot], 670)
    battle.planned_waves.pop(old_card, None)


def _read_count(battle, frame, i, role, name, use_snapshot):
    """Đọc số lượng hiện tại; OCR None thì xác minh lại chân dung/ô, chờ frame mới rồi bỏ ô nếu quá hạn."""
    vision = battle.vision
    card = (i, role, name)
    count = battle.snapshot_counts.get(card) if use_snapshot else None
    if count is not None:
        return count
    began = perf_counter_ns()
    count = vision.troop_count(i)
    battle.metrics["verify_ms"] += (perf_counter_ns() - began) / 1e6
    if count is None and not vision.selected(i) and not vision.known(i, role, name):
        moved = vision.find_slot(role, name)
        if moved is not None and moved != i:
            log.warning("[ARMY OCR] %s đổi ô %d -> %d trước khi thả; đọc lại ô mới.",
                        name, i + 1, moved + 1)
            _move_card(battle, card, moved, role, name)
            i = moved
            card = (i, role, name)
            began = perf_counter_ns()
            count = vision.troop_count(i)
            battle.metrics["verify_ms"] += (perf_counter_ns() - began) / 1e6
    if count is None:
        tick = battle.clock()
        if battle.count_unread_since is None:
            battle.count_unread_since = tick
            vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                            labels=[(i, f"{name} quantity unreadable")])
            vision.ocr_failure_evidence(battle.started, i, name, "before_batch")
            log.info("[ARMY OCR] phase=before slot=%d unit=%s count=N/A frame=%d",
                     i + 1, name, frame.id)
        elif tick - battle.count_unread_since > UNREADABLE_TIMEOUT:
            vision.evidence(battle.started, f"ocr_unreadable_slot_{i+1}_{frame.id}", ARMY_BAR)
            vision.ocr_failure_evidence(battle.started, i, name, "unreadable_timeout")
            return skip_card(battle, f"{name}: unreadable quantity")
        return None
    battle.count_unread_since = None
    if use_snapshot:
        battle.snapshot_counts[card] = count
        entry = next((item for item in battle.army_snapshot if item["slot"] == i), None)
        if entry is not None:
            entry["count"] = count
    return count


def deploy_troop(battle, frame, cancelled, card):
    """Đọc số lượng quân, chọn ô, thả theo batch kế hoạch và xác minh sau từng batch."""
    i, role, name = card
    count = _read_count(battle, frame, i, role, name, True)
    if count is None:
        return
    if battle.card < len(battle.deck or ()):
        card = i, role, name = battle.deck[battle.card]
    if count <= 0:
        log.info("[ARMY OCR] phase=before slot=%d unit=%s count=0 frame=%d", i + 1, name, frame.id)
        battle.unresolved_cards.discard((role, name))
        battle.selected_card = None
        battle.card += 1
        battle.maybe_initial_done()
        return
    if not ensure_selected(battle, frame, cancelled, card):
        return
    if battle.troop_group is not None or not drop_allowed(battle, battle.screen):
        return
    group = build_group(battle, card, count)
    if group is None:
        return skip_card(battle, f"{name}: no verified ONNX SlotsPerEdge plan")
    if troop_step(battle, frame, cancelled):
        skip_card(battle, "troop group not verified")


def deploy_hero(battle, frame, cancelled, card):
    """Chọn tướng, thả tại điểm an toàn và xác minh bằng vạch máu xanh trên hai frame mới."""
    i, role, name = card
    vision = battle.vision
    if vision.hero_health(i):
        return skip_card(battle, f"{name}: ability already active; refused another tap")
    if not ensure_selected(battle, frame, cancelled, card):
        return
    if vision.hero_health(i):
        return skip_card(battle, f"{name}: ability already active; refused another tap")
    if not drop_allowed(battle, battle.screen):
        return
    point = battle.hero_anchor
    if not point:
        return skip_card(battle, "no verified central anchor")
    index = _next_entry(battle, card)
    _set_entry(battle, index, "uncertain")
    sent_ns = perf_counter_ns()
    _mark_drop_tap(battle)
    health_frame = None

    def deployed(s):
        """Xác minh tướng đúng đã thả bằng vạch máu xanh trên hai frame mới."""
        nonlocal health_frame
        if s != "IN_BATTLE" or not vision.hero_health(i):
            health_frame = None
            return False
        if health_frame is None:
            health_frame = battle.last_id
            return False
        if health_frame == battle.last_id:
            return False
        battle.metrics["hero_deploy_ms"] += (perf_counter_ns() - sent_ns) / 1e6
        battle.mark_deployed()
        battle.card += 1
        _set_entry(battle, index, "sent")
        battle.verified_heroes[name] = vision.deployed_portrait(i)
        battle.verified_hero_slots.add(i)
        battle.unresolved_cards.discard((role, name))
        battle.hero_drops.append((point[0], point[1], name))
        battle.selected_card = None
        vision.positions_evidence(battle.started, "hero", battle.hero_drops,
                                  battle.spell_drops, battle.rage_used)
        log.info("Verified deployed hero health bar: %s slot=%d at %s", name, i + 1, point)
        return True

    battle.drops += 1
    battle._send(frame, cancelled, point, "Thả quân", deployed, 3)


def deploy_special(battle, frame, cancelled, card):
    """Chọn CC/Siege, ghi trạng thái trước thả và chỉ xác minh khi ô mất bằng bằng chứng dương."""
    i, role, name = card
    vision = battle.vision
    if not ensure_selected(battle, frame, cancelled, card):
        return
    if not drop_allowed(battle, battle.screen):
        return
    point = battle.hero_anchor
    if not point:
        return skip_card(battle, "no verified central anchor")
    pre_state = {"slot": i, "selected": bool(vision.selected(i)),
                 "known": bool(vision.known(i, role, name))}
    if not (pre_state["selected"] and pre_state["known"]):
        return skip_card(battle, f"{name}: pre-drop state not verified")
    index = _next_entry(battle, card)
    _set_entry(battle, index, "uncertain")
    sent_ns = perf_counter_ns()
    _mark_drop_tap(battle)
    evidence_frames = set()

    def deployed(s):
        """Xác minh CC/Siege đã rời thanh quân bằng ô trống/x0 ổn định trên hai frame mới."""
        if s != "IN_BATTLE":
            return False
        if vision.known(i, role, name) or vision.remaining(i):
            evidence_frames.clear()
            return False
        if any(vision.known(j, role, name) for j in range(len(CARD_X)) if j != i):
            evidence_frames.clear()
            return False
        positive = (vision.empty_slot(CARD_X[i]) or vision._zero_badge(i)
                    or (not vision.remaining(i) and vision.troop_count(i) == 0))
        if not positive:
            evidence_frames.clear()
            return False
        evidence_frames.add(battle.last_id)
        if len(evidence_frames) < 2:
            return False
        battle.metrics["special_deploy_ms"] += (perf_counter_ns() - sent_ns) / 1e6
        battle.mark_deployed()
        battle.card += 1
        _set_entry(battle, index, "sent")
        battle.unresolved_cards.discard((role, name))
        battle.hero_drops.append((point[0], point[1], name))
        battle.selected_card = None
        vision.positions_evidence(battle.started, "hero", battle.hero_drops,
                                  battle.spell_drops, battle.rage_used)
        log.info("Verified deployed %s: %s slot=%d at %s state=%s", role, name, i + 1, point, pre_state)
        return True

    battle.drops += 1
    log.info("Thả %s từ ô %d tại %s pre=%s", role, i + 1, point, pre_state)
    battle._send(frame, cancelled, point, "Thả quân", deployed, 3)


def _spell_point(battle, name):
    """Chọn tọa độ phép kế tiếp: Rage trải xa điểm đã thả, phép khác xoay vòng điểm ONNX."""
    points = spell_targets(battle, name)
    if not points:
        return None
    if name == "rage":
        point = spread_spell_point(points, battle.rage_attempted)
        if point is not None:
            battle.rage_attempted.append(point)
        return point
    casts = sum(1 for _, unit in battle.spell_drops if unit == name)
    return points[casts % len(points)]


def deploy_spell(battle, frame, cancelled, card):
    """Đọc số phép, chọn ô, đặt tại điểm hợp lệ và xác minh số giảm đúng một đơn vị."""
    i, role, name = card
    vision = battle.vision
    if not vision.known(i, role, name):
        return skip_card(battle, f"{name}: slot identity changed")
    count = _read_count(battle, frame, i, role, name, False)
    if count is None:
        return
    if count == 0:
        log.info("[ARMY OCR] phase=before slot=%d unit=%s count=0 frame=%d", i + 1, name, frame.id)
        battle.unresolved_cards.discard((role, name))
        battle.card += 1
        return
    if not ensure_selected(battle, frame, cancelled, card):
        return
    if not drop_allowed(battle, battle.screen):
        return
    point = _spell_point(battle, name)
    if point is None:
        return skip_card(battle, "no unused verified spell point")
    old = count
    log.info("[ARMY OCR] phase=before slot=%d unit=%s count=%d frame=%d", i + 1, name, count, frame.id)
    index = _next_entry(battle, card)
    _set_entry(battle, index, "uncertain")
    sent_ns = perf_counter_ns()
    _mark_drop_tap(battle)

    def deployed(s):
        """Xác nhận phép đã trừ đúng một đơn vị trên frame mới."""
        if s != "IN_BATTLE" or not vision.known(i, role, name):
            return False
        remaining = vision.troop_count(i)
        if remaining != old - 1:
            return False
        battle.metrics["spell_deploy_ms"] += (perf_counter_ns() - sent_ns) / 1e6
        battle.mark_deployed()
        _set_entry(battle, index, "sent")
        if name == "rage":
            battle.rage_used.append(point)
        battle.spell_drops.append((point, name))
        log.info("Verified %s slot=%d x%d -> x%d at %s", name, i + 1, old, remaining, point)
        vision.positions_evidence(battle.started, "spell", battle.hero_drops,
                                  battle.spell_drops, battle.rage_used)
        if remaining == 0:
            battle.unresolved_cards.discard((role, name))
            battle.card += 1
            battle.selected_card = None
        return True

    battle.drops += 1
    log.info("Thả %s từ ô %d tại %s", name, i + 1, point)
    battle._send(frame, cancelled, point, "Thả quân", deployed, 3)


def deploy_card(battle, frame, cancelled):
    """Điều phối đúng một thẻ theo thứ tự AllTroops sang hàm nghiệp vụ theo vai trò."""
    i, role, name = battle.deck[battle.card]
    card = (i, role, name)
    if role == "troops":
        return deploy_troop(battle, frame, cancelled, card)
    if role == "heroes":
        return deploy_hero(battle, frame, cancelled, card)
    if role in ("cc", "siege"):
        return deploy_special(battle, frame, cancelled, card)
    if role == "spells":
        return deploy_spell(battle, frame, cancelled, card)
    return skip_card(battle, f"{name}: unsupported role")


def skip_card(battle, reason):
    """Ghi ô chưa xác minh và lưu mẫu nếu bật bằng chứng; không giả định đã thả thành công."""
    battle.selected_card = None
    battle.count_unread_since = None
    if battle.troop_group is not None:
        group = battle.troop_group
        group.status = "unresolved"
        if group.unverified_batch:
            battle.metrics["uncertain_taps"] += group.unverified_batch
            group.unverified_batch = 0
        battle.troop_group = None
    if battle.card < len(battle.deck or ()):
        slot, role, name = battle.deck[battle.card]
        battle.unresolved_cards.add((role, name))
        for entry in battle.plan_entries:
            if (entry["slot"], entry["role"], entry["name"]) == (slot, role, name):
                if entry["status"] == "planned":
                    entry["status"] = "failed"
                elif entry["status"] == "sent":
                    entry["status"] = "uncertain"
        log.warning("Skipped army slot %d: %s", slot + 1, reason)
        battle.vision.save_army_sample(slot)
        if battle.screen == "OPPONENT_FOUND" and battle.metrics.get("first_tap_at") is not None:
            battle.scout_drop_failed = True
        battle.card += 1
    battle.save_plan_evidence()
    return True
