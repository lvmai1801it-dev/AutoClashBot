"""Vùng đọc OCR của MyBot (AutoIt), port nguyên sang Python.

Nguồn: MyBot.run -> COCBot/functions/Read Text/getOcr.au3
       MyBot.run -> COCBot/functions/Village/VillageReport.au3
       MyBot.run -> COCBot/functions/Search/GetResources.au3
       MyBot.run -> COCBot/functions/Attack/GoldElixirChangeEBO.au3

Mỗi mục ghi rõ:
  region  = (x1, y1, x2, y2) tính cho màn 860x732
  model   = profile glyph trong runtime/OcrSamples
  clean   = hàm lọc chuỗi như AutoIt ("\\D" = bỏ mọi ký tự không phải số)
  source  = dòng code AutoIt gốc
  status  = DUNG (đang dùng) | CHUA-DUNG (đã có toạ độ, chưa phát triển tới)

Quy ước toạ độ:
  AutoIt truyền (x_start, y_start, width, height) cho getOcrAndCapture.
  Ở đây chuyển hết sang (x1, y1, x2, y2) để dùng thẳng với numpy slicing
  screen[y1:y2, x1:x2] — không cần truyền width/height riêng.

Offsets của AutoIt đã được cộng sẵn:
  $g_iBottomOffsetY = $g_iDEFAULT_HEIGHT - 720 = 780 - 720 = 60
  $g_iMidOffsetY    = ($g_iDEFAULT_HEIGHT - 720) / 2 = 30
  Nhưng bot chạy màn 860x732 -> offset thực tế dùng là 12 và 6? KHÔNG:
  MyBot vẫn dùng $g_iDEFAULT_HEIGHT = 780 cho offset dù cua so game la 732,
  nên $g_iBottomOffsetY = 60 va $g_iMidOffsetY = 30 — giữ đúng như bản gốc.
"""

from __future__ import annotations

# OCR-only coordinates carried from REKTBOT.
OCR_DEFAULT_HEIGHT = 780
OCR_BOTTOM_OFFSET_Y = OCR_DEFAULT_HEIGHT - 720
OCR_MID_OFFSET_Y = (OCR_DEFAULT_HEIGHT - 720) // 2
def _ocr_box(x, y, w, h):
    """AutoIt (x, y, width, height) -> (x1, y1, x2, y2)."""
    return (x, y, x + w, y + h)
