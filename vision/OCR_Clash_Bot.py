"""
Port Python của OCR AutoIt (MyBot) — thuật toán gốc trong lib/OcrSamples.

Nguồn: MyBot.run -> COCBot/functions/Read Text/AutoItOCR.au3

Đặc điểm giữ nguyên bản gốc:
  * Không dùng Tesseract, không dùng template ảnh. Glyph là tập ĐIỂM THƯA
    (x, y, luma) đọc từ file .txt.
  * Chuyển ảnh về một kênh độ sáng: luma = (R + 2G + B) >> 2
  * Bucket hoá luma thành 16 rổ (>> 4) làm spatial hash để tìm nhanh.
  * Chọn ĐIỂM NEO là điểm hiếm nhất trong ảnh (aCost thấp nhất), rồi kiểm
    từng điểm còn lại bằng sai số TUYỆT ĐỐI (không chuẩn hoá).
  * Ưu tiên glyph rộng/cao hơn khi trùng vị trí, rồi mới xét sai số.

Vì sao quan trọng: TM_CCOEFF_NORMED chuẩn hoá mean/variance nên một mảng
màu khớp với mọi vùng tương tự. So sánh luma tuyệt đối với ngưỡng 35 và
sai số trung bình <= 10 thì glyph 8x10 vẫn định vị chính xác duy nhất.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

# Hằng số lấy đúng từ AutoItOCR.au3
TOLERANCE = 35        # sai số tuyệt đối tối đa cho mỗi điểm
ERROR_BUDGET = 10.0   # sai số trung bình tối đa mỗi điểm
BUCKET_SHIFT = 4      # luma >> 4 -> 16 rổ
SPACE_GAP = 4         # khoảng cách X tối thiểu để chèn dấu cách
YELLOW_PROBE_WIDTH = 25  # _IsYellowVillageLoot dò 25 cột đầu (MyBot: 25)
YELLOW_MIN_PIXELS = 12   # >=12 pixel vàng thì coi là loot vàng sự kiện


class Glyph:
    """Một glyph: nhãn + kích thước + tập điểm (dx, dy, luma)."""

    __slots__ = ("label", "width", "height", "dx", "dy", "luma")

    def __init__(self, label: str, width: int, height: int,
                 points: list[tuple[int, int, int]]) -> None:
        """Lưu nhãn, kích thước và mảng tọa độ, độ sáng thưa của một mẫu ký tự."""
        self.label = label
        self.width = width
        self.height = height
        arr = np.asarray(points, dtype=np.int32)
        self.dx = arr[:, 0]
        self.dy = arr[:, 1]
        self.luma = arr[:, 2]

    def __len__(self) -> int:
        """Trả số điểm độ sáng trong mẫu ký tự."""
        return int(self.dx.size)


class OcrProfile:
    """Tập glyph của một model (coc-ms, coc-build, ...)."""

    def __init__(self, name: str, glyphs: list[Glyph]) -> None:
        """Gắn tên profile với các mẫu ký tự đã nạp."""
        self.name = name
        self.glyphs = glyphs

    def __len__(self) -> int:
        """Trả số mẫu ký tự của profile."""
        return len(self.glyphs)


class AutoItOcr:
    """
    Đọc vùng ảnh bằng glyph AutoIt.

    Tham số:
        samples_dir: thư mục chứa các file <model>.txt
                     (mặc định trỏ tới MyBot/lib/OcrSamples nếu tồn tại)
    """

    _LINE = re.compile(r"^([0-9A-Fa-f]+)\|(\d+)\|(\d+)\|(.+)$")

    def __init__(self, samples_dir: str | Path) -> None:
        """Kiểm tra thư mục OCR TXT và tạo cache trống theo profile."""
        self.samples_dir = Path(samples_dir)
        if not self.samples_dir.is_dir():
            raise FileNotFoundError(f"Không thấy thư mục OcrSamples: {samples_dir}")
        self._cache: dict[str, OcrProfile | None] = {}

    # ---------------------------------------------------------------- nạp

    def profile(self, model: str) -> OcrProfile | None:
        """Nạp (có cache) một model; None nếu không có hoặc hỏng."""
        key = model.lower()
        if key in self._cache:
            return self._cache[key]

        loaded = self._load(key)
        self._cache[key] = loaded
        return loaded

    def _load(self, model: str) -> OcrProfile | None:
        # AutoIt kiểm tra tên bằng ^[a-z0-9-]+$
        """Phân tích một file profile TXT; bỏ mẫu lỗi và trả None khi không còn mẫu hợp lệ."""
        if not re.fullmatch(r"[a-z0-9-]+", model):
            return None

        path = self.samples_dir / f"{model}.txt"
        if not path.is_file():
            return None

        glyphs: list[Glyph] = []
        for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue

            m = self._LINE.match(line)
            if not m:
                return None

            hex_label, width, height, points_field = m.groups()
            try:
                # AutoIt: BinaryToString(Binary("0x" & hex), 4) -> giải mã UTF-8 bytes.
                # Ví dụ "30" -> "0", "312d" -> "1-".
                label = bytes.fromhex(hex_label).decode("utf-8", errors="replace")
            except ValueError:
                return None

            points: list[tuple[int, int, int]] = []
            for sample in points_field.split(";"):
                if not sample:
                    continue
                parts = sample.split(",")
                if len(parts) != 3:
                    return None
                points.append((int(parts[0]), int(parts[1]), int(parts[2])))

            if not points:
                continue

            glyphs.append(Glyph(label, int(width), int(height), points))

        return OcrProfile(model, glyphs) if glyphs else None

    # --------------------------------------------------------------- đọc

    def read(self, crop, model: str, remove_space: bool = False) -> str:
        """
        Đọc một vùng ảnh.

        crop: numpy array BGR (OpenCV) hoặc grayscale.
        model: tên profile, ví dụ "coc-ms".
        remove_space: True = xoá mọi dấu cách (như getOcrAndCapture).
        Trả về chuỗi đọc được, hoặc "" nếu không khớp glyph nào.
        """
        profile = self.profile(model)
        if profile is None:
            return ""

        luma = self._to_luma(crop)
        if luma is None or luma.size == 0:
            return ""

        height, width = luma.shape
        # Truy cập phẳng để tra điểm glyph bằng chỉ số tuyến tính như AutoIt.
        flat = luma.ravel()

        # 16 rổ theo luma >> 4, dùng làm spatial hash.
        bins = luma >> BUCKET_SHIFT
        bucket_count = np.bincount(bins.ravel(), minlength=16)

        # aCost[i] = số pixel trong ảnh có luma nằm trong ±35 của i.
        levels = np.arange(256, dtype=np.int32)
        first_bin = np.clip(levels - TOLERANCE, 0, 255) >> BUCKET_SHIFT
        last_bin = np.clip(levels + TOLERANCE, 0, 255) >> BUCKET_SHIFT
        cumulative = np.concatenate(([0], np.cumsum(bucket_count)))
        cost = cumulative[last_bin + 1] - cumulative[first_bin]

        # aBest[iX] = (label, width, height, error) tốt nhất tại cột iX.
        best_label = np.empty(width, dtype=object)
        best_label[:] = ""
        best_w = np.zeros(width, dtype=np.int32)
        best_h = np.zeros(width, dtype=np.int32)
        best_err = np.full(width, np.inf)

        for glyph in profile.glyphs:
            if glyph.width > width or glyph.height > height:
                continue

            # Chọn điểm neo: điểm có cost thấp nhất = luma hiếm nhất trong ảnh.
            anchor_index = int(np.argmin(cost[glyph.luma]))
            anchor_luma = int(glyph.luma[anchor_index])
            anchor_dx = int(glyph.dx[anchor_index])
            anchor_dy = int(glyph.dy[anchor_index])

            # Các pixel ứng viên: luma gần anchor trong ±35.
            lo = max(0, anchor_luma - TOLERANCE)
            hi = min(255, anchor_luma + TOLERANCE)
            candidate_mask = (luma >= lo) & (luma <= hi)
            if not candidate_mask.any():
                continue

            cand_y, cand_x = np.nonzero(candidate_mask)
            # Lọc theo sai số chính xác (bucket chỉ là xấp xỉ).
            keep = np.abs(luma[cand_y, cand_x] - anchor_luma) <= TOLERANCE
            if not keep.any():
                continue
            cand_y = cand_y[keep]
            cand_x = cand_x[keep]

            # Toạ độ góc trên-trái của glyph.
            origin_x = cand_x - anchor_dx
            origin_y = cand_y - anchor_dy

            # Phải nằm trọn trong ảnh.
            inside = (
                (origin_x >= 0)
                & (origin_y >= 0)
                & (origin_x + glyph.width <= width)
                & (origin_y + glyph.height <= height)
            )
            if not inside.any():
                continue

            origin_x = origin_x[inside]
            origin_y = origin_y[inside]

            # Kiểm toàn bộ điểm của glyph bằng sai số tuyệt đối.
            # start = origin_y*width + origin_x ; index = start + dy*width + dx
            base = origin_y * width + origin_x
            diffs = np.abs(
                flat[(base[:, None] + glyph.dy * width + glyph.dx)]
                - glyph.luma
            )

            hard_fail = (diffs > TOLERANCE).any(axis=1)
            error_sum = diffs.sum(axis=1)
            budget_fail = error_sum > len(glyph) * ERROR_BUDGET
            valid = ~(hard_fail | budget_fail)
            if not valid.any():
                continue

            mean_error = error_sum[valid] / len(glyph)
            xs = origin_x[valid]

            # Cập nhật aBest theo đúng luật AutoIt: rộng hơn > cao hơn > sai số nhỏ hơn.
            for x, err in zip(xs, mean_error):
                if best_w[x] > glyph.width:
                    continue
                if best_w[x] == glyph.width and best_h[x] > glyph.height:
                    continue
                if (best_w[x] == glyph.width
                        and best_h[x] == glyph.height
                        and best_err[x] <= err):
                    continue
                best_label[x] = glyph.label
                best_w[x] = glyph.width
                best_h[x] = glyph.height
                best_err[x] = err

        # --------------------------------------------------- ghép kết quả

        positions = np.nonzero(best_w > 0)[0]
        if positions.size == 0:
            return ""

        # Xếp hạng: ưu tiên glyph rộng, rồi cao, rồi sai số nhỏ.
        ranks = [
            (-100000 * int(best_w[x]) - 100 * int(best_h[x]) + float(best_err[x]), int(x))
            for x in positions
        ]
        ranks.sort()

        used = np.zeros(width, dtype=bool)
        text_at = np.empty(width, dtype=object)
        text_at[:] = ""

        for _, x in ranks:
            end = x + int(best_w[x])
            if used[x:end].any():
                continue
            used[x:end] = True
            text_at[x] = best_label[x]

        # Nối theo X, chèn dấu cách khi cách nhau quá SPACE_GAP.
        pieces: list[str] = []
        previous_end = 0
        for x in range(width):
            if text_at[x] == "":
                continue
            if pieces and x - previous_end > SPACE_GAP:
                pieces.append(" ")
            pieces.append(str(text_at[x]))
            previous_end = x + int(best_w[x])

        result = "".join(pieces)

        if remove_space:
            return result.replace(" ", "")

        # AutoIt StringStripWS(..., STRIPLEADING|STRIPTRAILING|STRIPSPACES):
        # gộp nhiều dấu cách thành một, bỏ đầu/cuối.
        return re.sub(r" {2,}", " ", result).strip()

    # ------------------------------------------------------------ tiện ích

    @staticmethod
    def is_yellow_loot(crop) -> bool:
        """Có phải chữ loot màu vàng sự kiện không?

        Tương đương _IsYellowVillageLoot() của MyBot, vốn dò trên 25 cột đầu
        (_OcrNormalizeYellowLoot($hSource, 25)) để không nhầm HUD gold thường
        (vốn cũng màu vàng) là loot vàng sự kiện.
        """
        return normalize_yellow_loot(crop, max_width=YELLOW_PROBE_WIDTH) is not None

    def read_loot(self, crop, model: str) -> str:
        """Đọc số loot, tự chuyển sang chế độ "bake" khi chữ màu vàng.

        Tương đương getOcrAndCapture("coc-v-g"/"coc-v-e"/"coc-v-de"):
        nếu vùng ảnh là loot vàng sự kiện thì chuẩn hoá về xám giữ độ sáng
        rồi đọc bằng bộ số chung "coc-ms"; ngược lại đọc bằng profile riêng.

        Chỉ giữ ký tự số, đúng như StringRegExpReplace(result, "\\D", "").
        """
        text = ""
        if self.is_yellow_loot(crop):
            baked = normalize_yellow_loot(crop)
            if baked is not None:
                text = self.read(baked, "coc-ms", remove_space=True)
        if not text:
            text = self.read(crop, model, remove_space=True)
        return re.sub(r"\D", "", text)

    @staticmethod
    def _to_luma(crop) -> np.ndarray | None:
        """Chuyển ảnh về luma (R + 2G + B) >> 2, đúng công thức AutoIt."""
        if crop is None:
            return None
        arr = np.asarray(crop)
        if arr.size == 0:
            return None

        if arr.ndim == 2:
            return arr.astype(np.int32)

        if arr.ndim != 3 or arr.shape[2] < 3:
            return None

        # OpenCV trả BGR.
        b = arr[:, :, 0].astype(np.int32)
        g = arr[:, :, 1].astype(np.int32)
        r = arr[:, :, 2].astype(np.int32)
        return (r + 2 * g + b) >> 2

    def available(self) -> list[str]:
        """Danh sách model có sẵn."""
        return sorted(p.stem for p in self.samples_dir.glob("*.txt"))


def normalize_yellow_loot(crop, min_pixels: int = 12, max_width: int = 0):
    """Chuẩn hoá chữ loot màu vàng sự kiện về xám, giữ nguyên độ sáng.

    Port nguyên _OcrNormalizeYellowLoot() của MyBot:

        If $r >= 160 And $g >= 140 And Abs($r - $g) <= 55 And $g - $b >= 35 Then
            DllStructSetData(..., 0xFF000000 | ($r<<16) | ($r<<8) | $r, ...)

    Điều kiện trên nhận diện pixel VÀNG (r,g cao và gần nhau, b thấp hơn).
    Pixel khớp được ghi lại thành xám cùng giá trị R, nên glyph giữ độ sáng
    và hình dạng nhưng mất tông màu — đọc được bằng bộ số chung "coc-ms".

    max_width > 0: chỉ xét max_width cột đầu (AutoIt dùng 25 khi dò xem một
    vùng có phải loot vàng hay không). Cần thiết vì chữ gold bình thường cũng
    có màu vàng: xét cả vùng sẽ bake cả HUD gold và làm sai kết quả.

    Trả về ảnh BGR đã bake, hoặc None nếu không đủ pixel vàng (<12).
    """
    if crop is None:
        return None
    arr = np.asarray(crop)
    if arr.ndim != 3 or arr.shape[2] < 3 or arr.size == 0:
        return None

    window = arr
    if max_width > 0 and arr.shape[1] > max_width:
        window = arr[:, :max_width]

    # OpenCV trả BGR; AutoIt đọc ARGB nên R là kênh 2, B là kênh 0.
    b = window[:, :, 0].astype(np.int16)
    g = window[:, :, 1].astype(np.int16)
    r = window[:, :, 2].astype(np.int16)

    yellow_window = (
        (r >= 160)
        & (g >= 140)
        & (np.abs(r - g) <= 55)
        & ((g - b) >= 35)
    )
    if int(yellow_window.sum()) < min_pixels:
        return None

    # Đủ vàng trong cửa sổ dò -> bake toàn ảnh bằng đúng điều kiện đó.
    b = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    r = arr[:, :, 2].astype(np.int16)
    yellow = (
        (r >= 160)
        & (g >= 140)
        & (np.abs(r - g) <= 55)
        & ((g - b) >= 35)
    )
    if int(yellow.sum()) < min_pixels:
        return None

    out = arr.copy()
    grey = r.astype(np.uint8)
    out[yellow] = np.stack([grey[yellow], grey[yellow], grey[yellow]], axis=-1)
    return out


def default_samples_dir() -> Path:
    """Trả thư mục assets/OcrSamples của dự án, không dò hay ghi dữ liệu người dùng."""
    return Path(__file__).resolve().parents[1] / "assets" / "OcrSamples"
