"""Enhanced logging utilities for ETL pipeline."""

import logging
import sys
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.logging import RichHandler
from rich.traceback import install as install_rich_traceback

from ..config import LOG_FORMAT, LOG_LEVEL


def setup_logging(
    level: str = LOG_LEVEL, log_file: Optional[str] = None, enable_rich_tracebacks: bool = True
) -> logging.Logger:
    """
    Setup enhanced logging with Rich formatting and optional file output.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
        log_file: Optional file path for logging output
        enable_rich_tracebacks: Whether to enable Rich traceback formatting

    Returns:
        Configured logger instance
    """
    # Install rich tracebacks for better error formatting
    if enable_rich_tracebacks:
        install_rich_traceback(show_locals=True)

    # Create console for rich output
    console = Console()

    # Configure logging
    handlers = []

    # Console handler with Rich formatting
    console_handler = RichHandler(
        console=console,
        rich_tracebacks=enable_rich_tracebacks,
        tracebacks_show_locals=True,
        show_path=False,
        show_time=True,
    )
    console_handler.setLevel(getattr(logging, level.upper()))
    handlers.append(console_handler)

    # File handler if specified
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)  # Always debug level for files
        file_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s"
        )
        file_handler.setFormatter(file_formatter)
        handlers.append(file_handler)

    # Configure root logger
    logging.basicConfig(
        level=logging.DEBUG,  # Set to DEBUG, handlers will filter
        handlers=handlers,
        force=True,  # Override any existing configuration
    )

    # Suppress noisy third-party loggers
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("playwright").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)
    logging.getLogger("anthropic").setLevel(logging.WARNING)

    # Return main ETL logger
    logger = logging.getLogger("etl")
    return logger


class ETLLogger:
    """Enhanced logger with context management and structured logging."""

    def __init__(self, name: str = "etl"):
        self.logger = logging.getLogger(name)
        self._context = {}

    def with_context(self, **kwargs) -> "ETLLogger":
        """Create logger with additional context."""
        new_logger = ETLLogger(self.logger.name)
        new_logger.logger = self.logger
        new_logger._context = {**self._context, **kwargs}
        return new_logger

    def _format_message(self, message: str) -> str:
        """Format message with context."""
        if not self._context:
            return message

        context_str = " | ".join(f"{k}={v}" for k, v in self._context.items())
        return f"[{context_str}] {message}"

    def debug(self, message: str, **kwargs):
        """Log debug message with context."""
        self.logger.debug(self._format_message(message), **kwargs)

    def info(self, message: str, **kwargs):
        """Log info message with context."""
        self.logger.info(self._format_message(message), **kwargs)

    def warning(self, message: str, **kwargs):
        """Log warning message with context."""
        self.logger.warning(self._format_message(message), **kwargs)

    def error(self, message: str, **kwargs):
        """Log error message with context."""
        self.logger.error(self._format_message(message), **kwargs)

    def exception(self, message: str, **kwargs):
        """Log exception with traceback and context."""
        self.logger.exception(self._format_message(message), **kwargs)

    def progress(self, current: int, total: int, message: str = "Processing"):
        """Log progress information."""
        percentage = (current / total * 100) if total > 0 else 0
        self.info(f"{message}: {current}/{total} ({percentage:.1f}%)")


def get_logger(name: str) -> ETLLogger:
    """Get enhanced logger instance."""
    return ETLLogger(name)


class PerformanceLogger:
    """Logger for tracking performance metrics."""

    def __init__(self, logger: ETLLogger):
        self.logger = logger
        self._metrics = {}

    def start_timer(self, operation: str):
        """Start timing an operation."""
        import time

        self._metrics[operation] = {"start": time.time()}
        self.logger.debug(f"Started {operation}")

    def end_timer(self, operation: str, count: Optional[int] = None):
        """End timing an operation and log results."""
        import time

        if operation not in self._metrics:
            self.logger.warning(f"Timer for {operation} was not started")
            return

        elapsed = time.time() - self._metrics[operation]["start"]
        self._metrics[operation]["elapsed"] = elapsed

        message = f"Completed {operation} in {elapsed:.2f}s"
        if count is not None:
            rate = count / elapsed if elapsed > 0 else 0
            message += f" ({count} items, {rate:.1f}/s)"

        self.logger.info(message)

    def log_memory_usage(self, operation: str):
        """Log memory usage for an operation."""
        try:
            import psutil

            process = psutil.Process()
            memory_mb = process.memory_info().rss / 1024 / 1024
            self.logger.debug(f"{operation} memory usage: {memory_mb:.1f} MB")
        except ImportError:
            self.logger.debug("psutil not available for memory monitoring")

    def get_metrics(self) -> dict:
        """Get all collected metrics."""
        return self._metrics.copy()


class ErrorTracker:
    """Utility for tracking and reporting errors across the pipeline."""

    def __init__(self, logger: ETLLogger):
        self.logger = logger
        self._errors = []
        self._warnings = []

    def add_error(self, error: Exception, context: str = ""):
        """Add error to tracker."""
        error_info = {"type": type(error).__name__, "message": str(error), "context": context}
        self._errors.append(error_info)
        self.logger.error(f"Error in {context}: {error}")

    def add_warning(self, message: str, context: str = ""):
        """Add warning to tracker."""
        warning_info = {"message": message, "context": context}
        self._warnings.append(warning_info)
        self.logger.warning(f"Warning in {context}: {message}")

    def has_errors(self) -> bool:
        """Check if any errors were recorded."""
        return len(self._errors) > 0

    def get_summary(self) -> dict:
        """Get error and warning summary."""
        return {
            "error_count": len(self._errors),
            "warning_count": len(self._warnings),
            "errors": self._errors,
            "warnings": self._warnings,
        }

    def log_summary(self):
        """Log summary of all errors and warnings."""
        summary = self.get_summary()

        if summary["error_count"] > 0:
            self.logger.error(f"Pipeline completed with {summary['error_count']} errors")
            for error in summary["errors"]:
                self.logger.error(f"  {error['context']}: {error['message']}")

        if summary["warning_count"] > 0:
            self.logger.warning(f"Pipeline completed with {summary['warning_count']} warnings")
            for warning in summary["warnings"]:
                self.logger.warning(f"  {warning['context']}: {warning['message']}")

        if summary["error_count"] == 0 and summary["warning_count"] == 0:
            self.logger.info("Pipeline completed successfully with no errors or warnings")


def configure_module_logging():
    """Configure logging for all ETL modules."""
    # This ensures consistent logging across all modules
    modules = ["etl.discovery", "etl.extract", "etl.validation", "etl.utils"]

    for module in modules:
        logger = logging.getLogger(module)
        logger.setLevel(logging.DEBUG)  # Will be filtered by handlers
