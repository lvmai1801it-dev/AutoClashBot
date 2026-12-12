from dataclasses import dataclass

@dataclass(frozen=True)
class Config:
    loop_interval_ms: int = 500
    log_level: str = "INFO"
    log_to_file: bool = True

    def __post_init__(self):
        if type(self.loop_interval_ms) is not int or self.loop_interval_ms <= 0:
            raise ValueError("Chu kỳ phải là số nguyên dương (ms).")
        if self.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            raise ValueError("Mức log phải là DEBUG, INFO, WARNING hoặc ERROR.")
        if type(self.log_to_file) is not bool:
            raise ValueError("log_to_file phải là True hoặc False.")
