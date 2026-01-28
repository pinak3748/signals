"""
Health Check Service

Service for monitoring the health of various system components.
Provides detailed diagnostics for troubleshooting.
"""

from typing import Dict, Any, Optional
from datetime import datetime

from utils.logger import get_logger

logger = get_logger("health_check")


class HealthCheckService:
    """Service for comprehensive health checking of system components."""
    
    def __init__(
        self,
        message_processor: Optional[Any] = None,
    ):
        """
        Initialize health check service.
        
        Args:
            message_processor: MessageProcessorService instance
        """
        self.message_processor = message_processor
    
    def check_processor(self) -> Dict[str, Any]:
        """
        Check message processor health.
        
        Returns:
            Dictionary with processor health status
        """
        if not self.message_processor:
            return {"status": "unavailable", "reason": "Message processor not initialized"}
        
        try:
            slack_status = (
                "connected" if (hasattr(self.message_processor, 'listener') 
                and self.message_processor.listener) else "disconnected"
            )
            
            email_status = "enabled" if self.message_processor.email_poller else "disabled"
            
            pm_status = (
                "configured" if (self.message_processor.pm_config 
                and self.message_processor.pm_config.has_pms_configured()) 
                else "not_configured"
            )
            
            return {
                "status": "ok" if self.message_processor.is_running else "stopped",
                "is_running": self.message_processor.is_running,
                "slack_listener": slack_status,
                "email_poller": email_status,
                "pm_reminders": pm_status,
            }
        except Exception as e:
            logger.error(f"Error checking processor health: {e}", exc_info=True)
            return {"status": "error", "reason": str(e)}
    
    def check_storage(self) -> Dict[str, Any]:
        """
        Check storage (database) health.
        
        Returns:
            Dictionary with storage health status
        """
        if not self.message_processor:
            return {"status": "unavailable", "reason": "Message processor not initialized"}
        
        try:
            db_health = self.message_processor.signal_store.get_database_health()
            
            return {
                "status": db_health.get("status", "unknown"),
                "database": {
                    "status": db_health.get("status"),
                    "signals_count": db_health.get("signals_count", 0),
                    "schema_version": db_health.get("schema_version", "N/A"),
                    "message": db_health.get("message"),
                },
            }
        except Exception as e:
            logger.error(f"Error checking storage health: {e}", exc_info=True)
            return {"status": "error", "reason": str(e)}
    
    def check_services(self) -> Dict[str, Any]:
        """
        Check AI and other services health.
        
        Returns:
            Dictionary with service health status
        """
        if not self.message_processor:
            return {"status": "unavailable", "reason": "Message processor not initialized"}
        
        service_statuses = {}
        
        # Check AI service
        try:
            ai_connected = self.message_processor.ai_service.test_connection()
            service_statuses["ai_service"] = "connected" if ai_connected else "disconnected"
        except Exception as e:
            logger.warning(f"Error checking AI service: {e}")
            service_statuses["ai_service"] = "error"
        
        # Check RAG services
        if self.message_processor._rag_service:
            try:
                rag_enabled = self.message_processor._rag_service.enabled
                service_statuses["rag_service"] = "enabled" if rag_enabled else "disabled"
            except Exception as e:
                logger.warning(f"Error checking RAG service: {e}")
                service_statuses["rag_service"] = "error"
        else:
            service_statuses["rag_service"] = "not_initialized"
        
        # Check embedding service
        if self.message_processor._embedding_service:
            try:
                embedding_connected = self.message_processor._embedding_service.test_connection()
                service_statuses["embedding_service"] = "connected" if embedding_connected else "disconnected"
            except Exception as e:
                logger.warning(f"Error checking embedding service: {e}")
                service_statuses["embedding_service"] = "error"
        else:
            service_statuses["embedding_service"] = "not_initialized"
        
        all_ok = all(v in ["connected", "enabled", "ok"] for v in service_statuses.values() 
                     if v not in ["not_initialized", "disabled"])
        
        return {
            "status": "ok" if all_ok else "degraded",
            "services": service_statuses,
        }
    
    def check_celery(self) -> Dict[str, Any]:
        """
        Check Celery background task system health.
        
        Returns:
            Dictionary with Celery health status
        """
        try:
            from celery_app import celery_app
            
            if not celery_app:
                return {"status": "unavailable", "reason": "Celery app not available"}
            
            # Try to get worker stats
            worker_stats = None
            worker_status = "unknown"
            try:
                worker_stats = celery_app.control.inspect().active(timeout=2)
                worker_status = "ok" if worker_stats else "no_workers"
            except Exception as e:
                logger.debug(f"Could not reach Celery workers: {e}")
                worker_status = "unreachable"
            
            # Check beat scheduler
            beat_status = "unknown"
            try:
                beat_stats = celery_app.control.inspect().scheduled(timeout=2)
                beat_status = "ok" if beat_stats else "not_running"
            except Exception as e:
                logger.debug(f"Could not check Celery Beat: {e}")
                beat_status = "unreachable"
            
            # Check registered tasks
            registered_tasks = list(celery_app.tasks.keys())
            reminder_tasks = [t for t in registered_tasks if "reminder" in t.lower()]
            
            # Count active tasks
            active_tasks_count = 0
            if worker_stats:
                for worker, tasks in worker_stats.items():
                    active_tasks_count += len(tasks) if isinstance(tasks, list) else 0
            
            overall_status = "ok" if worker_status == "ok" and beat_status in ["ok", "not_running"] else "degraded"
            
            return {
                "status": overall_status,
                "workers": {
                    "status": worker_status,
                    "active_tasks_count": active_tasks_count,
                },
                "beat": {
                    "status": beat_status,
                },
                "tasks": {
                    "total_registered": len(registered_tasks),
                    "reminder_tasks": len(reminder_tasks),
                    "reminder_tasks_list": reminder_tasks,
                },
            }
            
        except Exception as e:
            logger.error(f"Error checking Celery health: {e}", exc_info=True)
            return {"status": "error", "reason": str(e)}
    
    def get_full_health(self) -> Dict[str, Any]:
        """
        Get comprehensive health check for all components.
        
        Returns:
            Dictionary with full system health status
        """
        processor_health = self.check_processor()
        storage_health = self.check_storage()
        services_health = self.check_services()
        celery_health = self.check_celery()
        
        # Determine overall status
        all_statuses = [
            processor_health.get("status"),
            storage_health.get("status"),
            services_health.get("status"),
            celery_health.get("status"),
        ]
        
        # If all critical components are ok
        critical_ok = all(s in ["ok", "connected", "enabled"] for s in all_statuses 
                         if s not in ["not_running", "no_workers", "disabled"])
        
        overall_status = "healthy" if critical_ok else "degraded"
        
        return {
            "status": overall_status,
            "timestamp": datetime.utcnow().isoformat(),
            "components": {
                "processor": processor_health,
                "storage": storage_health,
                "services": services_health,
                "celery": celery_health,
            },
        }
