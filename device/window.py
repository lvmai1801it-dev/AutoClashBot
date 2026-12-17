"""Đọc cửa sổ MEmu bằng Win32; không chụp ảnh hay gửi thao tác."""
import ctypes as ct
import logging
import re
from contextlib import contextmanager
from ctypes import wintypes as w
from dataclasses import dataclass, replace

log = logging.getLogger("coc.WINDOW")
GAME_SIZE = (860, 732)
QT_CLASS = re.compile(r"Qt[0-9]+QWindow(?:Icon)?")
RENDER_NAMES = ("RenderWindowWindow", "RenderWindow")

@dataclass(frozen=True)
class Window:
    """Định danh cửa sổ chính, render và hình học client dùng chung cho Capture và Input."""
    main: int
    render: int
    render_class: str
    render_title: str
    render_parent: int
    outer_size: tuple[int, int] = (0, 0)
    main_client: tuple[int, int] = (0, 0)
    render_size: tuple[int, int] = (0, 0)
    origin: tuple[int, int] = (0, 0)
    dpi: int = 0

class MinimizedWindow(RuntimeError):
    """Cửa sổ đã xác minh nhưng bị thu nhỏ; chỉ Capture được phép phục hồi."""
    def __init__(self, main):
        super().__init__("MEmu is minimized.")
        self.main = main


