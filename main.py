import logging
import sys
from pathlib import Path

from core.lifecycle import Lifecycle
from core.loop import run_loop
from system.config import Config
from system.logger import configure

def idle_step() -> None:
    """M1 chỉ kiểm tra vòng đời, không thực hiện nghiệp vụ game."""

def main() -> int:
    if sys.platform != "win32" or not sys.stdin.isatty():
        print("Hãy chạy run.bat trong cửa sổ console Windows.")
        return 2

    import msvcrt

    def read_key() -> str:
        if not msvcrt.kbhit():
            return ""
        key = msvcrt.getwch()
        if key in ("\x00", "\xe0"):
            msvcrt.getwch()
            return ""
        return key

    config = Config()
    configure(config, Path(__file__).with_name("coc_core.log"))
    log = logging.getLogger("coc.CORE")
    log.info("S: Start | P: Pause | R: Resume | T: Stop | Q: Quit")
    lifecycle = Lifecycle()
    try:
        run_loop(lifecycle, idle_step, read_key, config.loop_interval_ms)
    except KeyboardInterrupt:
        log.info("Đã nhận Ctrl+C")
    finally:
        log.info("Đã đóng CoC Core")
        logging.shutdown()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
