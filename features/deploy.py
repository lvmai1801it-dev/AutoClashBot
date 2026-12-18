"""Lập kế hoạch AllTroops từ ONNX, chọn ô, thả theo wave/batch và xác minh trên frame mới."""
import logging
from time import perf_counter_ns

import numpy as np

from features.all_troops import hero_anchor, ordered, plan_wave
from features.reward import ARMY_BAR, confirm_event_troop
from features.troop_batch import new_group, record_wave, register_entries, troop_step
from vision.army import CARD_X, classify
from vision.deployment import spread_spell_point

log = logging.getLogger("coc.ATTACK")
FIELD = (0, 105, 860, 542)


def spell_targets(battle, name):
    """Lấy dãy mục tiêu Rage riêng hoặc các điểm phép thông thường trong vùng hợp lệ."""
    return battle.vision.rage_points if name == "rage" else battle.vision.spell_points


def deploy(battle, state, frame, cancelled):
    """Điều phối zoom, ONNX, PrepareAttack, AllTroops và xác minh sau từng batch."""
    if battle.event_reward and state in ("IN_BATTLE", "OPPONENT_FOUND"):
        confirm_event_troop(battle, frame)
        return
    if battle.troop_group is not None:
        if troop_step(battle, frame, cancelled):
            skip_card(battle, "troop group not verified")
        return
    if battle.prepared and battle.card >= len(battle.deck or ()):
        if state == "IN_BATTLE" and not battle.army_scanned:
            scan_army(battle)
        return
    if battle.zoom_out and not battle.zoomed and not zoom_ready(battle, state, cancelled):
        return
    if battle.points is None:
        battle.points = tuple(battle.vision.drop_points())
        geo = getattr(battle.vision, "geometry", None)
        if geo is not None:
            battle.metrics["onnx_ms"] += geo.timings["onnx"] * 1000
            battle.metrics["geometry_total_ms"] += geo.timings["total"] * 1000
        if not battle.points and not battle.rechecked_zone:
            battle.rechecked_zone = True
            battle.points = None
            log.warning("No safe edge on first frame; retrying on a fresh frame.")
        if battle.points:
            save_field_evidence(battle)
        return
    if not battle.points:
        raise RuntimeError("No verified ONNX deployment edge after two frames; no Next or drop.")
    if not battle.prepared:
        prepare_attack(battle, state, frame, cancelled)
        return
    deploy_card(battle, frame, cancelled)


