from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel
import threading
import asyncio
import uuid

from services import MessageProcessorService, HealthCheckService
from models import Signal
from utils.logger import get_logger

logger = get_logger("api")

app = FastAPI(
    title="Signals API",
    description="Multi Channel Project Command Center API",
    version="0.1.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure this properly in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global message processor service
message_processor: Optional[MessageProcessorService] = None
processor_thread: Optional[threading.Thread] = None

# Historical processing jobs tracking
historical_jobs: dict = {}


@app.on_event("startup")
async def startup_event():
    """Initialize services on startup."""
    global message_processor, processor_thread
    
    logger.info("🚀 Initializing Signals API...")
    
    # Initialize message processor
    message_processor = MessageProcessorService(
        store_jsonl=True,
        enable_email=False
    )
    
    # Automatically start the Slack listener in a background thread
    def run_processor():
        try:
            logger.info("Starting message processor in background thread")
            message_processor.start()
        except Exception as e:
            logger.error(f"❌ Error in processor thread: {e}", exc_info=True)
    
    processor_thread = threading.Thread(target=run_processor, daemon=True)
    processor_thread.start()
    
    logger.info("✅ Signals API initialized")
    logger.info("✅ Slack message listener started automatically")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    global message_processor
    
    logger.info("Shutting down Signals API...")
    
    if message_processor and message_processor.is_running:
        logger.info("🛑 Stopping message processor...")
        message_processor.stop()
    
    logger.info("✅ Signals API shutdown complete")


@app.get("/health")
async def health():
    """
    Health check endpoint.
    
    Returns:
        dict: Status and timestamp indicating the server is running
    """
    logger.debug("Health check requested")
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "processor_running": message_processor.is_running if message_processor else False,
    }


@app.get("/health/detailed")
async def health_detailed():
    """
    Detailed health check endpoint with component status.
    
    Uses HealthCheckService to comprehensively check all system components.
    
    Returns:
        dict: Detailed health status of all components
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    logger.debug("Detailed health check requested")
    
    health_service = HealthCheckService(message_processor=message_processor)
    return health_service.get_full_health()


@app.get("/health/celery")
async def health_celery():
    """
    Health check endpoint for Celery background tasks.
    
    Returns:
        dict: Status of Celery worker and scheduled tasks
    """
    logger.debug("Celery health check requested")
    
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    health_service = HealthCheckService(message_processor=message_processor)
    celery_health = health_service.check_celery()
    
    return {
        "status": celery_health.get("status"),
        "timestamp": datetime.utcnow().isoformat(),
        "celery": celery_health,
    }


@app.get("/")
async def root():
    """
    Root endpoint.
    
    Returns:
        dict: Welcome message and system status
    """
    stats = message_processor.get_stats() if message_processor else {}
    
    return {
        "message": "Signals API - Multi Channel Project Command Center",
        "version": "0.1.0",
        "processor_running": message_processor.is_running if message_processor else False,
        "stats": stats,
    }


# ============================================================================
# Signal Endpoints
# ============================================================================

@app.get("/api/signals")
async def get_signals(
    limit: Optional[int] = Query(50, description="Maximum number of signals to return"),
    sender_type: Optional[str] = Query(None, description="Filter by sender type (internal/external)"),
    priority: Optional[str] = Query(None, description="Filter by priority (urgent/high/medium/low)"),
    needs_reply: Optional[bool] = Query(None, description="Filter by needs_reply flag"),
    project_name: Optional[str] = Query(None, description="Filter by project name (e.g., 'geoside')"),
    tags: Optional[str] = Query(None, description="Filter by tags (comma-separated, e.g., 'ext,general')"),
    status: Optional[str] = Query(None, description="Filter by status (active/done/ignored/draft). Default: active"),
):
    """
    Get signals with optional filtering.
    
    Returns:
        List of signals matching the criteria
    """
    if not message_processor:
        logger.error("Message processor not initialized when getting signals")
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    # Parse tags if provided
    tag_list = None
    if tags:
        tag_list = [t.strip() for t in tags.split(",")]
    
    logger.debug(f"Fetching signals with filters: limit={limit}, sender_type={sender_type}, priority={priority}, project={project_name}, tags={tag_list}, status={status}")
    
    signals = message_processor.get_signals(
        limit=limit,
        sender_type=sender_type,
        priority=priority,
        project_name=project_name,
        tags=tag_list,
        status=status,
    )
    
    if needs_reply is not None:
        signals = [s for s in signals if s.needs_reply == needs_reply]
    
    logger.info(f"Returning {len(signals)} signals")
    
    return {
        "count": len(signals),
        "signals": [s.to_dict() for s in signals],
    }


@app.get("/api/signals/urgent/list")
async def get_urgent_signals(
    limit: Optional[int] = Query(50, description="Maximum number of signals to return"),
):
    """
    Get urgent signals (external messages needing reply).
    
    Returns:
        List of urgent signals
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    # Get external signals with high priority
    signals = message_processor.get_signals(
        limit=limit,
        sender_type="external",
    )
    
    # Filter for those needing reply
    urgent_signals = [s for s in signals if s.needs_reply]
    
    return {
        "count": len(urgent_signals),
        "signals": [s.to_dict() for s in urgent_signals],
    }


