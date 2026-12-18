"""Nhận diện thẻ quân, Hero, phép và thẻ thưởng trên cùng frame của Screen."""
import logging
from time import perf_counter

import cv2
import numpy as np

log = logging.getLogger("coc.SCREEN")
CARD_X = (64, 143, 218, 287, 365, 437, 508, 580, 650, 726, 797)
ROLE_ORDER = ("troops", "heroes", "cc", "siege", "spells", "unknown")


def classify(role, name):
    """Phân loại thẻ quân chuẩn bị thành Regular/Event/Hero/CC/Siege/Spell/Unknown."""
    if role == "troops":
        return "Event" if name.startswith("event_") else "Regular"
    return {"heroes": "Hero", "cc": "CC", "siege": "Siege", "spells": "Spell"}.get(role, "Unknown")


def _threshold(role, stem):
    """Ngưỡng khớp chân dung theo loại mẫu; CC chỉ nhận mẫu rất rõ để tránh nhầm phép."""
    if role == "cc":
        return .93
    if role == "heroes" and stem.endswith("__imgxml"):
        # Sau khi thả, thẻ tướng bị đổi chỗ do thẻ thưởng chèn vào và có vạch máu;
        # mẫu imgxml chỉ còn ~0.79-0.80 thay vì >=0.84.
        return .78
    return .84 if stem.endswith("__imgxml") else .72


def hero_health(screen, i):
    # MyBot-style verification: a new green health bar above the portrait,
    # not just changed portrait pixels (selection and glow also change them).
    """Kiểm tra vạch xanh trên chân dung trong thanh triển khai để nhận biết tướng đã thả."""
    x = CARD_X[i]
    b,g,r = cv2.split(screen.bgr[619:632, x-26:x+26])
    green = (g > 125) & (r < 115) & (b < 100)
    return bool((green.sum(axis=1) >= 22).sum() >= 2)

def _portrait_hit(screen, i, art):
    """Tìm mẫu chân dung trong ô quân và trả điểm khớp cùng tọa độ dự kiến chọn ô."""
    left = CARD_X[i]-36
    r = screen.gray[643:716,left:left+72]
    h,w = art.shape
    if h>r.shape[0] or w>r.shape[1]:
        return -1., None
    _,score,_,(x,y) = cv2.minMaxLoc(cv2.matchTemplate(r,art,cv2.TM_CCOEFF_NORMED))
    return score, (left+x+w//2, min(681,max(654,643+y+h//2)))

def _portrait(screen, i, art):
    """Trả riêng điểm khớp mẫu chân dung trong ô quân."""
    return screen._portrait_hit(i,art)[0]

def _unit_name(stem):
    # Variant filenames such as warden_live or dragon__winter are not unit IDs.
    """Bỏ hậu tố biến thể của mẫu để lấy cùng một tên quân hoặc tướng."""
    return stem.split("__",1)[0].removesuffix("_live")

def _unit_art(screen, role, name):
    """Duyệt các mẫu cùng tên và vai trò; không trộn quân với tướng hoặc phép."""
    return ((stem,art) for (r,stem),art in screen.catalog.items()
            if r == role and screen._unit_name(stem) == name)

def select_position(screen, i, role, name):
    """Chọn tọa độ của mẫu chân dung khớp nhất trong ô, hoặc None nếu chưa đủ tin cậy."""
    candidates = []
    for stem,art in screen._unit_art(role,name):
        score,point = screen._portrait_hit(i,art)
        threshold = screen._threshold(role, stem)
        if stem.endswith("__imgxml"):
            if score >= threshold:
                candidates.append((score,(CARD_X[i],670)))
        elif score >= threshold:
            candidates.append((score,point))
    return max(candidates,key=lambda hit:hit[0],default=(-1.,None))[1]

def empty_slot(screen, x):
    # The translucent placeholder has regularly spaced dashes on both horizontal sides.
    # Map colors can imitate a card, but not the dashed frame on two edges.
    """Kiểm tra đường viền nét đứt ở hai cạnh ngang của ô trống trên thanh triển khai."""
    if screen.gray is None:
        return False
    def dashed(rows):
        """Kiểm tra các nét sáng có độ dài và khoảng cách đều trong các hàng pixel của viền."""
        for y in rows:
            band = screen.gray[y-2:y+3, x-26:x+26].astype(np.int16)
            high = 2*band[2]-band[0]-band[4] > 18
            edges = np.diff(np.r_[False, high, False].astype(np.int8))
            starts = [a for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)) if 3<=b-a<=8]
            if len(starts)>=4 and sum(8<=b-a<=14 for a,b in zip(starts,starts[1:]))>=3:
                return True
        return False
    return dashed(range(636,642)) and dashed(range(718,725))

