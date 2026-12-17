"""Nhật ký GUI có giới hạn, chỉ nhận bản ghi do ứng dụng chuyển đến."""
import logging
import tkinter as tk
from tkinter import ttk


MAX_LINES = 1000


class LogTab:
    """Tô màu và giữ tối đa 1.000 dòng nhật ký gần nhất."""

    def __init__(self, parent, on_debug):
        """Tạo vùng log chỉ đọc và thanh điều khiển."""
        self.frame = ttk.Frame(parent, padding=16)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)
        self.autoscroll = tk.BooleanVar(self.frame, True)
        self.debug_log = tk.BooleanVar(self.frame, False)

        toolbar = ttk.Frame(self.frame)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Checkbutton(toolbar, text="Tự cuộn", variable=self.autoscroll).pack(side="left", padx=(0, 8))
        ttk.Checkbutton(
            toolbar, text="Debug", variable=self.debug_log,
            command=lambda: on_debug(self.debug_log.get()),
        ).pack(side="left", padx=(0, 8))
        ttk.Button(toolbar, text="Sao chép", command=self._copy).pack(side="left", padx=(0, 8))
        ttk.Button(toolbar, text="Xóa hiển thị", command=self._clear).pack(side="left")

        self.text = tk.Text(
            self.frame, width=60, height=14, state="disabled", wrap="word",
            background="#fbfcfe", foreground="#21324c", relief="flat", padx=8, pady=6,
            font=("Consolas", 10),
        )
        self.text.grid(row=1, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self.frame, command=self.text.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.text.configure(yscrollcommand=scrollbar.set)
        for level, color in (
            ("INFO", "#21324c"), ("WARNING", "#8a4b00"),
            ("ERROR", "#ad2339"), ("CRITICAL", "#ad2339"), ("DEBUG", "#53617c"),
        ):
            self.text.tag_configure(level, foreground=color)

    def append(self, level, formatted_message):
        """Thêm một bản ghi đã định dạng; gọi trên luồng GUI."""
        name = logging.getLevelName(level) if isinstance(level, int) else level
        self.text.configure(state="normal")
        self.text.insert("end", formatted_message.rstrip("\r\n") + "\n", name)
        excess = self.line_count() - MAX_LINES
        if excess > 0:
            self.text.delete("1.0", f"{excess + 1}.0")
        self.text.configure(state="disabled")
        if self.autoscroll.get():
            self.text.see("end")

    def line_count(self):
        """Đếm dòng log thực có, không tính dòng trống cuối widget."""
        return int(self.text.index("end-1c").split(".", 1)[0]) - 1

    def set_debug(self, enabled):
        """Đồng bộ công tắc mức log mà không gọi lại callback."""
        self.debug_log.set(enabled)

    def _clear(self):
        """Xóa nội dung hiển thị, không thay đổi file log."""
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")

    def _copy(self):
        """Sao chép vùng chọn hoặc toàn bộ log đang hiển thị."""
        if self.text.tag_ranges("sel"):
            content = self.text.get("sel.first", "sel.last")
        else:
            content = self.text.get("1.0", "end-1c")
        if content:
            self.frame.clipboard_clear()
            self.frame.clipboard_append(content)
