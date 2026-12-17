"""Điểm vào console Windows: đọc cấu hình, ghép các thành phần và chạy một chế độ đã chọn."""
import argparse
from dataclasses import replace
import logging
import sys
from time import perf_counter
from pathlib import Path

from core.lifecycle import Lifecycle, Status
from core.loop import run_loop
from device.capture import Capture, EmptyFrameError
from device.input import GuestInput
from device.memu import Device
from device.window import MinimizedWindow
from system.config import Config
from system.logger import configure

MAX_EMPTY_FRAMES = 3
def input_for(device: Device, lifecycle: Lifecycle) -> GuestInput:
    """Tạo điều khiển MEMUC guest input, chỉ cho phép gửi lệnh khi Lifecycle đang RUNNING."""
    return GuestInput(device, lambda: lifecycle.status is Status.RUNNING)

def main(argv=()) -> int:
    """Kiểm tra tham số, mở phiên console Windows và điều phối chụp, nhận diện hoặc thao tác cho đến khi thoát."""
    parser = argparse.ArgumentParser(description="AutoClashBot 860x732")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--observe", action="store_true", help="Chỉ nhận diện; không gửi thao tác")
    mode.add_argument("--attack", action="store_true", help="Chạy Battle thường trên tài khoản đang mở")
    mode.add_argument("--search-only", action="store_true", help="Chỉ OCR đối thủ, không triển khai quân")
    mode.add_argument("--storage", action="store_true", help="Đọc tài nguyên và sức chứa ở làng; không đánh")
    parser.add_argument("--auto-start", action="store_true", help="Start once; exit on Stop, completion or error")
    parser.add_argument("--debug-log", action="store_true", help="Enable extra diagnostics (DebugLog)")
    parser.add_argument("--evidence-dir", type=Path, help="Enable image diagnostics in this folder (DebugLogImg)")
    parser.add_argument("--model", type=Path, help="Đường dẫn deploy_zone.onnx")
    parser.add_argument("--max-battles", type=int, help="Giới hạn số lần xác nhận tìm trận trong phiên")
    parser.add_argument("--manual-rewards", action="store_true", help="Không tự chọn phần thưởng")
    parser.add_argument("--min-gold", type=int, default=50000)
    parser.add_argument("--min-elixir", type=int, default=50000)
    parser.add_argument("--min-dark", type=int, default=0)
    parser.add_argument("--loot-mode", choices=("and", "or"), default="and")
    args = parser.parse_args(argv)
    loot_min = {"gold": args.min_gold, "elixir": args.min_elixir, "dark": args.min_dark}
    if any(v < 0 for v in loot_min.values()):
        parser.error("Ngưỡng loot không được âm.")
    if args.max_battles is not None and args.max_battles < 0:
        parser.error("--max-battles không được âm")
    search = args.attack or args.search_only
    if args.search_only and not (args.max_battles and args.max_battles > 0):
        parser.error("--search-only cần giới hạn --max-battles dương")
    if args.attack and args.max_battles is None:
        parser.error("--attack cần giới hạn --max-battles")
    battle_input = args.attack and args.max_battles != 0
    if battle_input and (not args.model or not args.model.is_file()):
        parser.error("--attack cần --model trỏ tới deploy_zone.onnx đã xác minh")

    if sys.platform != "win32" or not sys.stdin.isatty():
        print("Hãy chạy run.bat trong cửa sổ console Windows.")
        return 2

    if args.auto_start and not (args.storage or (search and args.max_battles is not None)):
        parser.error("--auto-start requires --storage or bounded --attack")
    import msvcrt
    auto_start = args.auto_start
    exit_code = 0

    def read_key() -> str:
        """Đọc phím không chặn; ở chế độ tự chạy, phát Start một lần và thoát theo kết quả phiên."""
        nonlocal auto_start, exit_code
        if auto_start:
            auto_start = False
            return "s"
        if args.auto_start and lifecycle.status in (Status.STOPPED, Status.ERROR):
            exit_code = int(lifecycle.status is Status.ERROR or lifecycle.session is None)
            return "q"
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
    if (search or args.storage) and config.memu_index is None:
        parser.error("--attack/--storage require AUTOCLASH_MEMU_INDEX")
    if args.debug_log:
        config = replace(config, log_level="DEBUG")
    configure(config, Path(__file__).with_name("coc_core.log"))
    log = logging.getLogger("coc.CORE")
    log.info("S: Start | P: Pause | R: Resume | T: Stop | Q: Quit")
    device = Device(config.memuc_path, config.memu_index)
    capture = Capture()
    capture_log = logging.getLogger("coc.CAPTURE")
    empty_frames = 0
    restore = None
    feature = feature_session = vision = controller = None
    if args.observe or search or args.storage:
        try:
            from features.attack import Attack
            from features.storage import StorageScan
            from vision.screen import Screen
            vision = Screen(args.model if battle_input else None)
            vision.evidence_dir = args.evidence_dir
        except (ImportError, OSError, RuntimeError) as error:
            log.error("Không nạp được Vision M5: %s", error)
            return 2

    def prepare_device() -> bool:
        """Xác minh lại render và bộ đệm trước Start hoặc Resume, làm mới dữ liệu tạm của tính năng."""
        nonlocal empty_frames
        try:
            capture.prepare(device.check().render)
        except MinimizedWindow:
            # Defer restore to the cancellable run loop, including on Resume.
            pass
        except (OSError, RuntimeError) as error:
            capture.close()
            capture_log.error("%s", error)
            return False
        empty_frames = 0
        if feature is not None:
            feature.fresh()
        return True

    def begin_restore(main):
        """Chỉ xếp hàng một lần restore; giữ Session, ngân sách và thao tác chờ."""
        nonlocal restore
        foreground = device.restore_main(main)
        restore = (main, foreground, perf_counter() + 4, False)
        capture.close()
        if feature is not None:
            feature.fresh()
            if not args.storage and feature.pending:
                feature.pending.can_retry = None
                feature.menu_attempts = 0
        capture_log.info("MEmu minimized: main=0x%X foreground=0x%X; input blocked.", main, foreground)

    def capture_step(cancelled=None) -> None:
        """Chụp một frame hợp lệ và chuyển cho tính năng của phiên; dừng khi tính năng báo hoàn thành."""
        nonlocal empty_frames, feature, feature_session, restore
        if cancelled and cancelled():
            return
        try:
            if restore:
                main, foreground, deadline, lowered = restore
                if perf_counter() >= deadline:
                    raise RuntimeError("MEmu background restore timed out; no input retry.")
                device.windows.background(main, device.instance.pid)
                device.windows.require_visible(main)
                if not lowered:
                    device.windows.lower_background(main, device.instance.pid)
                    restore = (main, foreground, deadline, True)
                    return
                try:
                    window = (device.reacquire(main) if capture.hwnd is None else
                              device.windows.validate(device.window, device.instance.pid))
                    frame = capture.grab(window.render)
                except (OSError, RuntimeError) as error:
                    # Renderer can reappear a tick later than the main HWND.
                    capture_log.debug("Waiting for recovered renderer: %s", error)
                    return
            else:
                hwnd = device.check().render
                if hwnd != capture.hwnd:
                    empty_frames = 0
                frame = capture.grab(hwnd)
        except MinimizedWindow as error:
            if not restore:
                begin_restore(error.main)
            return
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
        if restore:
            after = device.windows.background(main, device.instance.pid)
            try:
                device.windows.require_visible(main)
            except MinimizedWindow:
                return
            capture_log.info("MEmu background restored: frame=%d time=%d foreground=0x%X→0x%X.",
                             frame.id, frame.started_ns, foreground, after)
            restore = None
        if empty_frames:
            empty_frames = 0
            capture_log.info("Đã nhận lại frame hợp lệ.")
        log.debug("Frame %d, %.3f ms", frame.id, frame.duration_ns / 1_000_000)
        if vision is not None:
            if feature_session is not lifecycle.session:
                feature_session = lifecycle.session
                storage = StorageScan(vision, controller, feature_session) if controller else None
                feature = (storage if args.storage else
                           Attack(vision, controller, args.max_battles,
                                  reward_currency=not (args.manual_rewards or args.search_only), loot_min=loot_min,
                                  zoom_out=controller.zoom_out if battle_input else None, storage=storage,
                                  search_only=args.search_only, loot_mode=args.loot_mode))
            try:
                done = feature.step(frame, cancelled or (lambda: False))
            except MinimizedWindow as error:
                if not cancelled or not cancelled():
                    begin_restore(error.main)
                return
            if done:
                if args.attack:
                    log.info("Đã đạt giới hạn phiên: %d/%d chu kỳ", feature.completed, feature.started)
                lifecycle.stop()

    def stop_device() -> None:
        """Nhả bộ đệm ảnh và tham chiếu MEmu, không tắt game hay trình giả lập."""
        nonlocal empty_frames, restore
        empty_frames = 0
        restore = None
        try:
            capture.close()
        finally:
            device.close()

    lifecycle = Lifecycle(prepare=prepare_device, cleanup=stop_device)
    if search or args.storage:
        controller = input_for(device, lifecycle)
    try:
        interval = 125 if vision is not None else config.loop_interval_ms
        run_loop(lifecycle, capture_step, read_key, interval, cooperative=True)
    except KeyboardInterrupt:
        log.info("Đã nhận Ctrl+C")
    finally:
        log.info("Đã đóng CoC Core")
        logging.shutdown()
    return exit_code

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
