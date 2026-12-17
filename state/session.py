"""Kiểu dữ liệu thống kê riêng của một phiên Core."""
from collections import Counter
from dataclasses import dataclass, field
import logging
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
    partial_reasons: Counter = field(default_factory=Counter)
    farm_status: dict[str, str] = field(default_factory=dict)

    def mark_partial(self, reason):
        """Đếm đúng một trận chưa đạt và nguyên nhân chính."""
        self.stats["partial"] += 1
        self.partial_reasons[reason] += 1
        logging.getLogger("coc.ATTACK").warning("[PARTIAL] battle=%d search=%d reason=%s",
            self.stats["deployed"], self.stats["find"] + self.stats["next"], reason)

    def log_summary(self):
        """Ghi tổng số toàn phiên và bảng nguyên nhân chưa đạt."""
        log = logging.getLogger("coc.ATTACK")
        log.info("[SESSION] Final %s", " ".join(f"{k}={v}" for k, v in self.stats.items()))
        if self.partial_reasons:
            log.info("[PARTIAL] %s", " ".join(f"{k}={v}" for k, v in self.partial_reasons.most_common()))
