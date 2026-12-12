import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Config:
    loop_interval_ms: int = 500
    log_level: str = "INFO"
    log_to_file: bool = True
    memuc_path: str | None = None
    memu_index: int | None = None

    @classmethod
    def from_env(cls):
        raw_index = os.environ.get("AUTOCLASH_MEMU_INDEX", "").strip()
        if raw_index and not (raw_index.isascii() and raw_index.isdecimal()):
            raise ValueError("AUTOCLASH_MEMU_INDEX phải là số nguyên không âm.")
        return cls(memuc_path=os.environ.get("AUTOCLASH_MEMUC", "").strip() or None,
                   memu_index=int(raw_index) if raw_index else None)

    def __post_init__(self):
        if type(self.loop_interval_ms) is not int or self.loop_interval_ms <= 0:
            raise ValueError("Chu kỳ phải là số nguyên dương (ms).")
        if self.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            raise ValueError("Mức log phải là DEBUG, INFO, WARNING hoặc ERROR.")
        if type(self.log_to_file) is not bool:
            raise ValueError("log_to_file phải là True hoặc False.")
        if self.memu_index is not None and (type(self.memu_index) is not int or self.memu_index < 0):
            raise ValueError("Index MEmu phải là số nguyên không âm.")