class Windows:
    """Tra cứu và xác minh HWND bằng Win32, không chụp ảnh hoặc gửi input."""
    def __init__(self):
        """Khai báo chữ ký Win32 để đọc cây cửa sổ, PID, kích thước và DPI."""
        try:
            self._api = ct.WinDLL("user32", use_last_error=True)
            self._callback = ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
            for name, result, args in (
                ("EnumWindows", w.BOOL, (self._callback, w.LPARAM)),
                ("EnumChildWindows", w.BOOL, (w.HWND, self._callback, w.LPARAM)),
                ("FindWindowExW", w.HWND, (w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR)),
                ("GetWindowThreadProcessId", w.DWORD, (w.HWND, ct.POINTER(w.DWORD))),
                ("GetClassNameW", ct.c_int, (w.HWND, w.LPWSTR, ct.c_int)),
                ("GetWindowTextW", ct.c_int, (w.HWND, w.LPWSTR, ct.c_int)),
                ("GetAncestor", w.HWND, (w.HWND, w.UINT)),
                ("IsChild", w.BOOL, (w.HWND, w.HWND)),
                ("IsWindowVisible", w.BOOL, (w.HWND,)),
                ("IsIconic", w.BOOL, (w.HWND,)),
                ("GetForegroundWindow", w.HWND, ()),
                ("ShowWindowAsync", w.BOOL, (w.HWND, ct.c_int)),
                ("SetWindowPos", w.BOOL, (w.HWND, w.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, w.UINT)),
                ("GetClientRect", w.BOOL, (w.HWND, ct.POINTER(w.RECT))),
                ("GetWindowRect", w.BOOL, (w.HWND, ct.POINTER(w.RECT))),
                ("ClientToScreen", w.BOOL, (w.HWND, ct.POINTER(w.POINT))),
                ("GetDpiForWindow", w.UINT, (w.HWND,)),
                ("SetThreadDpiAwarenessContext", w.HANDLE, (w.HANDLE,)),
            ):
                function = getattr(self._api, name)
                function.restype, function.argtypes = result, args
        except (AttributeError, OSError) as error:
            raise RuntimeError("Không có API Win32 quản lý cửa sổ/DPI cần thiết.") from error

    @contextmanager
    def _physical_pixels(self):
        """Tạm đặt ngữ cảnh DPI của luồng để đo bằng pixel vật lý, rồi trả về ngữ cảnh cũ."""
        set_dpi = self._api.SetThreadDpiAwarenessContext
        previous = set_dpi(-4) or set_dpi(-3)  # Per-monitor v2, rồi v1 trên Windows 10 cũ.
        if not previous:
            raise RuntimeError("Không thiết lập được ngữ cảnh DPI theo màn hình.")
        try:
            yield
        finally:
            set_dpi(previous)

    def _handles(self, parent=None):
        """Liệt kê cửa sổ cấp cao nếu không có parent, hoặc các cửa sổ con của parent."""
        result = []
        def collect(hwnd, _):
            """Thu một HWND từ callback của Win32 và tiếp tục duyệt cây cửa sổ."""
            result.append(hwnd)
            return True
        callback = self._callback(collect)
        if parent is None:
            if not self._api.EnumWindows(callback, 0):
                raise RuntimeError("Không liệt kê được cửa sổ Win32.")
        else:
            self._api.EnumChildWindows(parent, callback, 0)
        return result

    def _pid(self, hwnd):
        """Lấy PID sở hữu HWND từ Win32."""
        pid = w.DWORD()
        self._api.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        return pid.value

    def _text(self, hwnd, *, title=False):
        """Đọc class của HWND hoặc tiêu đề nếu được yêu cầu."""
        buffer = ct.create_unicode_buffer(256)
        get = self._api.GetWindowTextW if title else self._api.GetClassNameW
        get(hwnd, buffer, len(buffer))
        return buffer.value

    def _size(self, hwnd, *, outer=False):
        """Đọc kích thước theo pixel của client hoặc cửa sổ ngoài; báo lỗi nếu HWND không đọc được."""
        rect = w.RECT()
        get = self._api.GetWindowRect if outer else self._api.GetClientRect
        if not get(hwnd, ct.byref(rect)):
            raise RuntimeError("Không đọc được kích thước cửa sổ MEmu.")
        return rect.right - rect.left, rect.bottom - rect.top

    def _origin(self, hwnd):
        """Chuyển gốc client thành tọa độ màn hình."""
        point = w.POINT()
        if not self._api.ClientToScreen(hwnd, ct.byref(point)):
            raise RuntimeError("Không đọc được vị trí cửa sổ MEmu.")
        return point.x, point.y

    def _owns_main(self, hwnd, pid):
        """Kiểm tra HWND cấp cao có đúng PID và thuộc cửa sổ chính MEmu."""
        return (hwnd and self._pid(hwnd) == pid and
                self._api.GetAncestor(hwnd, 2) == hwnd and  # GA_ROOT
                self._api.IsWindowVisible(hwnd) and
                QT_CLASS.fullmatch(self._text(hwnd)))

    def _find_main(self, pid, hint):
        """Dùng HWND gợi ý nếu hợp lệ; nếu không, tìm duy nhất cửa sổ chính của PID."""
        if pid <= 0:
            raise RuntimeError("MEMUC không cung cấp PID hợp lệ cho máy đang chạy.")
        if self._owns_main(hint, pid):
            return hint
        matches = [hwnd for hwnd in self._handles() if self._owns_main(hwnd, pid)]
        if len(matches) != 1:
            raise RuntimeError("Không xác định được duy nhất HWND chính thuộc PID của instance MEmu.")
        return matches[0]

    def _has_render_surface(self, hwnd, origin):
        # MEmu thật đặt surface subWin/sub vừa khít ngay dưới wrapper Qt.
        """Kiểm tra cửa sổ con subWin hữu hiệu cho đường render Qt dự phòng."""
        surface = self._api.FindWindowExW(hwnd, None, "subWin", "sub")
        return (surface and self._api.IsWindowVisible(surface) and self._pid(surface)
                and self._size(surface) == GAME_SIZE and self._origin(surface) == origin)

    def _find_render(self, main, pid):
        """Tìm render bằng tên chuẩn hoặc theo cây Qt; từ chối nếu còn nhập nhằng."""
        children = [
            (hwnd, self._text(hwnd, title=True))
            for hwnd in self._handles(main)
            if self._pid(hwnd) == pid and self._api.IsWindowVisible(hwnd)
            and QT_CLASS.fullmatch(self._text(hwnd))
        ]
        matches = [
            (hwnd, name, self._api.GetAncestor(hwnd, 1))  # GA_PARENT
            for hwnd, name in children if name in RENDER_NAMES
        ]
        if not matches:
            # Chỉ xét con Qt trực tiếp của khu nội dung đã nhận diện, không xét toolbar.
            centers = [hwnd for hwnd, name in children if name == "CenterWidgetWindow"]
            if len(centers) == 1:
                matches = [
                    (hwnd, name, centers[0]) for hwnd, name in children
                    if self._api.GetAncestor(hwnd, 1) == centers[0]  # GA_PARENT
                    and self._size(hwnd) == GAME_SIZE
                    and self._has_render_surface(hwnd, self._origin(hwnd))
                ]
        if len(matches) != 1:
            raise RuntimeError("Không xác định được duy nhất HWND vùng render MEmu.")
        return matches[0]

    def resolve(self, pid, hint) -> Window:
        """Tìm và xác minh cửa sổ chính, render từ PID và HWND gợi ý, rồi ghi thông tin hình học."""
        with self._physical_pixels():
            main = self._find_main(pid, hint)
            self.require_visible(main)
            render, title, parent = self._find_render(main, pid)
            window = self._validate(Window(main, render, self._text(render), title, parent), pid)
        log.info(
            "Main HWND: 0x%X (%dx%d, client %dx%d) | Render HWND: 0x%X (%s) "
            "| Vị trí: (%d, %d) | DPI: %d | Vùng game: %dx%d",
            main, *window.outer_size, *window.main_client, render, window.render_class,
            *window.origin, window.dpi, *window.render_size,
        )
        return window

    def require_visible(self, main):
        """Từ chối thao tác khi cửa sổ đang thu nhỏ."""
        if self._api.IsIconic(main):
            raise MinimizedWindow(main)

    def background(self, main, pid):
        """Xác minh lại cửa sổ đã ghim và không thao tác khi MEmu đang foreground."""
        if not self._owns_main(main, pid):
            raise RuntimeError("MEmu main identity changed during background restore.")
        foreground = self._api.GetForegroundWindow()
        if not foreground or foreground == main:
            raise RuntimeError("Cannot verify MEmu is in the background.")
        return foreground

    def show_background(self, main, pid):
        """Yêu cầu bỏ thu nhỏ không kích hoạt cửa sổ; GUI đích xử lý bất đồng bộ."""
        foreground = self.background(main, pid)
        if self._api.IsIconic(main) and not self._api.ShowWindowAsync(main, 4):  # SW_SHOWNOACTIVATE
            raise RuntimeError("Cannot show MEmu without activation.")
        return foreground

    def lower_background(self, main, pid):
        """Đưa MEmu xuống dưới mà không di chuyển, đổi kích thước hoặc kích hoạt."""
        self.background(main, pid)
        self.require_visible(main)
        # HWND_BOTTOM | SWP_ASYNCWINDOWPOS, NOACTIVATE, NOMOVE, NOSIZE
        if not self._api.SetWindowPos(main, 1, 0, 0, 0, 0, 0x4013):
            raise RuntimeError("Cannot lower MEmu without activation.")

    def validate(self, window: Window, pid: int) -> Window:
        """Xác minh lại đúng cặp HWND đã ghim và trả hình học mới mà không duyệt toàn cây."""
        with self._physical_pixels():
            return self._validate(window, pid)

    def _validate(self, window, pid):
        """Kiểm PID, cây cha con, class, DPI và kích thước client 860×732 của render."""
        main, render, parent = window.main, window.render, window.render_parent
        if pid <= 0 or not self._owns_main(main, pid):
            raise RuntimeError("HWND chính MEmu không còn thuộc instance.")
        self.require_visible(main)
        if (self._pid(render) != pid or not self._api.IsChild(main, render)
                or not self._api.IsWindowVisible(render)
                or self._text(render) != window.render_class
                or not QT_CLASS.fullmatch(window.render_class)):
            raise RuntimeError("HWND MEmu không hợp lệ, bị ẩn/thu nhỏ hoặc không còn thuộc instance.")
        if (not parent or self._api.GetAncestor(render, 1) != parent
                or self._text(render, title=True) != window.render_title):
            raise RuntimeError("Render HWND MEmu đã đổi tiêu đề hoặc cửa sổ cha.")
        if window.render_title not in RENDER_NAMES and (
            self._pid(parent) != pid or self._text(parent, title=True) != "CenterWidgetWindow"
            or not QT_CLASS.fullmatch(self._text(parent))
        ):
            raise RuntimeError("Cửa sổ cha của render Qt không còn là vùng nội dung MEmu.")
        size = self._size(render)
        if size != GAME_SIZE:
            raise RuntimeError(f"Vùng render đo được {size[0]}x{size[1]}, cần đúng 860x732.")
        origin = self._origin(render)
        if window.render_title not in RENDER_NAMES and not self._has_render_surface(render, origin):
            raise RuntimeError("Render Qt không có surface subWin hợp lệ.")
        main_origin = self._origin(main)
        main_size = self._size(main)
        for start, length, base, span in zip(origin, size, main_origin, main_size):
            if not base <= start <= base + span - length:
                raise RuntimeError("Vùng render nằm ngoài vùng client của MEmu.")
        dpi = self._api.GetDpiForWindow(render)
        if not dpi:
            raise RuntimeError("Không đọc được DPI cửa sổ render MEmu.")
        return replace(window, outer_size=self._size(main, outer=True), main_client=main_size,
                       render_size=size, origin=origin, dpi=dpi)