@app.get("/api/signals/stats")
async def get_signal_stats():
    """
    Get statistics about signals.
    
    Returns:
        Signal statistics
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    return message_processor.signal_store.get_stats()


@app.get("/api/signals/{signal_id}")
async def get_signal(signal_id: str):
    """
    Get a specific signal by ID.
    
    Args:
        signal_id: Signal ID to retrieve
        
    Returns:
        Signal details
    """
    if not message_processor:
        logger.error("Message processor not initialized when getting signal")
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    logger.debug(f"Fetching signal: {signal_id}")
    signal = message_processor.signal_store.get_signal_by_id(signal_id)
    
    if not signal:
        logger.warning(f"Signal not found: {signal_id}")
        raise HTTPException(status_code=404, detail="Signal not found")
    
    logger.debug(f"Found signal: {signal_id}")
    return signal.to_dict()


class SendReplyRequest(BaseModel):
    """Request model for sending a reply."""
    reply_text: Optional[str] = None  # If not provided, uses draft_reply from signal
    use_draft_reply: bool = True  # Whether to use draft_reply if reply_text is not provided


@app.post("/api/signals/{signal_id}/reply")
async def send_signal_reply(signal_id: str, request: SendReplyRequest):
    """
    Send a reply to a Slack channel/thread for the given signal.
    
    Args:
        signal_id: Signal ID to reply to
        request: Reply request with optional reply_text (uses draft_reply if not provided)
        
    Returns:
        Information about the sent message
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    # Get the signal
    signal = message_processor.signal_store.get_signal_by_id(signal_id)
    if not signal:
        raise HTTPException(status_code=404, detail="Signal not found")
    
    # Only support Slack messages for now
    if signal.source_type != "slack":
        raise HTTPException(
            status_code=400,
            detail=f"Reply is only supported for Slack messages. This signal is from {signal.source_type}"
        )
    
    # Determine reply text
    reply_text = request.reply_text
    if not reply_text:
        if request.use_draft_reply and signal.draft_reply:
            reply_text = signal.draft_reply
        else:
            raise HTTPException(
                status_code=400,
                detail="No reply text provided and signal has no draft_reply. Please provide reply_text."
            )
    
    if not reply_text or not reply_text.strip():
        raise HTTPException(status_code=400, detail="Reply text cannot be empty")
    
    # Get Slack WebClient from listener
    if not hasattr(message_processor.listener, 'web_client'):
        raise HTTPException(status_code=503, detail="Slack WebClient not available")
    
    web_client = message_processor.listener.web_client
    
    try:
        # Prepare message parameters
        message_params = {
            "channel": signal.channel_id,
            "text": reply_text.strip(),
        }
        
        # If this is a thread, reply in thread
        if signal.thread_id:
            message_params["thread_ts"] = signal.thread_id
            logger.info(f"Sending reply to thread {signal.thread_id} in channel {signal.channel_name}")
        else:
            logger.info(f"Sending reply to channel {signal.channel_name}")
        
        # Send the message
        response = web_client.chat_postMessage(**message_params)
        
        if response["ok"]:
            ts = response["message"]["ts"]
            logger.info(f"✅ Successfully sent reply to Slack. Message timestamp: {ts}")
            
            # Update signal status to indicate reply was sent
            # Optionally mark needs_reply as False if it was True
            if signal.needs_reply:
                message_processor.signal_store.update_signal(
                    signal_id,
                    {"needs_reply": False}
                )
            
            return {
                "success": True,
                "message": "Reply sent successfully",
                "signal_id": signal_id,
                "channel": signal.channel_name,
                "thread_id": signal.thread_id,
                "slack_message_ts": ts,
                "reply_text": reply_text,
            }
        else:
            error = response.get("error", "Unknown error")
            logger.error(f"Failed to send reply to Slack: {error}")
            raise HTTPException(status_code=500, detail=f"Failed to send reply: {error}")
            
    except Exception as e:
        logger.error(f"Error sending reply to Slack: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error sending reply: {str(e)}"
        )


