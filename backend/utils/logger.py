"""
Centralized Logging Configuration

Provides a structured logging system for the Signals backend.
Supports different log levels, file output, and structured formatting.
"""

import logging
import sys
import os
from pathlib import Path
from logging.handlers import RotatingFileHandler
from datetime import datetime
from typing import Optional


class ColoredFormatter(logging.Formatter):
    """Custom formatter that adds colors to log levels."""
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
    }
    RESET = '\033[0m'
    
    def format(self, record):
        # Add color to levelname
        if record.levelname in self.COLORS:
            record.levelname = f"{self.COLORS[record.levelname]}{record.levelname}{self.RESET}"
        return super().format(record)


class StructuredFormatter(logging.Formatter):
    """Structured formatter for file logs."""
    
    def format(self, record):
        """Format log record with structured data."""
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        # Add extra fields if present
        if hasattr(record, 'extra_fields'):
            log_data.update(record.extra_fields)
        
        # Format as JSON-like string for readability
        parts = [f"{k}={v}" for k, v in log_data.items() if v]
        return " | ".join(parts)


def setup_logger(
    name: str = "signals",
    log_level: Optional[str] = None,
    log_dir: Optional[str] = None,
    enable_file_logging: bool = True,
    enable_console_logging: bool = True,
) -> logging.Logger:
    """
    Set up and configure the application logger.
    
    Args:
        name: Logger name (default: "signals")
        log_level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
                  Defaults to LOG_LEVEL env var or INFO
        log_dir: Directory for log files (defaults to ./logs)
        enable_file_logging: Whether to log to files
        enable_console_logging: Whether to log to console
        
    Returns:
        Configured logger instance
    """
    # Get log level from env or use default
    if log_level is None:
        log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    
    # Convert string to logging level
    numeric_level = getattr(logging, log_level, logging.INFO)
    
    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(numeric_level)
    
    # Avoid duplicate handlers if logger already configured
    if logger.handlers:
        return logger
    
    # Create log directory if needed
    if log_dir is None:
        log_dir = os.getenv("LOG_DIR", "logs")
    
    log_path = Path(log_dir)
    if enable_file_logging:
        log_path.mkdir(parents=True, exist_ok=True)
    
    # Console handler with colors
    if enable_console_logging:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        console_formatter = ColoredFormatter(
            fmt='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)
    
    # File handler with rotation
    if enable_file_logging:
        # Main log file
        file_handler = RotatingFileHandler(
            filename=log_path / "signals.log",
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding='utf-8'
        )
        file_handler.setLevel(numeric_level)
        file_formatter = StructuredFormatter()
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
        
        # Error log file (only errors and above)
        error_handler = RotatingFileHandler(
            filename=log_path / "signals_errors.log",
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding='utf-8'
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(file_formatter)
        logger.addHandler(error_handler)
    
    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Get a logger instance.
    
    If name is provided, creates a child logger.
    Otherwise returns the root signals logger.
    
    Args:
        name: Optional logger name (e.g., "signals.slack", "signals.ai")
        
    Returns:
        Logger instance
    """
    root_logger_name = "signals"
    
    if name:
        # Create child logger
        logger_name = f"{root_logger_name}.{name}"
    else:
        logger_name = root_logger_name
    
    logger = logging.getLogger(logger_name)
    
    # If logger has no handlers, set it up
    if not logger.handlers:
        # Set up root logger if not already done
        root_logger = logging.getLogger(root_logger_name)
        if not root_logger.handlers:
            setup_logger(name=root_logger_name)
    
    return logger


# Initialize root logger on import
_root_logger = setup_logger()
