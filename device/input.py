"""Gửi thao tác đến MEmu đã xác minh bằng sự kiện cảm ứng evdev qua MEMUC guest."""
from contextlib import nullcontext
import ctypes as ct
from ctypes import wintypes as w
import logging
import re
import struct
import subprocess
from tempfile import TemporaryFile
from time import perf_counter

from device.window import GAME_SIZE
from system.clock import sleep

log = logging.getLogger("coc.INPUT")
TAP_HOLD = .02
MAX_BATCH = 16
ABS_MT_SLOT, ABS_MT_TOUCH_MAJOR, ABS_MT_POSITION_X, ABS_MT_POSITION_Y = 0x2F, 0x30, 0x35, 0x36
ABS_MT_TRACKING_ID, ABS_MT_PRESSURE = 0x39, 0x3A
EV_SYN, EV_KEY, SYN_REPORT, BTN_TOOL_FINGER = 0x00, 0x01, 0x00, 0x145


def _point(x, y):
    """Kiểm tra tọa độ nguyên nằm trong vùng client game 860×732."""
    width, height = GAME_SIZE
    if type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height):
        raise ValueError("Tọa độ phải là số nguyên trong vùng 860x732.")
    return x, y


def _pack(events, fmt):
    """Mã hóa các sự kiện evdev thành khối input_event native của guest."""
    return b"".join(struct.pack(fmt, 0, 0, kind, code, value) for kind, code, value in events)


def _tap_pair(x, y, max_x, max_y, fmt, tracking_id):
    """Tạo cặp sự kiện chạm xuống/nhả giống chuỗi _pinch đã xác minh trên MEmu."""
    sx = round(x * max_x / GAME_SIZE[0])
    sy = round(y * max_y / GAME_SIZE[1])
    down = _pack(((3, ABS_MT_SLOT, 0), (3, ABS_MT_TRACKING_ID, tracking_id),
                  (3, ABS_MT_POSITION_Y, sy), (3, ABS_MT_TOUCH_MAJOR, 5),
                  (3, ABS_MT_PRESSURE, 8), (3, ABS_MT_POSITION_X, sx),
                  (EV_KEY, BTN_TOOL_FINGER, 1), (EV_SYN, SYN_REPORT, 0)), fmt)
    up = _pack(((3, ABS_MT_SLOT, 0), (3, ABS_MT_TRACKING_ID, -1),
                (EV_KEY, BTN_TOOL_FINGER, 0), (EV_SYN, SYN_REPORT, 0)), fmt)
    return down, up


def _escape(data):
    """Đổi byte thành chuỗi escape octal cho printf của shell Android."""
    return "".join("\\%03o" % byte for byte in data)


def _tap_command(path, max_x, max_y, fmt, points, gap_ms):
    """Dựng một lệnh guest mở thiết bị một lần, ghi từng tap và luôn nhả cảm ứng khi thoát."""
    pairs = [_tap_pair(x, y, max_x, max_y, fmt, 201 + index % 100)
             for index, (x, y) in enumerate(points)]
    release = pairs[-1][1] if pairs else _tap_pair(0, 0, max_x, max_y, fmt, 201)[1]
    lines = ["set -e", f"exec 3>{path}",
             f"trap 'set +e; printf \"{_escape(release)}\" >&3 2>/dev/null' EXIT"]
    for index, (down, up) in enumerate(pairs):
        lines.append(f"printf '{_escape(down)}' >&3")
        lines.append(f"sleep {TAP_HOLD:.3f}")
        lines.append(f"printf '{_escape(up)}' >&3")
        if gap_ms and index < len(pairs) - 1:
            lines.append(f"sleep {gap_ms / 1000:.3f}")
    lines.extend(("trap - EXIT", "exec 3>&-", "echo ok"))
    return "; ".join(lines)


class _GuiThreadInfo(ct.Structure):
    """Cấu trúc Win32 dùng đọc trạng thái giữ chuột của luồng dựng hình."""
    _fields_ = [("cbSize", w.DWORD), ("flags", w.DWORD)] + [
        (name, w.HWND) for name in ("active", "focus", "capture", "menu", "move", "caret")
    ] + [("caret_rect", w.RECT)]


