from datetime import datetime
from time import monotonic as now, sleep

def wall_now() -> datetime:
    """Thời điểm ghi nhận, không dùng để đo khoảng cách."""
    return datetime.now().astimezone()