def deck(screen, *, allow_empty=False):
    """Nhận diện các ô triển khai; đánh dấu ô có quân nhưng mơ hồ thay vì đoán danh tính."""
    began = perf_counter()
    cards=[]
    for i,x in enumerate(CARD_X):
        if screen.empty_slot(x):
            continue
        # Một thẻ có viền màu tối và nền sáng ở sát đầu; canvas trống vẫn thấy bản đồ.
        upper = screen.bgr[638:656,x-18:x+18].astype(np.int16)
        saturated = (upper.max(2)-upper.min(2)>45) & (upper.max(2)>128)
        filled = any(saturated[j:j+6].mean()>.62 for j in (0,3,6,9,12))
        depleted = allow_empty and not filled and screen._zero_badge(i)
        scores = {}
        counted = (screen.troop_count(i) or 0) > 0 if not filled and not depleted else None
        for (role,stem),art in screen.catalog.items():
            key = role,screen._unit_name(stem)
            score = screen._portrait(i,art)
            if stem.endswith("__imgxml"):
                if score < screen._threshold(role, stem):
                    continue
                if not filled:
                    if role not in ("troops","spells"):
                        continue
                    # Ice Wizard's pale card top fails the color gate even at x17.
                    # A strong portrait and readable positive badge establish a live card.
                    if not depleted and not counted:
                        continue
            scores[key] = max(scores.get(key,-1.),score)
        scored = sorted(((score,role,name) for (role,name),score in scores.items()),reverse=True)
        # Viền trắng ô đang chọn che nền thẻ, điểm chân dung giảm nhẹ nhưng số lượng vẫn đọc được.
        minimum = .72 if screen.selected(i) and counted else .79
        if not scored or scored[0][0]<minimum:
            if filled or counted:
                cards.append((i,"unknown",f"slot {i+1}"))
            continue
        best,role,name = scored[0]
        other = scored[1][0] if len(scored)>1 else -1.
        if best-other<.025:
            if filled or counted:
                cards.append((i,"unknown",f"slot {i+1}"))
            continue
        cards.append((i,role,name))
    if not cards and not allow_empty:
        raise RuntimeError("Chưa nhận ra quân trong thanh triển khai.")
    log.info("AttackBar ms=%.2f", (perf_counter()-began)*1000)
    return sorted(cards,key=lambda c:ROLE_ORDER.index(c[1]) if c[1] in ROLE_ORDER else len(ROLE_ORDER))

def deployed_portrait(screen, i):
    """Sao chép vùng chân dung để đối chiếu tướng đã xác minh khi ô dịch vị trí."""
    x = CARD_X[i]
    return screen.gray[651:700, x-25:x+25].copy()

def remaining_cards(screen, verified_heroes, verified_hero_slots=()):
    """Quét lại thanh quân sau khi thả hoặc nhận thưởng; giữ số lượng chưa đọc được là None."""
    deck = screen.deck(allow_empty=True)
    recognized = {name for _,role,name in deck if role == "heroes"}
    unknown = [i for i,role,_ in deck if role == "unknown" and i not in verified_hero_slots]
    # The health bar disappears when the Hero dies. Rematch the portrait
    # verified earlier in this battle only if the identity and slot are unique.
    matches = [i for hero,art in verified_heroes.items() if art is not None and hero not in recognized
               if len(hits := [i for i in unknown if screen._portrait(i,art) >= .85]) == 1
               for i in hits]
    cards = []
    for i,role,name in deck:
        if role == "unknown":
            # Reward insertion can move an already-deployed portrait.
            # Require both its live health bar and previously verified identity.
            if i in verified_hero_slots or matches.count(i) == 1 or (screen.hero_health(i) and any(
                screen._portrait(i,art) >= .79 for hero in verified_heroes
                for _,art in screen._unit_art("heroes",hero)
            )):
                continue
        if role == "heroes":
            if name in verified_heroes or not screen.remaining(i):
                continue
            count = None if screen.hero_health(i) else 1
        else:
            count = screen.troop_count(i) if role != "unknown" else None
        cards.append((i,role,name,count))
    return cards