OCR_HOME_GOLD = _ocr_box(690, 22, 125, 16)
OCR_HOME_ELIXIR = _ocr_box(690, 59, 125, 16)
OCR_HOME_DARK = _ocr_box(690, 96, 125, 16)
OCR_HOME_GEMS = _ocr_box(730, 133, 125, 16)
OCR_HOME_TROPHIES = _ocr_box(69, 86, 50, 16)
OCR_BB_GOLD = _ocr_box(690, 22, 125, 16)
OCR_BB_ELIXIR = _ocr_box(690, 59, 125, 16)
OCR_BB_GEMS = _ocr_box(730, 133, 125, 16)
OCR_BB_TROPHY_ANCHOR = (72, 133)
OCR_BB_TROPHY_OFFSETS = (0, -2, 2, -4, 4)
OCR_BB_TROPHY_CROP = (50, 18)
OCR_BB_TROPHY_X_SHIFT = 2
OCR_ENEMY_GOLD = _ocr_box(48, 69, 90, 20)
OCR_ENEMY_ELIXIR = _ocr_box(48, 98, 90, 20)
OCR_ENEMY_DARK = _ocr_box(48, 128, 75, 20)
OCR_ENEMY_TROPHY = _ocr_box(48, 69 + 99, 75, 15)
OCR_EBO_GOLD = _ocr_box(45, 68, 90, 20)
OCR_EBO_ELIXIR = _ocr_box(45, 98, 90, 20)
OCR_EBO_DARK = _ocr_box(45, 128, 75, 20)
OCR_OVERALL_DAMAGE = _ocr_box(780, 527 + OCR_BOTTOM_OFFSET_Y, 66, 20)
OCR_REPORT_GOLD = _ocr_box(325, 350, 160, 22)
OCR_REPORT_ELIXIR = _ocr_box(325, 380, 160, 22)
OCR_REPORT_DARK = _ocr_box(325, 410, 120, 22)
OCR_ARMY_CAMP_CURRENT = _ocr_box(374, 204, 55, 12)
OCR_ARMY_CAMP_TOTAL = _ocr_box(430, 204, 35, 12)
OCR_BUILDERS = _ocr_box(750, 540 + OCR_BOTTOM_OFFSET_Y, 45, 24)
OCR_BUILDERS_BB = _ocr_box(750, 540 + OCR_BOTTOM_OFFSET_Y, 45, 18)
OCR_LAB_BUILDER = _ocr_box(800, 540 + OCR_BOTTOM_OFFSET_Y, 45, 18)
OCR_BUILDERS_OFFSETS_MAIN = (0, -3, 3, -6, 6)
OCR_BUILDERS_OFFSETS_BB = (0, -1, 1)
OCR_BUILDERS_OFFSETS_LAB = (0, -1, 1)
OCR_TROOP_QUANTITY_CROP = (31, 12)
OCR_SPELL_QUANTITY_CROP = (22, 10)
OCR_CAMPS_CAP_CROP = (55, 12)
OCR_SPELLS_CAP_CROP = (35, 12)
OCR_SIEGE_CAP_CROP = (40, 16)
OCR_CC_SPELL_CAP_CROP = (25, 12)
OCR_CC_SIEGE_CAP_CROP = (28, 16)
OCR_ATTACKBAR_COUNT_Y = (642, 655)
OCR_ATTACKBAR_COUNT_DX = (-26, 3)
OCR_ATTACKBAR_LEVEL_Y = (705, 715)
OCR_ATTACKBAR_LEVEL_DX = (1, 17)
OCR_REMAIN_LAB = _ocr_box(565, 320 + OCR_MID_OFFSET_Y, 260, 28)
OCR_REMAIN_HERO = _ocr_box(716, 300 + OCR_MID_OFFSET_Y, 55, 13)
OCR_CLAN_GAMES_POINTS = _ocr_box(0, 0, 130, 26)
OCR_RELOAD_MESSAGE = _ocr_box(0, 0, 116, 19)
OCR_MAINTENANCE_MESSAGE = _ocr_box(0, 0, 200, 18)
_box = _ocr_box
HOME_GOLD = OCR_HOME_GOLD
HOME_ELIXIR = OCR_HOME_ELIXIR
HOME_DARK = OCR_HOME_DARK
HOME_GEMS = OCR_HOME_GEMS
HOME_TROPHIES = OCR_HOME_TROPHIES
BB_GOLD = OCR_BB_GOLD
BB_ELIXIR = OCR_BB_ELIXIR
BB_GEMS = OCR_BB_GEMS
BB_TROPHY_ANCHOR = OCR_BB_TROPHY_ANCHOR
BB_TROPHY_OFFSETS = OCR_BB_TROPHY_OFFSETS
BB_TROPHY_CROP = OCR_BB_TROPHY_CROP
BB_TROPHY_X_SHIFT = OCR_BB_TROPHY_X_SHIFT
ENEMY_GOLD = OCR_ENEMY_GOLD
ENEMY_ELIXIR = OCR_ENEMY_ELIXIR
ENEMY_DARK = OCR_ENEMY_DARK
ENEMY_TROPHY = OCR_ENEMY_TROPHY
EBO_GOLD = OCR_EBO_GOLD
EBO_ELIXIR = OCR_EBO_ELIXIR
EBO_DARK = OCR_EBO_DARK
OVERALL_DAMAGE = OCR_OVERALL_DAMAGE
REPORT_GOLD = OCR_REPORT_GOLD
REPORT_ELIXIR = OCR_REPORT_ELIXIR
REPORT_DARK = OCR_REPORT_DARK
ARMY_CAMP_CURRENT = OCR_ARMY_CAMP_CURRENT
ARMY_CAMP_TOTAL = OCR_ARMY_CAMP_TOTAL
BUILDERS = OCR_BUILDERS
BUILDERS_BB = OCR_BUILDERS_BB
LAB_BUILDER = OCR_LAB_BUILDER
BUILDERS_OFFSETS_MAIN = OCR_BUILDERS_OFFSETS_MAIN
BUILDERS_OFFSETS_BB = OCR_BUILDERS_OFFSETS_BB
BUILDERS_OFFSETS_LAB = OCR_BUILDERS_OFFSETS_LAB
TROOP_QUANTITY_CROP = OCR_TROOP_QUANTITY_CROP
SPELL_QUANTITY_CROP = OCR_SPELL_QUANTITY_CROP
CAMPS_CAP_CROP = OCR_CAMPS_CAP_CROP
SPELLS_CAP_CROP = OCR_SPELLS_CAP_CROP
SIEGE_CAP_CROP = OCR_SIEGE_CAP_CROP
CC_SPELL_CAP_CROP = OCR_CC_SPELL_CAP_CROP
CC_SIEGE_CAP_CROP = OCR_CC_SIEGE_CAP_CROP
ATTACKBAR_COUNT_Y = OCR_ATTACKBAR_COUNT_Y
ATTACKBAR_COUNT_DX = OCR_ATTACKBAR_COUNT_DX
ATTACKBAR_LEVEL_Y = OCR_ATTACKBAR_LEVEL_Y
ATTACKBAR_LEVEL_DX = OCR_ATTACKBAR_LEVEL_DX
REMAIN_LAB = OCR_REMAIN_LAB
REMAIN_HERO = OCR_REMAIN_HERO
CLAN_GAMES_POINTS = OCR_CLAN_GAMES_POINTS
RELOAD_MESSAGE = OCR_RELOAD_MESSAGE
MAINTENANCE_MESSAGE = OCR_MAINTENANCE_MESSAGE


