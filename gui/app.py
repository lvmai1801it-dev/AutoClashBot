"""Cửa sổ Tkinter tiếng Việt và cầu nối một chiều với runtime production."""
import logging
from collections import deque
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from time import perf_counter
import tkinter as tk
from tkinter import messagebox, ttk

from core.lifecycle import Status
from core.runtime import Runtime
from device.memu import find_memuc, list_instances
from gui.attack_tab import AttackTab
from gui.log_tab import LogTab
from gui.overview_tab import OverviewTab
from gui.settings_tab import SettingsTab
from system.config import Config, GUI_DEFAULTS, gui_options, read_gui, save_gui
from system.logger import configure

log = logging.getLogger("coc.GUI")
VILLAGE = {"HOME", "HOME_WELCOME", "HOME_EVENT_DISMISS"}
SCREEN_LABEL = {
    "ATTACK_MENU": "Đang mở menu tấn công", "ARMY_CONFIRM": "Đang xác nhận tìm trận",
    "SEARCHING": "Đang chờ mây", "OPPONENT_FOUND": "Đang đọc OCR đối thủ",
    "IN_BATTLE": "Đang triển khai quân", "BATTLE_RESULT": "Đang trở về làng",
    "LOADING": "Đang tải game", "POPUP": "Đang xử lý thông báo",
}


class GuiHandler(logging.Handler):
    """Đưa log vào bộ đệm có giới hạn, tuyệt đối không gọi Tk ở luồng bot."""

    def __init__(self, buffer):
        """Nhận nơi lưu các dòng log mới nhất."""
        super().__init__()
        self.buffer = buffer

    def emit(self, record):
        """Giữ mức log và định dạng đang dùng của logger production."""
        self.buffer.append((record.levelno, self.format(record)))


def runtime_snapshot(runtime):
    """Xuất bản bản sao thông tin phiên, không chụp ảnh hoặc chạy nhận diện thêm."""
    lifecycle = runtime.lifecycle
    session = lifecycle.session
    data = session.resources.copy() if session else {}
    feature = runtime.feature
    storage = getattr(feature, "storage", None)
    screen = getattr(feature, "screen", "")
    state = SCREEN_LABEL.get(screen, "Đang nhận diện màn hình")
    if screen in VILLAGE:
        state = "Đang đọc tài nguyên" if storage and storage.phase != "done" else "Đang ở làng"
    if screen == "IN_BATTLE" and getattr(feature, "army_scanned", False):
        state = "Đang chờ kết quả"
    if runtime.source.restore:
        state = "Đang phục hồi MEmu"
    state = {Status.PAUSED: "Tạm dừng", Status.STOPPED: "Đã dừng",
             Status.ERROR: "Lỗi"}.get(lifecycle.status, state)
    if lifecycle.status is Status.STOPPED and getattr(feature, "stop_reason", None):
        state = feature.stop_reason
    counters = session.stats.copy() if session else {}
    if counters:
        counters["started"] = counters["find"] + counters["next"]
        if getattr(runtime.feature, "limit", None):
            counters["batch_searches"] = runtime.feature.batch_searches
            counters["search_limit"] = runtime.feature.limit
        counters["skipped"] = counters["reject"] + counters["unreadable"]
    elapsed = (None if not session else (session.ended_at or datetime.now(
               session.started_at.tzinfo)) - session.started_at)
    return {"status": lifecycle.status, "state": state, "connection": runtime.connection,
            "render": runtime.render_size, "resources": data, "counters": counters,
            "maximum": {k: data.get(k + "_max") for k in ("gold", "elixir", "dark")},
            "builders": getattr(storage, "builders", {}).copy(),
            "farm_status": session.farm_status.copy() if session else {},
            "elapsed": elapsed.total_seconds() if elapsed is not None else None}


