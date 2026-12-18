"""Xử lý popup thưởng và xác nhận lính sự kiện trước khi tiếp tục triển khai."""
import logging

log = logging.getLogger("coc.ATTACK")
ARMY_BAR = (0, 619, 860, 727)
CHEST_STATES = {"CHEST_TAP", "CHEST_CONTINUE"}


def handle_chest(battle, state, frame, cancelled):
    """Chạm rương tối đa năm lần trên các frame còn thấy ruong.png."""
    if state not in CHEST_STATES or (battle.active and not battle.results):
        return False
    if not battle.reward_currency:
        return True
    if state == "CHEST_CONTINUE":
        battle._send(frame, cancelled, battle.vision.chest_button, "Tiếp tục sau quà rương",
                     lambda s: s in ("HOME", "HOME_WELCOME", "HOME_EVENT_DISMISS", "STAR_BONUS_CLAIM"), 12)
        return True
    if battle.chest_taps_sent >= 5:
        return True

    battle.chest_taps_sent += 1
    point = battle.vision.chest_button
    log.info("[CHEST] Tap %d/5", battle.chest_taps_sent)
    if battle.chest_taps_sent == 5:
        battle._send(frame, cancelled, point, "Chạm rương lần cuối",
                     lambda s: s in ("CHEST_CONTINUE", "HOME"), 15)
    else:
        battle.controller.click(*point, cancelled=cancelled)
    return True


def handle_reward(battle, state, frame, tick, cancelled):
    """Trả True nếu frame thuộc popup thưởng hoặc chuyển cảnh; chỉ bấm lựa chọn đã xác minh."""
    if state == "POPUP":
        battle.selected_card = None
        if battle.active and battle.vision.popup == "reward" and (
                battle.deck is not None or battle.troop_group is not None):
            if battle.pending and battle.pending.name in ("Chọn ô quân", "Thả quân"):
                if battle.pending.name == "Thả quân" and battle.deck and battle.card < len(battle.deck):
                    battle.unresolved_cards.add(battle.deck[battle.card][1:])
                battle.pending = None
            if battle.troop_group:
                group = battle.troop_group
                for index in getattr(group, "last_indices", ()):
                    if 0 <= index < len(battle.plan_entries) and battle.plan_entries[index]["status"] == "sent":
                        battle.plan_entries[index]["status"] = "uncertain"
                battle.unresolved_cards.add(group.card[1:])
                if group.sent:
                    log.info("[BATCH] Popup interrupted %s after %d sends; stop next batches and rescan bar.",
                             group.card[2], group.sent)
                battle.troop_group = None
            if battle.deck:
                # Thanh quân có thể dịch sau popup; bỏ slot cũ và quét lại trạng thái thực tế.
                battle.unresolved_cards.update(card[1:] for card in battle.deck[battle.card:])
            battle.deck = None
            battle.prepared = False
            battle.deck_probe = None
            battle.prepare_since = None
            battle.card = 0
            battle.verified_hero_slots.clear()  # A reward can shift every slot.
            battle.army_scanned = False
            battle.planned_waves = {}
            battle.planned_indices = {}
            battle.snapshot_counts = {}
            battle.event_spec = None
            battle.metrics["reward_interrupts"] += 1
        if battle.vision.popup not in ("reward","reward_end"):
            raise RuntimeError("Mất kết nối hoặc cần tải lại; dừng an toàn, không tự đăng nhập.")
        battle.popup_absent=0
        if battle.reward_wait is not None:
            # Một số bộ chọn chỉ đóng khi hết countdown. Chờ frame mới, không chặn phím hay click lại.
            if tick-battle.reward_wait>24:
                battle.vision.save_reward_stall()
                raise RuntimeError("Popup thưởng chưa đóng sau hết thời hạn chờ; không nhận lại.")
            return True
        # The title arrives before the cards finish sliding into their hitboxes.
        if tick-battle.since < 1.6:
            return True
        target = battle.vision.reward_target() if battle.reward_currency else None
        if not target:
            battle.reward_probe = None
            elapsed = tick-battle.since
            # The recognized battle reward is timed; the bar can vanish before the overlay.
            if battle.vision.popup == "reward":
                if elapsed > 8 and not battle.reward_unverified:
                    battle.vision.save_reward_stall()
                    battle.reward_unverified = battle.degraded = True
                    log.warning("Timed reward not identified; waiting without clicking.")
                if elapsed <= 24:
                    return True
            if elapsed > 8:
                raise RuntimeError("Popup thưởng chưa có lựa chọn đã xác minh.")
            return True
        if target != battle.reward_probe:
            battle.reward_probe = target
            return True
        battle.reward_probe = None
        xy, troop = target
        battle.reward_troop = troop if battle.vision.popup == "reward" else None
        battle.vision.evidence(battle.started, f"reward_{frame.id}", (90, 220, 775, 533))
        battle.vision.evidence(battle.started, f"reward_choice_{frame.id}", (90, 220, 775, 533), points=(xy,))
        battle.reward_wait=tick
        battle.controller.click(*xy,cancelled=cancelled)
        log.info("Đã gửi lựa chọn thưởng tại %s, đang xác minh popup đóng.", xy)
        return True
    if battle.reward_wait is not None:
        if state in ("UNKNOWN","LOADING","SEARCHING"):
            battle.popup_absent = 0
            if tick-battle.reward_wait > 24:
                battle.vision.save_reward_stall("reward-transition")
                raise RuntimeError("Reward screen did not resolve; no retry.")
            return True
        battle.popup_absent+=1
        if battle.popup_absent < 2:
            return True
        battle.vision.evidence(battle.started, f"reward_after_{frame.id}",
                             ARMY_BAR if state == "IN_BATTLE" else (365, 566, 497, 616))
        battle.reward_wait=None
        if battle.reward_troop and battle.active:
            battle.event_reward = (battle.reward_troop, tick + 8, None)
            battle.unresolved_cards.add(("troops", battle.reward_troop))
        battle.reward_troop = None
        log.info("Popup thưởng đã đóng.")
        return True
    battle.reward_probe = None
    return False


