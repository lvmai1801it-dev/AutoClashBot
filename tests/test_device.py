import subprocess
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from core.lifecycle import Lifecycle, Status
from device.memu import Device, DiscoveryTimeout, Instance, find_memuc, list_instances, parse_instances, select_instance
from device.window import Window, Windows

RUNNING = Instance(2, "Máy đang chạy", 854546, True, 18260)
STOPPED = Instance(4, "Máy đã tắt", 0, False, 0)

class MemuTests(unittest.TestCase):
    def test_memuc_missing(self):
        with patch("device.memu.shutil.which", return_value=None), patch("device.memu._install_roots", return_value=[]):
            with self.assertRaisesRegex(RuntimeError, "Không tìm thấy memuc"):
                find_memuc()

    def test_memuc_empty(self):
        def run(*args, **kwargs):
            kwargs["stdout"].write(b"\r\n")
            return Mock(returncode=0)
        with patch("device.memu.subprocess.run", side_effect=run):
            with self.assertRaisesRegex(RuntimeError, "không trả về máy ảo"):
                list_instances(Path("memuc.exe"))

    def test_memuc_timeout(self):
        with patch("device.memu.subprocess.run", side_effect=subprocess.TimeoutExpired("memuc", 1.5)):
            with self.assertRaisesRegex(RuntimeError, "quá thời hạn"):
                list_instances(Path("memuc.exe"))

    def test_parse_listvms_preserves_space_in_names(self):
        rows = "2,Máy đang chạy,854546,1,18260\r\n4,Máy đã tắt,0,0,0"
        self.assertEqual(parse_instances(rows), [RUNNING, STOPPED])

    def test_rejects_corrupted_or_duplicate_rows(self):
        for rows in ("2,name,broken", "2,name,10,maybe,4", "2,a,0,0,0\n2,b,0,0,0"):
            with self.subTest(rows=rows), self.assertRaisesRegex(RuntimeError, "sai định dạng"):
                parse_instances(rows)

    def test_one_running(self):
        self.assertEqual(select_instance([STOPPED, RUNNING], None), RUNNING)

    def test_multiple_running_need_index(self):
        other = Instance(5, "Khác", 1, True, 2)
        with self.assertRaisesRegex(RuntimeError, "Nhiều máy ảo"):
            select_instance([RUNNING, other], None)
        self.assertEqual(select_instance([RUNNING, other], 5), other)

    def test_none_running(self):
        with self.assertRaisesRegex(RuntimeError, "Không có máy ảo"):
            select_instance([STOPPED], None)

    def test_bad_or_stopped_index_never_falls_back(self):
        for index, message in ((9, "Không tìm thấy"), (4, "đang tắt")):
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, message):
                select_instance([RUNNING, STOPPED], index)