# ============================================================================
# Factory & Processor Endpoints
# ============================================================================

@app.get("/api/factory/stats")
async def get_factory_stats():
    """
    Get factory statistics.
    
    Returns:
        Factory operation statistics
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    return message_processor.get_stats()


@app.post("/api/processor/start")
async def start_processor(background_tasks: BackgroundTasks):
    """
    Start the message processor in the background.
    
    Note: This starts the Slack listener which will block until stopped.
    """
    global message_processor, processor_thread
    
    if not message_processor:
        logger.error("Message processor not initialized when starting")
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    if message_processor.is_running:
        logger.info("Message processor already running")
        return {
            "status": "already_running",
            "message": "Message processor is already running",
        }
    
    logger.info("Starting message processor via API endpoint")
    
    # Start processor in a background thread
    def run_processor():
        try:
            message_processor.start()
        except Exception as e:
            logger.error(f"Error in processor thread: {e}", exc_info=True)
    
    processor_thread = threading.Thread(target=run_processor, daemon=True)
    processor_thread.start()
    
    return {
        "status": "starting",
        "message": "Message processor is starting...",
    }


@app.post("/api/processor/stop")
async def stop_processor():
    """
    Stop the message processor.
    """
    global message_processor
    
    if not message_processor:
        logger.error("Message processor not initialized when stopping")
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    if not message_processor.is_running:
        logger.info("Message processor not running")
        return {
            "status": "not_running",
            "message": "Message processor is not running",
        }
    
    logger.info("Stopping message processor via API endpoint")
    message_processor.stop()
    
    return {
        "status": "stopped",
        "message": "Message processor stopped successfully",
    }


@app.get("/api/processor/status")
async def get_processor_status():
    """
    Get processor status.
    
    Returns:
        Processor running status and statistics
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    return {
        "is_running": message_processor.is_running,
        "stats": message_processor.get_stats(),
    }


# ============================================================================
# Configuration Endpoints
# ============================================================================

