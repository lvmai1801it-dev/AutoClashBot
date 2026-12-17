"""Tìm MEMUC, chọn máy ảo và giữ cửa sổ của đúng instance."""
import csv
import logging
import os
import shutil
import subprocess
from tempfile import TemporaryFile
from dataclasses import dataclass
from pathlib import Path

from device.window import MinimizedWindow, Windows

log = logging.getLogger("coc.DEVICE")

@dataclass(frozen=True)
class Instance:
    """Thông tin định danh và trạng thái của một máy ảo từ MEMUC listvms."""
    index: int
    name: str
    main_hwnd: int
    running: bool
    pid: int

def _install_roots():
    """Duyệt các thư mục cài đặt MEmu từ Registry và biến môi trường Windows."""
    if os.name == "nt":
        import winreg

        key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MEmu"
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(hive, key, access=winreg.KEY_READ | view) as handle:
                        value, _ = winreg.QueryValueEx(handle, "InstallLocation")
                    if isinstance(value, str) and value.strip():
                        yield Path(os.path.expandvars(value.strip().strip('"')))
                except OSError:
                    continue
    for key in ("MEmu_Path", "ProgramFiles", "ProgramFiles(x86)"):
        value = os.environ.get(key)
        if value:
            root = Path(value)
            yield root if key == "MEmu_Path" else root / "Microvirt"

def find_memuc(configured: str | None = None) -> Path:
    """Xác minh đường dẫn hay tìm memuc.exe từ PATH và thư mục cài đặt."""
    if configured is not None:
        path = Path(configured).expanduser()
        if not path.is_absolute() or path.name.lower() != "memuc.exe" or not path.is_file():
            raise RuntimeError("Đường dẫn MEMUC đã cấu hình không phải tệp memuc.exe hợp lệ.")
        return path

    found = shutil.which("memuc.exe")
    if found:
        return Path(found).absolute()
    for root in _install_roots():
        if root.is_absolute():
            for path in (root / "memuc.exe", root / "MEmu" / "memuc.exe"):
                if path.is_file():
                    return path
    raise RuntimeError("Không tìm thấy memuc.exe. Kiểm tra cài đặt MEmu hoặc đặt AUTOCLASH_MEMUC.")

def parse_instances(output: str) -> list[Instance]:
    """Đọc CSV từ listvms thành danh sách instance; từ chối dòng lỗi và index trùng."""
    instances = {}
    try:
        for row in csv.reader(output.splitlines(), strict=True):
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            index, name, hwnd, running, pid = (value.strip() for value in row)
            number = int(index)
            handle = int(hwnd, 16) if hwnd.lower().startswith("0x") else int(hwnd)
            process = int(pid)
            if (number < 0 or number in instances or not name or
                    running not in ("0", "1") or min(handle, process) < 0):
                raise ValueError
            instances[number] = Instance(number, name, handle, running == "1", process)
    except (csv.Error, ValueError) as error:
        raise RuntimeError("Đầu ra MEMUC listvms sai định dạng hoặc trùng index.") from error
    return list(instances.values())

class DiscoveryTimeout(RuntimeError):
    """MEMUC listvms không trả lời đúng hạn; khác lỗi dữ liệu hoặc instance đã tắt."""
    pass


