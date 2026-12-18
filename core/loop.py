"""Điều phối phím điều khiển và lịch chạy từng bước của Core."""
import logging
from collections.abc import Callable
from time import perf_counter

from core.lifecycle import Lifecycle, Status
from system.clock import now, sleep

log = logging.getLogger("coc.CORE")

def run_once(lifecycle: Lifecycle, step: Callable[[], None], clock=now, *, cancel_pending=None) -> bool:
    """Thực hiện một bước khi Core đang chạy; chỉ đếm bước hoàn thành và ghi thời gian xử lý."""
    session = lifecycle.session
    if lifecycle.status is not Status.RUNNING or session is None:
        return False
    started = clock()
    try:
        step()
    except Exception as error:
        if (isinstance(error, InterruptedError) and cancel_pending is not None
                and cancel_pending() and not getattr(error, "__notes__", ())):
            return False
        lifecycle.fail(error)
        log.exception("Vòng xử lý gặp lỗi")
        return False
    finally:
        session.last_iteration_ms = (clock() - started) * 1000
    session.iterations += 1
    log.debug("Vòng %d hoàn thành trong %.2f ms", session.iterations, session.last_iteration_ms)
    return True

def run_loop(
    lifecycle: Lifecycle,
    step: Callable[..., None],
    read_key: Callable[[], str],
    interval_ms: int,
    *,
    clock=now,
    wait=sleep,
    max_ticks: int | None = None,
    cooperative: bool = False,
) -> None:
    """Poll phím và chạy bước theo nhịp; chế độ hợp tác chuyển yêu cầu hủy vào bước đang chạy."""
    controls = {"s": lifecycle.start, "p": lifecycle.pause,
                "r": lifecycle.resume, "t": lifecycle.stop}
    pending = ""
    pressed_at = 0.0

    def cancelled() -> bool:
        """Ghi nhớ phím Pause, Stop hoặc Quit để áp dụng sau khi bước hiện tại dọn xong."""
        nonlocal pending, pressed_at
        if not pending and (key := read_key().lower()) in ("p", "t", "q"):
            pending = key
            pressed_at = perf_counter()
        return bool(pending)

    def cooperative_step():
        """Chạy bước hiện tại với hàm kiểm tra yêu cầu hủy."""
        step(cancelled)

    interval = interval_ms / 1000
    lifecycle.claim_loop()
    try:
        next_tick = clock()
        ticks = 0
        while pending or max_ticks is None or ticks < max_ticks:
            # Chỉ áp dụng P/T/Q sau khi thao tác đã cleanup và trả quyền.
            if pending:
                key, key_at = pending, pressed_at
            else:
                key, key_at = read_key().lower(), perf_counter()
            pending = ""
            if key == "q":
                break
            if key in controls:
                before = lifecycle.status
                controls[key]()
                if key in ("p", "t"):
                    log.info("[INPUT] key=%s latency_ms=%.1f status=%s", key,
                             (perf_counter() - key_at) * 1000, lifecycle.status)
                if lifecycle.status is Status.RUNNING and before is not Status.RUNNING:
                    next_tick = clock()
            current = clock()
            if current >= next_tick:
                if cooperative:
                    run_once(lifecycle, cooperative_step, clock, cancel_pending=lambda: pending)
                else:
                    run_once(lifecycle, step, clock)
                ticks += 1
                next_tick = max(current + interval, clock())
            if pending:
                continue
            if max_ticks is None or ticks < max_ticks:
                wait(min(0.05, max(0.001, next_tick - clock())))
    finally:
        try:
            lifecycle.stop()
        finally:
            lifecycle.release_loop()
