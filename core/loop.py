import logging
from collections.abc import Callable

from core.lifecycle import Lifecycle, Status
from system.clock import now, sleep

log = logging.getLogger("coc.CORE")

def run_once(lifecycle: Lifecycle, step: Callable[[], None], clock=now) -> bool:
    """Thực hiện tối đa một vòng. Chỉ đếm vòng hoàn thành."""
    session = lifecycle.session
    if lifecycle.status is not Status.RUNNING or session is None:
        return False
    started = clock()
    try:
        step()
    except Exception as error:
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
    step: Callable[[], None],
    read_key: Callable[[], str],
    interval_ms: int,
    *,
    clock=now,
    wait=sleep,
    max_ticks: int | None = None,
) -> None:
    """Điều khiển một vòng lặp; kiểm tra phím ít nhất mỗi 50 ms khi rảnh."""
    controls = {"s": lifecycle.start, "p": lifecycle.pause,
                "r": lifecycle.resume, "t": lifecycle.stop}
    interval = interval_ms / 1000
    lifecycle.claim_loop()
    try:
        next_tick = clock()
        ticks = 0
        while max_ticks is None or ticks < max_ticks:
            key = read_key().lower()
            if key == "q":
                break
            if key in controls:
                before = lifecycle.status
                controls[key]()
                if lifecycle.status is Status.RUNNING and before is not Status.RUNNING:
                    next_tick = clock()
            current = clock()
            if current >= next_tick:
                run_once(lifecycle, step, clock)
                ticks += 1
                next_tick = max(current + interval, clock())
            if max_ticks is None or ticks < max_ticks:
                wait(min(0.05, max(0.001, next_tick - clock())))
    finally:
        try:
            lifecycle.stop()
        finally:
            lifecycle.release_loop()
