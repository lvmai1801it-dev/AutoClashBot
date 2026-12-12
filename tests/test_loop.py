import unittest
from unittest.mock import Mock

from core.lifecycle import Lifecycle, Status
from core.loop import run_loop, run_once

class LoopTests(unittest.TestCase):
    def setUp(self):
        self.app = Lifecycle()
        self.app.start()
        self.time = 0.0
        self.waits = []

    def clock(self):
        return self.time

    def wait(self, seconds):
        self.waits.append(seconds)
        self.time += seconds

    def loop(self, step, keys, max_ticks=None):
        run_loop(self.app, step, keys, 500,
                 clock=self.clock, wait=self.wait, max_ticks=max_ticks)

    def test_paused_does_not_step(self):
        self.app.pause()
        step = Mock()
        self.loop(step, lambda: "", 2)
        step.assert_not_called()
        self.assertEqual(self.app.session.iterations, 0)

    def test_finite_loop(self):
        step = Mock()
        self.loop(step, lambda: "", 3)
        self.assertEqual(step.call_count, 3)
        self.assertEqual(self.app.session.iterations, 3)
        self.assertIs(self.app.status, Status.STOPPED)

    def test_waits_between_ticks(self):
        self.loop(lambda: None, lambda: "", 2)
        self.assertTrue(self.waits)
        self.assertTrue(all(0 < value <= 0.05 for value in self.waits))
        self.assertAlmostEqual(self.time, 0.5, places=2)

    def test_step_error(self):
        with self.assertLogs("coc", level="ERROR"):
            result = run_once(self.app, Mock(side_effect=ValueError("lỗi thử")), self.clock)
        self.assertFalse(result)
        self.assertIs(self.app.status, Status.ERROR)
        self.assertEqual(self.app.session.errors, 1)
        self.assertIn("lỗi thử", self.app.session.last_error)
        self.assertEqual(self.app.session.iterations, 0)

    def test_quit_cleans_up(self):
        step = Mock()
        self.loop(step, iter(("", "q")).__next__)
        step.assert_called_once()
        self.assertIs(self.app.status, Status.STOPPED)
        self.assertIsNotNone(self.app.session.ended_at)

    def test_rejects_nested_loop_without_stopping_outer_session(self):
        inner = Mock()
        rejections = []
        observed = []
        session = self.app.session

        def outer():
            try:
                self.loop(inner, lambda: "", 1)
            except RuntimeError as error:
                rejections.append(str(error))
            observed.append((self.app.status, self.app.session is session, session.ended_at))

        self.loop(outer, lambda: "", 2)
        self.assertEqual(len(rejections), 2)
        self.assertTrue(all("run_loop" in message for message in rejections))
        self.assertEqual(observed, [(Status.RUNNING, True, None)] * 2)
        self.assertEqual(session.iterations, 2)
        inner.assert_not_called()

    def test_can_run_again_after_quit(self):
        self.loop(Mock(), lambda: "q")
        step = Mock()
        self.loop(step, lambda: "s", 1)
        step.assert_called_once()

    def test_interrupt_cleans_up_and_allows_another_loop(self):
        with self.assertRaises(KeyboardInterrupt):
            self.loop(Mock(side_effect=KeyboardInterrupt), lambda: "")
        self.assertIs(self.app.status, Status.STOPPED)
        self.assertIsNotNone(self.app.session.ended_at)
        step = Mock()
        self.loop(step, lambda: "s", 1)
        step.assert_called_once()
