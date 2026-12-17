"""Lập đường triển khai và xác minh lần thả quân, tướng, phép trên các frame mới."""
import logging
from time import perf_counter_ns

import numpy as np

from features.reward import ARMY_BAR, confirm_event_troop
from vision.deployment import spread_spell_point

log = logging.getLogger("coc.ATTACK")
FIELD = (0, 105, 860, 542)


def spell_targets(battle, name):
    """Lấy dãy mục tiêu Rage riêng hoặc các điểm phép thông thường trong vùng hợp lệ."""
    return battle.vision.rage_points if name == "rage" else battle.vision.spell_points


def deploy(battle, state, frame, cancelled):
    """Điều phối đọc loot, zoom, lập điểm, chọn ô và thả; không vượt điều kiện của màn hình hiện tại."""
    if state == "IN_BATTLE" and battle.event_reward and battle.deck is not None:
        confirm_event_troop(battle)
        return
    if battle.deck is not None and battle.card >= len(battle.deck):
        if state == "IN_BATTLE" and not battle.army_scanned:
            scan_army(battle)
        return
    if not battle.loot_ok:
        check_loot(battle, state, frame, cancelled)
        return
    if battle.zoom_out and not battle.zoomed and not zoom_ready(battle, state, cancelled):
        return
    if battle.points is None:
        battle.points = battle.vision.drop_points()
        if not battle.points and not battle.rechecked_zone:
            battle.rechecked_zone = True
            battle.points = None
            log.warning("No safe edge on first frame; retrying on a fresh frame.")
        if battle.points:
            battle.vision.evidence(battle.started, "deployment_plan", FIELD, points=battle.points)
        return
    if not battle.points:
        raise RuntimeError("No verified ONNX deployment edge after two frames; no Next or drop.")
    battle.consecutive_skips=0
    if battle.deck is None:
        deck = battle.vision.deck()
        # Scout can be visible before clouds uncover the rightmost cards.
        if deck != battle.deck_probe:
            battle.deck_probe = deck
            return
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
        log.info("OCR tài nguyên đối thủ: %s", battle.vision.resources(enemy=True))
    deploy_card(battle, frame, cancelled)


def check_loot(battle, state, frame, cancelled):
    """Dò loot ổn định từ frame trinh sát; chỉ bỏ qua đối thủ trong giới hạn lượt được giao."""
    if state != "OPPONENT_FOUND":
        raise RuntimeError("Đã vào trận trước khi xác minh OCR loot; không thả quân.")
    now = battle.clock()
    if battle.loot_since is None:
        battle.loot_since = now
    loot = battle.vision.resources(enemy=True)
    readable = all(loot.get(key) is not None for key,minimum in battle.loot_min.items() if minimum)
    if readable and loot == battle.loot_probe:
        battle.loot_ok = all(loot.get(key, 0) >= minimum for key,minimum in battle.loot_min.items() if minimum)
        log.info("OCR loot=%s | ngưỡng=%s | %s",loot,battle.loot_min,
                 "ĐẠT" if battle.loot_ok else "KHÔNG ĐẠT")
        if not battle.loot_ok:
            battle._next(frame,cancelled,"Bỏ qua đối thủ không đạt ngưỡng loot")
        return
    battle.loot_probe = loot if readable else None
    if now-battle.loot_since > 4:
        battle._next(frame,cancelled,"Bỏ qua đối thủ chưa xác minh được OCR loot")
    return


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
    if counted:
        count = battle.vision.troop_count(i)
        if count is None:
            tick = battle.clock()
            if battle.count_unread_since is None:
                battle.count_unread_since = tick
            elif tick-battle.count_unread_since > 2.5:
                skip_card(battle, "unreadable quantity")
            return
        battle.count_unread_since = None
        if count == 0:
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
            if s not in live or not battle.vision.selected(i):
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
        raise RuntimeError("No verified spell targets inside the base.")
    if name == "rage":
        pt = spread_spell_point(points,battle.rage_attempted)
        if pt is None:
            return skip_card(battle, "no unused verified Rage point")
        battle.rage_attempted.append(pt)
    else:
        pt = points[battle.drops%len(points)]
    old = count if counted else None
    health_frame = unchanged_frame = None
    stable_unchanged = False
    def deployed(s):
        """Xác nhận lần thả qua số lượng hoặc thanh máu tướng trên các frame mới."""
        nonlocal health_frame, unchanged_frame, stable_unchanged
        if s not in live:
            return False
        if counted:
            remaining = battle.vision.troop_count(i)
            if remaining == old and s == "IN_BATTLE" and battle.vision.selected(i):
                stable_unchanged = unchanged_frame is not None and unchanged_frame < battle.last_id
                unchanged_frame = battle.last_id
            else:
                unchanged_frame = None
                stable_unchanged = False
            if remaining == old-1:
                battle.retry_card = None
                battle.verified_troops += (role == "troops")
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
        battle.card += 1
        battle.vision.evidence(battle.started, f"hero_{name}", ARMY_BAR)
        battle.verified_heroes[name] = battle.vision.deployed_portrait(i)
        battle.verified_hero_slots.add(i)
        battle.unresolved_cards.discard((role,name))
        log.info("Verified deployed hero health bar: %s slot=%d at %s",name,i+1,pt)
        return True
    def can_retry(state):
        """Cho phép thử đúng một điểm khác nếu frame mới chứng minh số quân chưa giảm."""
        key = (i, name, old)
        if (state != "IN_BATTLE" or not stable_unchanged or len(points)<2
                or battle.retry_card == key or battle.selected_card!=(i,role,name)):
            return False
        battle.retry_card = key
        return True

    battle.drops += 1
    log.info("Thả %s từ ô %d tại %s", name,i+1,pt)
    battle._send(frame,cancelled,pt,"Thả quân",deployed,3,
               can_retry=can_retry if role=="troops" else None)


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
