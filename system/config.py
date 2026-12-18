"""Đọc và xác minh thiết lập Core và MEmu mà không thay đổi cấu hình giả lập."""
import json
import os
from pathlib import Path
from types import SimpleNamespace
from dataclasses import dataclass

PROJECT_DIR = Path(__file__).resolve().parents[1]
LOG_DIR = PROJECT_DIR / "logs"
DEBUG_IMAGE_DIR = PROJECT_DIR / "debug_images"

@dataclass(frozen=True)
class Config:
    """Thiết lập bất biến cho nhịp Core, log và đường dẫn, index MEMUC."""
    loop_interval_ms: int = 500
    log_level: str = "INFO"
    log_to_file: bool = True
    memuc_path: str | None = None
    memu_index: int | None = None

    @classmethod
    def from_env(cls):
        """Đọc cấu hình MEmu từ biến môi trường; kiểm tra index phải là số nguyên không âm."""
        raw_index = os.environ.get("AUTOCLASH_MEMU_INDEX", "").strip()
        if raw_index and not (raw_index.isascii() and raw_index.isdecimal()):
            raise ValueError("AUTOCLASH_MEMU_INDEX phải là số nguyên không âm.")
        return cls(memuc_path=os.environ.get("AUTOCLASH_MEMUC", "").strip() or None,
                   memu_index=int(raw_index) if raw_index else None)

    def __post_init__(self):
        """Từ chối thiết lập nhịp, mức log và kiểu giá trị không hợp lệ."""
        if type(self.loop_interval_ms) is not int or self.loop_interval_ms <= 0:
            raise ValueError("Chu kỳ phải là số nguyên dương (ms).")
        if self.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            raise ValueError("Mức log phải là DEBUG, INFO, WARNING hoặc ERROR.")
        if type(self.log_to_file) is not bool:
            raise ValueError("log_to_file phải là True hoặc False.")
        if self.memu_index is not None and (type(self.memu_index) is not int or self.memu_index < 0):
            raise ValueError("Index MEmu phải là số nguyên không âm.")


FARM_RESOURCES = ("gold", "elixir", "dark")

GUI_DEFAULTS = {
    "mode": "storage", "loot_mode": "or", "min_gold": 500000,
    "min_elixir": 500000, "min_dark": 5000, "max_battles": 10,
    "model": "", "evidence_dir": "", "debug_log": False,
    "debug_image": False, "auto_restore": True, "memu_index": None, "repeat_search": False,
    "sides": "single", "batch_size": 8, "tap_gap_ms": 20,
    "smart_farm_enabled": False, "ignore_reached_resources": True, "stop_when_targets_reached": True,
    **{f"farm_{key}_enabled": True for key in FARM_RESOURCES},
    **{f"farm_{key}_target": 100 for key in FARM_RESOURCES},
}


def validate_options(args, config):
    """Áp cùng giới hạn an toàn cho tùy chọn CLI và GUI trước khi chạy."""
    if args.evidence_dir is not None and args.evidence_dir.resolve().is_relative_to(LOG_DIR.resolve()):
        raise ValueError("Thư mục logs chỉ dành cho log chữ. Chọn thư mục khác để lưu ảnh debug.")
    if min(args.min_gold, args.min_elixir, args.min_dark) < 0:
        raise ValueError("Ngưỡng loot không được âm.")
    if args.max_battles is not None and args.max_battles < 0:
        raise ValueError("Giới hạn lượt tìm không được âm.")
    if args.search_only and not args.max_battles:
        raise ValueError("Search Only cần giới hạn lượt tìm dương.")
    if args.attack and args.max_battles is None:
        raise ValueError("Auto Attack cần giới hạn lượt tìm.")
    if args.attack and args.max_battles and (not args.model or not args.model.is_file()):
        raise ValueError("Auto Attack cần file deploy_zone.onnx hợp lệ.")
    if getattr(args, "sides", "single") not in ("single", "two", "three", "all"):
        raise ValueError("Chế độ cạnh thả phải là single, two, three hoặc all.")
    batch = getattr(args, "batch_size", 8)
    if type(batch) is not int or not 1 <= batch <= 16:
        raise ValueError("Batch tap phải là số nguyên từ 1 đến 16.")
    gap = getattr(args, "tap_gap_ms", 20)
    if type(gap) is not int or not 0 <= gap <= 100:
        raise ValueError("Khoảng cách tap phải là số nguyên từ 0 đến 100 ms.")
    search = args.attack or args.search_only
    if (search or args.storage) and config.memu_index is None:
        raise ValueError("Chọn đúng MEmu đang chạy hoặc đặt AUTOCLASH_MEMU_INDEX.")
    if args.auto_start and not (args.storage or search):
        raise ValueError("--auto-start cần --storage, --search-only hoặc --attack.")