def _reset_bar_for_rescan(battle):
    """Bỏ deck/slot cũ sau popup để PrepareAttack đọc lại thanh quân thực tế."""
    battle.deck = None
    battle.prepared = False
    battle.deck_probe = None
    battle.prepare_since = None
    battle.card = 0
    battle.selected_card = None
    battle.army_scanned = False
    battle.rescans = 0
    battle.planned_waves = {}
    battle.planned_indices = {}
    battle.snapshot_counts = {}
    battle.verified_hero_slots.clear()


def confirm_event_troop(battle, frame):
    """Ghim quân sự kiện xuất hiện ổn định rồi quét lại toàn bar để tiếp tục từ trạng thái thực."""
    name, deadline, previous = battle.event_reward
    slots = battle.vision.event_slots(name)
    count = battle.vision.troop_count(slots[0]) if len(slots) == 1 else None
    observed = (slots[0], count) if count is not None and count > 0 else None
    if observed is not None and observed == previous:
        battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR,
                               labels=[(observed[0], f"event {name} x{count}")])
        battle.event_spec = (name, observed[0], count)
        battle.event_reward = None
        _reset_bar_for_rescan(battle)
        log.info("Đã xác minh lính sự kiện %s ở ô %d x%d sau popup; quét lại thanh quân.",
                 name, observed[0] + 1, count)
    elif battle.clock() >= deadline:
        battle.event_issue = battle.degraded = True
        battle.event_reward = None
        battle.unresolved_cards.add(("troops", name))
        _reset_bar_for_rescan(battle)
        battle.vision.evidence(battle.started, "10_army_remaining", ARMY_BAR)
        log.warning("Event grant unresolved: %s candidate slots=%s count=%s", name, slots, count)
    else:
        battle.event_reward = (name, deadline, observed)
