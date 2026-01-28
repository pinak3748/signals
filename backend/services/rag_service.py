"""
RAG Service for Project Context Retrieval

Uses Qdrant vector database for semantic search of historical signals.
Enables cross-channel project memory and context-aware AI classification.
"""

import os
from typing import Optional, List, Dict, Any
from datetime import datetime

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
)
from qdrant_client.http import models

from utils.logger import get_logger

logger = get_logger("rag")


class RAGService:
    """
    Service for managing project context using Qdrant vector database.
    """
    
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        collection_prefix: Optional[str] = None,
        enabled: Optional[bool] = None,
    ):
        """
        Initialize the RAG service.
        
        Args:
            host: Qdrant host (default: localhost)
            port: Qdrant port (default: 6333)
            collection_prefix: Prefix for collection names (default: signals_)
            enabled: Whether RAG is enabled (default: True)
        """
        self.enabled = enabled if enabled is not None else os.getenv("RAG_ENABLED", "true").lower() == "true"
        
        if not self.enabled:
            logger.info("RAG service is disabled via configuration")
            self.client = None
            self.collection_name = None
            return
        
        qdrant_host = host or os.getenv("QDRANT_HOST", "localhost")
        qdrant_port = port or int(os.getenv("QDRANT_PORT", "6333"))
        self.collection_prefix = collection_prefix or os.getenv("QDRANT_COLLECTION_PREFIX", "signals_")
        
        # Use single collection for all projects (filter by project_name metadata)
        self.collection_name = f"{self.collection_prefix}context"
        
        try:
            logger.info(f"Initializing Qdrant client: host={qdrant_host}, port={qdrant_port}")
            self.client = QdrantClient(host=qdrant_host, port=qdrant_port)
            
            # Test connection
            collections = self.client.get_collections()
            logger.info(f"✅ Connected to Qdrant successfully ({len(collections.collections)} collections)")
            
            # Ensure collection exists
            self._ensure_collection()
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize Qdrant client: {e}")
            self.client = None
            self.enabled = False
    
    def _ensure_collection(self) -> bool:
        """
        Ensure the signals collection exists, create if not.
        
        Returns:
            True if collection exists or was created successfully
        """
        if not self.client:
            return False
        
        try:
            # Check if collection exists
            collections = self.client.get_collections()
            collection_names = [c.name for c in collections.collections]
            
            if self.collection_name in collection_names:
                logger.debug(f"Collection {self.collection_name} already exists")
                return True
            
            # Create collection with appropriate vector size
            # Ollama llama3 embeddings are typically 4096 dimensions
            logger.info(f"Creating collection {self.collection_name}")
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=4096,  # Ollama llama3 embedding dimension
                    distance=Distance.COSINE,
                ),
            )
            
            logger.info(f"✅ Created collection {self.collection_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to ensure collection exists: {e}", exc_info=True)
            return False
    
    def index_signal(
        self,
        signal_id: str,
        embedding: List[float],
        signal_data: Dict[str, Any],
    ) -> bool:
        """
        Index a signal in Qdrant for semantic search.
        
        Args:
            signal_id: Unique signal identifier
            embedding: Vector embedding for the signal
            signal_data: Signal metadata (project_name, text, timestamp, etc.)
            
        Returns:
            True if indexing successful, False otherwise
        """
        if not self.enabled or not self.client:
            logger.debug("RAG service disabled, skipping indexing")
            return False
        
        if not embedding:
            logger.warning(f"No embedding provided for signal {signal_id}, skipping indexing")
            return False
        
        try:
            # Extract metadata for filtering
            payload = {
                "signal_id": signal_id,
                "project_name": signal_data.get("project_name"),
                "channel_name": signal_data.get("channel_name"),
                "sender_type": signal_data.get("sender_type"),
                "sender_name": signal_data.get("sender_name"),
                "message_type": signal_data.get("message_type"),
                "priority": signal_data.get("priority"),
                "text": signal_data.get("aggregated_text", "")[:1000],  # Truncate for storage
                "timestamp": signal_data.get("created_at"),
                "indexed_at": datetime.utcnow().isoformat(),
            }
            
            # Create point for Qdrant
            point = PointStruct(
                id=signal_id,
                vector=embedding,
                payload=payload,
            )
            
            # Upsert to Qdrant
            self.client.upsert(
                collection_name=self.collection_name,
                points=[point],
            )
            
            logger.debug(f"✅ Indexed signal {signal_id} in Qdrant (project: {payload['project_name']})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to index signal {signal_id} in Qdrant: {e}", exc_info=True)
            return False
    
    def search_project_context(
        self,
        project_name: str,
        query_embedding: List[float],
        limit: int = 20,
        min_score: float = 0.5,
    ) -> List[Dict[str, Any]]:
        """
        Search for similar signals in a project using semantic search.
        
        Args:
            project_name: Project name to filter by
            query_embedding: Query vector embedding
            limit: Maximum number of results to return
            min_score: Minimum similarity score (0-1)
            
        Returns:
            List of signal metadata dictionaries
        """
        if not self.enabled or not self.client:
            logger.debug("RAG service disabled, returning empty results")
            return []
        
        if not project_name:
            logger.debug("No project name provided, skipping RAG search")
            return []
        
        if not query_embedding:
            logger.warning("No query embedding provided for search")
            return []
        
        try:
            # Build filter for project
            query_filter = Filter(
                must=[
                    FieldCondition(
                        key="project_name",
                        match=MatchValue(value=project_name),
                    )
                ]
            )
            
            # Search Qdrant
            logger.debug(f"Searching Qdrant for project '{project_name}' (limit={limit}, min_score={min_score})")
            results = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                query_filter=query_filter,
                limit=limit,
                score_threshold=min_score,
            )
            
            # Extract results
            context_signals = []
            for result in results:
                context_signals.append({
                    "signal_id": result.payload.get("signal_id"),
                    "text": result.payload.get("text"),
                    "sender_name": result.payload.get("sender_name"),
                    "sender_type": result.payload.get("sender_type"),
                    "channel_name": result.payload.get("channel_name"),
                    "timestamp": result.payload.get("timestamp"),
                    "priority": result.payload.get("priority"),
                    "message_type": result.payload.get("message_type"),
                    "similarity_score": result.score,
                })
            
            logger.info(f"Found {len(context_signals)} similar signals in project '{project_name}'")
            return context_signals
            
        except Exception as e:
            logger.error(f"Failed to search Qdrant for project context: {e}", exc_info=True)
            return []
    
    def delete_signal(self, signal_id: str) -> bool:
        """
        Delete a signal from Qdrant index.
        
        Args:
            signal_id: Signal ID to delete
            
        Returns:
            True if deletion successful, False otherwise
        """
        if not self.enabled or not self.client:
            logger.debug("RAG service disabled, skipping deletion")
            return False
        
        try:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.PointIdsList(
                    points=[signal_id],
                ),
            )
            
            logger.debug(f"✅ Deleted signal {signal_id} from Qdrant")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete signal {signal_id} from Qdrant: {e}", exc_info=True)
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get RAG service statistics.
        
        Returns:
            Dictionary with service stats
        """
        if not self.enabled or not self.client:
            return {
                "enabled": False,
                "collection_name": None,
                "total_vectors": 0,
            }
        
        try:
            collection_info = self.client.get_collection(self.collection_name)
            return {
                "enabled": True,
                "collection_name": self.collection_name,
                "total_vectors": collection_info.points_count,
                "vector_size": collection_info.config.params.vectors.size,
            }
        except Exception as e:
            logger.error(f"Failed to get RAG stats: {e}")
            return {
                "enabled": True,
                "collection_name": self.collection_name,
                "total_vectors": 0,
                "error": str(e),
            }
    
    def test_connection(self) -> bool:
        """
        Test connection to Qdrant.
        
        Returns:
            True if connection successful, False otherwise
        """
        if not self.enabled:
            logger.info("RAG service is disabled")
            return False
        
        if not self.client:
            logger.error("Qdrant client not initialized")
            return False
        
        try:
            collections = self.client.get_collections()
            logger.info(f"✅ Qdrant connection test successful ({len(collections.collections)} collections)")
            return True
        except Exception as e:
            logger.error(f"❌ Qdrant connection test failed: {e}")
            return False
