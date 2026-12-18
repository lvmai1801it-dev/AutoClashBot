"""Lập kế hoạch AllTroops từ ONNX, PrepareAttack, Final Army Scan và điều phối Deploy."""
import logging
from time import perf_counter_ns

import numpy as np

from features.all_troops import hero_anchor, ordered, plan_wave
from features.deploy_cards import deploy_card, skip_card, spell_targets
from features.reward import ARMY_BAR, confirm_event_troop
from features.troop_batch import record_wave, register_entries, troop_step
from vision.army import CARD_X, classify
from vision.deployment import spread_spell_point

log = logging.getLogger("coc.ATTACK")


def deploy(battle, state, frame, cancelled):
    """Điều phối zoom, ONNX, PrepareAttack, AllTroops và xác minh sau từng batch."""
    if battle.event_reward and state in ("IN_BATTLE", "OPPONENT_FOUND"):
        confirm_event_troop(battle, frame)
        return
    if battle.troop_group is not None:
        if troop_step(battle, frame, cancelled):
            skip_card(battle, "troop group not verified")
        return
    if battle.scout_drop_failed and state == "OPPONENT_FOUND":
        return  # Không gửi thêm thao tác thả khi kết quả đợt đầu chưa rõ.
    if battle.prepared and battle.card >= len(battle.deck or ()):
        if state == "IN_BATTLE" and not battle.army_scanned:
            scan_army(battle)
            battle.save_plan_evidence()
        return
    if battle.zoom_out and not battle.zoomed and not zoom_ready(battle, state, cancelled):
        return
    if battle.points is None:
        battle.points = tuple(battle.vision.drop_points())
        geo = getattr(battle.vision, "geometry", None)
        if geo is not None:
            battle.metrics["onnx_ms"] += geo.timings["onnx"] * 1000
            battle.metrics["geometry_ms"] += geo.timings["total"] * 1000
            battle.vision.field_evidence(battle.started, geo, battle.evidence_saved)
        if battle.metrics["camera_ready_at"] is None and (battle.zoomed or not battle.zoom_out):
            battle.metrics["camera_ready_at"] = perf_counter_ns()
        if not battle.points and not battle.rechecked_zone:
            battle.rechecked_zone = True
            battle.points = None
            log.warning("No safe edge on first frame; retrying on a fresh frame.")
        return
    if not battle.points:
        raise RuntimeError("No verified ONNX deployment edge after two frames; no Next or drop.")
    if not battle.prepared:
        prepare_attack(battle, state, frame, cancelled)
        return
    deploy_card(battle, frame, cancelled)


def zoom_ready(battle, state, cancelled):
    """Kiểm tra bản đồ ổn định từ frame trinh sát trước khi chạy phân vùng thả."""
    stamp = battle.vision.camera_stamp()
    tick = battle.clock()
    if battle.zoom_probe is None:
        if state != "OPPONENT_FOUND":
            battle.degraded = True
            battle.zoomed = True
            log.warning("Camera not verified: battle began before zoom.")
            battle.metrics["camera_ready_at"] = battle.metrics["camera_ready_at"] or perf_counter_ns()
            return False
        settle = tick + .35
        battle.zoom_probe = stamp, None, settle
        battle.zoom_out(cancelled=cancelled)
        battle.zoom_probe = stamp, None, settle
        log.info("Zoom out: waiting for a fresh scout frame.")
        return False
    before, previous, settle = battle.zoom_probe
    if tick < settle:
        return False
    if previous is None or np.abs(stamp.astype(np.int16) - previous).mean() > 3:
        if tick < settle + 2:
            battle.zoom_probe = before, stamp, settle
            return False
        battle.degraded = True
        log.warning("Camera still unstable after zoom; will not count as a full pass.")
    else:
        log.info("Camera stable after zoom (map change %.2f); validating ONNX geometry.",
                 np.abs(stamp.astype(np.int16) - before).mean())
    battle.zoomed = True
    if battle.metrics["camera_ready_at"] is None:
        battle.metrics["camera_ready_at"] = perf_counter_ns()
    return True


def _resolve_event_slot(battle, vision, event_spec):
    """Xác nhận lại ô duy nhất của quân sự kiện sau popup; trả (sẵn sàng, spec mới)."""
    name, slot, saved_count = event_spec
    slots = vision.event_slots(name)
    if len(slots) == 1:
        return True, (name, slots[0], saved_count)
    if battle.clock() - battle.prepare_since <= 3:
        battle.deck_probe = None
        return False, event_spec
    battle.degraded = battle.event_issue = True
    battle.unresolved_cards.add(("troops", name))
    battle.event_spec = None
    vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                    labels=[(slot, f"{name}: event slot not confirmed")])
    log.warning("Event troop %s not rediscovered after popup; continuing actual bar.", name)
    return True, None


