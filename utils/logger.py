"""Logging configuration for QE AI System."""
# Import sys module for accessing standard input/output/error streams
import sys
# Import loguru logger for advanced logging capabilities
from loguru import logger
# Import Path for handling file paths
from pathlib import Path

# Remove default logger handler to customize logging
logger.remove()

# Create logs directory if it doesn't exist
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)

# Add console handler with colored output for interactive feedback
logger.add(
    sys.stdout,  # Log to standard output
    # Format string with colors for better readability
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    level="INFO",  # Only show INFO level and above on console
    colorize=True  # Enable colored output
)

# Add file handler for all logs with detailed information
logger.add(
    log_dir / "qe_ai_{time:YYYY-MM-DD}.log",  # Daily log files
    # Format string without colors for log files
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    level="DEBUG",  # Log all DEBUG and above to file
    rotation="00:00",  # Rotate log file at midnight
    retention="30 days",  # Keep logs for 30 days
    compression="zip"  # Compress rotated log files
)

# Add separate error log file for tracking issues
logger.add(
    log_dir / "errors_{time:YYYY-MM-DD}.log",  # Daily error log files
    # Format string without colors for log files
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    level="ERROR",  # Only log ERROR level and above
    rotation="00:00",  # Rotate log file at midnight
    retention="90 days",  # Keep error logs for 90 days
    compression="zip"  # Compress rotated log files
)

# Function to get a logger instance with the specified module name
def get_logger(name: str):
    """Get a logger instance with the specified name."""
    # Return logger bound to the module name for better context
    return logger.bind(name=name)
