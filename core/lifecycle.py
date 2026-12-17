"""Quy định trạng thái và vòng đời của một phiên chạy Core."""
import logging
from enum import StrEnum

from state.session import Session
from system.clock import now, wall_now

log = logging.getLogger("coc.LIFECYCLE")
session_log = logging.getLogger("coc.SESSION")

class Status(StrEnum):
    """Các trạng thái mà vòng lặp và bộ điều khiển đầu vào cùng sử dụng."""
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPING = "STOPPING"
    ERROR = "ERROR"

class Lifecycle:
    """Quản lý một phiên chạy, điều phối chuẩn bị thiết bị và dọn tài nguyên khi dừng."""
    def __init__(self, timestamp=wall_now, elapsed_clock=now, *, prepare=None, cleanup=None):
        """Khởi tạo Core ở trạng thái dừng, với đồng hồ và hai hàm chuẩn bị, dọn dẹp tùy chọn."""
        self.status = Status.STOPPED
        self.session: Session | None = None
        self._timestamp = timestamp
        self._clock = elapsed_clock
        self._started_at = 0.0
        self._loop_active = False
        self._prepare = prepare
        self._cleanup = cleanup

    def claim_loop(self) -> None:
        """Đánh dấu vòng điều khiển đang chạy; từ chối gọi lồng trên cùng Lifecycle."""
        if self._loop_active:
            raise RuntimeError("run_loop đã chạy trên Lifecycle này; không thể gọi lồng.")
        self._loop_active = True

    def release_loop(self) -> None:
        """Bỏ cờ vòng điều khiển để lần chạy sau có thể bắt đầu."""
        self._loop_active = False

    def _change(self, status: Status) -> None:
        """Ghi log chuyển trạng thái rồi cập nhật trạng thái hiện tại."""
        log.info("%s → %s", self.status, status)
        self.status = status

    def start(self) -> None:
        """Chuẩn bị thiết bị và tạo phiên mới nếu Core đang dừng và đã sẵn sàng."""
        if self.status is Status.STOPPED and (self._prepare is None or self._prepare()):
            session = Session(started_at=self._timestamp())
            self._started_at = self._clock()
            self._change(Status.STARTING)
            self.session = session
            self._change(Status.RUNNING)
            session_log.info("Bắt đầu phiên %s", session.id[:8])

    def pause(self) -> None:
        """Tạm dừng một phiên đang chạy mà không kết thúc phiên."""
        if self.status is Status.RUNNING:
            self._change(Status.PAUSED)

    def resume(self) -> None:
        """Kiểm tra lại thiết bị trước khi tiếp tục phiên đang tạm dừng."""
        if self.status is Status.PAUSED and (self._prepare is None or self._prepare()):
            self._change(Status.RUNNING)

    def stop(self) -> None:
        """Chốt thời gian, thống kê phiên và giải phóng tài nguyên; không đóng MEmu."""
        if self.status in (Status.RUNNING, Status.PAUSED, Status.ERROR):
            self._change(Status.STOPPING)
            session = self.session
            if session is not None:
                session.ended_at = self._timestamp()
                session_log.info(
                    "Kết thúc phiên %s | Vòng hoàn thành: %d | Lỗi: %d | Thời gian: %.3f giây",
                    session.id, session.iterations, session.errors, self._clock() - self._started_at,
                )
            self._change(Status.STOPPED)
            if self._cleanup is not None:
                self._cleanup()

    def fail(self, error: Exception) -> None:
        """Ghi lỗi của phiên đang chạy và chuyển Core sang trạng thái ERROR."""
        if self.status is Status.RUNNING and self.session is not None:
            self.session.errors += 1
            self.session.last_error = f"{type(error).__name__}: {error}"
            self._change(Status.ERROR)