@app.get("/api/config/external-identifiers")
async def get_external_identifiers():
    """
    Get current external identifier configuration.
    
    Returns:
        External user IDs and domains
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    return message_processor.config


@app.post("/api/config/external-identifiers")
async def update_external_identifiers(
    external_user_ids: List[str],
    external_domains: List[str],
):
    """
    Update external identifier configuration.
    
    Args:
        external_user_ids: List of Slack user IDs to mark as external
        external_domains: List of email domains to mark as external
        
    Returns:
        Updated configuration
    """
    if not message_processor:
        logger.error("Message processor not initialized when updating config")
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    logger.info(f"Updating external identifiers: {len(external_user_ids)} user IDs, {len(external_domains)} domains")
    
    # Save configuration
    from config import save_external_identifiers
    success = save_external_identifiers(external_user_ids, external_domains)
    
    if not success:
        logger.error("Failed to save external identifiers configuration")
        raise HTTPException(status_code=500, detail="Failed to save configuration")
    
    # Update factory
    message_processor.factory.external_user_ids = set(external_user_ids)
    message_processor.factory.external_domains = set(external_domains)
    message_processor.config = {
        "external_user_ids": external_user_ids,
        "external_domains": external_domains,
    }
    
    logger.info("External identifiers configuration updated successfully")
    
    return {
        "status": "updated",
        "config": message_processor.config,
    }


# ============================================================================
# Historical Message Processing Endpoints
# ============================================================================

class HistoricalProcessRequest(BaseModel):
    """Request model for historical message processing."""
    channel: str  # Channel name (e.g., "#general") or channel ID
    start_date: str  # ISO format date string (e.g., "2024-01-01T00:00:00")
    end_date: str  # ISO format date string (e.g., "2024-01-31T23:59:59")
    batch_size_days: Optional[int] = 1  # Fetch messages in batches of N days (for API rate limiting)


@app.post("/api/historical/process")
async def process_historical_messages(
    request: HistoricalProcessRequest,
    background_tasks: BackgroundTasks,
):
    """
    Process historical messages from a channel within a date range.
    
    This endpoint fetches all messages (including thread replies) from the specified
    channel within the date range, groups them by conversation/thread, summarizes them,
    and generates signals directly (no debounce). Messages are fetched in batches for
    API rate limiting, but processing happens immediately without waiting.
    
    Args:
        request: HistoricalProcessRequest with channel, dates, and batch settings
        
    Returns:
        Job information with job_id for tracking progress
    """
    if not message_processor:
        logger.error("Message processor not initialized")
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    # Parse dates
    try:
        start_date = datetime.fromisoformat(request.start_date.replace("Z", "+00:00"))
        end_date = datetime.fromisoformat(request.end_date.replace("Z", "+00:00"))
    except ValueError as e:
        logger.error(f"Invalid date format: {e}")
        raise HTTPException(status_code=400, detail=f"Invalid date format: {e}")
    
    # Validate date range
    if start_date >= end_date:
        raise HTTPException(status_code=400, detail="start_date must be before end_date")
    
    # Check date range size (warn if very large)
    days_diff = (end_date - start_date).days
    if days_diff > 90:
        logger.warning(f"Large date range requested: {days_diff} days")
    
    # Generate job ID
    job_id = str(uuid.uuid4())
    
    # Initialize job status
    historical_jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "channel": request.channel,
        "start_date": request.start_date,
        "end_date": request.end_date,
        "created_at": datetime.utcnow().isoformat(),
        "stats": None,
        "error": None,
    }
    
    logger.info(f"Queued historical processing job {job_id}: channel={request.channel}, "
               f"start={request.start_date}, end={request.end_date}")
    
    # Process in background
    def process_job():
        """Background task to process historical messages."""
        try:
            historical_jobs[job_id]["status"] = "processing"
            logger.info(f"Starting historical processing job {job_id}")
            
            stats = message_processor.process_historical_messages(
                channel_identifier=request.channel,
                start_date=start_date,
                end_date=end_date,
                batch_size_days=request.batch_size_days,
            )
            
            historical_jobs[job_id]["status"] = "completed"
            historical_jobs[job_id]["stats"] = stats
            historical_jobs[job_id]["completed_at"] = datetime.utcnow().isoformat()
            
            logger.info(f"Completed historical processing job {job_id}: {stats}")
            
        except Exception as e:
            historical_jobs[job_id]["status"] = "failed"
            historical_jobs[job_id]["error"] = str(e)
            historical_jobs[job_id]["failed_at"] = datetime.utcnow().isoformat()
            logger.error(f"Historical processing job {job_id} failed: {e}", exc_info=True)
    
    background_tasks.add_task(process_job)
    
    return {
        "job_id": job_id,
        "status": "queued",
        "message": "Historical message processing started",
        "channel": request.channel,
        "start_date": request.start_date,
        "end_date": request.end_date,
    }


@app.get("/api/historical/status/{job_id}")
async def get_historical_job_status(job_id: str):
    """
    Get status of a historical message processing job.
    
    Args:
        job_id: Job ID returned from /api/historical/process
        
    Returns:
        Job status and statistics
    """
    if job_id not in historical_jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return historical_jobs[job_id]


@app.get("/api/historical/jobs")
async def list_historical_jobs(
    limit: Optional[int] = Query(50, description="Maximum number of jobs to return"),
):
    """
    List all historical processing jobs.
    
    Returns:
        List of jobs sorted by creation time (newest first)
    """
    jobs = list(historical_jobs.values())
    jobs.sort(key=lambda x: x["created_at"], reverse=True)
    
    if limit:
        jobs = jobs[:limit]
    
    return {
        "count": len(jobs),
        "jobs": jobs,
    }


# ============================================================================
# Database Endpoints
# ============================================================================

@app.get("/api/db/health")
async def get_database_health():
    """
    Get database health status.
    
    Returns:
        Database health information including connection status and stats
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    return message_processor.signal_store.get_database_health()


