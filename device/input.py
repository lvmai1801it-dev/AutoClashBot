"""Gửi thao tác đến MEmu đã xác minh; đường chạy hiện tại dùng MEMUC guest input."""
from contextlib import nullcontext
import ctypes as ct
from ctypes import wintypes as w
import logging
import re
import subprocess
from tempfile import TemporaryFile
from time import perf_counter

from device.window import GAME_SIZE
from system.clock import sleep

log = logging.getLogger("coc.INPUT")

DOWN, UP, MOVE = 0x0201, 0x0202, 0x0200
CLICK_MS = 40
MAX_HOLD_MS = 10_000
MESSAGE_TIMEOUT_MS = 70

def _point(x, y):
    """Kiểm tra tọa độ nguyên nằm trong vùng client game 860×732."""
    width, height = GAME_SIZE
    if type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height):
        raise ValueError("Tọa độ phải là số nguyên trong vùng 860x732.")
    return x, y

class InputController:
    """Đường nhập Win32 cũ qua thông điệp cửa sổ, không dùng cho lệnh chạy hiện tại."""
    def __init__(self, device, is_running, *, clock=perf_counter, wait=sleep):
        """Gắn Device và hàm kiểm tra chạy; khai báo SendMessageTimeoutW cho đường Win32."""
        self._device, self._is_running = device, is_running
        self._clock, self._wait = clock, wait
        self._send = ct.WinDLL("user32", use_last_error=True).SendMessageTimeoutW
        self._send.restype = ct.c_ssize_t  # LRESULT
        self._send.argtypes = (w.HWND, w.UINT, ct.c_size_t, ct.c_ssize_t,
                               w.UINT, w.UINT, ct.POINTER(ct.c_size_t))

    def _dispatch(self, hwnd, message, position):
        """Gửi một thông điệp với tọa độ client; báo lỗi nếu việc nhận thông điệp chưa rõ."""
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
        """Ngắt thao tác khi Core không còn chạy hoặc có yêu cầu hủy."""
        if not self._is_running() or (cancelled is not None and (cancelled() or not self._is_running())):
            raise InterruptedError("Input bị hủy hoặc Core không RUNNING.")

    def _wait_until(self, until, cancelled):
        """Chờ đến mốc đồng hồ trong các khoảng ngắn để vẫn nhận yêu cầu hủy."""
        while True:
            self._guard(cancelled)
            remaining = until - self._clock()
            if remaining <= 0:
                return
            self._wait(min(remaining, .02))

    def _same_target(self, instance, window, *, cleanup=False):
        """Xác minh lại chính HWND ban đầu; không tìm đích mới giữa nhấn và nhả."""
        current = self._device.instance
        active_window = self._device.window
        if (current is not instance and not (cleanup and current is None)
                or active_window is not None and (active_window.main, active_window.render)
                != (window.main, window.render)):
            raise RuntimeError("Input target đã đổi trong lúc thao tác.")
        # Không gọi Device.check/rediscover giữa DOWN và UP, kể cả khi hủy.
        self._device.windows.validate(window, instance.pid)

    def _gesture(self, start, end, duration_ms, cancelled):
        """Gửi chuỗi nhấn, di chuyển, nhả; khi lỗi chỉ cố nhả trên đích đã xác minh cũ."""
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
        """Bấm ngắn tại một tọa độ client bằng đường Win32 cũ."""
        return self.long_press(x, y, CLICK_MS, cancelled=cancelled)

    def long_press(self, x, y, duration_ms, *, cancelled=None):
        """Giữ tại một tọa độ client trong thời lượng đã kiểm tra."""
        point = _point(x, y)
        return self._gesture(point, point, duration_ms, cancelled)

    def swipe(self, x1, y1, x2, y2, duration_ms, *, cancelled=None):
        """Kéo từ điểm đầu đến điểm cuối bằng đường Win32 cũ, có thể hủy."""
        return self._gesture(_point(x1, y1), _point(x2, y2), duration_ms, cancelled)


