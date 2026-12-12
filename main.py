import logging
import sys
from pathlib import Path

from core.lifecycle import Lifecycle, Status
from core.loop import run_loop
from device.capture import Capture, EmptyFrameError
from device.input import InputController
from device.memu import Device
from system.config import Config
from system.logger import configure

MAX_EMPTY_FRAMES = 3
_M4_INPUT_ACCEPTED = False  # MEmu Qt giữ Win32 mouse capture giữa DOWN và UP.

def input_for(device: Device, lifecycle: Lifecycle) -> InputController:
    """Không cấp input cho Core khi chưa đạt tiêu chí không giữ chuột."""
    if not _M4_INPUT_ACCEPTED:
        raise RuntimeError("M4 chưa nghiệm thu: RenderWindowWindow giữ quyền bắt chuột.")
    return InputController(device, lambda: lifecycle.status is Status.RUNNING)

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
    capture_log = logging.getLogger("coc.CAPTURE")
    empty_frames = 0

    def prepare_device() -> bool:
        nonlocal empty_frames
        try:
            capture.prepare(device.check().render)
        except (OSError, RuntimeError) as error:
            capture.close()
            capture_log.error("%s", error)
            return False
        empty_frames = 0
        return True

    def capture_step() -> None:
        nonlocal empty_frames
        try:
            hwnd = device.check().render
            if hwnd != capture.hwnd:
                empty_frames = 0
            frame = capture.grab(hwnd)
        except EmptyFrameError as error:
            empty_frames += 1
            if empty_frames == MAX_EMPTY_FRAMES:
                capture.close()
                raise RuntimeError(f"{empty_frames} frame bất thường liên tiếp: {error}") from None
            capture_log.warning("Frame bất thường (%d/%d), bỏ qua.", empty_frames, MAX_EMPTY_FRAMES)
            return
        except BaseException:
            capture.close()
            raise
        if empty_frames:
            empty_frames = 0
            capture_log.info("Đã nhận lại frame hợp lệ.")
        log.debug("Frame %d, %.3f ms", frame.id, frame.duration_ns / 1_000_000)

    def stop_device() -> None:
        nonlocal empty_frames
        empty_frames = 0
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
