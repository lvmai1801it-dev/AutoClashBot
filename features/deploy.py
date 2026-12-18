"""Lập đường triển khai và xác minh lần thả quân, tướng, phép trên các frame mới."""
import logging
from time import perf_counter_ns

import numpy as np

from features.reward import ARMY_BAR, confirm_event_troop
from features.troop_batch import GROUP_SIZE, TroopGroup, drop_plan, troop_points, troop_step
from vision.deployment import spread_spell_point

log = logging.getLogger("coc.ATTACK")
FIELD = (0, 105, 860, 542)


def spell_targets(battle, name):
    """Lấy dãy mục tiêu Rage riêng hoặc các điểm phép thông thường trong vùng hợp lệ."""
    return battle.vision.rage_points if name == "rage" else battle.vision.spell_points


def log_initial_counts(vision, deck, search, frame_id):
    """Doc so tung o tren cung mot frame, chi ghi mot lan truoc khi tha."""
    sections = {"troops": [], "spells": [], "unknown": []}
    for slot, role, name in sorted(deck):
        if role not in sections:
            continue
        count = None if role == "unknown" else vision.troop_count(slot)
        amount = "N/A" if count is None else f"x{count}"
        label = name if role != "unknown" else "?"
        sections[role].append(f"#{slot+1} {label}={amount}")
    log.info("[ARMY OCR] phase=start search=%s frame=%s | troops: %s | spells: %s | unknown: %s",
             search, frame_id, *(", ".join(items) or "-" for items in sections.values()))


def deploy(battle, state, frame, cancelled):
    """Điều phối zoom, lập điểm, chọn ô và thả sau khi điều kiện loot đã đạt."""
    if state == "IN_BATTLE" and battle.event_reward and battle.deck is not None:
        confirm_event_troop(battle, frame)
        return
    if battle.troop_group is not None:
        if troop_step(battle, frame, cancelled):
            skip_card(battle, "troop group not verified")
        return
    if battle.deck is not None and battle.card >= len(battle.deck):
        if state == "IN_BATTLE" and not battle.army_scanned:
            scan_army(battle)
        return
    if battle.zoom_out and not battle.zoomed and not zoom_ready(battle, state, cancelled):
        return
    if battle.points is None:
        battle.points = tuple(battle.vision.drop_points())
        if not battle.points and not battle.rechecked_zone:
            battle.rechecked_zone = True
            battle.points = None
            log.warning("No safe edge on first frame; retrying on a fresh frame.")
        if battle.points:
            battle.vision.evidence(battle.started, "deployment_plan", FIELD, points=battle.points)
        return
    if not battle.points:
        raise RuntimeError("No verified ONNX deployment edge after two frames; no Next or drop.")
    if battle.deck is None:
        deck = battle.vision.deck()
        # Scout can be visible before clouds uncover the rightmost cards.
        if deck != battle.deck_probe:
            battle.deck_probe = deck
            return
        log_initial_counts(battle.vision, deck, battle.started, frame.id)
        battle.deck, battle.deck_probe = [], None
        for i,role,name in deck:
            if role == "unknown" or (role == "spells" and not spell_targets(battle, name)):
                battle.degraded = True
                log.warning("Skipped army slot %d: unverified card or spell target",i+1)
                if role == "unknown":
                    battle.vision.save_army_sample(i)
            else:
                battle.deck.append((i,role,name))
        if not battle.deck:
            battle.degraded = True
            return
        battle.vision.evidence(battle.started, "army_before", ARMY_BAR)
        battle.vision.evidence(battle.started, "army_classified", ARMY_BAR,
                             labels=[(i, name) for i,_,name in deck])
        log.info("Thanh quân: %s", ", ".join(name for _,_,name in battle.deck))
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
            return False
        battle.zoom_probe = stamp, None, battle.clock() + .35
        battle.zoom_out(cancelled=cancelled)
        battle.zoom_probe = stamp, None, battle.clock() + .35
        log.info("Zoom out: waiting for a fresh scout frame.")
        return False
    before, previous, settle = battle.zoom_probe
    if tick < settle:
        return False
    if previous is None or np.abs(stamp.astype(np.int16)-previous).mean() > 3:
        if tick < settle + 2:
            battle.zoom_probe = before, stamp, settle
            return False
        battle.degraded = True
        log.warning("Camera still unstable after zoom; will not count as a full pass.")
    else:
        log.info("Camera stable after zoom (map change %.2f); validating ONNX geometry.",
                 np.abs(stamp.astype(np.int16)-before).mean())
    battle.zoomed = True
    return True