class _GuiThreadInfo(ct.Structure):
    """Cấu trúc Win32 dùng đọc trạng thái giữ chuột của luồng dựng hình."""
    _fields_ = [("cbSize", w.DWORD), ("flags", w.DWORD)] + [
        (name, w.HWND) for name in ("active", "focus", "capture", "menu", "move", "caret")
    ] + [("caret_rect", w.RECT)]


class GuestInput:
    """Gửi lệnh chạm trong Android qua MEMUC, không gửi thông điệp chuột Windows."""

    def __init__(self, device, is_running):
        """Gắn Device, tạo bộ nhớ liên kết thiết bị cảm ứng và đếm lệnh MEMUC."""
        self._device, self._is_running = device, is_running
        self._touch_binding = self._touch = None
        self.memuc_calls = 0
        user32 = ct.WinDLL("user32", use_last_error=True)
        self._thread = user32.GetWindowThreadProcessId
        self._thread.argtypes = (w.HWND, ct.POINTER(w.DWORD))
        self._thread.restype = w.DWORD
        self._info = user32.GetGUIThreadInfo
        self._info.argtypes = (w.DWORD, ct.POINTER(_GuiThreadInfo))
        self._info.restype = w.BOOL

    def _check_capture(self, hwnd):
        """Từ chối thao tác nếu Render HWND đang giữ chuột hoặc không thể xác minh."""
        tid = self._thread(hwnd, None)
        info = _GuiThreadInfo(cbSize=ct.sizeof(_GuiThreadInfo))
        if not tid or not self._info(tid, ct.byref(info)):
            raise RuntimeError("Cannot verify MEmu mouse capture.")
        if info.capture:
            raise RuntimeError("Mouse capture observed; no input retry.")

    def click(self, x, y, *, cancelled=None):
        """Gửi một lần chạm guest tại tọa độ đã kiểm tra; không gửi lại khi không rõ kết quả."""
        x, y = _point(x, y)
        self._guest(f"input tap {x} {y}", cancelled)
        return True

    def click_batch(self, points, gap_ms=40, *, cancelled=None):
        """Gửi nhiều tap trong một lệnh MEMUC, giới hạn 16 tap và kiểm tra hủy khi đang chạy."""
        points = [_point(x, y) for x, y in points]
        if not points:
            return True
        if len(points) > 16:
            raise ValueError("Batch tap tối đa 16 điểm để giữ stop latency hữu hạn.")
        if type(gap_ms) is not int or not 0 <= gap_ms <= 100:
            raise ValueError("Khoảng cách tap phải là số nguyên 0–100 ms.")
        parts = []
        for index, (x, y) in enumerate(points):
            if index and gap_ms:
                parts.append(f"sleep {gap_ms / 1000:.3f}")
            parts.append(f"input tap {x} {y}")
        timeout = max(4., 2. + len(points) * (.45 + gap_ms / 1000))
        self._guest(" && ".join(parts), cancelled, timeout=timeout, drain=True)
        return True

    def zoom_out(self, *, cancelled=None):
        """Thu nhỏ bản đồ bằng chụm hai điểm; dò lại thiết bị nếu instance hoặc HWND thay đổi."""
        current = self._device.check()
        instance = self._device.instance
        if (self._touch_binding is None or self._touch_binding[0] is not instance
                or self._touch_binding[1] != current.render):
            self._touch = _touchscreen(self._guest("getevent -pl", cancelled, output=True))
            self._touch_binding = instance, current.render
        try:
            self._guest(_pinch(*self._touch), cancelled)
        except (OSError, RuntimeError):
            self._touch_binding = None
            raise

    def _guest(self, command, cancelled, *, output=False, timeout=4., drain=False):
        """Chạy lệnh MEMUC cho đúng instance đã ghim; kiểm tra hủy, chuột và giới hạn thời gian."""
        device = self._device

        def guard():
            """Ngắt lệnh khi Core dừng hoặc người dùng hủy, dù guest có thể đã nhận lệnh."""
            if not self._is_running() or (cancelled and (cancelled() or not self._is_running())):
                raise InterruptedError("Guest input cancelled; delivery may already have happened.")

        guard()
        if device.index is None or device.instance is None or device.window is None:
            raise RuntimeError("Guest input requires explicit AUTOCLASH_MEMU_INDEX and a ready Device.")
        instance, window = device.instance, device.window
        current = device.check()
        if (device.instance is not instance or current.render != window.render
                or instance.index != device.index or instance.pid <= 0
                or not current.render or current.render_size != GAME_SIZE
                or current.render_title != "RenderWindowWindow"):
            raise RuntimeError("Guest input requires the pinned 860x732 render.")
        self._check_capture(current.render)
        guard()
        deadline = perf_counter() + timeout
        self.memuc_calls += 1
        with (TemporaryFile() if output else nullcontext()) as result, subprocess.Popen(
            [str(device.memuc), "execcmd", "-i", str(instance.index), command],
            cwd=device.memuc.parent, creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL, stdout=result if output else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as child:
            cancel = None
            try:
                while True:
                    if cancel is None:
                        try:
                            guard()
                        except (InterruptedError, KeyboardInterrupt) as error:
                            if not drain:
                                raise
                            # Killing MEMUC does not cancel an Android shell already running.
                            # Acknowledge Pause/Stop only after the bounded batch returns.
                            cancel = error
                            log.info("Waiting for the active MEMUC batch before stopping.")
                    device.windows.require_visible(current.main)
                    self._check_capture(current.render)
                    status = child.poll()
                    if status is not None:
                        if status:
                            raise RuntimeError(f"MEMUC guest command exited {status}; no retry.")
                        if cancel is not None:
                            log.info("Active MEMUC batch finished; no next batch sent.")
                            raise cancel
                        if output:
                            result.seek(0)
                            return result.read().decode(errors="replace")
                        return None
                    if perf_counter() >= deadline:
                        raise TimeoutError("MEMUC guest command timed out; delivery uncertain; no retry.")
                    sleep(.02)
            finally:
                if child.poll() is None:
                    child.kill()


def _touchscreen(listing):
    """Chọn đúng một thiết bị đa chạm từ getevent; trả đường dẫn và giới hạn hai trục."""
    matches = []
    for path, block in re.findall(
        r"^add device \d+: (/dev/input/event\d+)\r?\n(.*?)(?=^add device |\Z)",
        listing, re.M | re.S,
    ):
        axes = [re.search(rf"\b{axis}\s*:[^\n]*\bmin 0, max (\d+)", block)
                for axis in ("ABS_MT_SLOT","ABS_MT_POSITION_X","ABS_MT_POSITION_Y")]
        if all(axes) and "ABS_MT_TRACKING_ID" in block and "BTN_TOOL_FINGER" in block:
            slots, x, y = (int(a[1]) for a in axes)
            if slots >= 1 and x >= 300 and y >= 300:
                matches.append((path,x,y))
    if len(matches) != 1:
        raise RuntimeError("Cannot identify one MEmu multi-touch device.")
    return matches[0]


def _pinch(path, max_x, max_y, *, inward=True):
    # RektBot's symmetric two-contact evdev pinch; one guest command, no desktop input.
    """Tạo chuỗi sự kiện chụm hai điểm trong guest và nhả cả hai điểm khi thoát lệnh."""
    width,height = GAME_SIZE
    cx,cy = width//2,height//2
    start,end = (310,17) if inward else (45,305)
    def ev(*values):
        """Tạo một lệnh sendevent cho thiết bị cảm ứng đã xác định."""
        return "sendevent " + path + " " + " ".join(map(str,values))
    release = [ev(3,47,0),ev(3,57,-1),ev(3,47,1),ev(3,57,-1),ev(1,325,0),ev(0,0,0)]
    # Release both contacts even if a sendevent fails or the shell exits early.
    cmds = ["set -e", "trap 'set +e; " + "; ".join(release) + "' EXIT", ev(1,325,1)]
    for i in range(13):
        r = start + (end-start)*i/12
        for slot,x in enumerate((cx-r,cx+r)):
            cmds.append(ev(3,47,slot))
            if not i:
                cmds.extend((ev(3,57,201+slot),ev(3,54,round(cy*max_y/height)),
                             ev(3,48,5),ev(3,58,8)))
            cmds.append(ev(3,53,round(x*max_x/width)))
        cmds.extend((ev(0,0,0),"sleep 0.02"))
    return "; ".join(cmds)
