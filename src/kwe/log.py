"""Structured logging setup."""

from __future__ import annotations

import logging
import sys

import structlog


def get_logger(name: str = "kwe") -> structlog.stdlib.BoundLogger:
    if not structlog.is_configured():
        logging.basicConfig(format="%(message)s", stream=sys.stderr, level=logging.INFO)
        logging.getLogger("httpx").setLevel(logging.WARNING)
        structlog.configure(
            processors=[
                structlog.processors.add_log_level,
                structlog.processors.TimeStamper(fmt="%H:%M:%S"),
                structlog.dev.ConsoleRenderer(colors=False),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
            logger_factory=structlog.stdlib.LoggerFactory(),
        )
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger
