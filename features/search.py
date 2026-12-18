"""Chọn đối thủ, đọc loot hai frame và điều phối Find/Next có hạn mức."""
import logging
from time import perf_counter_ns

import numpy as np

log = logging.getLogger("coc.ATTACK")


def check_loot(loot, loot_min, mode):
    """Trả ACCEPT, REJECT hoặc UNREADABLE chỉ từ số đã xác minh của tài nguyên bật."""
    checks = [None if loot.get(key) is None else loot[key] >= minimum
              for key, minimum in loot_min.items() if minimum]
    if not checks:
        return "ACCEPT"
    if mode == "or":
        if True in checks:
            return "ACCEPT"
        return "UNREADABLE" if None in checks else "REJECT"
    if False in checks:
        return "REJECT"
    return "UNREADABLE" if None in checks else "ACCEPT"


def search_step(battle, frame, state, tick, cancelled):
    """Xác minh loot trước khi cho đánh; chỉ Next hoặc thoát ngay trong nhánh trinh sát."""
    if battle._wait_for_action(state, frame, tick):
        return False
    if state == "HOME" and battle.scout_exit:
        if not battle.home_ready(frame, cancelled):
            return bool(battle.stop_reason)
        if battle.repeat_search and battle.batch_searches == battle.limit and not battle.total_search_exhausted:
            battle._reset_search_batch_at_home()
            return False
        stats = battle.stats
        log.info("[SEARCH] HOME searches_started=%d opponents_seen=%d "
                 "ocr_verified=%d ocr_unreadable=%d deployment=%d ocr_result=%s",
                 battle.batch_searches, len(battle.scout_maps), battle.ocr_verified,
                 len(battle.scout_maps) - battle.ocr_verified, stats["deployed"],
                 "VERIFIED" if battle.ocr_verified == battle.batch_searches == battle.limit else "PARTIAL")
        return True
    if state == "BATTLE_RESULT" and battle.scout_exit:
        battle._send(frame,cancelled,battle.vision.return_button,"Search Return Home",lambda s:s=="HOME",18)
        return False
    if state == "IN_BATTLE" and not battle.scout_exit:
        # Nếu hết đồng hồ trinh sát, chỉ bấm nút thoát xác minh từ UI; không chạm thanh quân.
        end=battle.vision.locate("battle_surrender", (13,537,126,609), .93)
        if end:
            battle.scout_exit = True
            battle._send(frame,cancelled,end,"Search exit unexpected battle",
                       lambda s:s in ("BATTLE_RESULT","HOME"),12)
            return False
    if state in ("POPUP","IN_BATTLE") or tick-battle.search_sent > 60:
        battle.vision.save_reward_stall("search-state")
        raise RuntimeError(f"Trinh sát: không xác minh được tiến trình ({state}); không triển khai quân.")
    if battle.scout_exit or state != "OPPONENT_FOUND":
        battle.loot_probe = None
        return False
    buttons = battle.vision.scout_buttons()
    if not buttons or not battle.vision.scout_clear():
        battle.loot_probe = None
        return False
    stamp = battle.vision.camera_stamp().astype(np.int16)
    if any(np.abs(stamp-old).mean() < 12 for old in battle.scout_maps):
        battle.loot_probe = None
        return False
    battle.observe_opponent()
    if battle.loot_since is None:
        battle.loot_since = tick
    began = perf_counter_ns()
    loot = battle.vision.resources(enemy=True)
    duration = (perf_counter_ns()-began)/1e6
    previous = battle.loot_probe or {}
    verified = {key: value if previous.get(key) == value else None for key, value in loot.items()}
    if log.isEnabledFor(logging.DEBUG):
        fields = {key: ("UNREADABLE" if value is None else
                        "VERIFIED" if verified[key] is not None else "UNVERIFIED")
                  for key, value in loot.items()}
        log.debug("[SEARCH] OCR attempt=%d frame=%d raw=%s previous=%s verified=%s fields=%s",
                  battle.started, frame.id, loot, previous, verified, fields)
    battle.loot_probe = loot
    decision = check_loot(verified, battle.effective_loot, battle.loot_mode)
    stable = all(value is not None for value in verified.values())
    # Search Only giữ số ở các ô lọc để đối chiếu cả AND và OR; ô tắt không chặn quyết định.
    enabled = [key for key, minimum in battle.effective_loot.items() if minimum]
    missing_sample = battle.search_only and any(verified.get(key) is None for key in (enabled or loot))
    if (decision == "UNREADABLE" or missing_sample) and tick-battle.loot_since < 4:
        battle.scout_retries += 1
        return False
    number = len(battle.scout_maps) + 1
    battle.vision.scout_evidence(battle.batch_start + number, verified, duration)
    if cancelled():
        return False
    battle.scout_maps.append(stamp)
    battle.stats[decision.lower()] += 1
    battle.ocr_verified += int(stable)
    battle.stats["ocr_verified"] = battle.stats.get("ocr_verified", 0) + int(stable)
    log.info("[SEARCH] Opponent %02d/%d frame=%d loot=%s ocr_ms=%.3f load_ms=%.1f retries=%d "
             "status=%s decision=%s mode=%s min=%s",
             number,battle.limit,frame.id,verified,duration,(battle.loot_since-battle.search_sent)*1000,
             battle.scout_retries,"VERIFIED" if stable else "UNREADABLE",
             decision,battle.loot_mode,battle.effective_loot)
    if decision == "ACCEPT" and not battle.search_only:
        battle.loot_ok = True
        if battle.metrics.get("opponent_accepted_at") is None:
            battle.metrics["opponent_accepted_at"] = perf_counter_ns()
    elif not battle.search_exhausted and battle.vision.scout_next_cost_is_gold(buttons[0]):
        next_opponent(battle,frame,cancelled,tick,buttons[0])
    else:
        if not battle.search_exhausted:
            log.warning("Search Next không xác minh được phí Gold; chỉ thoát, không tìm thêm.")
        battle.scout_exit = True
        battle.search_sent = tick
        battle._send(frame,cancelled,buttons[1],"Search End Battle",
                   lambda s:s in ("BATTLE_RESULT","HOME"),12)
    return False


def next_opponent(battle, frame, cancelled, tick, point):
    """Gửi một Next đã xác minh UI; đợi bản đồ mới đã rõ trước khi đọc OCR."""
    if battle.pending or battle.search_exhausted:
        return
    battle.reserve_search("next", tick)
    battle._send(frame,cancelled,point,"Search Next",
               lambda s:s=="OPPONENT_FOUND" and battle.vision.scout_buttons() and battle.vision.scout_clear()
               and np.abs(battle.vision.camera_stamp().astype(np.int16)-battle.scout_maps[-1]).mean()>=12,12)