# ==========================================================================
# 1. LÀNG NHÀ — thanh tài nguyên góc phải trên
#    getResourcesMainScreen(x, y) = getOcrAndCapture("coc-ms", x, y, 125, 16, True)
#    AutoIt loại bỏ dấu "-" trong kết quả.
# ==========================================================================

HOME_MODEL = "coc-ms"
HOME_CLEAN = "dash"      # StringReplace(result, "-", "")

# ==========================================================================
# 1b. LÀNG PHỤ (Builder Base) — dùng CÙNG toạ độ 690/22 và 690/59
#     BuilderBaseReport.au3:38-39 gọi getResourcesMainScreen(690, 22) và (690, 59)
#     — y hệt làng chính. Chỉ trophy đọc vùng khác và cần voting.
# ==========================================================================

# Trophy Builder Base: aTrophiesBuilderBase = [72, 133]
#   getTrophyBuilderBase(72, 133): model "coc-t-b", đọc 5 lần lệch dọc
#   [0, -2, 2, -4, 4] tại (x+2, y+offset), crop 50x18, lấy kết quả lặp >= 2 lần.
BB_TROPHY_MODEL = "coc-t-b"

BB_MODEL = "coc-ms"
BB_CLEAN = "dash"

# ==========================================================================
# 2. ĐI DÒ NHÀ ĐỐI THỦ — panel loot góc trái trên (màn attack)
#    GetResources.au3:26-43
# ==========================================================================

ENEMY_MODELS = {
    "gold": "coc-v-g",
    "elixir": "coc-v-e",
    "dark": "coc-v-de",
    "trophy": "coc-v-t",
}
ENEMY_CLEAN = "digits"   # StringRegExpReplace(result, "\D", "")

# ==========================================================================
# 3. TRONG TRẬN — % Overall Damage
#    getOcrOverAllDamage(780, 527 + $g_iBottomOffsetY, 66)
#    GoldElixirChangeEBO.au3:42, 88, 90, 148, 219
# ==========================================================================
OVERALL_DAMAGE_MODEL = "coc-overalldamage"
OVERALL_DAMAGE_CLEAN = "digits"

# ==========================================================================
# 4. BÁO CÁO SAU TRẬN — loot nhận được
#    getResourcesLoot(160x22) / getResourcesLootDE(120x22) / getResourcesLootT(50x22)
#    Toạ độ do caller truyền; đây là hằng số mặc định dùng ở AttackReport.
# ==========================================================================
REPORT_LOOT_MODEL = "coc-loot"

# ==========================================================================
# 6. BUILDERS — thợ xây / lab (cả 2 làng)
#    getBuilderCount.au3:17 + getOcr.au3:218 (getBuilders)
#
#    AutoIt dùng nhiều độ lệch dọc rồi lấy lần đọc hợp lệ đầu tiên:
#      - Làng chính:  [0, -3, 3, -6, 6]  ($aMainBuilderOcrOffset)
#      - Làng phụ:    [0, -1, 1]         ($aBuilderOcrOffset)
#      - Lab:         [0, -1, 1]         (getLabBuilderCount)
#    Crop theo getBuilders: 45x24 (main, wide), 45x18 (BB / lab).
# ==========================================================================

