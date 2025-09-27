from __future__ import annotations
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging(log_dir: str | Path = "logs", level: int = logging.INFO) -> logging.Logger:
    """
    Set up rotating file logging: 5 files x 5 MB. Human-readable format.
    """
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"

    logger = logging.getLogger("win_cv_trigger")
    logger.setLevel(level)
    logger.handlers.clear()

    fmt = "%(asctime)s | %(levelname)s | %(name)s | %(threadName)s | %(message)s"
    formatter = logging.Formatter(fmt)

    fh = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
    fh.setFormatter(formatter)
    fh.setLevel(level)

    sh = logging.StreamHandler()
    sh.setFormatter(formatter)
    sh.setLevel(level)

    logger.addHandler(fh)
    logger.addHandler(sh)
    logger.debug("Logging initialized at %s", log_file)
    return logger