class App:
    """Điều khiển Tk trên luồng chính; một worker xử lý discovery và chạy runtime."""

    def __init__(self, root, config_path):
        """Dựng bốn tab, gắn trạng thái nút và nạp thiết lập đã lưu."""
        self.root, self.config_path = root, config_path
        self.env = Config.from_env()
        self.jobs = Queue(maxsize=1)
        self.commands = deque(maxlen=1)
        self.lines = deque(maxlen=1000)
        self.closing = Event()
        self.stopping = Event()
        self.busy = self.scanning = False
        self.result = None
        self.instances = {}
        self.snapshot = {"status": Status.STOPPED, "state": "Đã dừng"}
        initial_error = None
        try:
            self.saved = read_gui(config_path)
        except (OSError, ValueError) as error:
            self.saved, initial_error = GUI_DEFAULTS.copy(), error
        config = replace(self.env, log_level="DEBUG" if self.saved["debug_log"] else "INFO")
        configure(config)
        self.logger = logging.getLogger("coc")
        self.handler = GuiHandler(self.lines)
        self.handler.setFormatter(self.logger.handlers[0].formatter)
        self.logger.addHandler(self.handler)
        if initial_error:
            log.warning("Không đọc được cấu hình: %s", initial_error)
        self._layout()
        self.worker = Thread(target=self._worker, name="AutoClashBot")
        self.worker.start()
        self.refresh_instances()
        root.after(100, self._refresh)

    def _layout(self):
        """Tạo phần chọn thiết bị, bốn tab và các nút điều khiển."""
        root = self.root
        root.title("AutoClashBot · P6.6")
        root.geometry("760x560")
        root.minsize(700, 520)
        root.option_add("*Font", "{Segoe UI} 10")
        root.protocol("WM_DELETE_WINDOW", self.close)
        outer = ttk.Frame(root, padding=12)
        outer.pack(expand=True, fill="both")
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(0, 9))
        ttk.Label(head, text="AutoClashBot  P6.6", font=("Segoe UI", 13, "bold")).pack(side="left")
        self.device_choice = ttk.Combobox(head, width=23, state="readonly")
        self.device_choice.pack(side="left", padx=(12, 5))
        self.refresh_button = ttk.Button(head, text="Làm mới", command=self.refresh_instances)
        self.refresh_button.pack(side="left")
        self.connection_label = ttk.Label(head)
        self.connection_label.pack(side="right", padx=(6, 0))
        book = self.book = ttk.Notebook(outer)
        book.pack(expand=True, fill="both")
        self.overview = OverviewTab(book)
        self.attack = AttackTab(book, self.saved)
        self.settings = SettingsTab(book, self.saved, self.save, self.debug)
        self.logs = LogTab(book, self.debug)
        self.logs.set_debug(self.saved["debug_log"])
        for tab, name in ((self.overview, "Tổng quan"), (self.attack, "Tấn công"),
                          (self.settings, "Cài đặt"), (self.logs, "Nhật ký")):
            book.add(tab.frame, text=name)
        foot = ttk.Frame(outer)
        foot.pack(fill="x", pady=(10, 0))
        self.state_label = ttk.Label(foot)
        self.state_label.pack(side="left")
        self.stop_button = ttk.Button(foot, text="Dừng", command=self.stopping.set)
        self.pause_button = ttk.Button(foot, command=self.pause_resume)
        self.start_button = ttk.Button(foot, text="Bắt đầu", command=self.start)
        for button in (self.stop_button, self.pause_button, self.start_button):
            button.pack(side="right", padx=(5, 0))

    def _values(self):
        """Thu thiết lập hiển thị và index đã chọn; không thu nhận thông tin tài khoản."""
        chosen = self.instances.get(self.device_choice.get())
        return {**self.attack.values(), **self.settings.values(),
                "memu_index": chosen.index if chosen else None}

    def save(self):
        """Xác minh số trước khi ghi cấu hình JSON."""
        try:
            values = self._values()
            gui_options(values, replace(self.env, memu_index=values["memu_index"]))
            save_gui(self.config_path, values)
        except (OSError, ValueError) as error:
            messagebox.showerror("Không lưu được", str(error), parent=self.root)
            return
        self.saved = values
        log.info("Đã lưu cấu hình.")

    def debug(self, enabled):
        """Đổi mức logging thật ngay lập tức; đồng bộ hai checkbox."""
        self.logger.setLevel(logging.DEBUG if enabled else logging.INFO)
        self.settings.set_debug(enabled)
        self.logs.set_debug(enabled)

    def refresh_instances(self):
        """Xếp lượt đọc danh sách MEmu miễn phí; không thực hiện trên luồng Tk."""
        if not self.busy and not self.scanning and not self.closing.is_set():
            self.scanning = True
            self.jobs.put_nowait(("scan", None))

    def start(self):
        """Kiểm tra đầu vào rồi xếp đúng một phiên; chưa gửi thao tác từ Tk."""
        if self.busy or self.scanning or self.closing.is_set():
            return
        try:
            values = self._values()
            config = replace(self.env, memu_index=values["memu_index"])
            options = gui_options(values, config)
        except ValueError as error:
            messagebox.showerror("Không thể bắt đầu", str(error), parent=self.root)
            return
        self.commands.clear()
        self.stopping.clear()
        self.busy = True
        self.snapshot = {"status": Status.STARTING, "state": "Đang kết nối"}
        self.jobs.put_nowait(("run", (config, options)))

    def pause_resume(self):
        """Chuyển lệnh Pause/Resume cho đúng trạng thái đã xuất bản."""
        if not self.busy or self.stopping.is_set() or self.closing.is_set():
            return
        status = self.snapshot["status"]
        if status in (Status.RUNNING, Status.PAUSED):
            self.commands.append("p" if status is Status.RUNNING else "r")

    def close(self):
        """Yêu cầu Quit hợp tác, hủy cửa sổ sau khi worker đã dọn xong."""
        self.closing.set()

    def _worker(self):
        """Luồng duy nhất nhận discovery hoặc chạy bot; không chạm widget."""
        while not self.closing.is_set():
            try:
                action, payload = self.jobs.get(timeout=.1)
            except Empty:
                continue
            if action == "scan":
                try:
                    self.result = (list_instances(find_memuc(self.env.memuc_path)), None)
                except (OSError, RuntimeError) as error:
                    self.result = ([], str(error))
                continue
            try:
                self._run(*payload)
            except (OSError, RuntimeError, ImportError, ValueError) as error:
                log.exception("Không thể chạy bot")
                self.snapshot = {"status": Status.ERROR, "state": str(error)}
            finally:
                self.commands.clear()
                self.busy = False

    def _run(self, config, options):
        """Đưa phím GUI vào Core, trả tài nguyên rồi lưu snapshot cuối."""
        runtime = Runtime(config, options, lambda: self.closing.is_set() or self.stopping.is_set())
        first, publication, failed = True, 0., None

        def read_key():
            """Xuất bản tối đa bốn lần/giây; ưu tiên Quit và không chạy sau lỗi."""
            nonlocal first, publication, failed
            if self.closing.is_set():
                return "q"
            lifecycle = runtime.lifecycle
            tick = perf_counter()
            if tick >= publication:
                self.snapshot = runtime_snapshot(runtime)
                publication = tick + .25
            if self.stopping.is_set():
                return "q" if lifecycle.status is Status.STOPPED else "t"
            if first:
                first = False
                return "s"
            if lifecycle.status is Status.ERROR:
                failed = lifecycle.session.last_error
                return "q"
            if lifecycle.status is Status.STOPPED:
                return "q"
            return self.commands.popleft() if self.commands else ""

        runtime.run(read_key)
        self.snapshot = runtime_snapshot(runtime)
        if failed or (runtime.lifecycle.session is None and not self.stopping.is_set() and not self.closing.is_set()):
            self.snapshot.update(status=Status.ERROR, state=failed or runtime.connection)

    def _apply_discovery(self):
        """Đưa các máy ảo thực đang chạy vào combobox, không chọn đoán giữa nhiều máy."""
        if self.result is None:
            return
        rows, error = self.result
        self.result, self.scanning = None, False
        old = self.instances.get(self.device_choice.get())
        index = old.index if old else self.saved["memu_index"]
        if index is None:
            index = self.env.memu_index
        self.instances = {f"{vm.index} · {vm.name}": vm for vm in rows if vm.running}
        self.device_choice.configure(values=list(self.instances))
        choice = next((s for s, vm in self.instances.items() if vm.index == index), "")
        self.device_choice.set(choice or (next(iter(self.instances)) if len(self.instances) == 1 else ""))
        if error:
            log.warning("Làm mới MEmu: %s", error)

    def _refresh(self):
        """Cập nhật Tk ở luồng chính, đọc snapshot và số dòng log có giới hạn."""
        if self.closing.is_set() and not self.worker.is_alive():
            self.logger.removeHandler(self.handler)
            self.handler.close()
            self.root.destroy()
            return
        self._apply_discovery()
        snapshot = self.snapshot
        self.overview.refresh(snapshot)
        self.state_label.configure(text=snapshot.get("state", ""))
        link = snapshot.get("connection") or ("Đã tìm thấy MEmu" if self.instances else "Chưa kết nối")
        if size := snapshot.get("render"):
            link += f" · {size[0]}×{size[1]}"
        self.connection_label.configure(text=link)
        editable = not (self.busy or self.scanning or self.closing.is_set())
        self.attack.set_enabled(editable)
        self.settings.set_enabled(editable)
        self.device_choice.configure(state="readonly" if editable else "disabled")
        self.refresh_button.configure(state="normal" if editable else "disabled")
        self.start_button.configure(state="normal" if editable and self.instances else "disabled")
        state = snapshot["status"]
        self.pause_button.configure(text="Tiếp tục" if state is Status.PAUSED else "Tạm dừng",
                                    state="normal" if self.busy and not self.stopping.is_set() and state in (Status.RUNNING, Status.PAUSED) else "disabled")
        self.stop_button.configure(state="normal" if self.busy else "disabled")
        for _ in range(min(150, len(self.lines))):
            self.logs.append(*self.lines.popleft())
        self.root.after(250, self._refresh)


def run_gui():
    """Mở ứng dụng Tkinter, không tự bắt đầu bot."""
    root = tk.Tk()
    App(root, Path.home() / ".autoclashbot.json")
    root.mainloop()
