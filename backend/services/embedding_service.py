"""
Embedding Service for Generating Text Embeddings

Uses Ollama's embedding API to generate vector embeddings for text content.
These embeddings are used for semantic search in the RAG system.
"""

import os
import httpx
from typing import Optional, List
import numpy as np

from utils.logger import get_logger

logger = get_logger("embedding")


class EmbeddingService:
    """
    Service for generating text embeddings using Ollama.
    """
    
    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        """
        Initialize the embedding service.
        
        Args:
            base_url: Ollama API base URL (default: http://localhost:11434)
            model: Embedding model name (default: llama3:latest)
            timeout: Request timeout in seconds (default: 30)
        """
        self.base_url = base_url or os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.model = model or os.getenv("EMBEDDING_MODEL", os.getenv("MODEL_NAME", "llama3:latest"))
        self.timeout = timeout or int(os.getenv("MODEL_TIMEOUT_SECONDS", "30"))
        
        # Ensure base_url doesn't end with /
        if self.base_url.endswith("/"):
            self.base_url = self.base_url[:-1]
        
        logger.info(f"Embedding service initialized with model={self.model}, base_url={self.base_url}")
    
    def generate_embedding(self, text: str) -> Optional[List[float]]:
        """
        Generate embedding for given text.
        
        Args:
            text: Text to generate embedding for
            
        Returns:
            List of floats representing the embedding vector, or None if generation fails
        """
        if not text or not text.strip():
            logger.warning("Empty text provided for embedding generation")
            return None
        
        # Truncate text if too long (Ollama has token limits)
        max_chars = 8000  # Conservative limit
        if len(text) > max_chars:
            logger.debug(f"Truncating text from {len(text)} to {max_chars} chars for embedding")
            text = text[:max_chars]
        
        url = f"{self.base_url}/api/embeddings"
        
        payload = {
            "model": self.model,
            "prompt": text,
        }
        
        try:
            logger.debug(f"Generating embedding for text ({len(text)} chars)")
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                result = response.json()
                
                embedding = result.get("embedding")
                if not embedding:
                    logger.error("No embedding returned from Ollama")
                    return None
                
                logger.debug(f"Generated embedding with dimension {len(embedding)}")
                return embedding
                
        except httpx.TimeoutException:
            logger.error(f"Embedding request timed out after {self.timeout}s")
            return None
        except httpx.HTTPStatusError as e:
            logger.error(f"Ollama API error during embedding: {e.response.status_code} - {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"Failed to generate embedding: {str(e)}", exc_info=True)
            return None
    
    def generate_embeddings_batch(self, texts: List[str]) -> List[Optional[List[float]]]:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to generate embeddings for
            
        Returns:
            List of embeddings (or None for failed generations)
        """
        embeddings = []
        for i, text in enumerate(texts):
            logger.debug(f"Processing batch item {i+1}/{len(texts)}")
            embedding = self.generate_embedding(text)
            embeddings.append(embedding)
        
        success_count = sum(1 for e in embeddings if e is not None)
        logger.info(f"Generated {success_count}/{len(texts)} embeddings successfully")
        
        return embeddings
    
    def test_connection(self) -> bool:
        """
        Test connection to Ollama embedding endpoint.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            logger.info(f"Testing Ollama embedding connection at {self.base_url}")
            embedding = self.generate_embedding("test")
            if embedding and len(embedding) > 0:
                logger.info(f"✅ Embedding connection test successful (dimension: {len(embedding)})")
                return True
            else:
                logger.warning("Embedding connection test returned no embedding")
                return False
        except Exception as e:
            logger.error(f"❌ Embedding connection test failed: {e}")
            return False
