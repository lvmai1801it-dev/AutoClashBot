"""Lắp cùng một runtime production cho CLI và GUI, không sở hữu luồng giao diện."""
import logging

from core.lifecycle import Lifecycle, Status
from core.loop import run_loop
from device.frame_source import FrameSource
from device.input import GuestInput
from device.memu import Device
from device.window import MinimizedWindow

log = logging.getLogger("coc.CORE")


def cancel_never():
    """Không có lệnh hủy khi chạy từng bước trực tiếp."""
    return False


class Runtime:
    """Sở hữu Device, Vision và tính năng; chỉ truy cập trên luồng chạy bot."""

    def __init__(self, config, options, cancelled=cancel_never):
        """Nạp đúng một bộ Vision cho chế độ được chọn, chặn Start nếu đã yêu cầu đóng."""
        self.config, self.options = config, options
        self.cancelled = cancelled
        self.device = Device(config.memuc_path, config.memu_index)
        self.source = FrameSource(self.device, getattr(options, "auto_restore", True))
        self.lifecycle = Lifecycle(prepare=self.prepare, cleanup=self.cleanup)
        self.feature = self.feature_session = self.vision = self.controller = None
        self.render_size = None
        self.connection = "Đang kết nối"
        self.battle_input = options.attack and options.max_battles != 0
        if options.observe or options.attack or options.search_only or options.storage:
            from vision.screen import Screen
            self.vision = Screen(options.model if self.battle_input else None)

        if options.attack or options.search_only or options.storage:
            self.controller = GuestInput(self.device, lambda: self.lifecycle.status is Status.RUNNING)

    def prepare(self):
        """Xác minh frame source ở Start/Resume và bỏ kết quả nhận diện tạm."""
        if self.cancelled():
            return False
        try:
            self.source.prepare()
        except (OSError, RuntimeError) as error:
            self.source.close()
            self.connection = str(error)
            log.error("%s", error)
            return False
        if self.device.window:
            self.render_size = self.device.window.render_size
        self.connection = "Đã kết nối"
        if self.feature is not None:
            self.feature.fresh()
        return not self.cancelled()

    def _new_feature(self):
        """Chỉ tạo nghiệp vụ mới khi Lifecycle vừa tạo Session mới."""
        from features.attack import Attack
        from features.storage import StorageScan

        args = self.options
        self.feature_session = self.lifecycle.session
        if args.evidence_dir is not None:
            self.vision.evidence_dir = args.evidence_dir / self.feature_session.id
        storage = (StorageScan(self.vision, self.controller, self.feature_session,
                               getattr(args, "farm_targets", None)) if self.controller else None)
        if args.storage:
            return storage
        return Attack(self.vision, self.controller, args.max_battles,
                      reward_currency=not (args.manual_rewards or args.search_only),
                      loot_min={"gold": args.min_gold, "elixir": args.min_elixir, "dark": args.min_dark},
                      zoom_out=self.controller.zoom_out if self.battle_input else None,
                      storage=storage, search_only=args.search_only, loot_mode=args.loot_mode,
                      session=self.feature_session, repeat_search=getattr(args, "repeat_search", False),
                      total_search_limit=getattr(args, "total_search_limit", None),
                      ignore_reached=getattr(args, "ignore_reached_resources", True),
                      stop_when_reached=getattr(args, "stop_when_targets_reached", True),
                      sides_mode=getattr(args, "sides", "single"),
                      batch_size=getattr(args, "batch_size", 8),
                      tap_gap_ms=getattr(args, "tap_gap_ms", 40))

    def _restore(self, main):
        """Giữ hành động đang chờ xác minh nhưng cấm thử gửi lại sau restore."""
        if self.source.restore:
            return
        self.source.begin_restore(main)
        if self.feature is not None:
            self.feature.fresh()
            if not self.options.storage and self.feature.pending:
                self.feature.pending.can_retry = None
                self.feature.menu_attempts = 0

    def step(self, cancelled=cancel_never):
        """Chụp tối đa một ảnh rồi chuyển một bước cho tính năng production."""
        if cancelled():
            return
        try:
            frame = self.source.grab()
            if frame is None or cancelled():
                return
            self.render_size = (frame.width, frame.height)
            log.debug("Frame %d, %.3f ms", frame.id, frame.duration_ns / 1_000_000)
            if self.vision is None:
                return
            if self.feature_session is not self.lifecycle.session:
                self.feature = self._new_feature()
            if self.feature.step(frame, cancelled):
                if not self.options.storage and self.feature.limit and not self.feature.stop_reason:
                    used, limit = self.feature.batch_searches, self.feature.limit
                    log.info("Đã dùng %d/%d lượt tìm (Find + Next) | %d trận đạt | %d trận chưa đạt",
                             used, limit, self.feature.completed, self.feature.partial)
                self.lifecycle.stop()
        except MinimizedWindow as error:
            if not cancelled():
                self._restore(error.main)
        except BaseException:
            self.source.close()
            raise

    def cleanup(self):
        """Nhả capture và tham chiếu thiết bị khi dừng; không đóng game."""
        try:
            if (self.feature is not None and self.feature_session is self.lifecycle.session
                    and not self.options.storage):
                self.feature.log_summary()
        finally:
            try:
                self.source.close()
            finally:
                self.device.close()

    def run(self, read_key):
        """Chạy vòng lặp Core hiện có với nguồn lệnh CLI hoặc GUI."""
        run_loop(self.lifecycle, self.step, read_key,
                 125 if self.vision else self.config.loop_interval_ms, cooperative=True)
