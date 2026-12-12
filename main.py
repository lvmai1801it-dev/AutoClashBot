import logging
import sys
from pathlib import Path

from core.lifecycle import Lifecycle
from core.loop import run_loop
from device.capture import Capture
from device.memu import Device
from system.config import Config
from system.logger import configure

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

    try:
        config = Config.from_env()
    except ValueError as error:
        print(f"Cấu hình không hợp lệ: {error}", file=sys.stderr)
        return 2
    configure(config, Path(__file__).with_name("coc_core.log"))
    log = logging.getLogger("coc.CORE")
    log.info("S: Start | P: Pause | R: Resume | T: Stop | Q: Quit")
    device = Device(config.memuc_path, config.memu_index)
    capture = Capture()

    def prepare_device() -> bool:
        try:
            capture.prepare(device.check().render)
        except (OSError, RuntimeError) as error:
            capture.close()
            logging.getLogger("coc.CAPTURE").error("%s", error)
            return False
        return True

    def capture_step() -> None:
        try:
            frame = capture.grab(device.check().render)
        except BaseException:
            capture.close()
            raise
        log.debug("Frame %d, %.3f ms", frame.id, frame.duration_ns / 1_000_000)

    def stop_device() -> None:
        try:
            capture.close()
        finally:
            device.close()

    lifecycle = Lifecycle(prepare=prepare_device, cleanup=stop_device)
    try:
        run_loop(lifecycle, capture_step, read_key, config.loop_interval_ms)
    except KeyboardInterrupt:
        log.info("Đã nhận Ctrl+C")
    finally:
        log.info("Đã đóng CoC Core")
        logging.shutdown()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
