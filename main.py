"""Điểm vào AutoClashBot; GUI mặc định hoặc CLI production khi có tham số."""
import argparse
from dataclasses import replace
import logging
from pathlib import Path
import sys

from core.lifecycle import Status
from core.runtime import Runtime
from system.config import Config, validate_options
from system.logger import configure


def parse_cli(argv):
    """Đọc tham số CLI và dùng chung các điều kiện an toàn với GUI."""
    parser = argparse.ArgumentParser(description="AutoClashBot 860x732")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--observe", action="store_true", help="Chỉ nhận diện; không gửi thao tác")
    mode.add_argument("--attack", action="store_true", help="Chạy Battle thường trên tài khoản đang mở")
    mode.add_argument("--search-only", action="store_true", help="Chỉ OCR đối thủ, không triển khai quân")
    mode.add_argument("--storage", action="store_true", help="Đọc tài nguyên và sức chứa ở làng")
    parser.add_argument("--auto-start", action="store_true", help="Start một lần rồi thoát khi xong hoặc lỗi")
    parser.add_argument("--debug-log", action="store_true", help="Bật log chẩn đoán")
    parser.add_argument("--evidence-dir", type=Path, help="Bật lưu ảnh chẩn đoán vào thư mục")
    parser.add_argument("--model", type=Path, help="Đường dẫn deploy_zone.onnx")
    parser.add_argument("--max-battles", type=int, help="Giới hạn lượt tìm, tính cả Find và Next")
    parser.add_argument("--manual-rewards", action="store_true", help="Không tự chọn phần thưởng")
    parser.add_argument("--min-gold", type=int, default=50000)
    parser.add_argument("--min-elixir", type=int, default=50000)
    parser.add_argument("--min-dark", type=int, default=0)
    parser.add_argument("--loot-mode", choices=("and", "or"), default="and")
    parser.add_argument("--sides", choices=("single", "two", "three", "all"), default="single",
                        help="Số cạnh thả AllTroops; mặc định một cạnh (Single Side)")
    parser.add_argument("--batch-size", type=int, default=8, help="Số tap tối đa mỗi batch MEMUC (1-16)")
    parser.add_argument("--tap-gap-ms", type=int, default=40, help="Khoảng cách giữa các tap trong batch (0-100ms)")
    args = parser.parse_args(argv)
    try:
        config = Config.from_env()
        validate_options(args, config)
    except ValueError as error:
        parser.error(str(error))
    return args, replace(config, log_level="DEBUG") if args.debug_log else config


def run_cli(args, config):
    """Giữ các phím điều khiển Windows và mã thoát của phiên CLI tự chạy."""
    if sys.platform != "win32" or not sys.stdin.isatty():
        print("Hãy chạy run.bat trong cửa sổ console Windows.")
        return 2
    import msvcrt

    log = logging.getLogger("coc.CORE")
    configure(config)
    log.info("S: Start | P: Pause | R: Resume | T: Stop | Q: Quit")
    try:
        runtime = Runtime(config, args)
    except (ImportError, OSError, RuntimeError) as error:
        log.error("Không nạp được runtime: %s", error)
        return 2
    auto_start, exit_code = args.auto_start, 0

    def read_key():
        """Đọc một phím không chặn hoặc phát Start/Quit cho phiên tự chạy."""
        nonlocal auto_start, exit_code
        if auto_start:
            auto_start = False
            return "s"
        lifecycle = runtime.lifecycle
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
        runtime.run(read_key)
    except KeyboardInterrupt:
        log.info("Đã nhận Ctrl+C")
    finally:
        log.info("Đã đóng CoC Core")
        logging.shutdown()
    return exit_code


def main(argv=()):
    """Mở GUI khi không có tham số; mọi chế độ CLI giữ điểm vào cũ."""
    if argv:
        return run_cli(*parse_cli(argv))
    from gui.app import run_gui
    run_gui()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
