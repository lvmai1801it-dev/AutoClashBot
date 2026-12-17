import io
import logging
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core.lifecycle import Lifecycle, Status
from system.config import Config
from system.logger import configure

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

    def test_restart_after_error(self):
        self.app.start()
        failed_session = self.app.session
        with self.assertLogs("coc.LIFECYCLE", level="INFO") as logs:
            self.app.fail(ValueError("lỗi thử"))
            self.assertIs(self.app.status, Status.ERROR)
            self.app.stop()
            self.assertIs(self.app.status, Status.STOPPED)
            self.app.start()
        self.assertIs(self.app.status, Status.RUNNING)
        self.assertIsNotNone(failed_session.ended_at)
        self.assertNotEqual(self.app.session.id, failed_session.id)
        self.assertEqual([record.getMessage() for record in logs.records], [
            "RUNNING → ERROR", "ERROR → STOPPING", "STOPPING → STOPPED",
            "STOPPED → STARTING", "STARTING → RUNNING",
        ])

    def test_session_logs_once_with_id_counts_and_elapsed_time(self):
        app = Lifecycle(elapsed_clock=iter((10.0, 12.5)).__next__)
        with self.assertLogs("coc.SESSION", level="INFO") as logs:
            app.start()
            app.start()
            app.session.iterations = 3
            app.fail(ValueError("lỗi thử"))
            app.stop()
            app.stop()
        self.assertEqual([record.getMessage() for record in logs.records], [
            f"Bắt đầu phiên {app.session.id[:8]}",
            f"Kết thúc phiên {app.session.id} | Vòng hoàn thành: 3 | Lỗi: 1 | Thời gian: 2.500 giây",
        ])

class ConfigAndLoggerTests(unittest.TestCase):
    def test_rejects_nonpositive_interval(self):
        for interval in (-1, 0):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                Config(loop_interval_ms=interval)

    def test_rejects_invalid_log_level(self):
        with self.assertRaises(ValueError):
            Config(log_level="TRACE")

    def test_file_log_open_failure_keeps_console(self):
        logger = logging.Logger("coc")
        console = io.StringIO()
        with TemporaryDirectory() as folder:
            log_path = Path(folder) / "missing" / "test.log"
            with patch("system.logger.logging.getLogger", return_value=logger), redirect_stderr(console):
                configure(Config(), log_path)
                logger.info("loop continues")
        self.assertIn("File log unavailable", console.getvalue())
        self.assertIn("loop continues", console.getvalue())

    def test_reconfiguring_logger_does_not_duplicate_output(self):
        logger = logging.Logger("coc")
        console = io.StringIO()
        with TemporaryDirectory() as folder:
            log_path = Path(folder) / "test.log"
            try:
                with patch("system.logger.logging.getLogger", return_value=logger), redirect_stderr(console):
                    configure(Config(), log_path)
                    configure(Config(), log_path)
                    logger.info("Bản ghi thử")
            finally:
                for handler in logger.handlers[:]:
                    logger.removeHandler(handler)
                    handler.close()
            self.assertEqual(len(log_path.read_text(encoding="utf-8").splitlines()), 1)
        self.assertEqual(len(console.getvalue().splitlines()), 1)
        self.assertIn("Bản ghi thử", console.getvalue())
