"""
Database Module

Provides PostgreSQL database connectivity, connection pooling,
schema management, and repository classes.
"""

from .connection import DatabaseConnection, get_db_connection
from .schema import initialize_database, check_database_health
from .signal_repository import SignalRepository
from .task_repository import TaskRepository

__all__ = [
    "DatabaseConnection",
    "get_db_connection",
    "initialize_database",
    "check_database_health",
    "SignalRepository",
    "TaskRepository",
]
