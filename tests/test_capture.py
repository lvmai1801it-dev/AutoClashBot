import ctypes as ct
import unittest
from unittest.mock import Mock, patch

from core.lifecycle import Lifecycle, Status
from core.loop import run_once
from device.capture import BAD_OBJECT, Capture, SIZE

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
        with self.assertRaisesRegex(RuntimeError, "trống"):
            self.capture.grab(20)
        self.gdi.BitBlt.side_effect = self.draw
        self.assertEqual(self.capture.grab(20).id, a.id + 1)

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