BUILDERS_MODEL = "coc-Builders"
BUILDERS_MODEL_BB = "coc-BBAttackAvail"
BUILDERS_MODEL_FALLBACK = "coc-t-b"


# ==========================================================================
# 7. LÍNH / KHÍ — quân khí tấn công (Clan Castle + barracks quantity)
#    getArmyCCTroops.au3:35  vùng tìm quân trong CC
#    getOcr.au3:711          số lượng quân trong army window
#    getOcr.au3:316/359      sức chứa camp/spell
# ==========================================================================

TROOP_QUANTITY_MODEL = "coc-newarmy"

# Sức chứa (camp / spell / siege / CC)
CAP_MODEL = "coc-camps"

# Level của lính / spell / pet / siege trên attack bar
SPELL_LEVEL_MODEL = "coc-spellslevel"
PET_LEVEL_MODEL = "coc-petslevel"
SIEGE_LEVEL_MODEL = "coc-siegelevel"    # getOcr.au3:282

# Số lượng lính trên attack bar (Python đã có get_attack_bar dùng template)
TROOP_COUNT_SMALL_MODEL = "coc-t-s"     # getOcr.au3:245, 57x16
TROOP_COUNT_BIG_MODEL = "coc-t-b"       # getOcr.au3:249, 55x17

# --- Attack bar 860x732: toạ độ ĐO THẬT, không suy ra ------------------
# Đo trên ảnh MEmu thật: tile EDrag/Balloon/spell hiện "x6"/"x4"/"x1".
# Số lượng nằm góc trên-phải tile: y 642..655; level nằm góc dưới-trái y 705..714.
# AutoIt dùng Slot(x,y) để suy ra toạ độ từ tâm tile; ở đây đo trực tiếp.
ATTACKBAR_MODEL_COUNT = "coc-t-s"       # model đọc đúng nhất (3/3 lần đo)
ATTACKBAR_MODEL_LEVEL = "coc-spellslevel"

# ==========================================================================
# 7. THỜI GIAN CÒN LẠI (nâng cấp / train / lab)
# ==========================================================================
UPTIME_MODEL = "coc-uptime"

# ==========================================================================
# 8. CLAN GAMES / EVENTS
# ==========================================================================
EVENTS_MODEL = "coc-events"

# --------------------------------------------------------------------------
# Bộ lọc chuỗi, tương đương phần xử lý kết quả trong getOcr.au3
# --------------------------------------------------------------------------
import re as _re


def clean_digits(text: str) -> str:
    """StringRegExpReplace(result, "\\D", "") — bỏ mọi ký tự không phải số."""
    return _re.sub(r"\D", "", text or "")


def clean_dash(text: str) -> str:
    """StringReplace(result, "-", "") — bỏ dấu gạch nối."""
    return (text or "").replace("-", "")


def clean_lower(text: str) -> str:
    """StringLower(getOcrAndCapture(...)) — hạ chữ thường."""
    return (text or "").lower()


CLEANERS = {
    "digits": clean_digits,
    "dash": clean_dash,
    "lower": clean_lower,
    "none": lambda t: t or "",
}


def apply_clean(text: str, kind: str) -> str:
    """Áp bộ lọc theo tên."""
    return CLEANERS.get(kind, CLEANERS["none"])(text)


