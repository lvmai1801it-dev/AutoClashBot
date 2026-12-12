import logging
from enum import StrEnum

from state.session import Session
from system.clock import wall_now

log = logging.getLogger("coc.LIFECYCLE")

class Status(StrEnum):
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPING = "STOPPING"
    ERROR = "ERROR"

class Lifecycle:
    def __init__(self, timestamp=wall_now):
        self.status = Status.STOPPED
        self.session: Session | None = None
        self._timestamp = timestamp

    def _change(self, status: Status) -> None:
        log.info("%s → %s", self.status, status)
        self.status = status

    def start(self) -> None:
        if self.status is Status.STOPPED:
            session = Session(started_at=self._timestamp())
            self._change(Status.STARTING)
            self.session = session
            self._change(Status.RUNNING)

    def pause(self) -> None:
        if self.status is Status.RUNNING:
            self._change(Status.PAUSED)

    def resume(self) -> None:
        if self.status is Status.PAUSED:
            self._change(Status.RUNNING)

    def stop(self) -> None:
        if self.status in (Status.RUNNING, Status.PAUSED, Status.ERROR):
            self._change(Status.STOPPING)
            if self.session is not None:
                self.session.ended_at = self._timestamp()
            self._change(Status.STOPPED)

    def fail(self, error: Exception) -> None:
        if self.status is Status.RUNNING and self.session is not None:
            self.session.errors += 1
            self.session.last_error = f"{type(error).__name__}: {error}"
            self._change(Status.ERROR)
