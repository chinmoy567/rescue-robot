"""
Structured logging for all three processes.

Output is line-delimited JSON going to stderr. systemd captures it into
journalctl. A human-readable fallback kicks in if stderr isn't a pipe (local
dev).

Usage:
    from shared.logging_setup import configure_logging, get_logger

    configure_logging("p1", level="INFO")
    log = get_logger(__name__)
    log.info("serial_opened", port="/dev/ttyACM0", baud=115200)
"""
from __future__ import annotations

import logging
import sys
from typing import Any

import structlog


def configure_logging(process_name: str, level: str = "INFO") -> None:
    """Configure structlog + stdlib logging as JSON to stderr."""
    log_level = getattr(logging, level.upper(), logging.INFO)

    # stdlib logging goes to stderr, plain format — structlog wraps on top.
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stderr,
        level=log_level,
    )

    # Choose renderer based on whether stderr is a tty (dev) or pipe (systemd).
    if sys.stderr.isatty():
        renderer: Any = structlog.dev.ConsoleRenderer(colors=True)
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )

    # Bind the process name globally so every log line carries it.
    structlog.contextvars.bind_contextvars(process=process_name)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