class GuestInput:
    """Gửi lệnh chạm trong Android qua MEMUC, không gửi thông điệp chuột Windows."""

    def __init__(self, device, is_running):
        """Gắn Device, dò thiết bị cảm ứng theo phiên bản render và đếm lệnh MEMUC."""
        self._device, self._is_running = device, is_running
        self._touch_binding = None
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
        self._run_taps([(x, y)], 0, cancelled, timeout=4.)
        return True

    def click_batch(self, points, gap_ms=40, *, cancelled=None):
        """Gửi nhiều tap trong một lệnh MEMUC bằng evdev; giới hạn 16 tap và hủy có kiểm soát."""
        points = [_point(x, y) for x, y in points]
        if not points:
            return True
        if len(points) > MAX_BATCH:
            raise ValueError("Batch tap tối đa 16 điểm để giữ stop latency hữu hạn.")
        if type(gap_ms) is not int or not 0 <= gap_ms <= 100:
            raise ValueError("Khoảng cách tap phải là số nguyên 0–100 ms.")
        timeout = max(3., 2. + len(points) * (.12 + gap_ms / 1000))
        self._run_taps(points, gap_ms, cancelled, timeout)
        return True

    def _touch_device(self, cancelled=None):
        """Dò thiết bị cảm ứng đa chạm và định dạng input_event của guest theo render đã ghim."""
        device = self._device
        current = device.check()
        instance = device.instance
        cached = self._touch_binding
        if cached and cached[0] is instance and cached[1] == current.render:
            return cached[2:]
        listing = self._guest("uname -m; getevent -pl", cancelled, output=True, timeout=6.)
        current = device.check()
        instance = device.instance
        path, max_x, max_y = _touchscreen(listing)
        arch = listing.splitlines()[0].strip() if listing else ""
        fmt = "<qqHHi" if arch in ("x86_64", "aarch64") else "<iiHHi"
        self._touch_binding = instance, current.render, path, max_x, max_y, fmt
        return path, max_x, max_y, fmt

    def _run_taps(self, points, gap_ms, cancelled, timeout):
        """Thực thi chuỗi tap trong một lệnh guest; lỗi thiết bị sẽ buộc dò lại lần sau."""
        path, max_x, max_y, fmt = self._touch_device(cancelled)
        command = _tap_command(path, max_x, max_y, fmt, points, gap_ms)
        try:
            self._guest(command, cancelled, timeout=timeout, drain=True)
        except (OSError, RuntimeError) as error:
            if not isinstance(error, InterruptedError):
                self._touch_binding = None
            raise

    def zoom_out(self, *, cancelled=None):
        """Thu nhỏ bản đồ bằng chụm hai điểm; dò lại thiết bị nếu instance hoặc HWND thay đổi."""
        try:
            path, max_x, max_y, _ = self._touch_device(cancelled)
            self._guest(_pinch(path, max_x, max_y), cancelled)
        except (OSError, RuntimeError) as error:
            if not isinstance(error, InterruptedError):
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
                            cancel.completed = True
                            log.info("Active MEMUC batch finished; no next batch sent.")
                            raise cancel
                        if output:
                            result.seek(0)
                            return result.read().decode(errors="replace")
                        return None
                    if perf_counter() >= deadline:
                        error = TimeoutError("MEMUC guest command timed out; delivery uncertain; no retry.")
                        error.started = True
                        raise error
                    sleep(.01)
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
                for axis in ("ABS_MT_SLOT", "ABS_MT_POSITION_X", "ABS_MT_POSITION_Y")]
        if all(axes) and "ABS_MT_TRACKING_ID" in block and "BTN_TOOL_FINGER" in block:
            slots, x, y = (int(a[1]) for a in axes)
            if slots >= 1 and x >= 300 and y >= 300:
                matches.append((path, x, y))
    if len(matches) != 1:
        raise RuntimeError("Cannot identify one MEmu multi-touch device.")
    return matches[0]


def _pinch(path, max_x, max_y, *, inward=True):
    # RektBot's symmetric two-contact evdev pinch; one guest command, no desktop input.
    """Tạo chuỗi sự kiện chụm hai điểm trong guest và nhả cả hai điểm khi thoát lệnh."""
    width, height = GAME_SIZE
    cx, cy = width // 2, height // 2
    start, end = (310, 17) if inward else (45, 305)

    def ev(*values):
        """Tạo một lệnh sendevent cho thiết bị cảm ứng đã xác định."""
        return "sendevent " + path + " " + " ".join(map(str, values))

    release = [ev(3, 47, 0), ev(3, 57, -1), ev(3, 47, 1), ev(3, 57, -1), ev(1, 325, 0), ev(0, 0, 0)]
    # Release both contacts even if a sendevent fails or the shell exits early.
    cmds = ["set -e", "trap 'set +e; " + "; ".join(release) + "' EXIT", ev(1, 325, 1)]
    for i in range(13):
        r = start + (end - start) * i / 12
        for slot, x in enumerate((cx - r, cx + r)):
            cmds.append(ev(3, 47, slot))
            if not i:
                cmds.extend((ev(3, 57, 201 + slot), ev(3, 54, round(cy * max_y / height)),
                             ev(3, 48, 5), ev(3, 58, 8)))
            cmds.append(ev(3, 53, round(x * max_x / width)))
        cmds.extend((ev(0, 0, 0), "sleep 0.02"))
    return "; ".join(cmds)
