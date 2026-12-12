"""Primitive Win32 cho Render HWND đã được Device xác minh, không gửi lại."""
import ctypes as ct
from ctypes import wintypes as w
from time import perf_counter

from device.window import GAME_SIZE
from system.clock import sleep

DOWN, UP, MOVE = 0x0201, 0x0202, 0x0200
CLICK_MS = 40
MAX_HOLD_MS = 10_000
MESSAGE_TIMEOUT_MS = 70

def _point(x, y):
    width, height = GAME_SIZE
    if type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height):
        raise ValueError("Tọa độ phải là số nguyên trong vùng 860x732.")
    return x, y

class InputController:
    def __init__(self, device, is_running, *, clock=perf_counter, wait=sleep):
        self._device, self._is_running = device, is_running
        self._clock, self._wait = clock, wait
        self._send = ct.WinDLL("user32", use_last_error=True).SendMessageTimeoutW
        self._send.restype = ct.c_ssize_t  # LRESULT
        self._send.argtypes = (w.HWND, w.UINT, ct.c_size_t, ct.c_ssize_t,
                               w.UINT, w.UINT, ct.POINTER(ct.c_size_t))

    def _dispatch(self, hwnd, message, position):
        x, y = position  # Input HWND == Render HWND; LPARAM chứa tọa độ client.
        result = ct.c_size_t()
        ct.set_last_error(0)
        if self._send(hwnd, message, int(message != UP), (y << 16) | x,
                      0x0023, MESSAGE_TIMEOUT_MS, ct.byref(result)):
            return  # LRESULT của cửa sổ có thể bằng 0 dù API đã gửi.
        error = ct.get_last_error()
        if error == 1460:
            raise TimeoutError(f"Windows message 0x{message:04X} quá hạn; chưa rõ thao tác đã nhận.")
        if error:
            raise ct.WinError(error)
        raise RuntimeError(f"Không rõ kết quả gửi Windows message 0x{message:04X}.")

    def _guard(self, cancelled):
        if not self._is_running() or (cancelled is not None and (cancelled() or not self._is_running())):
            raise InterruptedError("Input bị hủy hoặc Core không RUNNING.")

    def _wait_until(self, until, cancelled):
        while True:
            self._guard(cancelled)
            remaining = until - self._clock()
            if remaining <= 0:
                return
            self._wait(min(remaining, .02))

    def _same_target(self, instance, window, *, cleanup=False):
        current = self._device.instance
        active_window = self._device.window
        if (current is not instance and not (cleanup and current is None)
                or active_window is not None and (active_window.main, active_window.render)
                != (window.main, window.render)):
            raise RuntimeError("Input target đã đổi trong lúc thao tác.")
        # Không gọi Device.check/rediscover giữa DOWN và UP, kể cả khi hủy.
        self._device.windows.validate(window, instance.pid)

    def _gesture(self, start, end, duration_ms, cancelled):
        if type(duration_ms) is not int or not 1 <= duration_ms <= MAX_HOLD_MS:
            raise ValueError(f"Thời lượng phải là số nguyên 1–{MAX_HOLD_MS} ms.")
        self._guard(cancelled)
        if self._device.instance is None or self._device.window is None:
            raise RuntimeError("Device chưa sẵn sàng cho Input.")
        window = self._device.check()
        instance = self._device.instance
        if (not window.render or instance.pid <= 0 or window.render_size != GAME_SIZE
                or window.render_title != "RenderWindowWindow"):
            raise RuntimeError("Input target không phải RenderWindowWindow 860x732 đã xác minh.")
        self._guard(cancelled)
        hwnd = window.render
        last = start
        try:
            self._dispatch(hwnd, DOWN, start)
            began = self._clock()
            if start != end:
                steps = max(1, duration_ms // 30)
                for i in range(1, steps + 1):
                    self._wait_until(began + duration_ms * i / steps / 1000, cancelled)
                    self._same_target(instance, window)
                    last = tuple(a + round((b - a) * i / steps) for a, b in zip(start, end))
                    self._dispatch(hwnd, MOVE, last)
            else:
                self._wait_until(began + duration_ms / 1000, cancelled)
            self._same_target(instance, window)
        except BaseException as error:
            # DOWN có thể đã được nhận ngay cả khi timeout. Chỉ thả trên đích cũ.
            try:
                self._same_target(instance, window, cleanup=True)
                self._dispatch(hwnd, UP, last)
            except BaseException as release_error:
                error.add_note(f"Không thể thả an toàn trên Input HWND cũ: {release_error}")
            raise
        # Nếu chính UP báo timeout, không gửi UP lần nữa.
        self._dispatch(hwnd, UP, last)
        return True

    def click(self, x, y, *, cancelled=None):
        return self.long_press(x, y, CLICK_MS, cancelled=cancelled)

    def long_press(self, x, y, duration_ms, *, cancelled=None):
        point = _point(x, y)
        return self._gesture(point, point, duration_ms, cancelled)

    def swipe(self, x1, y1, x2, y2, duration_ms, *, cancelled=None):
        return self._gesture(_point(x1, y1), _point(x2, y2), duration_ms, cancelled)
