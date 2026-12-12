import unittest

from core.lifecycle import Lifecycle, Status

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.app = Lifecycle()

    def test_initially_stopped(self):
        self.assertIs(self.app.status, Status.STOPPED)
        self.assertIsNone(self.app.session)

    def test_start(self):
        self.app.start()
        self.assertIs(self.app.status, Status.RUNNING)
        self.assertIsNotNone(self.app.session.started_at)

    def test_double_start(self):
        self.app.start()
        session = self.app.session
        self.app.start()
        self.assertIs(self.app.session, session)

    def test_pause(self):
        self.app.start()
        session = self.app.session
        self.app.pause()
        self.assertIs(self.app.status, Status.PAUSED)
        self.assertIs(self.app.session, session)

    def test_resume(self):
        self.app.start()
        session_id = self.app.session.id
        self.app.pause()
        self.app.resume()
        self.assertIs(self.app.status, Status.RUNNING)
        self.assertEqual(self.app.session.id, session_id)

    def test_stop(self):
        self.app.start()
        self.app.stop()
        self.assertIs(self.app.status, Status.STOPPED)
        self.assertIsNotNone(self.app.session.ended_at)

    def test_double_stop(self):
        self.app.start()
        self.app.stop()
        ended = self.app.session.ended_at
        self.app.stop()
        self.assertIs(self.app.session.ended_at, ended)

    def test_invalid_resume(self):
        self.app.resume()
        self.assertIs(self.app.status, Status.STOPPED)
        self.assertIsNone(self.app.session)

    def test_restart(self):
        self.app.start()
        session_id = self.app.session.id
        self.app.stop()
        self.app.start()
        self.assertNotEqual(self.app.session.id, session_id)