@app.post("/api/db/migrate")
async def migrate_jsonl_to_database(background_tasks: BackgroundTasks):
    """
    Migrate signals from JSONL file to PostgreSQL database.
    
    This endpoint migrates existing signals from the JSONL backup file
    to the PostgreSQL database. Signals that already exist in the database
    will be skipped.
    
    Returns:
        Migration status and statistics
    """
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    if not message_processor.signal_store.is_database_available():
        raise HTTPException(status_code=503, detail="Database not available")
    
    logger.info("Starting JSONL to PostgreSQL migration...")
    
    result = message_processor.signal_store.migrate_jsonl_to_database()
    
    return result


# ============================================================================
# Signal Status Update Endpoints
# ============================================================================

class SignalStatusUpdate(BaseModel):
    """Request model for signal status update."""
    status: str  # "active", "done", "ignored", "to_do"


# Global task repository (initialized on startup)
task_repository = None


@app.patch("/api/signals/{signal_id}/status")
async def update_signal_status(signal_id: str, update: SignalStatusUpdate):
    """
    Update a signal's status.
    
    When status is set to 'to_do', a task is automatically created from the signal.
    
    Args:
        signal_id: Signal ID to update
        update: Status update with new status value
        
    Returns:
        Updated signal (and task info if status is 'to_do')
    """
    global task_repository
    
    if not message_processor:
        raise HTTPException(status_code=503, detail="Message processor not initialized")
    
    valid_statuses = ["active", "done", "ignored", "to_do"]
    if update.status not in valid_statuses:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid status '{update.status}'. Must be one of: {valid_statuses}"
        )
    
    # Get the signal first to create task if needed
    signal = message_processor.signal_store.get_signal_by_id(signal_id)
    if not signal:
        raise HTTPException(status_code=404, detail="Signal not found")
    
    created_tasks = []
    
    # If status is 'to_do', create tasks from the signal
    if update.status == "to_do":
        try:
            # Initialize task repository if needed
            if task_repository is None:
                from db import TaskRepository
                task_repository = TaskRepository()
            
            # Check if tasks already exist for this signal
            existing_tasks = task_repository.get_by_signal_id(signal_id)
            if existing_tasks:
                logger.info(f"Tasks already exist for signal {signal_id}, skipping task creation")
            else:
                # Import Task model
                from models import Task
                
                # Check if signal has extracted tasks
                if signal.extracted_tasks and len(signal.extracted_tasks) > 0:
                    # Create a task for each extracted task
                    for idx, extracted_task in enumerate(signal.extracted_tasks):
                        try:
                            # Get task details from extracted task
                            task_title = extracted_task.get("title", "").strip()
                            task_description = extracted_task.get("description", "").strip()
                            task_priority = extracted_task.get("priority", signal.priority)
                            
                            # Validate and set defaults
                            if not task_title:
                                # Fallback to signal title or generate one
                                if len(signal.extracted_tasks) > 1:
                                    task_title = f"Task {idx + 1} from signal"
                                else:
                                    task_title = signal.get_title()
                            
                            if not task_description:
                                task_description = signal.aggregated_text
                            
                            # Validate priority
                            valid_priorities = ["urgent", "high", "medium", "low"]
                            if task_priority not in valid_priorities:
                                task_priority = signal.priority
                            
                            # Create task from extracted task
                            task = Task.from_signal(
                                signal_id=signal.signal_id,
                                title=task_title,
                                description=task_description,
                                priority=task_priority,
                                project_name=signal.project_name,
                            )
                            
                            # Save task to database
                            task_id = task_repository.create(task.to_dict())
                            if task_id:
                                created_tasks.append(task.to_dict())
                                logger.info(f"Created task {task_id} from extracted task '{task_title}' in signal {signal_id}")
                            else:
                                logger.warning(f"Failed to create task from extracted task '{task_title}' in signal {signal_id}")
                        except Exception as e:
                            logger.error(f"Error creating task from extracted task: {e}", exc_info=True)
                            continue
                else:
                    # Fallback: Create a single task from the signal if no extracted tasks
                    task_title = signal.get_title()
                    task = Task.from_signal(
                        signal_id=signal.signal_id,
                        title=task_title,
                        description=signal.aggregated_text,
                        priority=signal.priority,
                        project_name=signal.project_name,
                    )
                    
                    # Save task to database
                    task_id = task_repository.create(task.to_dict())
                    if task_id:
                        created_tasks.append(task.to_dict())
                        logger.info(f"Created task {task_id} from signal {signal_id}")
                    else:
                        logger.warning(f"Failed to create task from signal {signal_id}")
                
        except Exception as e:
            logger.error(f"Error creating tasks from signal: {e}", exc_info=True)
            # Don't fail the status update even if task creation fails
    
    # Update signal status
    success = message_processor.signal_store.update_status(signal_id, update.status)
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to update signal status")
    
    # Get updated signal
    updated_signal = message_processor.signal_store.get_signal_by_id(signal_id)
    
    response = {
        "status": "updated",
        "signal_id": signal_id,
        "new_status": update.status,
    }
    
    if updated_signal:
        response["signal"] = updated_signal.to_dict()
    
    if created_tasks:
        response["tasks"] = created_tasks
        response["task_count"] = len(created_tasks)
        if len(created_tasks) == 1:
            response["task"] = created_tasks[0]  # Keep backward compatibility
            response["message"] = "Signal status updated and task created"
        else:
            response["message"] = f"Signal status updated and {len(created_tasks)} tasks created"
    
    return response