def save_field_evidence(battle):
    """Lưu 01_map, 02_onnx_mask, 03_all_edges, 04_selected_edge đúng một lần cho trận."""
    vision = battle.vision
    if getattr(vision, "evidence_dir", None) is None or "01_map" in battle.evidence_saved:
        return
    geo = getattr(vision, "geometry", None)
    if geo is None or not hasattr(geo, "sides"):
        return
    battle.evidence_saved.add("01_map")
    vision.map_evidence(battle.started, "01_map", sides=geo.sides, boundary=geo.valid,
                        texts=[(f"center={geo.center} edge={geo.edge} valid={len(geo.points)}", (255, 255, 255))])
    vision.mask_evidence(battle.started, geo)
    vision.map_evidence(battle.started, "03_all_edges", sides=geo.sides,
                        texts=[(" ".join(f"{k}={len(v)}" for k, v in geo.sides.items()), (255, 255, 255))])
    vision.map_evidence(battle.started, "04_selected_edge",
                        sides={geo.edge: geo.sides.get(geo.edge, ())} if geo.edge else None,
                        selected=(geo.edge, geo.sides.get(geo.edge, ())) if geo.edge else None,
                        texts=[(f"selected={geo.edge} points={len(geo.sides.get(geo.edge, ()))}", (255, 255, 255))])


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
        name, slot, saved_count = event_spec
        slots = vision.event_slots(name)
        if len(slots) != 1:
            if battle.clock() - battle.prepare_since > 3:
                battle.degraded = battle.event_issue = True
                battle.unresolved_cards.add(("troops", name))
                battle.event_spec = event_spec = None
                vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                                labels=[(slot, f"{name}: event slot not confirmed")])
                log.warning("Event troop %s not rediscovered after popup; continuing actual bar.", name)
            else:
                battle.deck_probe = None
                return False
        else:
            event_spec = (name, slots[0], saved_count)
    started = perf_counter_ns()
    cards = {slot: (role, name) for slot, role, name in probe}
    if event_spec:
        name, slot, _ = event_spec
        cards[slot] = ("troops", name)  # OCR again on this frame, not the grant frame.
    snapshot = []
    counts = {}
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
    battle.army_snapshot = snapshot
    battle.snapshot_counts = counts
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
    deck = ordered([(entry["slot"], entry["role"], entry["name"]) for entry in snapshot
                    if entry["role"] != "unknown" and entry["count"] != 0
                    and not (entry["role"] == "spells" and not spell_targets(battle, entry["name"]))])
    battle.deck, battle.card, battle.selected_card = deck, 0, None
    battle.deck_probe = None
    labels = []
    for number, (slot, role, name) in enumerate(deck, 1):
        entry = next(item for item in snapshot if item["slot"] == slot)
        amount = "?" if entry["count"] is None else entry["count"]
        labels.append((slot, f"{number}:{entry['kind'][:4]} {name[:9]} x{amount}"))
    if "06_army_before" not in battle.evidence_saved:
        battle.evidence_saved.add("06_army_before")
        vision.evidence(battle.started, "06_army_before", ARMY_BAR, labels=labels)
    else:
        vision.evidence(battle.started, "10_army_remaining", ARMY_BAR, labels=labels)
    log.info("[PREPARE] frame=%d order=%s", frame.id,
             ", ".join(f"#{number} slot={slot+1} {role}/{name} x{counts[(slot, role, name)]}"
                       for number, (slot, role, name) in enumerate(deck, 1)))
    battle.event_spec = None
    battle.prepare_since = None
    plan_begin = perf_counter_ns()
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
        slot, role, name = card
        kind = classify(role, name)
        count = counts[card]
        if role == "troops":
            plan = plans.get(card)
            if plan is None:
                continue
            entries = register_entries(battle, card, plan.points, kind)
            record_wave(battle, card, plan, count, entries)
            battle.planned_waves[card] = (plan, entries)
            battle.planned_indices[card] = entries
        elif role in ("heroes", "cc", "siege"):
            if anchor is None:
                continue
            entries = register_entries(battle, card, [anchor], kind)
            battle.planned_indices[card] = entries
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
    battle.prepared = True
    battle.metrics["prepare_ms"] += (perf_counter_ns() - started) / 1e6
    battle.metrics["planning_ms"] += (perf_counter_ns() - plan_begin) / 1e6
    save_field_evidence(battle)
    battle.save_plan_evidence("05_deployment_plan")
    battle.save_plan_evidence("07_troop_deployment")
    return True


def zoom_ready(battle, state, cancelled):
    """Kiểm tra bản đồ ổn định từ frame trinh sát trước khi chạy phân vùng thả."""
    stamp = battle.vision.camera_stamp()
    tick = battle.clock()
    if battle.zoom_probe is None:
        if state != "OPPONENT_FOUND":
            battle.degraded = True
            battle.zoomed = True
            log.warning("Camera not verified: battle began before zoom.")
            return False
        battle.zoom_probe = stamp, None, battle.clock() + .35
        battle.zoom_out(cancelled=cancelled)
        battle.zoom_probe = stamp, None, battle.clock() + .35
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
    return True


def _next_entry(battle, card):
    """Chỉ số điểm kế hoạch kế tiếp của thẻ để đánh dấu sent/verified cho bằng chứng."""
    for index, entry in enumerate(battle.plan_entries):
        if ((entry["slot"], entry["role"], entry["name"]) == card
                and entry["status"] == "planned"):
            return index
    return None


def _set_entry(battle, index, status):
    """Cập nhật trạng thái một điểm kế hoạch nếu có."""
    if index is not None and 0 <= index < len(battle.plan_entries):
        battle.plan_entries[index]["status"] = status


def save_positions_evidence(battle, name, kind):
    """Lưu 08_hero_positions hoặc 09_spell_positions từ các lần thả đã xác minh."""
    vision = battle.vision
    if getattr(vision, "evidence_dir", None) is None:
        return
    geo = getattr(vision, "geometry", None)
    marks = []
    if kind == "hero":
        for x, y, unit in battle.hero_drops:
            marks.append((x, y, (255, 0, 255), f"Hero/CC {unit[:12]}"))
        count = len(battle.hero_drops)
    else:
        for x, y, unit in battle.spell_drops:
            marks.append((x, y, (0, 255, 255), f"Spell {unit[:12]}"))
        for x, y in battle.rage_used:
            marks.append((x, y, (0, 128, 255), "Rage cast"))
        count = len(battle.spell_drops)
    if kind == "hero":
        detail = ", ".join(unit for _, _, unit in battle.hero_drops)
    else:
        detail = ", ".join(unit for _, unit in battle.spell_drops)
        if battle.rage_used:
            detail = f"{detail} | rage={len(battle.rage_used)}"
    vision.map_evidence(battle.started, name, sides=geo.sides if geo else None, marks=marks,
                        texts=[(f"{kind}s={count} rage={len(battle.rage_used)}", (255, 255, 255)),
                               (detail[:110], (255, 255, 255))])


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