# --------------------------------------------------------------------------
# Bảng tra: tất cả vùng đã port, kèm trạng thái sử dụng
# --------------------------------------------------------------------------
REGIONS = {
    # --- DANG DUNG ---
    "home_gold":   (HOME_GOLD, HOME_MODEL, HOME_CLEAN, "VillageReport.au3:39", "DUNG"),
    "home_elixir": (HOME_ELIXIR, HOME_MODEL, HOME_CLEAN, "VillageReport.au3:40", "DUNG"),
    "home_dark":   (HOME_DARK, HOME_MODEL, HOME_CLEAN, "VillageReport.au3:41", "DUNG"),
    "home_gems":   (HOME_GEMS, HOME_MODEL, HOME_CLEAN, "VillageReport.au3:42", "DUNG"),
    "home_trophies": (HOME_TROPHIES, HOME_MODEL, "digits", "getOcr.au3:69", "DUNG"),

    "enemy_gold":   (ENEMY_GOLD, ENEMY_MODELS["gold"], ENEMY_CLEAN, "GetResources.au3:33", "DUNG"),
    "enemy_elixir": (ENEMY_ELIXIR, ENEMY_MODELS["elixir"], ENEMY_CLEAN, "GetResources.au3:35", "DUNG"),
    "enemy_dark":   (ENEMY_DARK, ENEMY_MODELS["dark"], ENEMY_CLEAN, "GetResources.au3:43", "DUNG"),

    # --- LANG PHU (Builder Base) ---
    "bb_gold":   (BB_GOLD, BB_MODEL, BB_CLEAN, "BuilderBaseReport.au3:38", "DUNG"),
    "bb_elixir": (BB_ELIXIR, BB_MODEL, BB_CLEAN, "BuilderBaseReport.au3:39", "DUNG"),
    "bb_gems":   (BB_GEMS, BB_MODEL, BB_CLEAN, "BuilderBaseReport.au3:38 (gem, CHUA xac minh)", "CHUA-DUNG"),

    # --- THO XAY / LAB (ca 2 lang) ---
    "builders_main": (BUILDERS, BUILDERS_MODEL, "none", "getBuilderCount.au3:37", "DUNG"),
    "builders_bb":   (BUILDERS_BB, BUILDERS_MODEL, "none", "getBuilderCount.au3:47", "DUNG"),
    "lab_builder":   (LAB_BUILDER, BUILDERS_MODEL, "none", "getBuilderCount.au3:92", "DUNG"),

    "overall_damage": (OVERALL_DAMAGE, OVERALL_DAMAGE_MODEL, OVERALL_DAMAGE_CLEAN,
                       "GoldElixirChangeEBO.au3:42", "DUNG"),

    # --- DA CO TOA DO, CHUA PHAT TRIEN TOI ---
    "enemy_trophy": (ENEMY_TROPHY, ENEMY_MODELS["trophy"], ENEMY_CLEAN, "getOcr.au3:65", "CHUA-DUNG"),
    "ebo_gold":     (EBO_GOLD, ENEMY_MODELS["gold"], ENEMY_CLEAN, "GoldElixirChangeEBO.au3:39", "CHUA-DUNG"),
    "ebo_elixir":   (EBO_ELIXIR, ENEMY_MODELS["elixir"], ENEMY_CLEAN, "GoldElixirChangeEBO.au3:40", "CHUA-DUNG"),
    "ebo_dark":     (EBO_DARK, ENEMY_MODELS["dark"], ENEMY_CLEAN, "GoldElixirChangeEBO.au3:41", "CHUA-DUNG"),
    "report_gold":  (REPORT_GOLD, REPORT_LOOT_MODEL, "none", "getOcr.au3:125", "CHUA-DUNG"),
    "report_elixir": (REPORT_ELIXIR, REPORT_LOOT_MODEL, "none", "getOcr.au3:125", "CHUA-DUNG"),
    "report_dark":  (REPORT_DARK, REPORT_LOOT_MODEL, "none", "getOcr.au3:129", "CHUA-DUNG"),
    "army_camp_current": (ARMY_CAMP_CURRENT, "coc-camps", "lower", "getOcr.au3:317", "CHUA-DUNG"),
    "army_camp_total":   (ARMY_CAMP_TOTAL, "coc-camps", "lower", "getOcr.au3:360", "CHUA-DUNG"),
    "builders":     (BUILDERS, BUILDERS_MODEL, "none", "getOcr.au3:222", "CHUA-DUNG"),
    "remain_lab":   (REMAIN_LAB, "coc-RemainLaboratory", "none", "getOcr.au3:596", "CHUA-DUNG"),
    "remain_hero":  (REMAIN_HERO, "coc-remainhero", "dash", "getOcr.au3:685", "CHUA-DUNG"),
    "reload_msg":   (RELOAD_MESSAGE, "coc-reloadmsg", "none", "getOcr.au3:530", "CHUA-DUNG"),
    "maintenance":  (MAINTENANCE_MESSAGE, "coc-maintenance", "none", "getOcr.au3:547", "CHUA-DUNG"),
    "clan_games_points": (CLAN_GAMES_POINTS, "coc-clangames", "none", "getOcr.au3:563", "CHUA-DUNG"),
}


