"""Kiểu dữ liệu thống kê riêng của một phiên Core."""
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

@dataclass
class Session:
    """Lưu thời điểm, mã phiên, số vòng, số lỗi và lần xử lý gần nhất."""
    started_at: datetime
    id: str = field(default_factory=lambda: uuid4().hex, init=False)
    ended_at: datetime | None = None
    iterations: int = 0
    last_iteration_ms: float = 0.0
    errors: int = 0
    last_error: str | None = None
    resources: dict[str, int | None] = field(default_factory=dict)
    stats: dict[str, int] = field(default_factory=lambda: dict.fromkeys(
        ("find", "next", "seen", "accept", "reject", "unreadable", "deployed", "completed", "partial"), 0))
