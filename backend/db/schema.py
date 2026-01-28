"""
Database Schema Management

Defines the database schema and provides initialization/migration utilities.
"""

from typing import Optional

from .connection import DatabaseConnection, get_db_connection
from utils.logger import get_logger

logger = get_logger("db.schema")


# Schema version for migrations
SCHEMA_VERSION = 3


# SQL statements for creating tables
CREATE_SIGNALS_TABLE = """
CREATE TABLE IF NOT EXISTS signals (
    -- Primary key
    signal_id VARCHAR(255) PRIMARY KEY,
    
    -- Source information
    source_type VARCHAR(50) NOT NULL,
    
    -- Content
    aggregated_text TEXT NOT NULL,
    message_count INTEGER DEFAULT 1,
    
    -- Metadata
    channel_id VARCHAR(255),
    channel_name VARCHAR(255),
    sender_id VARCHAR(255),
    sender_name VARCHAR(255),
    sender_type VARCHAR(50),
    
    -- Timing
    first_message_timestamp TIMESTAMPTZ,
    last_message_timestamp TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Prioritization
    priority VARCHAR(50) DEFAULT 'medium',
    needs_reply BOOLEAN DEFAULT FALSE,
    
    -- Classification (AI-filled)
    message_type VARCHAR(100),
    actionability VARCHAR(50),
    sentiment VARCHAR(50),
    
    -- Tasks (stored as JSONB array)
    extracted_tasks JSONB,
    
    -- Context
    thread_id VARCHAR(255),
    project_name VARCHAR(255),
    tags JSONB,
    
    -- Links and metadata
    extra_metadata JSONB,
    slack_message_link TEXT,
    email_message_link TEXT,
    links JSONB,
    is_file BOOLEAN DEFAULT FALSE,
    
    -- Status management
    status VARCHAR(50) DEFAULT 'active',
    
    -- Draft reply (AI-generated)
    draft_reply TEXT
);
"""


# SQL statement for creating tasks table
CREATE_TASKS_TABLE = """
CREATE TABLE IF NOT EXISTS tasks (
    -- Primary key
    task_id VARCHAR(255) PRIMARY KEY,
    
    -- Task content
    title VARCHAR(500) NOT NULL,
    description TEXT,
    
    -- Priority
    priority VARCHAR(50) DEFAULT 'medium',
    
    -- Status/State for Kanban board
    status VARCHAR(50) DEFAULT 'backlog',
    
    -- Progress (0-100)
    progress INTEGER DEFAULT 0,
    
    -- Assignment
    assignee_id VARCHAR(255),
    assignee_name VARCHAR(255),
    
    -- Link to source signal
    signal_id VARCHAR(255) REFERENCES signals(signal_id) ON DELETE SET NULL,
    
    -- Project name for filtering
    project_name VARCHAR(255),
    
    -- Counts for UI display
    attachments_count INTEGER DEFAULT 0,
    comments_count INTEGER DEFAULT 0,
    
    -- Timing
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
"""


# Create indexes for common queries
CREATE_INDEXES = """
-- Index for filtering by sender type
CREATE INDEX IF NOT EXISTS idx_signals_sender_type ON signals(sender_type);

-- Index for filtering by priority
CREATE INDEX IF NOT EXISTS idx_signals_priority ON signals(priority);

-- Index for filtering by project name
CREATE INDEX IF NOT EXISTS idx_signals_project_name ON signals(project_name);

-- Index for filtering by needs_reply
CREATE INDEX IF NOT EXISTS idx_signals_needs_reply ON signals(needs_reply);

-- Index for sorting by created_at (descending for newest first)
CREATE INDEX IF NOT EXISTS idx_signals_created_at ON signals(created_at DESC);

-- Index for filtering by status
CREATE INDEX IF NOT EXISTS idx_signals_status ON signals(status);

-- Index for filtering by source type
CREATE INDEX IF NOT EXISTS idx_signals_source_type ON signals(source_type);

-- GIN index for JSONB tags array (for contains queries)
CREATE INDEX IF NOT EXISTS idx_signals_tags ON signals USING GIN(tags);

-- Composite index for common filter combinations
CREATE INDEX IF NOT EXISTS idx_signals_status_created ON signals(status, created_at DESC);

-- Index for channel lookups
CREATE INDEX IF NOT EXISTS idx_signals_channel_id ON signals(channel_id);
"""