def deploy_card(battle, frame, cancelled):
    """Xử lý một ô quân, tướng hay phép; chờ nhận diện ô và xác minh thả trước khi đi tiếp."""
    i,role,name=battle.deck[battle.card]
    counted=role in ("troops","spells")
    if counted and (role == "spells" or battle.vision.selected(i)):
        if not battle.vision.known(i,role,name):
            return skip_card(battle, f"{name}: slot identity changed")
        began = perf_counter_ns()
        count = battle.vision.troop_count(i)
        if role == "troops":
            log.debug("[DEPLOY] Pre-group OCR %s frame=%d ms=%.3f count=%s",
                      name, frame.id, (perf_counter_ns()-began)/1e6, count)
        if count is None:
            tick = battle.clock()
            if battle.count_unread_since is None:
                battle.count_unread_since = tick
                log.info("[ARMY OCR] phase=before slot=%d unit=%s count=N/A frame=%d selected=%s",
                         i+1, name, frame.id, battle.vision.selected(i))
            elif tick-battle.count_unread_since > 2.5:
                battle.vision.evidence(battle.started, f"ocr_unreadable_slot_{i+1}_{frame.id}", ARMY_BAR)
                skip_card(battle, f"{name}: unreadable quantity")
            return
        battle.count_unread_since = None
        if count == 0:
            log.info("[ARMY OCR] phase=before slot=%d unit=%s count=0 frame=%d", i+1,name,frame.id)
            battle.unresolved_cards.discard((role,name))
            battle.card += 1
            return
    if role == "heroes" and battle.vision.hero_health(i):
        return skip_card(battle, f"{name}: ability already active; refused another tap")
    live = ("OPPONENT_FOUND","IN_BATTLE")
    if not battle.vision.selected(i):
        xy = battle.vision.select_position(i,role,name)
        if not xy:
            return skip_card(battle, f"{name}: portrait not verified")
        def selected(s):
            """Xác minh ô dự kiến đã nổi viền trên màn hình trinh sát hoặc giao chiến."""
            if s not in live or not battle.vision.selected(i) or not battle.vision.known(i,role,name):
                return False
            battle.selected_card = (i,role,name)
            return True
        return battle._send(frame,cancelled,xy,"Chọn ô quân",selected,2.5)
    if battle.selected_card != (i,role,name):
        if not battle.vision.known(i,role,name):
            return skip_card(battle, f"{name}: selected portrait not verified")
        battle.selected_card = (i,role,name)
    points = spell_targets(battle, name) if role == "spells" else battle.points
    if not points:
        return skip_card(battle, "no verified target")
    if role == "troops":
        key = (i,name,count)
        if battle.retry_card == key:
            return skip_card(battle, f"{name}: no-progress retry already used")
        ordered = troop_points(battle, name)
        plan = drop_plan(ordered, count)
        log.info("[DROP PLAN] %s count=%d edge_points=%s first_group=%s",
                 name, count, ordered, plan[:GROUP_SIZE])
        if name.startswith("event_"):
            log.info("[EVENT DROP] %s count=%d saved_points=%s reverse_plan=%s",
                     name, count, battle.points, plan)
            battle.vision.evidence(battle.started, f"event_plan_{frame.id}", FIELD, points=plan[:len(ordered)])
        battle.troop_group = TroopGroup((i,role,name), count, plan)
        battle.unresolved_cards.add((role,name))
        log.info("[ARMY OCR] phase=before slot=%d unit=%s count=%d frame=%d", i+1,name,count,frame.id)
        if troop_step(battle, frame, cancelled):
            skip_card(battle, "troop group not verified")
        return
    if name == "rage":
        pt = spread_spell_point(points,battle.rage_attempted)
        if pt is None:
            return skip_card(battle, "no unused verified Rage point")
        battle.rage_attempted.append(pt)
    else:
        pt = points[battle.drops%len(points)]
    old = count if counted else None
    if counted:
        log.info("[ARMY OCR] phase=before slot=%d unit=%s count=%d frame=%d", i+1,name,count,frame.id)
    health_frame = None
    def deployed(s):
        """Xác nhận lần thả qua số lượng hoặc thanh máu tướng trên các frame mới."""
        nonlocal health_frame
        if s not in live:
            return False
        if counted:
            if not battle.vision.known(i,role,name):
                return False
            remaining = battle.vision.troop_count(i)
            if remaining == old-1:
                battle.mark_deployed()
                if name == "rage":
                    battle.rage_used.append(pt)
                log.info("Verified %s slot=%d x%d -> x%d at %s", name,i+1,old,remaining,pt)
                if remaining == 0:
                    battle.unresolved_cards.discard((role,name))
                    battle.card += 1
                return True
            return False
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
        battle.vision.evidence(battle.started, f"hero_{name}", ARMY_BAR)
        battle.verified_heroes[name] = battle.vision.deployed_portrait(i)
        battle.verified_hero_slots.add(i)
        battle.unresolved_cards.discard((role,name))
        log.info("Verified deployed hero health bar: %s slot=%d at %s",name,i+1,pt)
        return True
    battle.drops += 1
    log.info("Thả %s từ ô %d tại %s", name,i+1,pt)
    battle._send(frame,cancelled,pt,"Thả quân",deployed,3)