def read_gui(path):
    """Đọc một tệp JSON thiết lập; tệp chưa tồn tại thì dùng mặc định."""
    if not path.exists():
        return GUI_DEFAULTS.copy()
    data = json.loads(path.read_text("utf8"))
    if not isinstance(data, dict):
        raise ValueError("Cấu hình GUI không phải một bảng JSON.")
    return {key: data.get(key, default) for key, default in GUI_DEFAULTS.items()}


def save_gui(path, values):
    """Lưu duy nhất cấu hình người dùng, không lưu PID/HWND hay trạng thái runtime."""
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    pending.replace(path)


def gui_options(values, config):
    """Chuyển ô nhập thành tùy chọn production; đọc làng dùng ngân sách bằng 0."""
    for name in ("min_gold", "min_elixir", "min_dark", "max_battles"):
        raw = str(values[name]).strip()
        if not (raw.isascii() and raw.isdecimal()):
            raise ValueError("Ngưỡng tài nguyên và giới hạn lượt tìm phải là số nguyên không âm.")
    mode = values["mode"]
    if mode not in ("storage", "search", "attack") or values["loot_mode"] not in ("and", "or"):
        raise ValueError("Chế độ hoặc phép lọc không hợp lệ.")
    if mode != "storage" and not int(values["max_battles"]):
        raise ValueError("Đặt giới hạn lượt tìm dương cho chế độ này.")
    flags = ("smart_farm_enabled", "ignore_reached_resources", "stop_when_targets_reached",
             *(f"farm_{key}_enabled" for key in FARM_RESOURCES))
    if any(type(values.get(key, GUI_DEFAULTS[key])) is not bool for key in flags):
        raise ValueError("Công tắc Smart Farm không hợp lệ.")
    targets = {}
    for key in FARM_RESOURCES:
        raw = str(values.get(f"farm_{key}_target", 100)).strip()
        if not (raw.isascii() and raw.isdecimal() and len(raw) <= 3 and 1 <= int(raw) <= 100):
            raise ValueError("Mục tiêu kho phải là số nguyên từ 1 đến 100%.")
        if values.get(f"farm_{key}_enabled", True):
            targets[key] = int(raw)
    if values.get("smart_farm_enabled") and not targets:
        raise ValueError("Smart Farm cần ít nhất một tài nguyên.")
    opts = SimpleNamespace(
        sides=values.get("sides", "single"), batch_size=values.get("batch_size", 8),
        tap_gap_ms=values.get("tap_gap_ms", 20),
        observe=False, storage=False, attack=mode != "search", search_only=mode == "search",
        max_battles=0 if mode == "storage" else int(values["max_battles"]),
        min_gold=int(values["min_gold"]), min_elixir=int(values["min_elixir"]),
        min_dark=int(values["min_dark"]), loot_mode=values["loot_mode"],
        model=Path(values["model"]).expanduser() if values["model"].strip() else None,
        evidence_dir=(Path(values["evidence_dir"]).expanduser() if values["evidence_dir"].strip()
                      else DEBUG_IMAGE_DIR) if values["debug_image"] else None,
        auto_restore=values["auto_restore"], manual_rewards=False, auto_start=False,
        repeat_search=mode == "attack" and values.get("repeat_search") is True,
        farm_targets=targets if values.get("smart_farm_enabled") and mode != "search" else None,
        ignore_reached_resources=values.get("ignore_reached_resources", True),
        stop_when_targets_reached=values.get("stop_when_targets_reached", True),
    )
    validate_options(opts, config)
    return opts