def _snapshot_cards(battle, vision, cards):
    """Chụp trạng thái từng ô trong một frame: loại, vai trò, số lượng và ghi nhận ô chưa rõ."""
    snapshot, counts = [], {}
    for slot in sorted(cards):
        role, name = cards[slot]
        kind = classify(role, name)
        available = True
        if role in ("troops", "spells"):
            count = vision.troop_count(slot)
        elif role in ("cc", "siege"):
            count = 1
        elif role == "heroes":
            available = name not in battle.verified_heroes and not vision.hero_health(slot)
            count = 1 if available else 0
        else:
            count = None
        snapshot.append({"slot": slot, "role": role, "name": name, "kind": kind,
                         "count": count, "available": available, "position": (CARD_X[slot], 670)})
        counts[(slot, role, name)] = count
    for slot in sorted(cards):
        role, name = cards[slot]
        entry = next(item for item in snapshot if item["slot"] == slot)
        if role == "unknown":
            battle.degraded = True
            battle.unresolved_cards.add(("unknown", name))
            vision.save_army_sample(slot)
            log.warning("[PREPARE] slot=%d unknown/ambiguous card; not counted as deployed.", slot + 1)
        elif entry["count"] == 0 and role == "heroes" and name not in battle.verified_heroes:
            battle.degraded = True
            battle.unresolved_cards.add((role, name))
            log.warning("[PREPARE] hero %s already active/unavailable; no ability tap.", name)
        elif entry["count"] == 0:
            battle.unresolved_cards.discard((role, name))
        elif role == "spells" and not spell_targets(battle, name):
            battle.degraded = True
            battle.unresolved_cards.add((role, name))
            log.warning("[PREPARE] spell %s has no verified ONNX target.", name)
    return snapshot, counts


def _plan_card(battle, card, plan, anchor, counts):
    """Đăng ký điểm thả kế hoạch cho đúng một thẻ theo vai trò."""
    slot, role, name = card
    kind = classify(role, name)
    count = counts[card]
    if role == "troops":
        if plan is None:
            return
        entries = register_entries(battle, card, plan.points, kind)
        record_wave(battle, card, plan, count, entries)
        battle.planned_waves[card] = (plan, entries)
        battle.planned_indices[card] = entries
    elif role in ("heroes", "cc", "siege"):
        if anchor is not None:
            battle.planned_indices[card] = register_entries(battle, card, [anchor], kind)
    elif role == "spells" and count:
        targets = spell_targets(battle, name)
        points, used = [], []
        for _ in range(count):
            point = (spread_spell_point(targets, used) if name == "rage"
                     else targets[len(used) % len(targets)])
            if point is None:
                break
            used.append(point)
            points.append(point)
        if points:
            battle.planned_indices[card] = register_entries(battle, card, points, kind)


def _build_plans(battle, vision, deck, counts):
    """Lập kế hoạch điểm ONNX cho toàn bộ thẻ và lưu điểm Hero trung tâm."""
    geo = getattr(vision, "geometry", None)
    plans = {}
    for card in deck:
        slot, role, name = card
        count = counts[card]
        if role == "troops" and count is not None and count > 0:
            plan = plan_wave(geo, card, count, battle.sides_mode, giant_count=battle.giant_count(name))
            if plan is not None:
                plans[card] = plan
    anchor = hero_anchor(geo, list(plans.values())) if geo is not None else None
    battle.hero_anchor = anchor
    battle.planned_waves, battle.planned_indices = {}, {}
    for card in deck:
        _plan_card(battle, card, plans.get(card), anchor, counts)


def _save_army_before(battle, vision, snapshot, deck):
    """Lưu ảnh thanh quân trước khi thả (06 nếu lần đầu, còn lại 10 với hậu tố tránh ghi đè)."""
    labels = []
    for number, (slot, role, name) in enumerate(deck, 1):
        entry = next(item for item in snapshot if item["slot"] == slot)
        amount = "?" if entry["count"] is None else entry["count"]
        labels.append((slot, f"{number}:{entry['kind'][:4]} {name[:9]} x{amount}"))
    name = ("06_army_before" if "06_army_before" not in battle.evidence_saved
            else "10_army_remaining")
    battle.evidence_saved.add("06_army_before")
    vision.evidence(battle.started, name, ARMY_BAR, labels=labels)


