"""Logging helpers for DocBuilder."""

import logging

from rich.logging import RichHandler


def get_logger(verbose: bool = False, quiet: bool = False) -> logging.Logger:
    """Return a logger with a RichHandler.

    ``verbose`` enables DEBUG logging; ``quiet`` is plumbed through for
    downstream progress-bar control but does not affect the handler level here.
    """
    logger = logging.getLogger("docbuilder")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.handlers.clear()
    handler = RichHandler(rich_tracebacks=True)
    handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.addHandler(handler)
    return logger