def read_region(ocr, screen, name: str):
    """Đọc một vùng theo tên trong REGIONS.

    ocr    : đối tượng AutoItOcr đã nạp
    screen : numpy BGR của cả khung hình
    name   : khoá trong REGIONS
    Trả về chuỗi đã lọc, hoặc None nếu không có vùng / ảnh.
    """
    spec = REGIONS.get(name)
    if spec is None or screen is None:
        return None
    (x1, y1, x2, y2), model, clean, _src, _status = spec
    if not (0 <= x1 < x2 <= screen.shape[1] and 0 <= y1 < y2 <= screen.shape[0]):
        return None
    text = ocr.read(screen[y1:y2, x1:x2], model, remove_space=True)
    return apply_clean(text, clean)


def read_bb_trophy(ocr, screen):
    """Đọc trophy Builder Base bằng voting 5 lần, đúng getTrophyBuilderBase.

    MyBot đọc 5 lần tại các độ lệch dọc [0, -2, 2, -4, 4], mỗi lần crop 50x18
    tại (anchor_x + 2, anchor_y + offset), rồi chọn kết quả LẶP LẠI >= 2 lần.

    Lý do: các model OCR khác nhau cho giá trị lệch nhau (3527 vs 4527), nên
    voting trên 5 lần đọc cùng model ổn định hơn là bỏ phiếu giữa nhiều model.

    Trả về int, hoặc None nếu không đủ phiếu.
    """
    if ocr is None or screen is None:
        return None
    ax, ay = BB_TROPHY_ANCHOR
    w, h = BB_TROPHY_CROP
    x = ax + BB_TROPHY_X_SHIFT
    sh, sw = screen.shape[:2]

    reads = []
    for off in BB_TROPHY_OFFSETS:
        y = ay + off
        x1, y1, x2, y2 = x, y, x + w, y + h
        if not (0 <= x1 < x2 <= sw and 0 <= y1 < y2 <= sh):
            reads.append("")
            continue
        text = ocr.read(screen[y1:y2, x1:x2], BB_TROPHY_MODEL, remove_space=True)
        digits = clean_digits(text)
        # AutoIt chỉ nhận kết quả dài 1..4 ký tự
        reads.append(digits if 1 <= len(digits) <= 4 else "")

    for candidate in reads:
        if not candidate:
            continue
        if reads.count(candidate) >= 2:
            try:
                return int(candidate)
            except ValueError:
                return None
    return None


# --------------------------------------------------------------------------
# Thợ xây (cả 2 làng + lab)
# --------------------------------------------------------------------------
import re as _re2


def normalize_builder_count(raw: str) -> str:
    """_NormalizeBuilderCount của AutoIt.

    Chuẩn hoá "3/5" -> "3#5", bỏ khoảng trắng. Chỉ chấp nhận dạng "<số>#<số>"
    với free > 0 hoặc free <= total. Trả "" nếu không hợp lệ.
    """
    if not raw:
        return ""
    s = _re2.sub(r"\s+", "", (raw or "").replace("/", "#"))
    m = _re2.fullmatch(r"(\d)#(\d)", s)
    if not m:
        return ""
    free, total = int(m.group(1)), int(m.group(2))
    if total > 0 and free <= total:
        return f"{free}#{total}"
    return ""


def _read_builders_raw(ocr, screen, box, offsets, wide, bb):
    """Vòng lặp đọc thợ xây như getBuilderCount — thử lần lượt các độ lệch dọc.

    Trả về (raw_text, normalized) của lần đọc hợp lệ đầu tiên, hoặc ("","").
    """
    x, y, r, b = box
    w = (45 if wide else 40)
    h = (18 if bb else (24 if wide else 20))
    x2 = min(screen.shape[1], x + w)
    sh = screen.shape[0]

    for off in offsets:
        y1 = y + off
        y2 = min(sh, y1 + h)
        if y1 < 0 or y1 >= y2:
            continue
        crop = screen[y1:y2, x:x2]
        if crop.size == 0:
            continue

        # getBuilders: thử coc-Builders, rồi coc-BBAttackAvail (BB), rồi coc-t-b
        candidates = [BUILDERS_MODEL]
        if bb:
            candidates.append(BUILDERS_MODEL_BB)
        candidates.append(BUILDERS_MODEL_FALLBACK)

        for model in candidates:
            text = ocr.read(crop, model, remove_space=True)
            norm = normalize_builder_count(text)
            if norm:
                return text, norm
    return "", ""