# ============================================================================
# Task Endpoints
# ============================================================================

class TaskCreate(BaseModel):
    """Request model for creating a task."""
    title: str
    description: str = ""
    priority: str = "medium"
    signal_id: Optional[str] = None
    project_name: Optional[str] = None
    status: Optional[str] = "backlog"
    progress: Optional[int] = 0


class TaskUpdate(BaseModel):
    """Request model for updating a task."""
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    progress: Optional[int] = None
    assignee_id: Optional[str] = None
    assignee_name: Optional[str] = None
    project_name: Optional[str] = None
    attachments_count: Optional[int] = None
    comments_count: Optional[int] = None


def _get_task_repository():
    """Get or initialize the task repository."""
    global task_repository
    if task_repository is None:
        from db import TaskRepository
        task_repository = TaskRepository()
    return task_repository


@app.get("/api/tasks")
async def get_tasks(
    limit: Optional[int] = Query(50, description="Maximum number of tasks to return"),
    signal_id: Optional[str] = Query(None, description="Filter by linked signal ID"),
    priority: Optional[str] = Query(None, description="Filter by priority (urgent/high/medium/low)"),
    status: Optional[str] = Query(None, description="Filter by status (backlog/in_progress/done)"),
    project_name: Optional[str] = Query(None, description="Filter by project name"),
    assignee_id: Optional[str] = Query(None, description="Filter by assignee ID"),
    channel_name: Optional[str] = Query(None, description="Filter by channel name"),
):
    """
    Get tasks with optional filtering.
    
    Returns:
        List of tasks matching the criteria
    """
    try:
        repo = _get_task_repository()
        tasks = repo.get_all(
            limit=limit,
            signal_id=signal_id,
            priority=priority,
            status=status,
            project_name=project_name,
            assignee_id=assignee_id,
            channel_name=channel_name,
        )
        
        return {
            "count": len(tasks),
            "tasks": tasks,
        }
    except Exception as e:
        logger.error(f"Error getting tasks: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/tasks/stats")