class WindowTests(unittest.TestCase):
    def setUp(self):
        self.windows = Windows.__new__(Windows)
        self.windows._api = Mock()
        self.windows._callback = None
        self.windows._physical_pixels = nullcontext
        self.windows._pid = Mock(return_value=RUNNING.pid)
        self.windows._text = Mock(side_effect=lambda h, title=False: (
            "RenderWindowWindow" if title else "Qt5152QWindowIcon"
        ))
        self.windows._size = Mock(side_effect=lambda h, outer=False: (901, 765) if h == 10 else (860, 732))
        self.windows._origin = Mock(side_effect=lambda h: (0, 0) if h == 10 else (1, 32))
        self.windows._handles = Mock(return_value=[20])
        api = self.windows._api
        api.GetAncestor.return_value = 10
        api.IsIconic.return_value = False
        api.IsWindowVisible.return_value = api.IsChild.return_value = True
        api.GetDpiForWindow.return_value = 96
        api.FindWindowExW.return_value = 0
        self.window = Window(10, 20, "Qt5152QWindowIcon", "RenderWindowWindow", 10)

    def test_invalid_cached_hwnd(self):
        self.windows._pid.side_effect = lambda h: 0 if h == 10 else RUNNING.pid
        with self.assertRaisesRegex(RuntimeError, "HWND MEmu không hợp lệ"):
            self.windows.validate(self.window, RUNNING.pid)

    def test_rejects_render_or_main_belonging_to_other_pid(self):
        for foreign in (10, 20):
            self.windows._pid.side_effect = lambda h: 99 if h == foreign else RUNNING.pid
            with self.subTest(hwnd=foreign), self.assertRaisesRegex(RuntimeError, "không còn thuộc instance"):
                self.windows.validate(self.window, RUNNING.pid)

    def test_no_render_or_ambiguous_render(self):
        for children in ([], [20, 21]):
            self.windows._handles.return_value = children
            with self.subTest(children=children), self.assertRaisesRegex(RuntimeError, "duy nhất HWND vùng render"):
                self.windows.resolve(RUNNING.pid, 10)

    def test_rejects_wrong_resolution_and_includes_measurement(self):
        self.windows._size.return_value = (800, 600)
        self.windows._size.side_effect = None
        with self.assertRaisesRegex(RuntimeError, "800x600"):
            self.windows.resolve(RUNNING.pid, 10)

    def test_correct_resolution_and_separate_main_client(self):
        result = self.windows.resolve(RUNNING.pid, 10)
        self.assertEqual(
            (result.main, result.render, result.main_client, result.render_size, result.origin, result.dpi),
            (10, 20, (901, 765), (860, 732), (1, 32), 96),
        )

    def test_qt_fallback_requires_content_parent(self):
        self.windows._api.FindWindowExW.side_effect = lambda hwnd, *_: 40 if hwnd in (20, 21) else 0
        self.windows._handles.return_value = [19, 20, 21]
        self.windows._text.side_effect = lambda h, title=False: (
            {19: "CenterWidgetWindow", 20: "Surface", 21: "Toolbar"}.get(h, "") if title else "Qt5152QWindowIcon"
        )
        self.windows._api.GetAncestor.side_effect = lambda hwnd, flag: {20: 19, 21: 10}.get(hwnd, 10)
        self.assertEqual(self.windows.resolve(RUNNING.pid, 10).render, 20)

    def test_cached_title_and_discovery_reject_launcher_and_toolbar(self):
        self.windows._handles.return_value = [19, 20]
        titles = {19: "CenterWidgetWindow", 20: "RenderWindowWindow"}
        self.windows._api.GetAncestor.side_effect = lambda h, flag: 19 if h == 20 else 10
        self.windows._text.side_effect = lambda h, title=False: (
            titles.get(h, "") if title else "Qt5152QWindowIcon"
        )
        cached = self.windows.resolve(RUNNING.pid, 10)
        for wrong_title in ("LaunchWidgetClassWindow", "shapeToolBarWindow"):
            with self.subTest(title=wrong_title):
                titles[20] = wrong_title
                with self.assertRaisesRegex(RuntimeError, "đổi tiêu đề"):
                    self.windows.validate(cached, RUNNING.pid)
                with self.assertRaisesRegex(RuntimeError, "duy nhất HWND vùng render"):
                    self.windows.resolve(RUNNING.pid, 10)

    def test_fallback_accepts_untitled_qt_child_of_live_layout(self):
        self.windows._api.FindWindowExW.side_effect = lambda hwnd, *_: 40 if hwnd == 20 else 0
        self.windows._handles.return_value = [19, 20]
        parent = {20: 19}
        titles = {19: "CenterWidgetWindow", 20: ""}
        self.windows._api.GetAncestor.side_effect = lambda h, flag: parent.get(h, 10)
        self.windows._text.side_effect = lambda h, title=False: (
            titles.get(h, "") if title else "Qt5152QWindowIcon"
        )
        cached = self.windows.resolve(RUNNING.pid, 10)
        self.assertEqual((cached.render, cached.render_parent, cached.render_title), (20, 19, ""))
        self.windows._handles.reset_mock()
        self.assertEqual(self.windows.validate(cached, RUNNING.pid), cached)
        self.windows._handles.assert_not_called()
        parent[20] = 18
        with self.assertRaisesRegex(RuntimeError, "cửa sổ cha"):
            self.windows.validate(cached, RUNNING.pid)
        parent[20] = 19
        titles[19] = "MainWindowWindow"
        with self.assertRaisesRegex(RuntimeError, "không còn là vùng nội dung"):
            self.windows.validate(cached, RUNNING.pid)

    def test_settings_window_without_surface_is_not_render(self):
        titles = {19: "CenterWidgetWindow", 20: "SettingsWindow"}
        self.windows._handles.return_value = [19, 20]
        self.windows._api.GetAncestor.side_effect = lambda h, flag: 19 if h == 20 else 10
        self.windows._text.side_effect = lambda h, title=False: (
            titles.get(h, "") if title else "Qt5152QWindowIcon"
        )
        with self.assertRaisesRegex(RuntimeError, "duy nhất HWND vùng render"):
            self.windows.resolve(RUNNING.pid, 10)
        titles[20] = ""
        self.windows._api.FindWindowExW.return_value = 40
        cached = self.windows.resolve(RUNNING.pid, 10)
        self.windows._api.FindWindowExW.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "không có surface subWin"):
            self.windows.validate(cached, RUNNING.pid)

    def test_reused_render_handle_triggers_recovery_on_same_instance(self):
        vm = Instance(RUNNING.index, RUNNING.name, 10, True, RUNNING.pid)
        titles = {19: "CenterWidgetWindow", 20: "RenderWindowWindow", 21: "RenderWindowWindow"}
        self.windows._api.GetAncestor.side_effect = lambda h, flag: 19 if h in (20, 21) else 10
        self.windows._text.side_effect = lambda h, title=False: (
            titles.get(h, "") if title else "Qt5152QWindowIcon"
        )
        self.windows._handles.return_value = [19, 20]
        other = Instance(4, "Khác", 30, True, 99)
        with (patch("device.memu.find_memuc", return_value=Path("memuc.exe")),
              patch("device.memu.list_instances", return_value=[vm, other]) as listing):
            device = Device(index=vm.index, windows=self.windows)
            self.assertEqual(device.check().render, 20)
            titles[20] = "LaunchWidgetClassWindow"
            self.windows._handles.return_value = [19, 20, 21]
            with self.assertLogs("coc.DEVICE", level="WARNING"):
                self.assertEqual(device.check().render, 21)
            self.assertEqual(device.instance, vm)
            self.assertEqual(listing.call_count, 2)
            self.windows._handles.reset_mock()
            self.assertEqual(device.check().render, 21)
            self.assertEqual(listing.call_count, 2)
            self.windows._handles.assert_not_called()

