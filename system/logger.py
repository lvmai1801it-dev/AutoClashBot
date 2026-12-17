"""Cấu hình log console và file xoay vòng cho các logger của Core."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from system.config import Config, LOG_DIR

def configure(config: Config, log_path: Path = LOG_DIR / "coc_core.log") -> None:
    """Cấu hình duy nhất các logger thuộc CoC Core."""
    logger = logging.getLogger("coc")
    logger.setLevel(config.log_level)
    logger.propagate = False
    formatter = logging.Formatter(
        "[%(asctime)s.%(msecs)03d] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    handlers = [logging.StreamHandler()]
    file_error = None
    if config.log_to_file:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(RotatingFileHandler(
                log_path, maxBytes=5 * 1024 * 1024, backupCount=4, encoding="utf-8",
            ))
        except OSError as error:
            file_error = error
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()
    for handler in handlers:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    if file_error:
        logger.warning("File log unavailable; continuing on console: %s", file_error)
