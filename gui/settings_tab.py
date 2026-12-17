"""Thiết lập model, khôi phục cửa sổ và chẩn đoán."""
import tkinter as tk
from tkinter import filedialog, ttk


class SettingsTab:
    """Nhận cấu hình từ người dùng; giao việc lưu và đổi mức log cho ứng dụng."""

    def __init__(self, parent, values, on_save, on_debug):
        """Tạo ô model, thư mục ảnh và các công tắc chẩn đoán."""
        self.frame = ttk.Frame(parent, padding=16)
        self.frame.columnconfigure(0, weight=1)
        self.model = tk.StringVar(self.frame, str(values.get("model") or ""))
        self.evidence_dir = tk.StringVar(self.frame, str(values.get("evidence_dir") or ""))
        self.debug_log = tk.BooleanVar(self.frame, bool(values.get("debug_log", False)))
        self.debug_image = tk.BooleanVar(self.frame, bool(values.get("debug_image", False)))
        self.auto_restore = tk.BooleanVar(self.frame, bool(values.get("auto_restore", True)))
        self.controls = []

        paths = ttk.LabelFrame(self.frame, text="Đường dẫn", padding=12)
        paths.grid(row=0, column=0, sticky="ew")
        paths.columnconfigure(1, weight=1)
        for row, (label, field, choose) in enumerate((
            ("Model ONNX", self.model, self._choose_model),
            ("Thư mục ảnh", self.evidence_dir, self._choose_directory),
        )):
            ttk.Label(paths, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
            entry = ttk.Entry(paths, textvariable=field)
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            button = ttk.Button(paths, text="Duyệt…", command=choose)
            button.grid(row=row, column=2, padx=(8, 0), pady=4)
            self.controls.extend((entry, button))

        options = ttk.LabelFrame(self.frame, text="Vận hành và chẩn đoán", padding=12)
        options.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        ttk.Checkbutton(
            options, text="Ghi log chi tiết (Debug Log)", variable=self.debug_log,
            command=lambda: on_debug(self.debug_log.get()),
        ).grid(row=0, column=0, sticky="w", pady=3)
        image = ttk.Checkbutton(options, text="Lưu ảnh chẩn đoán (Debug Image)", variable=self.debug_image)
        image.grid(row=1, column=0, sticky="w", pady=3)
        restore = ttk.Checkbutton(options, text="Tự khôi phục MEmu khi bị thu nhỏ", variable=self.auto_restore)
        restore.grid(row=2, column=0, sticky="w", pady=3)
        self.controls.extend((image, restore))
        ttk.Label(options, text="Chụp ảnh: Win32 BitBlt  •  Thao tác: MEMUC trong giả lập").grid(
            row=3, column=0, sticky="w", pady=(8, 0),
        )
        save = ttk.Button(self.frame, text="Lưu cấu hình", command=on_save)
        save.grid(row=2, column=0, sticky="w", pady=(12, 0))
        self.controls.append(save)

    def values(self):
        """Trả đường dẫn và công tắc để ứng dụng xác minh và lưu."""
        return {
            "model": self.model.get().strip(), "evidence_dir": self.evidence_dir.get().strip(),
            "debug_log": self.debug_log.get(), "debug_image": self.debug_image.get(),
            "auto_restore": self.auto_restore.get(),
        }

    def set_enabled(self, enabled):
        """Khóa thay đổi phiên, riêng mức log vẫn có thể đổi trực tiếp."""
        for control in self.controls:
            control.state(["!disabled" if enabled else "disabled"])

    def set_debug(self, enabled):
        """Đồng bộ công tắc mức log mà không gọi lại callback."""
        self.debug_log.set(enabled)

    def _choose_model(self):
        """Chỉ đổi ô model khi hộp thoại trả đường dẫn."""
        path = filedialog.askopenfilename(
            parent=self.frame, title="Chọn model ONNX", filetypes=[("Model ONNX", "*.onnx")],
        )
        if path:
            self.model.set(path)

    def _choose_directory(self):
        """Chỉ đổi thư mục ảnh khi có lựa chọn."""
        path = filedialog.askdirectory(parent=self.frame, title="Chọn thư mục lưu ảnh")
        if path:
            self.evidence_dir.set(path)