def skip_card(battle, reason):
    """Ghi ô chưa xác minh và lưu mẫu nếu bật bằng chứng; không giả định đã thả thành công."""
    battle.selected_card = None
    slot,role,name = battle.deck[battle.card]
    battle.unresolved_cards.add((role,name))
    log.warning("Skipped army slot %d: %s",slot+1,reason)
    battle.vision.save_army_sample(slot)
    battle.card += 1
    battle.count_unread_since = None


def scan_army(battle):
    """Đối chiếu thanh quân ổn định, thử xử lý ô còn quân và không chấm đạt nếu còn sai lệch."""
    began = perf_counter_ns()
    cards = battle.vision.remaining_cards(battle.verified_heroes,battle.verified_hero_slots)
    log.debug("Final Army Scan ms=%.2f: %s",(perf_counter_ns()-began)/1e6,cards)
    if cards != battle.deck_probe:
        battle.deck_probe = cards
        return
    battle.deck_probe = battle.selected_card = None
    battle.unresolved_cards.difference_update((role,name) for _,role,name,count in cards if count == 0)
    left = [c for c in cards if c[3] != 0]
    retry = [c[:3] for c in left if c[3] is not None
             and (c[1] != "spells" or spell_targets(battle, c[2]))]
    if retry and battle.rescans < 2:
        battle.rescans += 1
        battle.deck, battle.card = retry, 0
        battle.vision.evidence(battle.started, f"army_remaining_{battle.last_id}", ARMY_BAR)
        log.info("Final Army Scan recovery %d: %s",battle.rescans,left)
        return
    battle.army_scanned = True
    log.info("Final Army verified: %s; unresolved=%s", cards, sorted(battle.unresolved_cards))
    battle.vision.evidence(battle.started, f"final_army_{battle.last_id}", ARMY_BAR)
    if battle.rage_used:
        battle.vision.evidence(battle.started, "rage_distribution", FIELD, points=battle.rage_used)
    if left:
        battle.degraded = True
        log.warning("Final Army Scan found remaining or unreadable slots: %s",left)
        battle.vision.save_reward_stall("remaining-army")
