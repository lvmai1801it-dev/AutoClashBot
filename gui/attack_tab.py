"""Tab chọn chế độ tìm đối thủ và cấu hình ngưỡng tài nguyên."""
import tkinter as tk
from tkinter import ttk


class AttackTab:
    """Thu thập cấu hình tấn công mà không thực hiện thao tác trong game."""

    def __init__(self, parent, values):
        """Tạo điều khiển chế độ, ngưỡng và giới hạn Find + Next."""
        self.frame = ttk.Frame(parent, padding=16)
        self.frame.columnconfigure(0, weight=1)
        self.fields = {
            key: tk.StringVar(self.frame, str(values.get(key, default)))
            for key, default in {
                "mode": "storage", "loot_mode": "or", "min_gold": "500000",
                "min_elixir": "500000", "min_dark": "5000", "max_battles": "10",
            }.items()
        }
        self.fields["repeat_search"] = tk.BooleanVar(self.frame, values.get("repeat_search") is True)
        self.controls = []
        modes = ttk.LabelFrame(self.frame, text="Chế độ", padding=12)
        modes.grid(row=0, column=0, sticky="ew")
        for column, (value, label) in enumerate((
            ("storage", "Chỉ đọc tài nguyên"), ("search", "Chỉ tìm đối thủ"),
            ("attack", "Tự động tấn công"),
        )):
            button = ttk.Radiobutton(modes, text=label, variable=self.fields["mode"], value=value)
            button.grid(row=0, column=column, sticky="w", padx=(0, 12), pady=4)
            self.controls.append(button)

        limits = ttk.LabelFrame(self.frame, text="Điều kiện tìm đối thủ", padding=12)
        limits.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        validate = self.frame.register(_valid_number)
        for row, (key, label) in enumerate((
            ("min_gold", "Vàng tối thiểu"), ("min_elixir", "Dầu tím tối thiểu"),
            ("min_dark", "Dầu đen tối thiểu"), ("max_battles", "Giới hạn lượt tìm"),
        )):
            ttk.Label(limits, text=label).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 12))
            entry = ttk.Entry(
                limits, textvariable=self.fields[key], width=15,
                validate="key", validatecommand=(validate, "%P"),
            )
            entry.grid(row=row, column=1, sticky="w", pady=4)
            self.controls.append(entry)

        choices = ttk.Frame(limits)
        choices.grid(row=0, column=2, rowspan=2, sticky="nw", padx=(22, 0))
        for row, (value, label) in enumerate((("or", "OR: chỉ cần một ngưỡng"),
                                                ("and", "AND: phải đạt mọi ngưỡng"))):
            button = ttk.Radiobutton(choices, text=label, variable=self.fields["loot_mode"], value=value)
            button.grid(row=row, column=0, sticky="w", pady=4)
            self.controls.append(button)

        ttk.Label(limits, text="Ngưỡng 0: bỏ qua tài nguyên đó. Find và Next đều tính lượt.").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(8, 0),
        )
        repeat = ttk.Checkbutton(limits, text="Auto Attack: về làng, reset lượt và tiếp tục đến khi bấm Dừng",
                                 variable=self.fields["repeat_search"])
        repeat.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.controls.append(repeat)
        ttk.Label(self.frame, text="Chiến thuật: One-side spam (thả quân một phía).").grid(
            row=2, column=0, sticky="w", pady=(12, 0),
        )

    def values(self):
        """Trả giá trị thô để điểm vào GUI xác minh trước khi chạy hoặc lưu."""
        return {key: value.get() for key, value in self.fields.items()}

    def set_enabled(self, enabled):
        """Khóa cấu hình trong phiên đang chạy, kể cả khi tạm dừng."""
        for control in self.controls:
            control.state(["!disabled" if enabled else "disabled"])


def _valid_number(value):
    """Cho nhập số ASCII không âm hoặc xóa ô để sửa lại."""
    return not value or (value.isascii() and value.isdecimal())