def deploy_card(battle, frame, cancelled):
    """Xử lý một thẻ theo thứ tự AllTroops: chọn ô, thả batch/kế hoạch và xác minh."""
    i, role, name = battle.deck[battle.card]
    card = (i, role, name)
    live = ("OPPONENT_FOUND", "IN_BATTLE")
    if role == "troops":
        count = battle.snapshot_counts.get(card)
        if count is None:
            began = perf_counter_ns()
            count = battle.vision.troop_count(i)
            battle.metrics["verify_ocr_ms"] += (perf_counter_ns() - began) / 1e6
            if count is None:
                tick = battle.clock()
                if battle.count_unread_since is None:
                    battle.count_unread_since = tick
                    battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                                           labels=[(i, f"{name} quantity unreadable")])
                    log.info("[ARMY OCR] phase=before slot=%d unit=%s count=N/A frame=%d",
                             i + 1, name, frame.id)
                elif tick - battle.count_unread_since > 2.5:
                    battle.vision.evidence(battle.started, f"ocr_unreadable_slot_{i+1}_{frame.id}", ARMY_BAR)
                    return skip_card(battle, f"{name}: unreadable quantity")
                return
            battle.count_unread_since = None
            battle.snapshot_counts[card] = count
            entry = next((item for item in battle.army_snapshot if item["slot"] == i), None)
            if entry is not None:
                entry["count"] = count
        if count <= 0:
            log.info("[ARMY OCR] phase=before slot=%d unit=%s count=0 frame=%d", i + 1, name, frame.id)
            battle.unresolved_cards.discard((role, name))
            battle.card += 1
            return
        if not battle.vision.selected(i):
            xy = battle.vision.select_position(i, role, name)
            if not xy:
                return skip_card(battle, f"{name}: portrait not verified")

            def selected(s):
                """Xác minh ô dự kiến đã nổi viền và đúng chân dung trên frame mới."""
                if s not in live or not battle.vision.selected(i) or not battle.vision.known(i, role, name):
                    return False
                battle.metrics["selection_ms"] += (perf_counter_ns() - battle.selection_started) / 1e6
                battle.selected_card = card
                return True

            battle.selection_started = perf_counter_ns()
            battle._send(frame, cancelled, xy, "Chọn ô quân", selected, 2.5)
            return
        if battle.selected_card != card:
            if not battle.vision.known(i, role, name):
                return skip_card(battle, f"{name}: selected portrait not verified")
            battle.selected_card = card
        if battle.troop_group is not None:
            return
        if battle.screen != "IN_BATTLE":
            return  # Đếm ngược trinh sát chưa kết thúc: chưa thả quân.
        group = build_group(battle, card, count)
        if group is None:
            return skip_card(battle, f"{name}: no verified ONNX SlotsPerEdge plan")
        if troop_step(battle, frame, cancelled):
            skip_card(battle, "troop group not verified")
        return
    if role in ("heroes", "cc", "siege"):
        if role == "heroes" and battle.vision.hero_health(i):
            return skip_card(battle, f"{name}: ability already active; refused another tap")
        if not battle.vision.selected(i):
            xy = battle.vision.select_position(i, role, name)
            if not xy:
                return skip_card(battle, f"{name}: portrait not verified")

            def selected(s):
                """Xác minh đúng tướng/quân đặc biệt đã được chọn trước khi thả."""
                if s not in live or not battle.vision.selected(i) or not battle.vision.known(i, role, name):
                    return False
                battle.selected_card = card
                return True

            battle._send(frame, cancelled, xy, "Chọn ô quân", selected, 2.5)
            return
        if battle.selected_card != card:
            if not battle.vision.known(i, role, name):
                return skip_card(battle, f"{name}: selected portrait not verified")
            battle.selected_card = card
        if role == "heroes" and battle.vision.hero_health(i):
            return skip_card(battle, f"{name}: ability already active; refused another tap")
        if battle.screen != "IN_BATTLE":
            return  # Chỉ thả tướng/CC/Siege khi trận đã bắt đầu.
        point = battle.hero_anchor
        if not point:
            return skip_card(battle, "no verified central anchor")
        index = _next_entry(battle, card)
        _set_entry(battle, index, "sent")
        health_frame = None
        if role == "heroes":
            def deployed(s):
                """Xác minh tướng đúng đã thả bằng vạch máu xanh trên hai frame mới."""
                nonlocal health_frame
                if s != "IN_BATTLE" or not battle.vision.hero_health(i):
                    health_frame = None
                    return False
                if health_frame is None:
                    health_frame = battle.last_id
                    return False
                if health_frame == battle.last_id:
                    return False
                battle.mark_deployed()
                battle.card += 1
                _set_entry(battle, index, "verified")
                battle.verified_heroes[name] = battle.vision.deployed_portrait(i)
                battle.verified_hero_slots.add(i)
                battle.unresolved_cards.discard((role, name))
                battle.hero_drops.append((point[0], point[1], name))
                battle.selected_card = None
                save_positions_evidence(battle, "08_hero_positions", "hero")
                log.info("Verified deployed hero health bar: %s slot=%d at %s", name, i + 1, point)
                return True
        else:
            def deployed(s):
                """Xác minh CC/Siege đã rời thanh quân hoặc về x0 sau một frame mới."""
                if s != "IN_BATTLE":
                    return False
                if (battle.vision.known(i, role, name) and battle.vision.remaining(i)
                        and battle.vision.troop_count(i) != 0):
                    return False
                battle.mark_deployed()
                battle.card += 1
                _set_entry(battle, index, "verified")
                battle.unresolved_cards.discard((role, name))
                battle.hero_drops.append((point[0], point[1], name))
                battle.selected_card = None
                save_positions_evidence(battle, "08_hero_positions", "hero")
                log.info("Verified deployed %s: %s slot=%d at %s", role, name, i + 1, point)
                return True
        battle.drops += 1
        battle._send(frame, cancelled, point, "Thả quân", deployed, 3)
        return
    if role != "spells":
        return skip_card(battle, f"{name}: unsupported role")
    if not battle.vision.known(i, role, name):
        return skip_card(battle, f"{name}: slot identity changed")
    began = perf_counter_ns()
    count = battle.vision.troop_count(i)
    battle.metrics["verify_ocr_ms"] += (perf_counter_ns() - began) / 1e6
    if count is None:
        tick = battle.clock()
        if battle.count_unread_since is None:
            battle.count_unread_since = tick
            battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                                   labels=[(i, f"{name} quantity unreadable")])
            log.info("[ARMY OCR] phase=before slot=%d unit=%s count=N/A frame=%d", i + 1, name, frame.id)
        elif tick - battle.count_unread_since > 2.5:
            battle.vision.evidence(battle.started, f"ocr_unreadable_slot_{i+1}_{frame.id}", ARMY_BAR)
            return skip_card(battle, f"{name}: unreadable quantity")
        return
    battle.count_unread_since = None
    if count == 0:
        log.info("[ARMY OCR] phase=before slot=%d unit=%s count=0 frame=%d", i + 1, name, frame.id)
        battle.unresolved_cards.discard((role, name))
        battle.card += 1
        return
    if not battle.vision.selected(i):
        xy = battle.vision.select_position(i, role, name)
        if not xy:
            return skip_card(battle, f"{name}: portrait not verified")

        def selected(s):
            """Xác minh ô phép đã được chọn trước khi đặt."""
            if s not in live or not battle.vision.selected(i) or not battle.vision.known(i, role, name):
                return False
            battle.selected_card = card
            return True

        battle._send(frame, cancelled, xy, "Chọn ô quân", selected, 2.5)
        return
    if battle.selected_card != card:
        if not battle.vision.known(i, role, name):
            return skip_card(battle, f"{name}: selected portrait not verified")
        battle.selected_card = card
    if battle.screen != "IN_BATTLE":
        return  # Chỉ đặt phép khi trận đã bắt đầu.
    points = spell_targets(battle, name)
    if not points:
        return skip_card(battle, "no verified target")
    if name == "rage":
        point = spread_spell_point(points, battle.rage_attempted)
        if point is None:
            return skip_card(battle, "no unused verified Rage point")
        battle.rage_attempted.append(point)
    else:
        casts = sum(1 for _, unit in battle.spell_drops if unit == name)
        point = points[casts % len(points)]
    old = count
    log.info("[ARMY OCR] phase=before slot=%d unit=%s count=%d frame=%d", i + 1, name, count, frame.id)
    index = _next_entry(battle, card)
    _set_entry(battle, index, "sent")

    def deployed(s):
        """Xác nhận phép đã trừ đúng một đơn vị trên frame mới."""
        if s not in live or not battle.vision.known(i, role, name):
            return False
        remaining = battle.vision.troop_count(i)
        if remaining == old - 1:
            battle.mark_deployed()
            if name == "rage":
                battle.rage_used.append(point)
            battle.spell_drops.append((point, name))
            _set_entry(battle, index, "verified")
            log.info("Verified %s slot=%d x%d -> x%d at %s", name, i + 1, old, remaining, point)
            save_positions_evidence(battle, "09_spell_positions", "spell")
            if remaining == 0:
                battle.unresolved_cards.discard((role, name))
                battle.card += 1
                battle.selected_card = None
            return True
        return False

    battle.drops += 1
    log.info("Thả %s từ ô %d tại %s", name, i + 1, point)
    battle._send(frame, cancelled, point, "Thả quân", deployed, 3)