def known(screen,i,role,name):
    """Kiểm chứng tên quân, tướng hoặc phép bằng các mẫu chân dung phù hợp vai trò."""
    return any(screen._portrait(i,art) >= screen._threshold(role, stem)
               for stem,art in screen._unit_art(role,name))

def reward_target(screen):
    # Chỉ bấm vùng thân thẻ đã đối chiếu từ UI compact, không bấm nhãn ở chân thẻ.
    """Trả điểm chọn trên thân thẻ thưởng và tên quân sự kiện nếu có; bỏ qua thẻ đầy hoặc không rõ."""
    slots = [(left,right) for left,right in ((95,291),(325,540),(550,775))
             if not screen.locate("full",(left,228,right,321),.86)]
    troops = [(name, name.removeprefix("battle_reward_troop_"))
              for name in sorted(screen.templates) if name.startswith("battle_reward_troop_")]
    for left,right in slots:
        for name, troop in troops:
            troop = "event_yeti" if troop == "frost_yeti" else "event_" + troop
            if any(screen._unit_art("troops",troop)) and (hit := screen.locate(name,(left,402,right,530),.87)):
                return (hit[0],hit[1]-100), troop
    for left,right in slots:
        box = left,412,right,515
        hit = screen.locate("currency",box,.86) or screen.locate("currency_compact",box,.89)
        if hit:
            return (hit[0],hit[1]-55), None
    # Match the full Dark Elixir label before its Elixir suffix, in any card.
    for resource in ("dark_elixir","elixir","gold"):
        for left,right in slots:
            hit = screen.locate("battle_reward_"+resource,(left,402,right,530),.94)
            if hit:
                return (hit[0],hit[1]-95), None
    return None

def event_slots(screen, name):
    """Tìm các ô còn màu có chân dung quân sự kiện đủ rõ và tách biệt với mọi mẫu khác."""
    arts = tuple(screen._unit_art("troops", name))
    other_arts = [art for (role,stem),art in screen.catalog.items()
                  if role != "troops" or screen._unit_name(stem) != name]
    matches = []
    for i in range(len(CARD_X)):
        if not screen.remaining(i) and (name != "event_ice_minion" or not screen.troop_count(i)):
            continue
        score = max((screen._portrait(i,art) for _,art in arts), default=-1.)
        if score >= .84 and all(screen._portrait(i,art) <= score-.025 for art in other_arts):
            matches.append(i)
    return tuple(matches)

def selected(screen, i):
    """Kiểm tra viền trắng liên tục phía trên và bên trái để biết ô đã được chọn."""
    x = CARD_X[i]
    # Khi chọn, viền trắng liên tục xuất hiện ở cạnh trên và cạnh dọc.
    top = screen.bgr[632:641,x-18:x+18].min(axis=2)
    side = screen.bgr[668:708,x-48:x-22].min(axis=2)
    return (top > 215).mean(axis=1).max() > .85 and (side > 215).mean(axis=0).max() > .80

def _zero_badge(screen, i):
    """Xác minh nhãn x0 gọn của ô không còn hiện màu, không suy ra 0 chỉ vì ô tối."""
    x = CARD_X[i]
    return screen.gray is not None and not screen.remaining(i) and screen.locate(
        "troop_xzero_compact",(x-15,633,min(860,x+33),659),.96) is not None

def find_slot(screen, role, name):
    """Tìm duy nhất một ô còn nhận ra đúng vai trò và tên; dùng khi thanh quân dịch chuyển."""
    try:
        cards = screen.deck(allow_empty=True)
    except (RuntimeError, AttributeError):
        return None
    matches = [slot for slot, card_role, card_name in cards if card_role == role and card_name == name]
    return matches[0] if len(matches) == 1 else None


