import ctypes as ct
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.lifecycle import Lifecycle, Status
from core.loop import run_loop
from device.input import DOWN, MOVE, UP, GuestInput, InputController
from device.window import Window
from main import input_for

class InputTests(unittest.TestCase):
    def setUp(self):
        self.send = Mock(return_value=1)
        self.err = 0
        self.clock = 0.0
        self.app = Lifecycle()
        self.app.start()
        self.window = Window(100, 200, "Qt5152QWindowIcon", "RenderWindowWindow", 150,
                             render_size=(860, 732), origin=(700, 200), dpi=96)
        self.instance = SimpleNamespace(pid=345)
        self.device = Mock(window=self.window, instance=self.instance)
        self.device.check.return_value = self.window
        for patcher in (
            patch.object(ct, "WinDLL", return_value=SimpleNamespace(
                SendMessageTimeoutW=self.send, GetWindowThreadProcessId=Mock(return_value=1),
                GetGUIThreadInfo=Mock(return_value=1),
            ), create=True),
            patch.object(ct, "get_last_error", side_effect=lambda: self.err, create=True),
            patch.object(ct, "set_last_error", create=True),
            patch.object(ct, "WinError", side_effect=lambda code: OSError(code, "Win32"), create=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.input = InputController(self.device, lambda: self.app.status is Status.RUNNING,
                                     clock=lambda: self.clock, wait=self.sleep)

    def sleep(self, sec):
        self.assertLessEqual(sec, .02)
        self.clock += sec

    def messages(self):
        return [call.args[:4] for call in self.send.call_args_list]

    def test_click_boundaries_in_client_space(self):
        for x, y in ((0, 0), (859, 0), (0, 731), (859, 731), (430, 366)):
            with self.subTest(x=x, y=y):
                self.send.reset_mock()
                self.assertTrue(self.input.click(x, y))
                packed = y << 16 | x
                self.assertEqual(self.messages(), [(200, DOWN, 1, packed), (200, UP, 0, packed)])
        self.assertEqual(self.device.check.call_count, 5)

    def test_origin_changes_do_not_offset_client_coords(self):
        from dataclasses import replace
        moved = replace(self.window, origin=(-600, 200))
        self.device.check.return_value = moved
        self.input.click(30, 40)
        self.assertEqual(self.messages()[0][-1], 40 << 16 | 30)

    def test_refuses_invalid_points_and_duration_before_checking_device(self):
        for x, y in [(-1, 0), (860, 1), (0, 732), (1, -1), (True, 1), (1, False),
                     (None, 0), (float("nan"), 1), (1., 2), ("3", 4)]:
            with self.subTest(x=x, y=y), self.assertRaises(ValueError):
                self.input.click(x, y)
        for ms in (0, -1, True, 1.5, 10001):
            with self.subTest(ms=ms), self.assertRaises(ValueError):
                self.input.long_press(430, 366, ms)
        with self.assertRaises(ValueError):
            self.input.swipe(0, 0, 860, 731, 100)
        self.device.check.assert_not_called()
        self.send.assert_not_called()

    def test_wrong_window_pid_size_or_unready_device(self):
        from dataclasses import replace
        for bad in (replace(self.window, render=0), replace(self.window, render_size=(859, 732)),
                    replace(self.window, render_title="OtherWindow")):
            self.device.check.return_value = bad
            with self.assertRaises(RuntimeError):
                self.input.click(1, 1)
        self.device.check.return_value = self.window
        self.instance.pid = 0
        with self.assertRaises(RuntimeError):
            self.input.click(1, 1)
        self.device.instance = None
        with self.assertRaisesRegex(RuntimeError, "chưa sẵn sàng"):
            self.input.click(1, 1)
        self.send.assert_not_called()

    def test_device_failure_propagates_without_dispatch(self):
        self.device.check.side_effect = RuntimeError("minimized")
        with self.assertRaisesRegex(RuntimeError, "minimized"):
            self.input.click(1, 1)
        self.send.assert_not_called()

    def test_long_press_clock_and_swipe_endpoints(self):
        self.input.long_press(1, 2, 147)
        self.assertAlmostEqual(self.clock, .147)
        self.send.reset_mock()
        self.input.swipe(0, 731, 859, 0, 120)
        rows = self.messages()
        self.assertEqual(rows[0], (200, DOWN, 1, 731 << 16))
        self.assertEqual(rows[-2:], [(200, MOVE, 1, 859), (200, UP, 0, 859)])
        self.assertAlmostEqual(self.clock, .267)
        self.assertEqual(len(rows), 6)
        for _, _, _, packed in rows:
            self.assertLess(packed & 0xffff, 860)
            self.assertLess(packed >> 16, 732)

    def test_timeout_down_has_one_cleanup_and_no_repeat(self):
        self.err = 1460
        self.send.side_effect = [0, 1]
        with self.assertRaises(TimeoutError):
            self.input.click(1, 1)
        self.assertEqual([m[1] for m in self.messages()], [DOWN, UP])

    def test_unknown_return_and_definite_dispatch_error(self):
        for code, error in ((0, RuntimeError), (1400, OSError)):
            with self.subTest(code=code), self.assertRaises(error):
                self.err = code
                self.send.side_effect = [1, 0]
                self.input.click(1, 1)
        self.assertEqual([m[1] for m in self.messages()], [DOWN, UP, DOWN, UP])

    def test_up_timeout_never_sends_second_up(self):
        self.err = 1460
        self.send.side_effect = [1, 0]
        with self.assertRaises(TimeoutError):
            self.input.click(1, 1)
        self.assertEqual([m[1] for m in self.messages()], [DOWN, UP])

    def test_interrupt_and_exception_preserve_original_and_clean_up(self):
        for original in (KeyboardInterrupt(), RuntimeError("gốc")):
            with self.subTest(error=type(original)):
                self.send.reset_mock()
                self.send.side_effect = [1, original, 1]
                with self.assertRaises(type(original)) as caught:
                    self.input.swipe(1, 2, 11, 12, 90)
                self.assertIs(caught.exception, original)
                self.assertEqual([m[1] for m in self.messages()], [DOWN, MOVE, UP])

    def test_does_not_release_on_new_hwnd_or_instance(self):
        from dataclasses import replace
        for change in (lambda: setattr(self.device, "window", replace(self.window, render=201)),
                       lambda: setattr(self.device, "instance", SimpleNamespace(pid=999))):
            with self.subTest(change=change):
                self.device.window, self.device.instance = self.window, self.instance
                self.send.reset_mock()
                def invalidate(seconds):
                    self.sleep(seconds)
                    change()
                self.input._wait = invalidate
                with self.assertRaisesRegex(RuntimeError, "đã đổi"):
                    self.input.click(1, 1)
                self.assertEqual(self.messages(), [(200, DOWN, 1, 1 << 16 | 1)])

    def test_lost_hwnd_between_messages_never_sends_up(self):
        self.device.windows.validate.side_effect = RuntimeError("HWND mất")
        with self.assertRaisesRegex(RuntimeError, "HWND mất") as caught:
            self.input.click(1, 1)
        self.assertEqual([m[1] for m in self.messages()], [DOWN])
        self.assertIn("Không thể thả", caught.exception.__notes__[0])

    def test_core_input_setup_does_not_dispatch_and_requires_ready_device(self):
        controller = input_for(self.device, self.app)
        self.assertIsInstance(controller, GuestInput)
        self.device.check.assert_not_called()
        self.send.assert_not_called()
        self.app.status = Status.RUNNING
        self.device.window = None
        with self.assertRaisesRegex(RuntimeError, "Device"):
            controller.click(1, 1)
        self.device.check.assert_not_called()
        self.send.assert_not_called()

    def test_core_state_gate_and_cleanup_after_stop(self):
        controller = input_for(self.device, self.app)
        for state in (Status.PAUSED, Status.STOPPING, Status.STOPPED, Status.STARTING, Status.ERROR):
            self.app.status = state
            with self.assertRaises(InterruptedError):
                controller.click(1, 1)
        self.send.assert_not_called()
        self.app.status = Status.RUNNING
        def stop():
            if self.clock < .03:
                return False
            self.app.stop()
            self.device.instance = self.device.window = None
            return True

        with self.assertRaises(InterruptedError):
            self.input.long_press(1, 2, 500, cancelled=stop)
        self.assertLess(self.clock, .06)
        self.assertEqual([m[1] for m in self.messages()], [DOWN, UP])

    def test_console_cooperative_keys_cleanup_before_transition(self):
        for shortcut in ("p","t","q"):
            for swipe in (False,True):
                with self.subTest(shortcut=shortcut,swipe=swipe):
                    self.clock=0
                    self.send.reset_mock()
                    first_session=[]
                    handled=[]
                    transitions=[]
                    def prepare():
                        self.device.instance,self.device.window=self.instance,self.window
                        return True
                    def close():
                        self.assertEqual(self.messages()[-1][1],UP)
                        self.device.instance=self.device.window=None
                    app=Lifecycle(prepare=prepare,cleanup=close)
                    app.start()
                    controller=InputController(self.device,lambda:app.status is Status.RUNNING,
                                               clock=lambda:self.clock,wait=self.sleep)
                    def read_key():
                        if not handled and self.clock>=.07:
                            self.assertEqual(app.status,Status.RUNNING)
                            self.assertIsNotNone(self.device.window)
                            handled.append(shortcut)
                            return shortcut
                        if handled and shortcut=="p" and app.status is Status.PAUSED:
                            self.assertEqual(self.messages()[-1][1],UP)
                            self.assertIs(app.session,first_session[0])
                            transitions.append("r")
                            return "r"
                        if handled and shortcut=="t" and app.status is Status.STOPPED:
                            self.assertIsNone(self.device.window)
                            transitions.append("s")
                            return "s"
                        if transitions:
                            return "q"
                        return ""
                    def step(cancelled):
                        if first_session:
                            self.assertEqual(app.session is first_session[0],shortcut=="p")
                            return
                        first_session.append(app.session)
                        if swipe:
                            controller.swipe(40,40,80,80,2000,cancelled=cancelled)
                        else:
                            controller.long_press(40,40,2000,cancelled=cancelled)
                    run_loop(app,step,read_key,500,cooperative=True,
                             clock=lambda:self.clock,wait=lambda sec:setattr(self,"clock",self.clock+sec),max_ticks=4)
                    codes=[row[1] for row in self.messages()]
                    self.assertEqual((codes.count(DOWN),codes.count(UP)),(1,1))
                    self.assertEqual(codes[-1],UP)
                    self.assertEqual(first_session[0].errors,0)
                    self.assertEqual(first_session[0].iterations,int(shortcut=="p"))
                    self.assertEqual(app.status,Status.STOPPED)

    def test_console_interrupt_still_releases_before_device_close(self):
        for swipe in (False,True):
            with self.subTest(swipe=swipe):
                self.clock=0
                self.send.reset_mock()
                order=[]
                app=Lifecycle(cleanup=lambda:order.append(self.messages()[-1][1]))
                app.start()
                controller=InputController(self.device,lambda:app.status is Status.RUNNING,
                                           clock=lambda:self.clock,wait=self.sleep)
                def read_key():
                    if self.clock>=.07:
                        raise KeyboardInterrupt()
                    return ""
                def step(cancelled):
                    if swipe:
                        controller.swipe(40,40,80,80,2000,cancelled=cancelled)
                    else:
                        controller.long_press(40,40,2000,cancelled=cancelled)
                with self.assertRaises(KeyboardInterrupt):
                    run_loop(app,step,read_key,500,cooperative=True,
                             clock=lambda:self.clock,wait=self.sleep)
                self.assertEqual(order,[UP])
                self.assertEqual(app.status,Status.STOPPED)
                self.assertEqual(app.session.errors,0)

    def test_console_cancellation_does_not_hide_unsafe_release_error(self):
        self.send.side_effect=[1,0]
        self.err=1460
        def read_key():
            return "q" if self.clock>=.02 else ""
        with self.assertLogs("coc.CORE","ERROR"):
            run_loop(self.app,lambda cancelled:self.input.long_press(4,4,2000,cancelled=cancelled),
                     read_key,500,cooperative=True,clock=lambda:self.clock,wait=self.sleep)
        self.assertEqual([row[1] for row in self.messages()],[DOWN,UP])
        self.assertEqual(self.app.session.errors,1)


class GuestInputTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        render = SimpleNamespace(render=20, render_size=(860, 732), render_title="RenderWindowWindow")
        self.device = Mock(index=2, instance=SimpleNamespace(index=2, pid=12),
                           window=render, memuc=Path("memuc.exe"))
        self.device.check.return_value = render
        with patch.object(ct, "WinDLL", return_value=SimpleNamespace(
            GetWindowThreadProcessId=Mock(return_value=4), GetGUIThreadInfo=Mock(return_value=1),
        ), create=True):
            self.controller = GuestInput(self.device, lambda: True)
        patcher = patch("device.input.subprocess.Popen")
        self.spawn = patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch("device.input.subprocess.CREATE_NO_WINDOW", 0x08000000, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.child = self.spawn.return_value.__enter__.return_value

    def test_pinned_guest_tap(self):
        self.child.poll.return_value = 0
        self.assertTrue(self.controller.click(10, 20))
        self.assertEqual(self.spawn.call_args.args[0],
                         ["memuc.exe", "execcmd", "-i", "2", "input tap 10 20"])
        self.assertEqual(self.spawn.call_args.kwargs["creationflags"], 0x08000000)

    def test_not_sent_on_inferred_index_or_active_capture(self):
        self.device.index = None
        with self.assertRaises(RuntimeError):
            self.controller.click(10, 20)
        self.device.index = 2
        def captured(tid, info):
            info._obj.capture = 5
            return 1
        self.controller._info.side_effect = captured
        with self.assertRaisesRegex(RuntimeError, "capture observed"):
            self.controller.click(10, 20)
        self.spawn.assert_not_called()

    def test_cancel_kills_child_without_retry(self):
        self.child.poll.return_value = None
        cancelled = Mock(side_effect=[False, False, True])
        with self.assertRaises(InterruptedError):
            self.controller.click(10, 20, cancelled=cancelled)
        self.child.kill.assert_called_once()
        self.spawn.assert_called_once()


class GuestZoomTests(unittest.TestCase):
    def test_zoom_uses_discovered_guest_touch_only(self):
        from device.input import GuestInput
        listing = """add device 1: /dev/input/event2
  name: "User Input"
  BTN_TOOL_FINGER
  ABS_MT_SLOT : value 0, min 0, max 15, fuzz 0
  ABS_MT_TRACKING_ID : value 0, min 0, max 65535, fuzz 0
  ABS_MT_POSITION_X : value 0, min 0, max 860, fuzz 0
  ABS_MT_POSITION_Y : value 0, min 0, max 732, fuzz 0
"""
        guest = object.__new__(GuestInput)
        guest._device = Mock()
        guest._device.check.return_value.render = 12
        guest._touch_binding = None
        guest._guest = Mock(side_effect=[listing,None,None])
        guest.zoom_out()
        self.assertEqual(guest._guest.call_args_list[0].args,("getevent -pl",None))
        command = guest._guest.call_args_list[1].args[0]
        self.assertIn("trap 'set +e; ",command)
        self.assertEqual(command.count("/dev/input/event2 3 57 -1"),2)
        self.assertIn("/dev/input/event2 3 53 120",command)
        self.assertIn("/dev/input/event2 3 53 413",command)
        self.assertNotIn("input tap",command)
        guest.zoom_out()
        self.assertEqual(guest._guest.call_count,3)
        self.assertEqual(guest._guest.call_args.args,(command,None))
        guest._device.check.return_value.render = 13
        guest._guest = Mock(return_value=listing+listing.replace("event2","event3"))
        with self.assertRaises(RuntimeError):
            guest.zoom_out()
        guest._guest.assert_called_once()