def skip_card(battle, reason):
    """Ghi ô chưa xác minh và lưu mẫu nếu bật bằng chứng; không giả định đã thả thành công."""
    battle.selected_card = None
    if battle.card < len(battle.deck or ()):
        slot, role, name = battle.deck[battle.card]
        battle.unresolved_cards.add((role, name))
        for entry in battle.plan_entries:
            if (entry["slot"], entry["role"], entry["name"]) == (slot, role, name) and entry["status"] in ("planned", "sent"):
                entry["status"] = "failed"
        log.warning("Skipped army slot %d: %s", slot + 1, reason)
        battle.vision.save_army_sample(slot)
        battle.card += 1
    battle.count_unread_since = None
    if hasattr(battle, "save_plan_evidence"):
        battle.save_plan_evidence()


def scan_army(battle):
    """Final Army Scan: đối chiếu thanh quân ổn định, bổ sung ô còn quân có giới hạn."""
    began = perf_counter_ns()
    cards = battle.vision.remaining_cards(battle.verified_heroes, battle.verified_hero_slots)
    battle.metrics["verify_ocr_ms"] += (perf_counter_ns() - began) / 1e6
    log.debug("Final Army Scan ms=%.2f: %s", (perf_counter_ns() - began) / 1e6, cards)
    if cards != battle.deck_probe:
        battle.deck_probe = cards
        return
    battle.deck_probe = battle.selected_card = None
    battle.unresolved_cards.difference_update((role, name) for _, role, name, count in cards if count == 0)
    left = [c for c in cards if c[3] != 0]
    retry = [c[:3] for c in left if c[3] is not None
             and (c[1] != "spells" or spell_targets(battle, c[2]))]
    numeric = [c[3] for c in cards if c[3] is not None]
    unreadable = sum(1 for c in cards if c[3] is None and c[1] != "unknown")
    battle.metrics["final_remaining"] = sum(numeric) if not unreadable else None
    battle.metrics["remaining_unreadable"] = unreadable
    if retry and battle.rescans < 2:
        battle.rescans += 1
        for slot, role, name in retry:
            battle.snapshot_counts[(slot, role, name)] = next(c[3] for c in left if c[:3] == (slot, role, name))
            battle.planned_waves.pop((slot, role, name), None)
        battle.deck, battle.card = retry, 0
        battle.prepared = True
        battle.army_scanned = False
        battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                               labels=[(slot, f"{role}/{name} x{count}") for slot, role, name, count in left])
        battle.save_plan_evidence()
        log.info("Final Army Scan recovery %d: %s", battle.rescans, left)
        return
    battle.army_scanned = True
    battle.metrics["deploy_done_ns"] = perf_counter_ns()
    log.info("Final Army verified: %s; unresolved=%s", cards, sorted(battle.unresolved_cards))
    battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                           labels=[(slot, f"{role}/{name} x{count}") for slot, role, name, count in left])
    battle.vision.evidence(battle.started, "11_army_final", ARMY_BAR,
                           labels=[(slot, f"{role}/{name} x{count}") for slot, role, name, count in cards])
    save_positions_evidence(battle, "08_hero_positions", "hero")
    save_positions_evidence(battle, "09_spell_positions", "spell")
    battle.save_plan_evidence()
    if left:
        battle.degraded = True
        log.warning("Final Army Scan found remaining or unreadable slots: %s", left)
        battle.vision.save_reward_stall("remaining-army")
