"""Phối hợp chụp và phục hồi renderer cho đúng một thiết bị đã chọn."""
import logging
from time import perf_counter

from device.capture import Capture, EmptyFrameError
from device.window import MinimizedWindow

log = logging.getLogger("coc.CAPTURE")
MAX_EMPTY_FRAMES = 3


class FrameSource:
    """Giữ bộ đệm và hạn phục hồi 4 giây, không phát sinh input."""

    def __init__(self, device, auto_restore=True):
        """Gắn Capture vào Device; chưa thực hiện I/O."""
        self.device = device
        self.capture = Capture()
        self.auto_restore = auto_restore
        self.restore = None
        self.empty = 0

    def prepare(self):
        """Chuẩn bị bộ đệm; nếu đang minimize, để tick đầu phục hồi."""
        try:
            self.capture.prepare(self.device.check().render)
        except MinimizedWindow:
            if not self.auto_restore:
                raise
        self.empty = 0

    def begin_restore(self, main):
        """Lên lịch một lần phục hồi nền, giữ trạng thái phiên của caller."""
        if self.restore:
            return
        if not self.auto_restore:
            raise RuntimeError("MEmu đang thu nhỏ và tự phục hồi đã tắt.")
        foreground = self.device.restore_main(main)
        self.restore = (main, foreground, perf_counter() + 4, False)
        self.capture.close()
        log.info("MEmu minimized: main=0x%X foreground=0x%X; input blocked.", main, foreground)

    def _recover(self):
        """Trả ảnh mới sau khi render, client rect và foreground đều hợp lệ."""
        main, foreground, deadline, lowered = self.restore
        if perf_counter() >= deadline:
            raise RuntimeError("MEmu background restore timed out; no input retry.")
        device = self.device
        try:
            device.windows.background(main, device.instance.pid)
            device.windows.require_visible(main)
            if not lowered:
                device.windows.lower_background(main, device.instance.pid)
                self.restore = (main, foreground, deadline, True)
                return
            window = (device.reacquire(main) if self.capture.hwnd is None else
                      device.windows.validate(device.window, device.instance.pid))
            frame = self.capture.grab(window.render)
        except MinimizedWindow:
            return
        except (OSError, RuntimeError) as error:
            log.debug("Waiting for recovered renderer: %s", error)
            return
        after = device.windows.background(main, device.instance.pid)
        try:
            device.windows.require_visible(main)
        except MinimizedWindow:
            return
        log.info("MEmu background restored: frame=%d time=%d foreground=0x%X→0x%X.",
                 frame.id, frame.started_ns, foreground, after)
        self.restore = None
        return frame

    def grab(self):
        """Trả một frame hợp lệ; bỏ qua ảnh lỗi tạm thời và tick đang phục hồi."""
        if self.restore:
            return self._recover()
        try:
            hwnd = self.device.check().render
            if hwnd != self.capture.hwnd:
                self.empty = 0
            frame = self.capture.grab(hwnd)
        except EmptyFrameError as error:
            self.empty += 1
            if self.empty >= MAX_EMPTY_FRAMES:
                raise RuntimeError(f"{self.empty} frame bất thường liên tiếp: {error}") from None
            log.warning("Frame bất thường (%d/%d), bỏ qua.", self.empty, MAX_EMPTY_FRAMES)
            return
        if self.empty:
            self.empty = 0
            log.info("Đã nhận lại frame hợp lệ.")
        return frame

    def close(self):
        """Nhả bộ đệm và quên phục hồi đang chờ, không đóng MEmu."""
        self.restore = None
        self.empty = 0
        self.capture.close()