async def get_task_stats():
    """
    Get statistics about tasks.
    
    Returns:
        Task statistics
    """
    try:
        repo = _get_task_repository()
        return repo.get_stats()
    except Exception as e:
        logger.error(f"Error getting task stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str):
    """
    Get a specific task by ID.
    
    Args:
        task_id: Task ID to retrieve
        
    Returns:
        Task details
    """
    try:
        repo = _get_task_repository()
        task = repo.get_by_id(task_id)
        
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        
        return task
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting task {task_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/tasks")
async def create_task(task_data: TaskCreate):
    """
    Create a new task manually.
    
    Args:
        task_data: Task creation data
        
    Returns:
        Created task
    """
    try:
        from models import Task
        
        # Validate priority
        valid_priorities = ["urgent", "high", "medium", "low"]
        if task_data.priority not in valid_priorities:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid priority '{task_data.priority}'. Must be one of: {valid_priorities}"
            )
        
        # Validate status
        valid_statuses = ["backlog", "in_progress", "done"]
        status = task_data.status or "backlog"
        if status not in valid_statuses:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status '{status}'. Must be one of: {valid_statuses}"
            )
        
        # Validate progress
        progress = task_data.progress or 0
        if not (0 <= progress <= 100):
            raise HTTPException(
                status_code=400,
                detail="Progress must be between 0 and 100"
            )
        
        # Create task
        task = Task.create(
            title=task_data.title,
            description=task_data.description or "",
            priority=task_data.priority,
            signal_id=task_data.signal_id,
            project_name=task_data.project_name,
        )
        # Override status and progress if provided
        task.status = status
        task.progress = progress
        
        # Save to database
        repo = _get_task_repository()
        task_id = repo.create(task.to_dict())
        
        if not task_id:
            raise HTTPException(status_code=500, detail="Failed to create task")
        
        logger.info(f"Created task {task_id}")
        return task.to_dict()
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating task: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/api/tasks/{task_id}")
async def update_task(task_id: str, task_data: TaskUpdate):
    """
    Update a task's fields.
    
    Args:
        task_id: Task ID to update
        task_data: Fields to update
        
    Returns:
        Updated task
    """
    try:
        repo = _get_task_repository()
        
        # Check if task exists
        existing = repo.get_by_id(task_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Task not found")
        
        # Build updates dict
        updates = {}
        if task_data.title is not None:
            updates["title"] = task_data.title
        if task_data.description is not None:
            updates["description"] = task_data.description
        if task_data.priority is not None:
            valid_priorities = ["urgent", "high", "medium", "low"]
            if task_data.priority not in valid_priorities:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid priority '{task_data.priority}'. Must be one of: {valid_priorities}"
                )
            updates["priority"] = task_data.priority
        if task_data.status is not None:
            valid_statuses = ["backlog", "in_progress", "done"]
            if task_data.status not in valid_statuses:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid status '{task_data.status}'. Must be one of: {valid_statuses}"
                )
            updates["status"] = task_data.status
        if task_data.progress is not None:
            if not (0 <= task_data.progress <= 100):
                raise HTTPException(
                    status_code=400,
                    detail="Progress must be between 0 and 100"
                )
            updates["progress"] = task_data.progress
        if task_data.assignee_id is not None:
            updates["assignee_id"] = task_data.assignee_id
        if task_data.assignee_name is not None:
            updates["assignee_name"] = task_data.assignee_name
        if task_data.project_name is not None:
            updates["project_name"] = task_data.project_name
        if task_data.attachments_count is not None:
            updates["attachments_count"] = task_data.attachments_count
        if task_data.comments_count is not None:
            updates["comments_count"] = task_data.comments_count
        
        if not updates:
            # Nothing to update, return existing task
            return existing
        
        # Update task
        success = repo.update(task_id, updates)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update task")
        
        # Get updated task
        updated = repo.get_by_id(task_id)
        logger.info(f"Updated task {task_id}")
        return updated
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating task {task_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: str):
    """
    Delete a task.
    
    Args:
        task_id: Task ID to delete
        
    Returns:
        Deletion confirmation
    """
    try:
        repo = _get_task_repository()
        
        # Check if task exists
        existing = repo.get_by_id(task_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Task not found")
        
        # Delete task
        success = repo.delete(task_id)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to delete task")
        
        logger.info(f"Deleted task {task_id}")
        return {"status": "deleted", "task_id": task_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting task {task_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Users/People Directory Endpoints
# ============================================================================

@app.get("/api/users")
async def get_users():
    """
    Get all users from the Slack user cache (people directory).
    
    Returns:
        List of users with their details
    """
    try:
        import json
        from pathlib import Path
        
        # Path to Slack user cache
        backend_dir = Path(__file__).parent
        cache_file = backend_dir / "slack_user_cache.json"
        
        if not cache_file.exists():
            logger.warning("Slack user cache file not found")
            return {"users": [], "count": 0}
        
        # Read cache file
        with open(cache_file, "r") as f:
            cache_data = json.load(f)
        
        users = cache_data.get("users", {})
        
        # Convert to list format
        user_list = []
        for user_id, user_data in users.items():
            # Skip bots
            if user_data.get("is_bot", False):
                continue
            
            user_list.append({
                "id": user_data.get("id", user_id),
                "name": user_data.get("name", ""),
                "real_name": user_data.get("real_name", ""),
                "display_name": user_data.get("display_name", ""),
                "email": user_data.get("email"),
            })
        
        return {
            "users": user_list,
            "count": len(user_list),
        }
        
    except Exception as e:
        logger.error(f"Error getting users: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/channels")
async def get_channels():
    """
    Get all unique channels from signals (for filtering).
    
    Returns:
        List of unique channel names
    """
    try:
        if not message_processor:
            raise HTTPException(status_code=503, detail="Message processor not initialized")
        
        # Get signals to extract unique channels
        signals = message_processor.get_signals(limit=10000)
        
        # Extract unique channel names
        channels = set()
        for signal in signals:
            if signal.channel_name:
                channels.add(signal.channel_name)
        
        channel_list = sorted(list(channels))
        
        return {
            "channels": channel_list,
            "count": len(channel_list),
        }
        
    except Exception as e:
        logger.error(f"Error getting channels: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