class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.windows = Mock(spec=Windows)
        self.window = self.windows.resolve.return_value
        self.windows.validate.return_value = self.window
        self.device = Device(windows=self.windows)
        for target, value in (("find_memuc", Path("memuc.exe")), ("list_instances", [RUNNING])):
            patcher = patch(f"device.memu.{target}", return_value=value)
            setattr(self, target, patcher.start())
            self.addCleanup(patcher.stop)

    def test_cached_hwnd_does_not_discover_again(self):
        self.device.check()
        self.assertIs(self.device.check(), self.window)
        self.find_memuc.assert_called_once()
        self.list_instances.assert_called_once()
        self.windows.resolve.assert_called_once()
        self.windows.validate.assert_called_once_with(self.window, RUNNING.pid)

    def test_recovers_hwnd_and_pid_for_same_instance(self):
        self.device.check()
        moved = Instance(RUNNING.index, RUNNING.name, 55, True, 56)
        self.list_instances.return_value = [moved]
        self.windows.validate.side_effect = RuntimeError("HWND cũ")
        with self.assertLogs("coc.DEVICE", level="WARNING"):
            self.device.check()
        self.windows.resolve.assert_called_with(56, 55)
        self.assertEqual(self.device.instance, moved)
        self.assertEqual(self.list_instances.call_count, 2)

    def test_pinned_rediscovery_retries_only_one_list_timeout(self):
        self.device.check()
        self.windows.validate.side_effect = RuntimeError("stale render")
        self.list_instances.side_effect = [DiscoveryTimeout("timed out"), [RUNNING]]
        with self.assertLogs("coc.DEVICE", level="WARNING"):
            self.assertEqual(self.device.check(), self.window)
        self.assertEqual(self.list_instances.call_count, 3)
        self.list_instances.side_effect = DiscoveryTimeout("timed out again")
        with self.assertLogs("coc.DEVICE", level="WARNING"), self.assertRaises(DiscoveryTimeout):
            self.device.check()
        self.assertEqual(self.list_instances.call_count, 5)

    def test_pinned_window_recovers_after_two_list_timeouts(self):
        self.device.check()
        self.windows.validate.side_effect = RuntimeError("stale render")
        self.list_instances.side_effect = DiscoveryTimeout("timed out")
        self.window.main = RUNNING.main_hwnd
        with self.assertLogs("coc.DEVICE", level="INFO"):
            self.assertIs(self.device.check(), self.window)
        self.windows.resolve.assert_called_with(RUNNING.pid, RUNNING.main_hwnd)
        self.assertEqual(self.device.instance, RUNNING)
        self.assertEqual(self.list_instances.call_count, 3)

    def test_does_not_switch_instance_on_recovery(self):
        self.device.check()
        self.list_instances.return_value = [Instance(8, "Khác", 3, True, 4)]
        self.windows.validate.side_effect = RuntimeError("HWND cũ")
        with self.assertLogs("coc.DEVICE", level="WARNING"):
            with self.assertRaisesRegex(RuntimeError, "index 2"):
                self.device.check()
        self.assertIsNone(self.device.window)
        self.assertEqual(self.device.instance, RUNNING)
        self.windows.resolve.assert_called_once()

    def test_lifecycle_validates_start_and_resume_and_releases_on_stop(self):
        allow = Mock(side_effect=[False, True, False, True])
        app = Lifecycle(prepare=allow, cleanup=self.device.close)
        app.start()
        self.assertIs(app.status, Status.STOPPED)
        self.assertIsNone(app.session)
        app.start()
        self.device.check()
        app.pause()
        session = app.session
        app.resume()
        self.assertIs(app.status, Status.PAUSED)
        app.resume()
        self.assertIs(app.status, Status.RUNNING)
        self.assertIs(app.session, session)
        app.stop()
        self.assertIs(app.status, Status.STOPPED)
        self.assertIsNone(self.device.window)
        self.assertIsNone(self.device.instance)
