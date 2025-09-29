"""Logging interface using loguru for the application."""

import sys
from pathlib import Path
from typing import Optional
from loguru import logger


def setup_logger(
    level: str = "DEBUG",
    log_file: Optional[str] = None,
    rotation: str = "10 MB",
    retention: str = "1 week",
    format: Optional[str] = None,
) -> None:
    """
    Configure the application logger with file and console outputs.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file. Defaults to 'app.log' in current directory
        rotation: When to rotate log file (e.g., "10 MB", "1 day", "1 week")
        retention: How long to keep old log files (e.g., "1 week", "30 days")
        format: Custom log format string. If None, uses default format
    """
    # Remove default handler
    logger.remove()

    # Set default log file path if not provided
    if log_file is None:
        log_file = Path.cwd() / "app.log"

    # Set default format if not provided
    if format is None:
        format = (
            "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        )

    # Add console handler (stdout for INFO and below, stderr for WARNING and above)
    logger.add(
        sys.stdout,
        format=format,
        level=level,
        filter=lambda record: record["level"].no < 30,  # Below WARNING
        colorize=True,
    )

    logger.add(
        sys.stderr,
        format=format,
        level="WARNING",
        colorize=True,
    )

    # Add file handler with rotation and retention
    logger.add(
        log_file,
        format=format,
        level=level,
        rotation=rotation,
        retention=retention,
        compression="zip",
        enqueue=True,  # Thread-safe logging
    )

    logger.info(f"Logger initialized with level: {level}, log file: {log_file}")


def get_logger(name: Optional[str] = None):
    """
    Get a logger instance, optionally with a specific name context.

    Args:
        name: Optional name for context (e.g., module name)

    Returns:
        Logger instance
    """
    if name:
        return logger.bind(name=name)
    return logger


# Initialize with default settings when module is imported
setup_logger()

# Export the main logger instance for direct use
__all__ = ["logger", "setup_logger", "get_logger"]