def read_builders(ocr, screen, builder_base=False):
    """Đọc số thợ xây free/total — port getBuilderCount.au3:17.

    builder_base=False: làng chính, offsets [0,-3,3,-6,6], crop 45x24
    builder_base=True : làng phụ,  offsets [0,-1,1],     crop 45x18

    Trả về (free, total) hoặc None nếu không đọc được.
    """
    if ocr is None or screen is None:
        return None
    if builder_base:
        box, offsets, wide, bb = BUILDERS_BB, BUILDERS_OFFSETS_BB, True, True
    else:
        box, offsets, wide, bb = BUILDERS, BUILDERS_OFFSETS_MAIN, True, False

    _raw, norm = _read_builders_raw(ocr, screen, box, offsets, wide, bb)
    if not norm:
        return None
    free, total = norm.split("#")
    return int(free), int(total)


def read_lab_builder(ocr, screen, raw_count=False):
    """Đọc bộ đếm lab — port getLabBuilderCount (getBuilderCount.au3:89).

    Vùng $aLabBuilderDigits (800, 540+60), crop cao 18, offsets [0,-1,1].

    AutoIt trả chuỗi "f#t" và có xử lý đặc biệt:
      - 1/2 đọc nhập nhằng trong Research: nếu total=1 trả nguyên;
        nếu free=0 -> "0#1", free=2 -> "1#1", còn lại đọc slot thật.
      Chỉ nhận dạng ^[0-2]#[12]$ vì lab chỉ có tối đa 2 slot.

    raw_count=True: trả chuỗi gốc "f#t" thay vì giá trị đã diễn giải.
    Trả về (free, total) hoặc None.
    """
    if ocr is None or screen is None:
        return None
    _raw, norm = _read_builders_raw(
        ocr, screen, LAB_BUILDER, BUILDERS_OFFSETS_LAB, True, False)
    if not _re2.fullmatch(r"[0-2]#[12]", norm or ""):
        return None

    free_s, total_s = norm.split("#")
    free, total = int(free_s), int(total_s)
    if raw_count:
        return free, total

    if total != 1:
        # total = 2: 0/2 hoặc 2/2 được quy về dạng 0/1 hoặc 1/1
        if free == 0:
            return 0, 1
        if free == 2:
            return 1, 1
        return free, total
    return free, total


