"""Đọc tài nguyên tại làng chính bằng popup HUD, không tìm trận hay mua."""

import logging
from time import perf_counter

from system.clock import now
from vision.screen import STORAGE_ROWS

log = logging.getLogger("coc.STORAGE")
DISMISS = (516, 18)  # Điểm ngoài HUD xác minh trên MEmu 860×732.


class StorageScan:
    """Một chu kỳ đọc số hiện tại và ba popup Max trên các frame mới."""

    def __init__(self, vision, controller):
        """Giữ kết quả và thao tác đang chờ riêng cho phiên hiện tại."""
        self.vision, self.controller = vision, controller
        self.current = self.probe = None
        self.maxima = {}
        self.phase = "initial"
        self.sent = now()

    def fresh(self):
        """Sau Resume, đo lại từ frame mới mà không gửi lại thao tác đang chờ."""
        self.probe = None
        self.sent = now()

    def _send(self, phase, point, cancelled):
        """Đánh dấu chuyển trạng thái trước khi gửi click guest có thể hủy."""
        self.phase = phase
        self.fresh()
        self.controller.click(*point, cancelled=cancelled)

    def step(self, frame, cancelled):
        """Chỉ bấm khi HOME và popup khớp; trả True khi hoàn thành một chu kỳ."""
        if cancelled():
            return False
        if self.vision.read(frame) != "HOME":
            raise RuntimeError("Cần HOME để đọc sức chứa; không gửi thao tác ngoài làng.")
        popups = self.vision.storage_popups()
        if len(popups) > 1:
            raise RuntimeError("Có nhiều nhãn Max; không xác định được cửa sổ dung lượng.")
        popup = popups[0] if popups else None

        if self.phase == "closing":
            if not popup:
                self.phase = "initial" if self.current is None else "ready"
                self.fresh()
            elif now()-self.sent > 4:
                raise RuntimeError("Popup Max chưa đóng; không gửi click tiếp theo.")
            return False

        if self.phase == "initial":
            if popup:
                # Phiên trước có thể đã Stop khi popup vẫn mở.
                self._send("closing", DISMISS, cancelled)
                return False
            start = perf_counter()
            values = self.vision.home_resources()
            log.debug("HOME frame=%d capture_ms=%.3f total_ocr_ms=%.3f values=%s",
                      frame.started_ns, frame.duration_ns/1e6, (perf_counter()-start)*1000, values)
            if all(v is not None for v in values.values()) and values == self.probe:
                self.current = values
                self.vision.resource_evidence(frame.started_ns, values)
                log.info("[HOME] frame=%d current=%s", frame.started_ns, values)
                log.info("Builder/Lab/Pet: %s", self.vision.builder_status())
                self.phase = "ready"
            elif now()-self.sent > 5:
                self.vision.resource_evidence(frame.started_ns, values)
                raise RuntimeError(f"Không đọc ổn định HUD tài nguyên: {values}")
            self.probe = values
            return False

        if self.phase == "ready":
            if popup:
                raise RuntimeError("Popup ngoài dự kiến; không bấm sang tài nguyên kế tiếp.")
            if len(self.maxima) == len(STORAGE_ROWS):
                log.info("[HOME] hoàn tất ba tài nguyên; đã đóng popup Max.")
                return True
            key = tuple(STORAGE_ROWS)[len(self.maxima)]
            self._send("opening", (833, STORAGE_ROWS[key][0]), cancelled)
            return False

        key = tuple(STORAGE_ROWS)[len(self.maxima)]
        if popup and popup != key:
            raise RuntimeError(f"Popup Max {popup} không phải {key}; không gửi tiếp.")
        start = perf_counter()
        value = self.vision.storage_capacity(key) if popup == key else None
        elapsed = (perf_counter()-start)*1000
        if value is not None and value == self.probe:
            self.maxima[key] = value
            self.vision.resource_evidence(frame.started_ns, self.current, key)
            log.info("[HOME] %s %s / %s", key, f"{self.current[key]:,}", f"{value:,}")
            log.debug("Max %s frame=%d ocr_ms=%.3f open_ms=%.3f", key, frame.started_ns,
                      elapsed, (now()-self.sent)*1000)
            self._send("closing", DISMISS, cancelled)
        elif now()-self.sent > 4:
            if popup == key:
                self.vision.resource_evidence(frame.started_ns, self.current, key)
            raise RuntimeError(f"Không đọc được Max {key} từ popup đã xác minh; không suy đoán.")
        else:
            self.probe = value
        return False
