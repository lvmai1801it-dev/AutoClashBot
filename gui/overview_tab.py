"""Hiển thị ảnh chụp trạng thái phiên; không tự đọc game hay OCR."""
import tkinter as tk
from tkinter import ttk

FARM_LABELS = {
    "FULL": ("Đầy", "#14723b"), "REACHED": ("Đạt mục tiêu", "#14723b"),
    "FARMING": ("Đang farm", "#a34c00"), "UNKNOWN": ("Chưa xác minh", "#606770"),
    "DISABLED": ("Không chọn", "#606770"),
}


class OverviewTab:
    """Trình bày tài nguyên, thời gian chạy và thống kê phiên."""

    def __init__(self, parent):
        """Tạo các nhóm thông tin và để trống số liệu chưa có."""
        self.frame = ttk.Frame(parent, padding=16)
        self.frame.columnconfigure((0, 1), weight=1, uniform="overview")
        self.status = tk.StringVar(self.frame, "--")
        ttk.Label(self.frame, textvariable=self.status, font=("Segoe UI", 12, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12),
        )

        storage = ttk.LabelFrame(self.frame, text="Tài nguyên", padding=12)
        storage.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        storage.columnconfigure((1, 2), weight=1)
        ttk.Label(storage, text="Hiện tại").grid(row=0, column=1, sticky="e")
        ttk.Label(storage, text="Tối đa").grid(row=0, column=2, sticky="e")
        self.resources = {}
        self.farm_titles = {}
        for row, (key, title) in enumerate(
            (("gold", "Vàng"), ("elixir", "Dầu tím"), ("dark", "Dầu đen")), 1
        ):
            ttk.Label(storage, text=title).grid(row=row * 2 - 1, column=0, sticky="w", pady=3)
            current = tk.StringVar(self.frame, "--")
            maximum = tk.StringVar(self.frame, "--")
            ttk.Label(storage, textvariable=current).grid(row=row * 2 - 1, column=1, sticky="e", padx=8)
            ttk.Label(storage, textvariable=maximum).grid(row=row * 2 - 1, column=2, sticky="e")
            farm = ttk.Label(storage)
            farm.grid(row=row * 2, column=0, columnspan=3, sticky="w")
            self.resources[key] = (current, maximum, farm)
            self.farm_titles[key] = title
        self.farm_hint = ttk.Label(storage, wraplength=275)
        self.farm_hint.grid(row=7, column=0, columnspan=3, sticky="w", pady=(6, 0))

        session = ttk.LabelFrame(self.frame, text="Thống kê phiên", padding=12)
        session.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        session.columnconfigure(0, weight=1)
        self.counters = {}
        for row, (key, title) in enumerate((
            ("elapsed", "Thời gian hoạt động"), ("started", "Lượt tìm đợt hiện tại"),
            ("total_searches", "Tổng lượt tìm (Find + Next)"),
            ("skipped", "Đối thủ bỏ qua"), ("deployed", "Trận đã triển khai"),
            ("completed", "Trận hoàn thành"), ("partial", "Trận chưa hoàn thành"),
            ("completion_rate", "Tỷ lệ hoàn thành"),
        )):
            value = tk.StringVar(self.frame, "--")
            ttk.Label(session, text=title).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Label(session, textvariable=value).grid(row=row, column=1, sticky="e", padx=(8, 0))
            self.counters[key] = value

        builders = ttk.LabelFrame(self.frame, text="Thợ và nghiên cứu", padding=12)
        builders.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        builders.columnconfigure((0, 1, 2), weight=1)
        self.builders = {}
        for column, (key, title) in enumerate(
            (("builder", "Thợ xây"), ("lab", "Phòng nghiên cứu"), ("pet", "Nhà thú cưng"))
        ):
            value = tk.StringVar(self.frame, "--")
            ttk.Label(builders, text=title).grid(row=0, column=column, sticky="w")
            ttk.Label(builders, textvariable=value).grid(row=1, column=column, sticky="w", pady=(4, 0))
            self.builders[key] = value

    def refresh(self, snapshot):
        """Cập nhật từ bản sao do runtime cung cấp; không suy đoán số 0."""
        self.status.set(snapshot.get("state") or "--")
        current = snapshot.get("resources", {})
        maximum = snapshot.get("maximum", {})
        statuses = snapshot.get("farm_status", {})
        for key, (current_label, max_label, farm_label) in self.resources.items():
            amount, capacity = current.get(key), maximum.get(key)
            current_label.set(_number(amount))
            max_label.set(_number(capacity))
            title, color = FARM_LABELS.get(statuses.get(key), ("", "#606770"))
            if title:
                ratio = (f"{amount / capacity:.2%}".replace(".", ",")
                         if amount is not None and amount >= 0 and capacity and capacity > 0 else "--")
                farm_label.configure(text=f"{ratio} · {title}", foreground=color)
            else:
                farm_label.configure(text="")
        needed = [self.farm_titles[key] for key, status in statuses.items() if status == "FARMING"]
        self.farm_hint.configure(text=(
            "Chưa xác minh đủ tài nguyên." if "UNKNOWN" in statuses.values() else
            "Mục tiêu hiện tại: " + ", ".join(needed) if needed else
            "Đã đạt tất cả mục tiêu farm." if statuses else ""
        ))

        counts = snapshot.get("counters", {})
        for key, label in self.counters.items():
            if key == "started" and counts.get("search_limit"):
                label.set(f"{_number(counts['batch_searches'])}/{_number(counts['search_limit'])}")
            elif key == "total_searches":
                label.set(_number(counts.get("started")))
            elif key == "completion_rate":
                deployed = counts.get("deployed", 0)
                label.set(f"{counts['completed'] / deployed:.1%}" if deployed else "--")
            elif key != "elapsed":
                label.set(_number(counts.get(key)))
        elapsed = snapshot.get("elapsed")
        if elapsed is None:
            self.counters["elapsed"].set("--")
        else:
            hours, seconds = divmod(max(0, int(elapsed)), 3600)
            minutes, seconds = divmod(seconds, 60)
            self.counters["elapsed"].set(f"{hours:02d}:{minutes:02d}:{seconds:02d}")

        builders = snapshot.get("builders", {})
        for key, label in self.builders.items():
            value = builders.get(key)
            label.set("--" if value is None else str(value))


def _number(value):
    """Định dạng số theo nhóm hàng nghìn; giữ dấu -- cho số chưa biết."""
    return "--" if value is None else f"{value:,}".replace(",", ".")
