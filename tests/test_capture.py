import ctypes as ct
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import main
from core.lifecycle import Lifecycle, Status
from core.loop import run_loop, run_once
from device.capture import BAD_OBJECT, Capture, EmptyFrameError, SIZE

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.user, self.gdi = Mock(), Mock()
        launcher = patch.object(ct, "WinDLL", side_effect=(self.user, self.gdi), create=True)
        with launcher:
            self.capture = Capture()
        self.addCleanup(self.capture.close)
        self.events = []
        self.storage = (ct.c_ubyte * SIZE)()
        self.user.GetDC.return_value = 7
        self.user.ReleaseDC.return_value = 1
        self.gdi.CreateCompatibleDC.return_value = 2
        self.gdi.GdiFlush.return_value = True
        self.gdi.CreateDIBSection.side_effect = self.dib
        self.gdi.SelectObject.side_effect = lambda dc, bitmap: self.events.append(("select", bitmap)) or 3
        self.gdi.DeleteObject.side_effect = lambda bitmap: self.events.append(("delete", bitmap)) or True
        self.gdi.DeleteDC.side_effect = lambda dc: self.events.append(("dc", dc)) or True
        self.gdi.BitBlt.side_effect = self.draw
        self.color = 95

    def dib(self, dc, info, usage, pointer, section, offset):
        ct.cast(pointer, ct.POINTER(ct.c_void_p)).contents.value = ct.addressof(self.storage)
        self.assertLess(int.from_bytes(info[8:12], "little", signed=True), 0)
        return 4

    def draw(self, *args):
        self.storage[4 * 503] = self.color
        return True

    def test_dimensions_format_and_successful_ids(self):
        a = self.capture.grab(20)
        b = self.capture.grab(20)
        self.assertEqual((a.width, a.height, a.stride, len(a.pixels)), (860, 732, 3440, 860 * 732 * 4))
        self.assertEqual((a.id, b.id, a.hwnd), (1, 2, 20))
        self.assertLessEqual(a.started_ns, a.finished_ns)
        self.assertEqual(a.duration_ns, a.finished_ns - a.started_ns)
        self.assertLessEqual(a.finished_ns, b.started_ns)
        self.gdi.CreateDIBSection.assert_called_once()
        self.assertEqual(self.user.ReleaseDC.call_count, 2)

    def test_retained_frame_is_independent_of_new_frame_and_cleanup(self):
        a = self.capture.grab(20)
        self.color = 35
        b = self.capture.grab(20)
        self.capture.close()
        self.assertEqual(a.pixels[4 * 503], 95)
        self.assertEqual(b.pixels[4 * 503], 35)

    def test_blank_frame_cannot_reuse_previous_buffer(self):
        a = self.capture.grab(20)
        self.gdi.BitBlt.side_effect = lambda *args: True
        with self.assertRaisesRegex(EmptyFrameError, "trống"):
            self.capture.grab(20)
        self.gdi.CreateDIBSection.assert_called_once()
        self.gdi.DeleteObject.assert_not_called()
        self.gdi.BitBlt.side_effect = self.draw
        self.assertEqual(self.capture.grab(20).id, a.id + 1)

    def test_single_bgr_pixel_off_sample_is_valid(self):
        def draw(*args):
            self.storage[4 + 2] = 123
            return True

        self.gdi.BitBlt.side_effect = draw
        self.assertEqual(self.capture.grab(20).pixels[6], 123)

    def test_uniform_bgr_even_when_x_differs(self):
        for word in (b"\\x00" * 4, b"\\xff" * 4, bytes((12, 87, 34, 0))):
            for varies in (False, True):
                with self.subTest(word=word, varies=varies):
                    def draw(*args):
                        ct.memmove(self.storage, word * (SIZE // 4), SIZE)
                        if varies:
                            self.storage[3] ^= 255
                            self.storage[-1] ^= 255
                        return True

                    self.gdi.BitBlt.side_effect = draw
                    with self.assertRaises(EmptyFrameError):
                        self.capture.grab(20)
        self.gdi.CreateDIBSection.assert_called_once()
        self.gdi.DeleteObject.assert_not_called()

    def test_content_at_edges_and_small_region(self):
        for offsets in ((0,), (SIZE - 2,), (4, 8, 12), (4 * 503, 8 * 503, 12 * 503)):
            with self.subTest(offsets=offsets):
                def draw(*args):
                    for offset in offsets:
                        self.storage[offset] = 127
                    return True

                self.gdi.BitBlt.side_effect = draw
                pixels = self.capture.grab(20).pixels
                self.assertTrue(all(pixels[i] == 127 for i in offsets))

    def test_error_and_interrupt_release_source_and_gdi(self):
        for error in (RuntimeError("GDI lỗi"), KeyboardInterrupt()):
            with self.subTest(error=type(error)):
                self.gdi.BitBlt.side_effect = error
                self.events.clear()
                before = self.user.ReleaseDC.call_count
                with self.assertRaises(type(error)):
                    self.capture.grab(20)
                self.assertEqual(self.user.ReleaseDC.call_count, before + 1)
                self.assertEqual(self.events[-3:], [("select", 3), ("dc", 2), ("delete", 4)])

    def test_partial_initialization_and_repeated_close(self):
        self.gdi.SelectObject.side_effect = None
        self.gdi.SelectObject.return_value = BAD_OBJECT
        with self.assertRaisesRegex(RuntimeError, "Không chọn"):
            self.capture.prepare(20)
        self.capture.close()
        self.capture.close()
        self.assertEqual(self.events, [("dc", 2), ("delete", 4)])
        self.user.GetDC.assert_not_called()

    def test_dib_failure_and_missing_buffer_are_not_blank_frames(self):
        with patch.object(self.gdi, "CreateDIBSection", return_value=0):
            with self.assertRaisesRegex(RuntimeError, "DIB section") as caught:
                self.capture.grab(20)
            self.assertNotIsInstance(caught.exception, EmptyFrameError)
        self.assertEqual(self.events, [("dc", 2)])

        self.capture.prepare(20)
        self.capture._bits.value = None
        with self.assertRaisesRegex(RuntimeError, "Tài nguyên") as caught:
            self.capture.grab(20)
        self.assertNotIsInstance(caught.exception, EmptyFrameError)
        self.assertIsNone(self.capture.hwnd)
        self.gdi.BitBlt.assert_not_called()
        self.gdi.DeleteObject.assert_called_once()

    def test_hwnd_change_releases_old_dib_and_keeps_frame_order(self):
        a = self.capture.grab(20)
        b = self.capture.grab(21)
        self.assertEqual((b.id, b.hwnd), (a.id + 1, 21))
        self.assertEqual(self.events[1:4], [("select", 3), ("dc", 2), ("delete", 4)])
        self.assertEqual(self.gdi.CreateDIBSection.call_count, 2)

    def test_lifecycle_pause_resume_stop(self):
        frames = []
        app = Lifecycle(prepare=lambda: self.capture.prepare(20) is None, cleanup=self.capture.close)
        step = lambda: frames.append(self.capture.grab(20))
        app.start()
        self.assertTrue(run_once(app, step))
        app.pause()
        self.assertFalse(run_once(app, step))
        app.resume()
        self.assertTrue(run_once(app, step))
        app.stop()
        self.assertIs(app.status, Status.STOPPED)
        self.assertEqual([frame.id for frame in frames], [1, 2])
        self.gdi.DeleteObject.assert_called_once()
        app.start()
        self.assertTrue(run_once(app, step))
        self.assertEqual(frames[-1].id, 3)
        app.stop()

    def run_app(self, exercise):
        device = Mock()
        device.check.return_value = SimpleNamespace(render=20)
        console = SimpleNamespace(kbhit=lambda: True, getwch=lambda: "s")
        def drive(app, step, read_key, interval):
            self.assertEqual(interval, 500)
            try:
                exercise(app, step, device, read_key)
            finally:
                app.stop()

        with (patch.object(main, "Capture", return_value=self.capture),
              patch.object(main, "Device", return_value=device),
              patch.object(main, "run_loop", side_effect=drive),
              patch.object(main, "configure"),
              patch.object(main.logging, "shutdown"),
              patch.object(main.sys, "platform", "win32"),
              patch.object(main.sys, "stdin", Mock(isatty=lambda: True)),
              patch.dict(sys.modules, {"msvcrt": console})):
            self.assertEqual(main.main(), 0)

    def test_main_skips_one_or_two_blanks_and_recovers_same_session(self):
        def exercise(app, step, device, read_key):
            app.start()
            session = app.session
            for frame_ids, misses in ((1, 1), (2, 2), (3, 1)):
                self.gdi.BitBlt.side_effect = lambda *args: True
                self.assertEqual(self.capture._id, frame_ids - 1)
                for _ in range(misses):
                    self.assertTrue(run_once(app, step))
                    self.assertEqual(self.capture._id, frame_ids - 1)
                self.gdi.BitBlt.side_effect = self.draw
                self.assertTrue(run_once(app, step))
                self.assertEqual(self.capture._id, frame_ids)
                self.assertIs(app.session, session)
                self.assertIs(app.status, Status.RUNNING)
            self.gdi.CreateDIBSection.assert_called_once()
            self.gdi.DeleteObject.assert_not_called()
            self.assertEqual((session.iterations, session.errors, self.gdi.BitBlt.call_count), (7, 0, 7))

        with self.assertLogs("coc.CAPTURE", "INFO") as logs:
            self.run_app(exercise)
        self.assertEqual(sum("Đã nhận lại frame hợp lệ" in m for m in logs.output), 3)
        self.assertEqual(sum("bỏ qua" in m for m in logs.output), 4)

    def test_main_third_blank_enters_error_and_releases_gdi(self):
        def exercise(app, step, device, read_key):
            app.start()
            self.gdi.BitBlt.side_effect = lambda *args: True
            self.assertTrue(run_once(app, step))
            self.assertTrue(run_once(app, step))
            self.assertFalse(run_once(app, step))
            self.assertIs(app.status, Status.ERROR)
            self.assertEqual((app.session.iterations, app.session.errors, self.capture._id), (2, 1, 0))
            self.assertIn("3 frame bất thường liên tiếp", app.session.last_error)
            self.assertFalse(run_once(app, step))
            self.assertEqual(self.gdi.BitBlt.call_count, 3)
            self.gdi.DeleteObject.assert_called_once()

        with self.assertLogs("coc", "WARNING") as logs:
            self.run_app(exercise)
        self.assertEqual(len(logs.records), 3)
        self.assertTrue(all(record.exc_info is None for record in logs.records[:2]))

    def test_main_resets_streak_on_start_resume_hwnd_and_reinit(self):
        def exercise(app, step, device, read_key):
            app.start()
            self.gdi.BitBlt.side_effect = lambda *args: True
            for reset in (lambda: (app.stop(), app.start()), lambda: (app.pause(), app.resume()),
                          lambda: setattr(device.check.return_value, "render", 21), self.capture.close):
                with self.subTest(reset=reset):
                    self.assertTrue(run_once(app, step))
                    self.assertTrue(run_once(app, step))
                    reset()
            self.assertTrue(run_once(app, step))
            self.assertIs(app.status, Status.RUNNING)
            self.assertEqual(self.capture._id, 0)

        with self.assertLogs("coc.CAPTURE", "WARNING") as logs:
            self.run_app(exercise)
        self.assertEqual(sum("(1/3)" in m for m in logs.output), 5)
        self.assertEqual(sum("(2/3)" in m for m in logs.output), 4)

    def test_main_technical_failures_are_fatal_without_retry(self):
        def exercise(app, step, device, read_key):
            for api, cause, check in (
                (self.user.GetDC, "GetDC", self.gdi.BitBlt),
                (self.gdi.BitBlt, "BitBlt", self.gdi.GdiFlush),
                (self.gdi.GdiFlush, "GdiFlush", self.user.ReleaseDC),
                (self.user.ReleaseDC, "DC nguồn", self.gdi.BitBlt),
                (device.check, "HWND", self.gdi.BitBlt),
            ):
                with self.subTest(api=cause):
                    app.start()
                    old = api.side_effect
                    calls = api.call_count
                    api.side_effect = [RuntimeError(cause) if cause == "HWND" else 0]
                    clears = self.gdi.DeleteObject.call_count
                    downstream = check.call_count
                    self.assertFalse(run_once(app, step))
                    self.assertIs(app.status, Status.ERROR)
                    self.assertIn(cause, app.session.last_error)
                    self.assertEqual((app.session.iterations, app.session.errors), (0, 1))
                    self.assertEqual(api.call_count, calls + 1)
                    self.assertEqual(self.gdi.DeleteObject.call_count, clears + 1)
                    self.assertEqual(check.call_count, downstream + (cause in ("GdiFlush", "DC nguồn")))
                    api.side_effect = old
                    app.stop()

        with self.assertLogs("coc.CORE", "ERROR") as logs:
            self.run_app(exercise)
        self.assertEqual(len(logs.records), 5)

    def test_main_ctrl_c_releases_source_and_dib(self):
        self.gdi.BitBlt.side_effect = KeyboardInterrupt()
        with self.assertLogs("coc.CORE", "INFO") as logs:
            self.run_app(lambda app, step, device, read_key: run_loop(app, step, read_key, 500))
        self.assertTrue(any("Đã nhận Ctrl+C" in m for m in logs.output))
        self.user.ReleaseDC.assert_called_once()
        self.gdi.DeleteObject.assert_called_once()