# Create indexes for tasks table
CREATE_TASKS_INDEXES = """
-- Index for looking up tasks by signal
CREATE INDEX IF NOT EXISTS idx_tasks_signal_id ON tasks(signal_id);

-- Index for filtering by priority
CREATE INDEX IF NOT EXISTS idx_tasks_priority ON tasks(priority);

-- Index for filtering by status
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);

-- Index for filtering by project
CREATE INDEX IF NOT EXISTS idx_tasks_project_name ON tasks(project_name);

-- Index for filtering by assignee
CREATE INDEX IF NOT EXISTS idx_tasks_assignee_id ON tasks(assignee_id);

-- Index for sorting by created_at (descending for newest first)
CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at DESC);
"""


# Schema version tracking table
CREATE_SCHEMA_VERSION_TABLE = """
CREATE TABLE IF NOT EXISTS schema_versions (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMPTZ DEFAULT NOW(),
    description TEXT
);
"""


def initialize_database(db: Optional[DatabaseConnection] = None) -> bool:
    """
    Initialize the database schema.
    
    Creates all required tables and indexes if they don't exist.
    
    Args:
        db: Optional database connection. If None, uses global connection.
        
    Returns:
        True if initialization successful, False otherwise
    """
    if db is None:
        db = get_db_connection()
    
    logger.info("=" * 60)
    logger.info("🗄️  INITIALIZING DATABASE SCHEMA")
    logger.info("=" * 60)
    
    try:
        # Ensure we're connected
        if not db.connect():
            logger.error("❌ Failed to connect to database")
            return False
        
        # Create schema version table
        logger.info("Creating schema version table...")
        db.execute(CREATE_SCHEMA_VERSION_TABLE)
        
        # Create signals table
        logger.info("Creating signals table...")
        db.execute(CREATE_SIGNALS_TABLE)
        
        # Create tasks table
        logger.info("Creating tasks table...")
        db.execute(CREATE_TASKS_TABLE)
        
        # Create indexes for signals
        logger.info("Creating signal indexes...")
        for statement in CREATE_INDEXES.split(";"):
            statement = statement.strip()
            if statement and not statement.startswith("--"):
                try:
                    db.execute(statement)
                except Exception as e:
                    logger.debug(f"Index creation note: {e}")
        
        # Create indexes for tasks
        logger.info("Creating task indexes...")
        for statement in CREATE_TASKS_INDEXES.split(";"):
            statement = statement.strip()
            if statement and not statement.startswith("--"):
                try:
                    db.execute(statement)
                except Exception as e:
                    logger.debug(f"Index creation note: {e}")
        
        # Run migrations for existing databases
        _run_migrations(db)
        
        # Ensure draft_reply column exists (direct check, not relying on migration)
        _ensure_draft_reply_column(db)
        
        # Ensure Kanban task columns exist (direct check, not relying on migration)
        _ensure_task_kanban_columns(db)
        
        # Record schema version
        logger.info("Recording schema version...")
        db.execute(
            """
            INSERT INTO schema_versions (version, description)
            VALUES (%s, %s)
            ON CONFLICT (version) DO NOTHING
            """,
            (SCHEMA_VERSION, "Schema v3: Added Kanban fields (status, progress, assignee, project_name, counts) to tasks table")
        )
        
        logger.info("=" * 60)
        logger.info("✅ DATABASE SCHEMA INITIALIZED SUCCESSFULLY")
        logger.info("=" * 60)
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize database schema: {e}", exc_info=True)
        return False


