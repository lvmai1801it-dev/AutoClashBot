"""Handle reward selection and confirm the event troop before resuming deployment."""
import logging

log = logging.getLogger("coc.ATTACK")
ARMY_BAR = (0, 619, 860, 727)


def handle_reward(battle, state, frame, tick, cancelled):
    """Return True when this frame belongs to a reward or its transition."""
    if state == "POPUP":
        battle.selected_card = None
        if battle.active and battle.deck is not None and battle.vision.popup == "reward":
            if battle.pending and battle.pending.name in ("Chọn ô quân", "Thả quân"):
                if battle.pending.name == "Thả quân" and battle.card < len(battle.deck):
                    battle.unresolved_cards.add(battle.deck[battle.card][1:])
                battle.pending = None
            battle.card = len(battle.deck)
            battle.verified_hero_slots.clear()  # A reward can shift every slot.
            battle.army_scanned = False
            battle.deck_probe = None
        if battle.vision.popup not in ("reward","reward_end"):
            raise RuntimeError("Mất kết nối hoặc cần tải lại; dừng an toàn, không tự đăng nhập.")
        battle.popup_absent=0
        if battle.reward_wait is not None:
            if log.isEnabledFor(logging.DEBUG):
                width=battle.vision.reward_progress()
                if width is not None and (battle.reward_bar is None or abs(width-battle.reward_bar)>=5):
                    log.debug("Đếm ngược popup thưởng: %d px; không phát lại click",width)
                    battle.reward_bar=width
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
        if log.isEnabledFor(logging.DEBUG):
            battle.reward_bar = battle.vision.reward_progress()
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
        battle.reward_bar=None
        if battle.reward_troop and battle.active:
            battle.event_reward = (battle.reward_troop, tick + 2.5, ())
        battle.reward_troop = None
        log.info("Popup thưởng đã đóng.")
        return True
    battle.reward_probe = None
    battle.reward_unverified = False
    return False


def confirm_event_troop(battle):
    name, deadline, previous = battle.event_reward
    slots = battle.vision.event_slots(name)
    if len(slots) == 1 and slots == previous:
        battle.card = len(battle.deck)
        battle.deck_probe = None
        battle.army_scanned = False
        battle.rescans = 0
        battle.event_reward = None
        log.info("Đã xác minh lính sự kiện %s ở ô %d sau popup.", name, slots[0]+1)
    elif battle.clock() >= deadline:
        battle.degraded = True
        battle.event_reward = None
        log.info("Không thấy ô lính sự kiện %s đã xác minh; không thả.", name)
    else:
        battle.event_reward = (name, deadline, slots)
