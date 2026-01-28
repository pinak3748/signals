"""
Database Connection Management

Provides connection pooling and connection management for PostgreSQL.
Uses psycopg3 (psycopg) for database connectivity.
"""

import time
from contextlib import contextmanager
from typing import Optional, Generator, Any
from threading import Lock

import psycopg
from psycopg import Connection, OperationalError
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from config.database import DatabaseConfig, get_database_config
from utils.logger import get_logger

logger = get_logger("db.connection")


class DatabaseConnection:
    """
    Database connection manager with connection pooling.
    
    Provides:
    - Connection pooling for efficient resource usage
    - Automatic reconnection on connection loss
    - Health checking
    - Graceful shutdown
    """
    
    _instance: Optional["DatabaseConnection"] = None
    _lock = Lock()
    
    def __new__(cls, config: Optional[DatabaseConfig] = None) -> "DatabaseConnection":
        """
        Singleton pattern to ensure only one connection pool exists.
        
        Args:
            config: Optional database configuration
            
        Returns:
            DatabaseConnection instance
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, config: Optional[DatabaseConfig] = None):
        """
        Initialize database connection manager.
        
        Args:
            config: Optional database configuration. If None, loads from environment.
        """
        # Skip if already initialized (singleton)
        if getattr(self, "_initialized", False):
            return
        
        self.config = config or get_database_config()
        self._pool: Optional[ConnectionPool] = None
        self._is_connected = False
        self._connection_attempts = 0
        self._max_retries = 3
        self._retry_delay = 2  # seconds
        
        logger.info("=" * 60)
        logger.info("🗄️  DATABASE CONNECTION MANAGER INITIALIZED")
        logger.info("=" * 60)
        logger.info(f"Host: {self.config.host}:{self.config.port}")
        logger.info(f"Database: {self.config.database}")
        logger.info(f"User: {self.config.user}")
        logger.info(f"Pool size: {self.config.min_connections}-{self.config.max_connections}")
        logger.info("=" * 60)
        
        self._initialized = True
    
    def connect(self) -> bool:
        """
        Establish connection pool to the database.
        
        Implements retry logic with exponential backoff.
        
        Returns:
            True if connection successful, False otherwise
        """
        if self._is_connected and self._pool:
            logger.debug("Already connected to database")
            return True
        
        for attempt in range(1, self._max_retries + 1):
            try:
                logger.info(f"🔌 Connecting to PostgreSQL (attempt {attempt}/{self._max_retries})...")
                
                # Build connection string
                conninfo = (
                    f"host={self.config.host} "
                    f"port={self.config.port} "
                    f"dbname={self.config.database} "
                    f"user={self.config.user} "
                    f"password={self.config.password}"
                )
                
                # Create connection pool
                self._pool = ConnectionPool(
                    conninfo=conninfo,
                    min_size=self.config.min_connections,
                    max_size=self.config.max_connections,
                    timeout=self.config.connection_timeout,
                    open=True,
                    configure=self._configure_connection,
                )
                
                # Test connection
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT 1 as test")
                        result = cur.fetchone()
                        # Result is a dict due to dict_row factory
                        if result and result.get("test") == 1:
                            self._is_connected = True
                            self._connection_attempts = 0
                            logger.info("✅ Successfully connected to PostgreSQL")
                            return True
                
            except OperationalError as e:
                logger.error(f"❌ Database connection failed (attempt {attempt}): {e}")
                self._connection_attempts = attempt
                
                if attempt < self._max_retries:
                    delay = self._retry_delay * (2 ** (attempt - 1))  # Exponential backoff
                    logger.info(f"⏳ Retrying in {delay} seconds...")
                    time.sleep(delay)
            
            except Exception as e:
                logger.error(f"❌ Unexpected error connecting to database: {e}", exc_info=True)
                self._connection_attempts = attempt
                
                if attempt < self._max_retries:
                    delay = self._retry_delay * (2 ** (attempt - 1))
                    logger.info(f"⏳ Retrying in {delay} seconds...")
                    time.sleep(delay)
        
        logger.error(f"❌ Failed to connect to database after {self._max_retries} attempts")
        return False
    
    def _configure_connection(self, conn: Connection) -> None:
        """
        Configure a new connection from the pool.
        
        Args:
            conn: New connection to configure
        """
        # Set autocommit to False for explicit transaction control
        conn.autocommit = False
        
        # Set row factory to return dicts
        conn.row_factory = dict_row
    
    def disconnect(self) -> None:
        """Close all connections and shutdown the pool."""
        if self._pool:
            try:
                logger.info("🔌 Closing database connection pool...")
                self._pool.close()
                self._pool = None
                self._is_connected = False
                logger.info("✅ Database connection pool closed")
            except Exception as e:
                logger.error(f"❌ Error closing connection pool: {e}", exc_info=True)
    
    @contextmanager
    def get_connection(self) -> Generator[Connection, None, None]:
        """
        Get a connection from the pool.
        
        Usage:
            with db.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM signals")
        
        Yields:
            Database connection
            
        Raises:
            RuntimeError: If not connected to database
        """
        if not self._is_connected or not self._pool:
            # Try to connect
            if not self.connect():
                raise RuntimeError("Not connected to database and connection failed")
        
        try:
            with self._pool.connection() as conn:
                yield conn
        except OperationalError as e:
            logger.error(f"❌ Database operation failed: {e}")
            self._is_connected = False
            raise
    
    @contextmanager
    def get_cursor(self, commit: bool = True) -> Generator[Any, None, None]:
        """
        Get a cursor with automatic transaction management.
        
        Usage:
            with db.get_cursor() as cur:
                cur.execute("INSERT INTO signals ...")
        
        Args:
            commit: Whether to auto-commit after successful execution
            
        Yields:
            Database cursor with dict row factory
        """
        with self.get_connection() as conn:
            try:
                with conn.cursor() as cur:
                    yield cur
                if commit:
                    conn.commit()
            except Exception as e:
                conn.rollback()
                logger.error(f"❌ Database transaction failed, rolled back: {e}")
                raise
    
    def execute(
        self,
        query: str,
        params: Optional[tuple] = None,
        commit: bool = True,
    ) -> Optional[list]:
        """
        Execute a query and return results.
        
        Args:
            query: SQL query to execute
            params: Query parameters
            commit: Whether to commit after execution
            
        Returns:
            List of result rows for SELECT, None for other queries
        """
        with self.get_cursor(commit=commit) as cur:
            cur.execute(query, params)
            
            # Check if this is a SELECT query
            if cur.description:
                return cur.fetchall()
            return None
    
    def execute_many(
        self,
        query: str,
        params_list: list,
        commit: bool = True,
    ) -> None:
        """
        Execute a query with multiple parameter sets.
        
        Args:
            query: SQL query to execute
            params_list: List of parameter tuples
            commit: Whether to commit after execution
        """
        with self.get_cursor(commit=commit) as cur:
            cur.executemany(query, params_list)
    
    def is_connected(self) -> bool:
        """
        Check if database is connected.
        
        Returns:
            True if connected, False otherwise
        """
        return self._is_connected and self._pool is not None
    
    def health_check(self) -> dict:
        """
        Perform a health check on the database connection.
        
        Returns:
            Dictionary with health status information
        """
        health = {
            "connected": False,
            "pool_size": 0,
            "pool_available": 0,
            "response_time_ms": None,
            "error": None,
        }
        
        if not self._pool:
            health["error"] = "Connection pool not initialized"
            return health
        
        try:
            start_time = time.time()
            
            with self._pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 as test")
                    cur.fetchone()
            
            response_time = (time.time() - start_time) * 1000
            
            health["connected"] = True
            health["response_time_ms"] = round(response_time, 2)
            
            # Get pool stats (psycopg_pool uses different method names)
            try:
                stats = self._pool.get_stats()
                health["pool_size"] = stats.pool_size
                health["pool_available"] = stats.pool_available
            except AttributeError:
                # Fallback if stats are not available
                health["pool_size"] = self.config.max_connections
                health["pool_available"] = "N/A"
            
        except Exception as e:
            health["error"] = str(e)
            logger.error(f"❌ Database health check failed: {e}")
        
        return health


# Global connection instance
_db_connection: Optional[DatabaseConnection] = None


def get_db_connection() -> DatabaseConnection:
    """
    Get the global database connection instance.
    
    Returns:
        DatabaseConnection singleton instance
    """
    global _db_connection
    if _db_connection is None:
        _db_connection = DatabaseConnection()
    return _db_connection