def read_troop_quantity(ocr, screen, x, y, spell=False):
    """Đọc số lượng lính/khí — getBarracksNewTroopQuantity (getOcr.au3:711).

    x, y: góc trên-trái vùng số lượng (thường từ Slot()).
    spell=True dùng crop 22x10 (getBarracksNewSpellQuantity), ngược lại 31x12.
    Trả về int hoặc None.
    """
    if ocr is None or screen is None:
        return None
    w, h = SPELL_QUANTITY_CROP if spell else TROOP_QUANTITY_CROP
    x2, y2 = min(screen.shape[1], x + w), min(screen.shape[0], y + h)
    if x < 0 or y < 0 or x >= x2 or y >= y2:
        return None
    text = ocr.read(screen[y:y2, x:x2], TROOP_QUANTITY_MODEL, remove_space=True)
    # AutoIt: StringReplace(result, "b", "") — bỏ ký tự 'b' do OCR nhầm
    digits = clean_digits((text or "").replace("b", ""))
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def read_capacity(ocr, screen, box, kind="camps"):
    """Đọc sức chứa camp/spell/siege/CC — getArmyCampCap và họ (getOcr.au3:316+).

    kind: 'camps' 55x12 | 'spells' 35x12 | 'siege' 40x16
          'cc_spell' 25x12 | 'cc_siege' 28x16
    Bỏ mọi chữ cái (AutoIt dùng StringRegExpReplace(..., "[a-z]", "")).
    Trả về int hoặc None.
    """
    if ocr is None or screen is None:
        return None
    crops = {
        "camps": CAMPS_CAP_CROP,
        "spells": SPELLS_CAP_CROP,
        "siege": SIEGE_CAP_CROP,
        "cc_spell": CC_SPELL_CAP_CROP,
        "cc_siege": CC_SIEGE_CAP_CROP,
    }
    w, h = crops.get(kind, CAMPS_CAP_CROP)
    x, y = box[0], box[1]
    x2, y2 = min(screen.shape[1], x + w), min(screen.shape[0], y + h)
    if x < 0 or y < 0 or x >= x2 or y >= y2:
        return None
    text = ocr.read(screen[y:y2, x:x2], CAP_MODEL, remove_space=True)
    digits = _re2.sub(r"[a-z]", "", (text or ""))
    digits = clean_digits(digits)
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Attack bar — số lượng và level lính/khí
# --------------------------------------------------------------------------
def find_attackbar_tiles(screen, min_bright=190):
    """Tìm các tile trên attack bar bằng cách quét cột sáng.

    Python đã có vision.get_attack_bar dùng template; hàm này dùng khi cần
    toạ độ thô để đọc số lượng/level. Trả về [(x0, x1), ...] theo thứ tự trái->phải.

    Ngưỡng 190: đo trên ảnh thật, ngưỡng thấp hơn (150) làm dính 2 tile liền
    nhau vì nền tile sáng vừa; 190 tách đúng 4 tile với khoảng trống >=15px.
    """
    import numpy as np
    if screen is None:
        return []
    h = screen.shape[0]
    # attack bar nằm dưới cùng: lấy 110 px cuối
    strip = screen[max(0, h - 110):h, :]
    luma = ((strip[:, :, 2].astype(np.int32) + 2 * strip[:, :, 1].astype(np.int32)
             + strip[:, :, 0].astype(np.int32)) >> 2)
    cols = np.where(luma.max(axis=0) > min_bright)[0]
    if cols.size == 0:
        return []

    tiles, start = [], cols[0]
    prev = cols[0]
    for c in cols[1:]:
        if c - prev > 12:
            tiles.append((int(start), int(prev)))
            start = c
        prev = c
    tiles.append((int(start), int(prev)))
    return [t for t in tiles if t[1] - t[0] >= 20]


def read_attackbar_count(ocr, screen, tile):
    """Đọc "xN" ở góc trên-phải một tile attack bar.

    Toạ độ đo thật trên 860x732: y 642..655, x tính từ mép phải tile.
    Model coc-t-s (đo 3/3 đúng với EDrag/Balloon/spell). Trả về int hoặc None.
    """
    if ocr is None or screen is None:
        return None
    x0, x1 = tile
    y1, y2 = ATTACKBAR_COUNT_Y
    dx0, dx1 = ATTACKBAR_COUNT_DX
    cx0 = max(0, x1 + dx0)
    cx1 = min(screen.shape[1], x1 + dx1)
    y2 = min(screen.shape[0], y2)
    if cx0 >= cx1 or y1 >= y2:
        return None
    raw = ocr.read(screen[y1:y2, cx0:cx1], ATTACKBAR_MODEL_COUNT, remove_space=True)
    digits = clean_digits(raw)
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def read_attackbar_level(ocr, screen, tile):
    """Đọc level ở góc dưới-trái một tile attack bar (y 705..715).

    Model coc-spellslevel. Trả về int hoặc None.
    """
    if ocr is None or screen is None:
        return None
    x0, x1 = tile
    y1, y2 = ATTACKBAR_LEVEL_Y
    dx0, dx1 = ATTACKBAR_LEVEL_DX
    cx0 = max(0, x0 + dx0)
    cx1 = min(screen.shape[1], x0 + dx1)
    y2 = min(screen.shape[0], y2)
    if cx0 >= cx1 or y1 >= y2:
        return None
    raw = ocr.read(screen[y1:y2, cx0:cx1], ATTACKBAR_MODEL_LEVEL, remove_space=True)
    digits = clean_digits(raw)
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def read_attackbar(ocr, screen):
    """Đọc toàn bộ attack bar: [(count, level), ...] cho từng tile.

    Bỏ qua tile không đọc được count. Trả về list rỗng nếu không tìm thấy tile.
    """
    out = []
    for tile in find_attackbar_tiles(screen):
        count = read_attackbar_count(ocr, screen, tile)
        if count is None:
            continue
        level = read_attackbar_level(ocr, screen, tile)
        out.append({'x': tile, 'count': count, 'level': level})
    return out