def quantity_roi(screen, i):
    """Tính ROI số lượng dương của ô i, loại phần viền trắng ô đang chọn ở mép phải."""
    x = CARD_X[i]
    right = min(860, x + 35)
    selected_card = screen.selected(i)
    if selected_card:
        # The white selected edge can be misread as an extra "1".
        edge = screen.bgr[668:708, x + 15:min(860, x + 46)].min(axis=2)
        white = np.flatnonzero((edge > 215).mean(axis=0) >= .85)
        if white.size:
            right = min(right, x + 15 + int(white[0]))
    # Leave the left edge of the quantity badge out of positive-count OCR.
    roi = (max(0, x - 5), 632, right, 655)
    positive_roi = None
    # Selected badges enlarge the x glyph; the quantity still needs OCR agreement.
    # Viền trắng ô đang chọn làm mẫu chữ x mờ hơn (điểm thật ~0.78) nên hạ ngưỡng riêng.
    if anchor := screen.locate("troop_amount_x", (x - 30, 632, x + 28, 655), .76 if selected_card else .90):
        u, v = anchor
        # Dừng ở mép phải ô hiện tại (đã loại viền chọn) để không cắt chữ số hoặc sang ô kế.
        positive_roi = (u + 3, v - 9, right, v + 8)
    return bool(selected_card), roi, positive_roi


def _positive_number(text, *, strip_dash=False):
    """Chuẩn hóa một chuỗi OCR số lượng thành số nguyên dương 1–999, hoặc None."""
    if strip_dash:
        text = text.replace("-", "")
    if text.isascii() and text.isdigit() and 1 <= int(text) <= 999:
        return int(text)
    return None


def _positive_count(screen, roi):
    """Đọc số quân dương bằng ba profile OCR hiện có; chỉ nhận khi hai kết quả hợp lệ trùng nhau.

    Thứ tự này giữ đường nhanh hai lượt OCR khi `coc-t-b` và `coc-t-s` khớp, đồng thời dùng
    `coc-troopcount` làm trọng tài khi một profile đọc lệch (ví dụ Ice Minion x8/x13).
    """
    first = _positive_number(screen.ocr_text(roi, "coc-t-b"))
    second = _positive_number(screen.ocr_text(roi, "coc-t-s"))
    if first is not None and first == second:
        return first
    third = _positive_number(screen.ocr_text(roi, "coc-troopcount"), strip_dash=True)
    valid = [value for value in (first, second, third) if value is not None]
    return next((value for value in valid if valid.count(value) >= 2), None)


def troop_count(screen, i):
    """Đọc số lượng quân hoặc phép, loại phần viền chọn ô; trả None nếu chưa xác minh được."""
    x = CARD_X[i]
    selected_card, roi, positive_roi = quantity_roi(screen, i)
    if not screen.remaining(i):
        # Ice Minion x18 can be paler than the live-card color gate. Require
        # the exact portrait and multi-profile positive-count agreement.
        # Viền chọn trắng hạ điểm chân dung Ice Minion còn ~0.89 nên hạ ngưỡng riêng.
        ice_min = .86 if selected_card else .90
        if positive_roi and screen.gray is not None and any(screen._portrait(i, art) >= ice_min
               for _, art in screen._unit_art("troops", "event_ice_minion")):
            value = _positive_count(screen, positive_roi)
            if value is not None:
                return value
        zero = screen.ocr_text(roi, "coc-autoclash-empty")
        if zero == "0" or screen._zero_badge(i) or (screen.gray is not None and screen.locate(
                "troop_xzero_gray", (x - 9, 632, min(860, x + 35), 657), .95)):
            return 0
        return None
    if positive_roi is None:
        return None
    return _positive_count(screen, positive_roi)

def remaining(screen,i):
    """Dùng độ bão hòa chân dung để phân biệt ô còn hiện màu, không phải kết quả đếm quân."""
    x=CARD_X[i]
    b=screen.bgr[661:702,x-18:x+18].astype(np.int16)
    return bool((b.max(2)-b.min(2)).mean()>24)