def _run_migrations(db: DatabaseConnection) -> None:
    """
    Run database migrations for existing databases.
    
    This handles upgrading existing databases to new schema versions.
    
    Args:
        db: Database connection
    """
    try:
        # Check current schema version
        result = db.execute(
            "SELECT MAX(version) as version FROM schema_versions"
        )
        current_version = 0
        if result and result[0]:
            current_version = result[0].get("version") or 0
        
        logger.info(f"Current schema version: {current_version}")
        
        # Migration from version 1 to 2: Add draft_reply column
        if current_version < 2:
            logger.info("Running migration: v1 -> v2 (adding draft_reply column)...")
            try:
                # Check if column exists
                result = db.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'signals' AND column_name = 'draft_reply'
                    """
                )
                if not result:
                    db.execute("ALTER TABLE signals ADD COLUMN draft_reply TEXT")
                    logger.info("✅ Added draft_reply column to signals table")
                else:
                    logger.info("draft_reply column already exists")
            except Exception as e:
                logger.warning(f"Migration note (draft_reply): {e}")
        
        # Migration from version 2 to 3: Add Kanban fields to tasks table
        if current_version < 3:
            logger.info("Running migration: v2 -> v3 (adding Kanban fields to tasks table)...")
            try:
                # Check and add status column
                result = db.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'tasks' AND column_name = 'status'
                    """
                )
                if not result:
                    db.execute("ALTER TABLE tasks ADD COLUMN status VARCHAR(50) DEFAULT 'backlog'")
                    logger.info("✅ Added status column to tasks table")
                
                # Check and add progress column
                result = db.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'tasks' AND column_name = 'progress'
                    """
                )
                if not result:
                    db.execute("ALTER TABLE tasks ADD COLUMN progress INTEGER DEFAULT 0")
                    logger.info("✅ Added progress column to tasks table")
                
                # Check and add assignee columns
                result = db.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'tasks' AND column_name = 'assignee_id'
                    """
                )
                if not result:
                    db.execute("ALTER TABLE tasks ADD COLUMN assignee_id VARCHAR(255)")
                    db.execute("ALTER TABLE tasks ADD COLUMN assignee_name VARCHAR(255)")
                    logger.info("✅ Added assignee columns to tasks table")
                
                # Check and add project_name column
                result = db.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'tasks' AND column_name = 'project_name'
                    """
                )
                if not result:
                    db.execute("ALTER TABLE tasks ADD COLUMN project_name VARCHAR(255)")
                    logger.info("✅ Added project_name column to tasks table")
                
                # Check and add count columns
                result = db.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'tasks' AND column_name = 'attachments_count'
                    """
                )
                if not result:
                    db.execute("ALTER TABLE tasks ADD COLUMN attachments_count INTEGER DEFAULT 0")
                    db.execute("ALTER TABLE tasks ADD COLUMN comments_count INTEGER DEFAULT 0")
                    logger.info("✅ Added count columns to tasks table")
                
            except Exception as e:
                logger.warning(f"Migration note (tasks Kanban fields): {e}")
        
        logger.info("✅ Migrations complete")
        
    except Exception as e:
        logger.warning(f"Migration check failed: {e}")