def list_instances(memuc: Path) -> list[Instance]:
    """Gọi listvms có thời hạn và đọc các máy ảo; không khởi động hay thay đổi máy ảo."""
    try:
        # MEMUC can leave a child holding redirected pipe handles on Windows.
        with TemporaryFile() as out:
            result = subprocess.run(
                [str(memuc), "listvms"], cwd=memuc.parent, stdin=subprocess.DEVNULL,
                stdout=out, stderr=subprocess.DEVNULL,
                timeout=1.5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            out.seek(0)
            raw = out.read()
    except subprocess.TimeoutExpired as error:
        raise DiscoveryTimeout("MEMUC listvms quá thời hạn 1,5 giây.") from error
    except OSError as error:
        raise RuntimeError("Không chạy được MEMUC listvms.") from error
    if result.returncode:
        raise RuntimeError(f"MEMUC listvms thất bại (mã {result.returncode}).")
    try:
        output = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            output = raw.decode("mbcs" if os.name == "nt" else "utf-8")
        except UnicodeDecodeError as error:
            raise RuntimeError("Không giải mã được đầu ra MEMUC listvms.") from error
    instances = parse_instances(output)
    if not instances:
        raise RuntimeError("MEMUC listvms không trả về máy ảo nào.")
    return instances

def select_instance(instances: list[Instance], index: int | None) -> Instance:
    """Chọn index chỉ định hoặc máy ảo duy nhất đang chạy; không chọn đoán khi có nhiều máy."""
    if index is not None:
        selected = next((vm for vm in instances if vm.index == index), None)
        if selected is None:
            raise RuntimeError(f"Không tìm thấy instance MEmu index {index}.")
        if not selected.running:
            raise RuntimeError(f"Instance MEmu index {index} đang tắt.")
        return selected
    running = [vm for vm in instances if vm.running]
    if not running:
        raise RuntimeError("Không có máy ảo MEmu nào đang chạy.")
    if len(running) != 1:
        indices = ", ".join(str(vm.index) for vm in running)
        raise RuntimeError(f"Nhiều máy ảo đang chạy ({indices}); hãy đặt AUTOCLASH_MEMU_INDEX.")
    return running[0]

class Device:
    """Ghim một instance MEmu và tái xác minh cửa sổ game khi cần chụp hay gửi lệnh."""
    def __init__(self, memuc_path=None, index=None, windows=None):
        """Lưu cấu hình và nguồn xác minh cửa sổ; chưa tìm hay khởi động MEmu."""
        self.memuc_path = memuc_path
        self.index = index
        self.windows = windows
        self.close()

    def close(self) -> None:
        # HWND là tham chiếu mượn, không đóng cửa sổ hay tiến trình MEmu.
        """Bỏ các tham chiếu cache trong Core, không tắt MEmu hay tiến trình game."""
        self.memuc = self.instance = self.window = None

    def check(self):
        """Kiểm tra HWND và tìm đúng instance; chỉ thử lại một lần khi MEMUC quá hạn."""
        if self.window is not None:
            try:
                self.window = self.windows.validate(self.window, self.instance.pid)
                return self.window
            except MinimizedWindow:
                raise
            except RuntimeError:
                self.window = None
                log.warning("Cửa sổ MEmu không còn hợp lệ; xác minh lại đúng instance một lần.")

        if self.memuc is None:
            log.info("Đang tìm MEmu.")
            self.memuc = find_memuc(self.memuc_path)
            log.info("Đã tìm thấy MEMUC.")
        try:
            instances = list_instances(self.memuc)
        except DiscoveryTimeout:
            log.warning("MEMUC discovery timed out; one read-only retry.")
            try:
                instances = list_instances(self.memuc)
            except DiscoveryTimeout as timeout:
                pinned = self.instance
                if pinned is None:
                    raise
                # Like MyBot, try native window lookup without restarting the guest.
                # No MEMUC identity update is possible: require the exact pinned main.
                try:
                    window = self.windows.resolve(pinned.pid, pinned.main_hwnd)
                except MinimizedWindow:
                    raise
                except (OSError, RuntimeError):
                    raise timeout from None
                if window.main != pinned.main_hwnd:
                    raise
                self.window = window
                log.info("Recovered render within the same pinned MEmu main window.")
                return window
        log.info("Phát hiện %d máy ảo đang chạy.", sum(vm.running for vm in instances))
        pinned = self.instance
        vm = select_instance(instances, pinned.index if pinned else self.index)
        if pinned is not None and pinned.name != vm.name:
            raise RuntimeError(f"Instance index {vm.index} đã đổi tên; không tự chuyển máy ảo.")
        if self.windows is None:
            self.windows = Windows()
        try:
            window = self.windows.resolve(vm.pid, vm.main_hwnd)
        except MinimizedWindow:
            self.instance = vm
            raise
        self.instance, self.window = vm, window
        log.info("Giả lập đã sẵn sàng: %s (index %d, PID %d).", vm.name, vm.index, vm.pid)
        return window

    def restore_main(self, main):
        """Xác nhận HWND là cửa sổ chính đã ghim của instance MEMUC."""
        vm = self.instance
        pinned = self.window.main if self.window else vm.main_hwnd if vm else None
        if not vm or main != pinned:
            raise RuntimeError("Cannot restore a main HWND outside the pinned MEmu instance.")
        return self.windows.show_background(main, vm.pid)

    def reacquire(self, main):
        """Tìm lại render sau restore; không chấp nhận đổi HWND chính hay instance."""
        self.windows.background(main, self.instance.pid)
        window = self.windows.resolve(self.instance.pid, main)
        if window.main != main:
            raise RuntimeError("MEmu main HWND changed during recovery.")
        self.window = window
        return window
