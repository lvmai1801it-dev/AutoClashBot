import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from system.config import Config

def configure(config: Config, log_path: Path) -> None:
    """Cấu hình duy nhất các logger thuộc CoC Core."""
    logger = logging.getLogger("coc")
    logger.setLevel(config.log_level)
    logger.propagate = False
    formatter = logging.Formatter(
        "[%(asctime)s.%(msecs)03d] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    handlers = [logging.StreamHandler()]
    if config.log_to_file:
        handlers.append(RotatingFileHandler(
            log_path, maxBytes=5 * 1024 * 1024, backupCount=4, encoding="utf-8",
        ))
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()
    for handler in handlers:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
