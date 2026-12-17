"""Chụp client MEmu đã xác minh bằng BitBlt; ảnh BGRX top-down trong RAM."""
import ctypes as ct
import logging
import struct
from ctypes import wintypes as w
from dataclasses import dataclass
from time import perf_counter_ns

from device.window import GAME_SIZE

log = logging.getLogger("coc.CAPTURE")
WIDTH, HEIGHT = GAME_SIZE
STRIDE = WIDTH * 4
SIZE = STRIDE * HEIGHT
BAD_OBJECT = ct.c_void_p(-1).value

@dataclass(frozen=True)
class Frame:
    """Ảnh BGRX bất biến, kèm HWND nguồn, thứ tự và thời điểm chụp trong cùng Capture."""
    id: int
    started_ns: int
    finished_ns: int
    hwnd: int
    pixels: bytes
    width: int = WIDTH
    height: int = HEIGHT
    stride: int = STRIDE

    @property
    def duration_ns(self) -> int:
        """Trả thời gian chụp tính bằng nano giây từ đồng hồ hiệu năng."""
        return self.finished_ns - self.started_ns

class EmptyFrameError(RuntimeError):
    """BitBlt thành công nhưng các pixel có cùng màu BGR."""

class Capture:
    """Quản lý bộ đệm GDI tái sử dụng để chụp Render HWND do Device xác minh."""
    def __init__(self):
        """Khai báo các lời gọi Win32/GDI và tạo đối tượng chưa giữ bộ đệm ảnh."""
        self._user = ct.WinDLL("user32", use_last_error=True)
        self._gdi = ct.WinDLL("gdi32", use_last_error=True)
        handle = w.HANDLE
        for dll, name, result, args in (
            (self._user, "GetDC", handle, (w.HWND,)),
            (self._user, "ReleaseDC", ct.c_int, (w.HWND, handle)),
            (self._gdi, "CreateCompatibleDC", handle, (handle,)),
            (self._gdi, "DeleteDC", w.BOOL, (handle,)),
            (self._gdi, "CreateDIBSection", handle,
             (handle, ct.c_void_p, w.UINT, ct.POINTER(ct.c_void_p), handle, w.DWORD)),
            (self._gdi, "SelectObject", handle, (handle, handle)),
            (self._gdi, "DeleteObject", w.BOOL, (handle,)),
            (self._gdi, "BitBlt", w.BOOL,
             (handle, ct.c_int, ct.c_int, ct.c_int, ct.c_int, handle, ct.c_int, ct.c_int, w.DWORD)),
            (self._gdi, "GdiFlush", w.BOOL, ()),
        ):
            api = getattr(dll, name)
            api.restype, api.argtypes = result, args
        self._id = 0
        self._hwnd = self._dc = self._bitmap = self._old = None
        self._bits = ct.c_void_p()

    @property
    def hwnd(self) -> int | None:
        """Trả HWND đang gắn với bộ đệm hiện có, hoặc None khi chưa chuẩn bị."""
        return self._hwnd

    def prepare(self, hwnd: int) -> None:
        """Giữ bộ đệm nếu HWND không đổi; nếu đổi thì cấp lại bộ đệm BGRX 860×732."""
        if hwnd and hwnd == self._hwnd:
            return
        self.close()
        if not hwnd:
            raise RuntimeError("Không có Render HWND đã xác minh để chụp.")
        try:
            self._dc = self._gdi.CreateCompatibleDC(None)
            if not self._dc:
                raise RuntimeError("Không tạo được memory DC để chụp.")
            info = struct.pack("<IiiHHIIiiII", 40, WIDTH, -HEIGHT, 1, 32, 0, 0, 0, 0, 0, 0)
            self._bitmap = self._gdi.CreateDIBSection(
                self._dc, info, 0, ct.byref(self._bits), None, 0,
            )
            if not self._bitmap or not self._bits.value:
                raise RuntimeError("Không tạo được DIB section BGRX.")
            old = self._gdi.SelectObject(self._dc, self._bitmap)
            if not old or old == BAD_OBJECT:
                raise RuntimeError("Không chọn được bitmap vào memory DC.")
            self._old = old
            self._hwnd = hwnd
            log.info("Capture sẵn sàng: BitBlt 0x%X, %dx%d BGRX.", hwnd, WIDTH, HEIGHT)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """Nhả bitmap và memory DC đang giữ; gọi lại được và không đóng cửa sổ MEmu."""
        dc, bitmap, old = self._dc, self._bitmap, self._old
        self._hwnd = self._dc = self._bitmap = self._old = None
        self._bits = ct.c_void_p()
        restored = True
        if dc and old:
            result = self._gdi.SelectObject(dc, old)
            restored = bool(result and result != BAD_OBJECT)
        released = not dc or bool(self._gdi.DeleteDC(dc))
        if not released:
            log.error("Không giải phóng được memory DC.")
        if bitmap and (not (restored or released) or not self._gdi.DeleteObject(bitmap)):
            log.error("Không giải phóng được bitmap GDI.")

    def grab(self, hwnd: int) -> Frame:
        """Chụp ảnh riêng của khung hiện tại; từ chối ảnh trống, đồng màu hoặc lỗi GDI."""
        started = perf_counter_ns()
        try:
            self.prepare(hwnd)
            if not self._dc or not self._bitmap or not self._bits.value or not self._old:
                raise RuntimeError("Tài nguyên chụp MEmu không hợp lệ.")
            # Xóa frame trước: nếu driver báo thành công nhưng không ghi pixel,
            # không trả nhầm dữ liệu cũ. RGB đồng nhất không phải vùng game.
            ct.memset(self._bits, 0, SIZE)
            src = None
            try:
                src = self._user.GetDC(hwnd)
                if not src:
                    raise RuntimeError("GetDC không lấy được DC nguồn MEmu.")
                if not self._gdi.BitBlt(
                    self._dc, 0, 0, WIDTH, HEIGHT, src, 0, 0, 0x00CC0020,  # SRCCOPY
                ):
                    raise RuntimeError("BitBlt không lấy được frame MEmu.")
                if not self._gdi.GdiFlush():
                    raise RuntimeError("GdiFlush thất bại khi chụp MEmu.")
            finally:
                if src and not self._user.ReleaseDC(hwnd, src):
                    raise RuntimeError("Không trả được DC nguồn MEmu.")
            view = memoryview((ct.c_ubyte * SIZE).from_address(self._bits.value)).cast("B")
            first = view[:3]
            # Một bản sao sở hữu độc lập; không lộ con trỏ DIB tái sử dụng.
            pixels = bytes(view)
            # Chỉ quét chính xác ba kênh BGR khi các mẫu đều giống nhau.
            uniform = (all(view[i:i + 3] == first for i in range(0, SIZE, 4 * 503))
                       and all(pixels[c::4].count(first[c]) == WIDTH * HEIGHT for c in range(3)))
        except BaseException:
            self.close()
            raise
        if uniform:
            raise EmptyFrameError("Frame MEmu trống hoặc đồng nhất.")
        self._id += 1
        return Frame(self._id, started, perf_counter_ns(), hwnd, pixels)
