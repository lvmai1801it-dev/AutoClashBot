"""Đọc tài nguyên HOME theo phiên, chỉ dùng popup HUD miễn phí."""

import logging
from time import perf_counter

from system.clock import now
from vision.resources import STORAGE_ROWS

log = logging.getLogger("coc.STORAGE")
DISMISS = (516, 18)  # Điểm ngoài HUD xác minh trên MEmu 860×732.


class StorageScan:
    """Đọc HOME một lần mỗi lượt về làng, giữ Max đã xác minh trong Session."""

    def __init__(self, vision, controller, session, farm_targets=None):
        """Dùng dict của Session làm nguồn lưu duy nhất cho current và Max."""
        self.vision, self.controller, self.session = vision, controller, session
        self.builders = {}
        self.farm_targets = farm_targets or {}
        self.left_home()

    def left_home(self):
        """Khi xác minh đã rời làng, chuẩn bị lượt đọc tiếp theo nhưng giữ Max."""
        self.phase = "initial"
        self.todo = []
        self.fresh()

    def invalidate(self):
        """Bỏ cache khi render hoặc làng không còn xác minh được là cùng phiên."""
        self.session.resources.clear()
        self.session.farm_status.clear()
        self.left_home()

    def fresh(self):
        """Lấy mẫu mới khi Resume, không gửi lại thao tác còn chờ."""
        if self.farm_targets and self.phase == "done":
            self.phase = "initial"
        self._reset_probe()
        self.sent = now() if self.phase in ("opening", "closing", "closing_initial") else None

    def _reset_probe(self):
        """Bỏ mẫu và đồng hồ OCR; thời hạn chỉ bắt đầu khi có lượt đọc mới."""
        self.probe = self.ocr_started_at = None
        self.attempts = 0
        self.next_read = 0

    def suspend_ocr(self):
        """Khi frame rời HOME, bỏ lượt đọc dở nhưng giữ popup đang chờ và Max."""
        if self.phase == "initial":
            self._reset_probe()

    def _send(self, phase, point, cancelled):
        """Ghi trạng thái trước khi gửi click guest để không bấm trùng khi Resume."""
        self.phase = phase
        self.fresh()
        self.controller.click(*point, cancelled=cancelled)

    def _log_snapshot(self, frame):
        """Log một lần cho mỗi lượt cập nhật, kể cả trường chưa xác minh."""
        values = self.session.resources
        log.info("[HOME] Resources updated session=%s frame=%d", self.session.id[:8], frame.started_ns)
        for key in STORAGE_ROWS:
            current, maximum = values.get(key), values.get(f"{key}_max")
            actual = "N/A" if current is None else f"{current:,}"
            capacity = "N/A" if maximum is None else f"{maximum:,}"
            percent = f"  {current / maximum:.2%}" if current is not None and maximum and maximum > 0 else ""
            if self.farm_targets:
                target = self.farm_targets.get(key)
                if target is None:
                    status = "DISABLED"
                elif current is None or current < 0 or maximum is None or maximum <= 0:
                    status = "UNKNOWN"
                elif current >= maximum:
                    status = "FULL"
                elif current * 100 >= maximum * target:
                    status = "REACHED"
                else:
                    status = "FARMING"
                self.session.farm_status[key] = status
                percent += f" {status}"
            log.info("%-7s %12s / %12s%s", key.title(), actual, capacity, percent)

    def step(self, frame, cancelled, *, home_verified=False):
        """Tiến một bước trên frame HOME; True chỉ khi đã trả quyền cho Attack."""
        if cancelled():
            return False
        if not home_verified and self.vision.read(frame) != "HOME":
            raise RuntimeError("Cần HOME để đọc sức chứa; không gửi thao tác ngoài làng.")
        if self.phase == "done":
            return True
        popups = self.vision.storage_popups()
        if len(popups) > 1:
            raise RuntimeError("Có nhiều nhãn Max; không xác định được cửa sổ dung lượng.")
        popup = popups[0] if popups else None
        values = self.session.resources

        if self.phase in ("closing", "closing_initial"):
            if not popup:
                self.phase = "initial" if self.phase == "closing_initial" else "ready"
                self.fresh()
            elif now()-self.sent > 4:
                raise RuntimeError("Popup Max chưa đóng; không gửi click tiếp theo.")
            return False

        if self.phase == "initial":
            if popup:
                self._send("closing_initial", DISMISS, cancelled)
                return False
            tick = now()
            if tick < self.next_read:
                return False
            if self.ocr_started_at is None:
                self.ocr_started_at = tick
            self.next_read = tick + .25
            start = perf_counter()
            reading = self.vision.home_resources()
            log.debug("HOME OCR session=%s frame=%d capture_ms=%.3f total_ms=%.3f values=%s",
                      self.session.id[:8], frame.started_ns, frame.duration_ns/1e6,
                      (perf_counter()-start)*1000, reading)
            stable = {k: v if self.probe and v == self.probe.get(k) else None
                      for k,v in reading.items()}
            self.attempts += 1
            self.probe = reading
            visible = sum(v is not None for v in stable.values())
            required_ready = all(stable.get(key) is not None for key in self.farm_targets)
            if visible == len(stable) or (visible and required_ready and self.attempts >= 3):
                first = not values
                values.update(stable)
                if any(v is None for v in stable.values()):
                    log.warning("HOME có tài nguyên chưa xác minh: %s", stable)
                self.vision.resource_evidence(frame.started_ns, stable)
                if first:
                    self.builders = self.vision.builder_status()
                    log.info("Builder/Lab/Pet: %s", self.builders)
                self.todo = [key for key in STORAGE_ROWS if (values.get(f"{key}_max") or 0) <= 0]
                log.debug("HOME Max session=%s pending=%s", self.session.id[:8], self.todo)
                self.phase = "ready"
            elif now()-self.ocr_started_at > 5:
                values.update(stable)
                self.vision.resource_evidence(frame.started_ns, stable)
                if self.farm_targets:
                    self.phase = "done"
                    self._log_snapshot(frame)
                    return True
                raise RuntimeError("HOME chưa xác minh được HUD; không bấm xuyên lớp phủ.")
            return False

        if self.phase == "ready":
            if popup:
                raise RuntimeError("Popup ngoài dự kiến; không bấm sang tài nguyên kế tiếp.")
            if not self.todo:
                self.phase = "done"
                self._log_snapshot(frame)
                return True
            self._send("opening", (833, STORAGE_ROWS[self.todo[0]][0]), cancelled)
            log.info("Mở Max %s session=%s frame=%d", self.todo[0], self.session.id[:8], frame.started_ns)
            return False

        key = self.todo[0]
        if popup and popup != key:
            raise RuntimeError(f"Popup Max {popup} không phải {key}; không gửi tiếp.")
        start = perf_counter()
        value = self.vision.storage_capacity(key) if popup == key else None
        elapsed = (perf_counter()-start)*1000
        expired = now()-self.sent > 4
        if expired or (value is not None and value == self.probe):
            verified = value if value is not None and value == self.probe else None
            values[f"{key}_max"] = verified
            self.todo.pop(0)
            if verified is None:
                log.warning("Max %s chưa xác minh; không dùng số suy đoán.", key)
            else:
                log.debug("Max %s frame=%d ocr_ms=%.3f open_ms=%.3f", key, frame.started_ns,
                          elapsed, (now()-self.sent)*1000)
            if popup == key:
                self.vision.resource_evidence(frame.started_ns, values, key)
                self._send("closing", DISMISS, cancelled)
            else:
                # Không biết click đã đến game hay chưa: bỏ phần Max còn thiếu lượt này.
                self.todo.clear()
                self.phase = "ready"
        else:
            self.probe = value
        return False