def _ensure_draft_reply_column(db: DatabaseConnection) -> None:
    """
    Ensure the draft_reply column exists in the signals table.
    
    This is a direct check that runs regardless of schema version,
    to handle cases where the migration failed or was skipped.
    """
    try:
        # Check if column exists
        result = db.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_name = 'signals' AND column_name = 'draft_reply'
            """
        )
        
        if not result:
            logger.info("Adding missing draft_reply column to signals table...")
            db.execute("ALTER TABLE signals ADD COLUMN draft_reply TEXT")
            logger.info("✅ Added draft_reply column")
        else:
            logger.debug("draft_reply column already exists")
            
    except Exception as e:
        logger.error(f"❌ Failed to ensure draft_reply column: {e}")
        raise  # Re-raise to make the error visible


def _ensure_task_kanban_columns(db: DatabaseConnection) -> None:
    """
    Ensure all Kanban-related columns exist in the tasks table.
    
    This is a direct check that runs regardless of schema version,
    to handle cases where the migration failed or was skipped.
    """
    try:
        # Check if tasks table exists
        result = db.execute(
            """
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_name = 'tasks'
            )
            """
        )
        
        if not result or not result[0].get("exists", False):
            logger.debug("Tasks table doesn't exist yet, will be created with full schema")
            return
        
        # List of columns to check and add if missing
        columns_to_add = [
            ("status", "VARCHAR(50) DEFAULT 'backlog'"),
            ("progress", "INTEGER DEFAULT 0"),
            ("assignee_id", "VARCHAR(255)"),
            ("assignee_name", "VARCHAR(255)"),
            ("project_name", "VARCHAR(255)"),
            ("attachments_count", "INTEGER DEFAULT 0"),
            ("comments_count", "INTEGER DEFAULT 0"),
        ]
        
        for column_name, column_def in columns_to_add:
            result = db.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_name = 'tasks' AND column_name = %s
                """,
                (column_name,)
            )
            
            if not result:
                logger.info(f"Adding missing {column_name} column to tasks table...")
                db.execute(f"ALTER TABLE tasks ADD COLUMN {column_name} {column_def}")
                logger.info(f"✅ Added {column_name} column to tasks table")
            else:
                logger.debug(f"{column_name} column already exists")
                
    except Exception as e:
        logger.error(f"❌ Failed to ensure task Kanban columns: {e}")
        raise  # Re-raise to make the error visible


def check_database_health(db: Optional[DatabaseConnection] = None) -> dict:
    """
    Check database health and schema status.
    
    Args:
        db: Optional database connection. If None, uses global connection.
        
    Returns:
        Dictionary with health status:
        {
            "healthy": bool,
            "connected": bool,
            "schema_version": int or None,
            "tables_exist": bool,
            "signals_count": int,
            "error": str or None
        }
    """
    if db is None:
        db = get_db_connection()
    
    health = {
        "healthy": False,
        "connected": False,
        "schema_version": None,
        "tables_exist": False,
        "signals_count": 0,
        "error": None,
    }
    
    try:
        # Check connection
        if not db.is_connected():
            if not db.connect():
                health["error"] = "Failed to connect to database"
                return health
        
        health["connected"] = True
        
        # Check if signals table exists
        result = db.execute(
            """
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_name = 'signals'
            )
            """
        )
        
        if result and result[0]:
            health["tables_exist"] = result[0].get("exists", False)
        
        if health["tables_exist"]:
            # Get signal count
            result = db.execute("SELECT COUNT(*) as count FROM signals")
            if result and result[0]:
                health["signals_count"] = result[0].get("count", 0)
            
            # Get schema version
            try:
                result = db.execute(
                    "SELECT MAX(version) as version FROM schema_versions"
                )
                if result and result[0]:
                    health["schema_version"] = result[0].get("version")
            except Exception:
                # Schema versions table might not exist yet
                pass
        
        health["healthy"] = health["connected"] and health["tables_exist"]
        
    except Exception as e:
        health["error"] = str(e)
        logger.error(f"❌ Database health check failed: {e}")
    
    return health


def drop_all_tables(db: Optional[DatabaseConnection] = None, confirm: bool = False) -> bool:
    """
    Drop all tables (for testing/reset purposes).
    
    WARNING: This will delete all data!
    
    Args:
        db: Optional database connection
        confirm: Must be True to actually drop tables
        
    Returns:
        True if successful, False otherwise
    """
    if not confirm:
        logger.warning("⚠️  drop_all_tables called without confirm=True, skipping")
        return False
    
    if db is None:
        db = get_db_connection()
    
    logger.warning("⚠️  DROPPING ALL TABLES - THIS WILL DELETE ALL DATA!")
    
    try:
        db.execute("DROP TABLE IF EXISTS tasks CASCADE")
        db.execute("DROP TABLE IF EXISTS signals CASCADE")
        db.execute("DROP TABLE IF EXISTS schema_versions CASCADE")
        logger.info("✅ All tables dropped")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to drop tables: {e}", exc_info=True)
        return False