def prepare_attack(battle, state, frame, cancelled):
    """PrepareAttack: khóa thanh quân ổn định, chụp slot/loại/vai trò/số lượng một frame và lập kế hoạch."""
    vision = battle.vision
    if battle.prepare_since is None:
        battle.prepare_since = battle.clock()
    try:
        probe = tuple((slot, role, name) for slot, role, name, _ in
                      vision.remaining_cards(battle.verified_heroes, battle.verified_hero_slots))
    except RuntimeError as error:
        if battle.clock() - battle.prepare_since > 3:
            raise RuntimeError(str(error)) from None
        return False
    if probe != battle.deck_probe:
        battle.deck_probe = probe
        return False
    event_spec = battle.event_spec
    if event_spec:
        ready, event_spec = _resolve_event_slot(battle, vision, event_spec)
        if not ready:
            return False
    started = perf_counter_ns()
    cards = {slot: (role, name) for slot, role, name in probe}
    if event_spec:
        name, slot, _ = event_spec
        cards[slot] = ("troops", name)  # OCR again on this frame, not the grant frame.
    snapshot, counts = _snapshot_cards(battle, vision, cards)
    battle.army_snapshot, battle.snapshot_counts = snapshot, counts
    deck = ordered([(entry["slot"], entry["role"], entry["name"]) for entry in snapshot
                    if entry["role"] != "unknown" and entry["count"] != 0
                    and not (entry["role"] == "spells" and not spell_targets(battle, entry["name"]))])
    battle.deck, battle.card, battle.selected_card = deck, 0, None
    battle.deck_probe = None
    _save_army_before(battle, vision, snapshot, deck)
    log.info("[PREPARE] frame=%d order=%s", frame.id,
             ", ".join(f"#{number} slot={slot+1} {role}/{name} x{counts[(slot, role, name)]}"
                       for number, (slot, role, name) in enumerate(deck, 1)))
    battle.event_spec = None
    battle.prepare_since = None
    prepare_done = perf_counter_ns()
    plan_begin = perf_counter_ns()
    _build_plans(battle, vision, deck, counts)
    battle.prepared = True
    battle.metrics["prepare_ms"] += (prepare_done - started) / 1e6
    battle.metrics["planning_ms"] += (perf_counter_ns() - plan_begin) / 1e6
    if battle.metrics["army_ready_at"] is None:
        battle.metrics["army_ready_at"] = perf_counter_ns()
    geo = getattr(vision, "geometry", None)
    vision.field_evidence(battle.started, geo, battle.evidence_saved)
    battle.save_plan_evidence()
    return True


def _retry_candidate(battle, card):
    """Quyết định ô nào được Final Army Scan thử lại; không thả lại CC/Siege khi kết quả chưa rõ."""
    slot, role, name, count = card
    if role == "unknown" or role in ("cc", "siege"):
        return False
    if role == "heroes" and count is None:
        return False
    if role == "spells" and not spell_targets(battle, name):
        return False
    return True


def _final_evidence(battle, cards, left):
    """Lưu ảnh thanh quân còn lại, ảnh cuối, vị trí đặc biệt và chẩn đoán OCR None của Final Scan."""
    vision = battle.vision
    vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                    labels=[(slot, f"{role}/{name} x{count}") for slot, role, name, count in left])
    for slot, role, name, count in cards:
        if count is None and role != "unknown":
            vision.ocr_failure_evidence(battle.started, slot, name, "final_scan")
    vision.evidence(battle.started, "11_army_final", ARMY_BAR,
                    labels=[(slot, f"{role}/{name} x{count}") for slot, role, name, count in cards])
    for kind in ("hero", "spell"):
        vision.positions_evidence(battle.started, kind, battle.hero_drops,
                                  battle.spell_drops, battle.rage_used)
    battle.save_plan_evidence()


def scan_army(battle):
    """Final Army Scan: đối chiếu thanh quân ổn định, bổ sung ô còn quân hoặc OCR None có giới hạn."""
    began = perf_counter_ns()
    cards = battle.vision.remaining_cards(battle.verified_heroes, battle.verified_hero_slots)
    scan_ms = (perf_counter_ns() - began) / 1e6
    battle.metrics["final_scan_ms"] += scan_ms
    log.debug("Final Army Scan ms=%.2f: %s", scan_ms, cards)
    if cards != battle.deck_probe:
        battle.deck_probe = cards
        return
    battle.deck_probe = battle.selected_card = None
    battle.unresolved_cards.difference_update((role, name) for _, role, name, count in cards if count == 0)
    left = [c for c in cards if c[3] != 0]
    for _, role, name, count in cards:
        if count is None and role != "unknown":
            battle.unresolved_cards.add((role, name))
    retry = [c[:3] for c in left if _retry_candidate(battle, c)]
    numeric = [c[3] for c in cards if c[3] is not None]
    unreadable = sum(1 for c in cards if c[3] is None and c[1] != "unknown")
    battle.metrics["remaining_troops"] = sum(numeric) if not unreadable else None
    battle.metrics["unreadable_slots"] = unreadable
    if retry and battle.rescans < 2:
        battle.rescans += 1
        for slot, role, name in retry:
            match = next(c for c in left if c[:3] == (slot, role, name))
            battle.snapshot_counts[(slot, role, name)] = match[3]
            battle.planned_waves.pop((slot, role, name), None)
        battle.count_unread_since = None
        battle.deck, battle.card = retry, 0
        battle.prepared = True
        battle.army_scanned = False
        battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                               labels=[(slot, f"{role}/{name} x{count}") for slot, role, name, count in left])
        battle.save_plan_evidence()
        log.info("Final Army Scan recovery %d: %s", battle.rescans, left)
        return
    battle.army_scanned = True
    battle.finish_initial_deploy()
    log.info("Final Army verified: %s; unresolved=%s", cards, sorted(battle.unresolved_cards))
    _final_evidence(battle, cards, left)
    if left:
        battle.degraded = True
        log.warning("Final Army Scan found remaining or unreadable slots: %s", left)
        battle.vision.save_reward_stall("remaining-army")
