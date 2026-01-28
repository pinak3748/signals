"""
Backfill Script for Qdrant Vector Database

Indexes existing signals from PostgreSQL into Qdrant for RAG-based context retrieval.
This script should be run once after upgrading to the RAG system.
"""

import sys
from pathlib import Path

# Add parent directory to path for imports
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

import time
from typing import List, Dict, Any

from models.signal import SignalStore, Signal
from services.embedding_service import EmbeddingService
from services.rag_service import RAGService
from utils.logger import get_logger

logger = get_logger("backfill")


class QdrantBackfiller:
    """
    Backfill existing signals into Qdrant for semantic search.
    """
    
    def __init__(self):
        """Initialize backfiller with required services."""
        logger.info("=" * 80)
        logger.info("🔄 QDRANT BACKFILL INITIALIZATION")
        logger.info("=" * 80)
        
        # Initialize services
        self.signal_store = SignalStore(use_database=True)
        self.embedding_service = EmbeddingService()
        self.rag_service = RAGService()
        
        # Verify services are available
        if not self.rag_service.enabled:
            raise Exception("RAG service is not enabled. Check QDRANT configuration.")
        
        if not self.rag_service.test_connection():
            raise Exception("Cannot connect to Qdrant. Ensure Qdrant is running.")
        
        if not self.embedding_service.test_connection():
            raise Exception("Cannot connect to Ollama. Ensure Ollama is running.")
        
        logger.info("✅ All services initialized successfully")
        logger.info("=" * 80)
    
    def backfill_all_signals(
        self,
        batch_size: int = 100,
        skip_existing: bool = True,
    ) -> Dict[str, int]:
        """
        Backfill all signals from PostgreSQL into Qdrant.
        
        Args:
            batch_size: Number of signals to process in each batch
            skip_existing: Whether to skip signals already in Qdrant
            
        Returns:
            Dictionary with statistics
        """
        logger.info("=" * 80)
        logger.info("🚀 STARTING QDRANT BACKFILL")
        logger.info("=" * 80)
        
        stats = {
            "total_signals": 0,
            "processed": 0,
            "skipped": 0,
            "indexed": 0,
            "failed": 0,
            "no_project": 0,
        }
        
        start_time = time.time()
        
        try:
            # Get all signals from store
            logger.info("📥 Fetching all signals from database...")
            all_signals = self.signal_store.get_signals(limit=None)
            stats["total_signals"] = len(all_signals)
            
            logger.info(f"Found {stats['total_signals']} signals to process")
            
            if stats["total_signals"] == 0:
                logger.warning("No signals found in database. Nothing to backfill.")
                return stats
            
            # Process in batches
            for i in range(0, len(all_signals), batch_size):
                batch = all_signals[i:i + batch_size]
                batch_num = (i // batch_size) + 1
                total_batches = (len(all_signals) + batch_size - 1) // batch_size
                
                logger.info(f"📦 Processing batch {batch_num}/{total_batches} ({len(batch)} signals)")
                
                for signal in batch:
                    result = self._process_signal(signal, skip_existing)
                    
                    if result == "indexed":
                        stats["indexed"] += 1
                    elif result == "skipped":
                        stats["skipped"] += 1
                    elif result == "no_project":
                        stats["no_project"] += 1
                    elif result == "failed":
                        stats["failed"] += 1
                    
                    stats["processed"] += 1
                
                # Log progress
                progress = (stats["processed"] / stats["total_signals"]) * 100
                logger.info(
                    f"Progress: {stats['processed']}/{stats['total_signals']} ({progress:.1f}%) - "
                    f"Indexed: {stats['indexed']}, Skipped: {stats['skipped']}, "
                    f"No project: {stats['no_project']}, Failed: {stats['failed']}"
                )
            
            elapsed = time.time() - start_time
            
            logger.info("=" * 80)
            logger.info("✅ BACKFILL COMPLETE")
            logger.info("=" * 80)
            logger.info(f"Total signals: {stats['total_signals']}")
            logger.info(f"Successfully indexed: {stats['indexed']}")
            logger.info(f"Skipped (existing/no text): {stats['skipped']}")
            logger.info(f"No project name: {stats['no_project']}")
            logger.info(f"Failed: {stats['failed']}")
            logger.info(f"Time elapsed: {elapsed:.2f}s")
            logger.info(f"Rate: {stats['total_signals'] / elapsed:.2f} signals/sec")
            logger.info("=" * 80)
            
            return stats
            
        except Exception as e:
            logger.error(f"❌ Backfill failed: {e}", exc_info=True)
            raise
    
    def _process_signal(self, signal: Signal, skip_existing: bool) -> str:
        """
        Process a single signal for indexing.
        
        Args:
            signal: Signal to process
            skip_existing: Whether to skip if already exists
            
        Returns:
            Status: "indexed", "skipped", "no_project", or "failed"
        """
        try:
            # Check if signal has project name
            if not signal.project_name:
                logger.debug(f"Signal {signal.signal_id} has no project name, skipping")
                return "no_project"
            
            # Check if signal has text
            if not signal.aggregated_text or not signal.aggregated_text.strip():
                logger.debug(f"Signal {signal.signal_id} has no text, skipping")
                return "skipped"
            
            # Generate embedding
            embedding = self.embedding_service.generate_embedding(signal.aggregated_text)
            
            if not embedding:
                logger.warning(f"Failed to generate embedding for signal {signal.signal_id}")
                return "failed"
            
            # Prepare signal data
            signal_data = {
                "signal_id": signal.signal_id,
                "project_name": signal.project_name,
                "channel_name": signal.channel_name,
                "sender_type": signal.sender_type,
                "sender_name": signal.sender_name,
                "message_type": signal.message_type,
                "priority": signal.priority,
                "aggregated_text": signal.aggregated_text,
                "created_at": signal.created_at,
            }
            
            # Index in Qdrant
            success = self.rag_service.index_signal(
                signal_id=signal.signal_id,
                embedding=embedding,
                signal_data=signal_data,
            )
            
            if success:
                logger.debug(f"✅ Indexed signal {signal.signal_id} (project: {signal.project_name})")
                return "indexed"
            else:
                logger.warning(f"Failed to index signal {signal.signal_id}")
                return "failed"
                
        except Exception as e:
            logger.error(f"Error processing signal {signal.signal_id}: {e}")
            return "failed"


def main():
    """Main entry point for backfill script."""
    try:
        # Create backfiller
        backfiller = QdrantBackfiller()
        
        # Run backfill
        stats = backfiller.backfill_all_signals(
            batch_size=100,
            skip_existing=True,
        )
        
        # Exit with success
        if stats["failed"] > 0:
            logger.warning(f"Backfill completed with {stats['failed']} failures")
            sys.exit(1)
        else:
            logger.info("Backfill completed successfully")
            sys.exit(0)
            
    except KeyboardInterrupt:
        logger.warning("Backfill interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Backfill failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
