"""
User Mention Resolver Service

Handles replacement of Slack user mentions (<@USER_ID>) with actual user names.
Caches user information locally to avoid repeated API calls.
"""

import json
import os
import re
from pathlib import Path
from typing import Dict, Optional, Set
from datetime import datetime, timedelta
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from utils.logger import get_logger

logger = get_logger("user_mention_resolver")


class UserMentionResolver:
    """
    Resolves Slack user mentions (<@USER_ID>) to user names.
    
    Features:
    - Caches user information locally in JSON file
    - Makes API calls only when user info is not cached
    - Replaces mentions in message text with user names
    - Handles rate limiting and errors gracefully
    """
    
    # Cache file location
    CACHE_FILE_NAME = "slack_user_cache.json"
    
    # Cache expiration (30 days)
    CACHE_EXPIRATION_DAYS = 30
    
    def __init__(self, web_client: Optional[WebClient] = None, cache_dir: Optional[Path] = None):
        """
        Initialize the user mention resolver.
        
        Args:
            web_client: Slack WebClient instance (required for API calls)
            cache_dir: Directory to store cache file (default: backend directory)
        """
        self.web_client = web_client
        self._cache: Dict[str, Dict] = {}
        self._cache_loaded = False
        
        # Determine cache file path
        if cache_dir:
            self.cache_file = cache_dir / self.CACHE_FILE_NAME
        else:
            # Default to backend directory
            backend_dir = Path(__file__).parent.parent
            self.cache_file = backend_dir / self.CACHE_FILE_NAME
        
        # Load cache on initialization
        self._load_cache()
    
    def _load_cache(self) -> None:
        """Load user cache from JSON file."""
        if self._cache_loaded:
            return
        
        if not self.cache_file.exists():
            logger.debug(f"User cache file does not exist: {self.cache_file}")
            self._cache = {}
            self._cache_loaded = True
            return
        
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                cache_data = json.load(f)
                self._cache = cache_data.get("users", {})
                logger.info(f"Loaded {len(self._cache)} users from cache")
                self._cache_loaded = True
        except Exception as e:
            logger.warning(f"Failed to load user cache: {e}")
            self._cache = {}
            self._cache_loaded = True
    
    def _save_cache(self) -> None:
        """Save user cache to JSON file."""
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_data = {
                "users": self._cache,
                "last_updated": datetime.utcnow().isoformat(),
            }
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)
            logger.debug(f"Saved {len(self._cache)} users to cache")
        except Exception as e:
            logger.warning(f"Failed to save user cache: {e}")
    
    def _is_cache_valid(self, user_data: Dict) -> bool:
        """
        Check if cached user data is still valid.
        
        Args:
            user_data: Cached user data dictionary
            
        Returns:
            True if cache is valid, False otherwise
        """
        if not user_data:
            return False
        
        # Check if cache has expiration timestamp
        cached_at = user_data.get("cached_at")
        if not cached_at:
            # Old cache format without timestamp - consider valid but mark for update
            return True
        
        try:
            cached_time = datetime.fromisoformat(cached_at)
            age = datetime.utcnow() - cached_time
            return age < timedelta(days=self.CACHE_EXPIRATION_DAYS)
        except Exception:
            # Invalid timestamp - consider invalid
            return False
    
    def _get_user_from_api(self, user_id: str) -> Optional[Dict]:
        """
        Fetch user information from Slack API.
        
        Args:
            user_id: Slack user ID
            
        Returns:
            User data dictionary or None if fetch failed
        """
        if not self.web_client:
            logger.warning("WebClient not available, cannot fetch user info from API")
            return None
        
        try:
            response = self.web_client.users_info(user=user_id)
            if response["ok"]:
                user = response["user"]
                user_data = {
                    "id": user.get("id"),
                    "name": user.get("name"),
                    "real_name": user.get("real_name"),
                    "display_name": user.get("profile", {}).get("display_name"),
                    "email": user.get("profile", {}).get("email"),
                    "is_bot": user.get("is_bot", False),
                    "cached_at": datetime.utcnow().isoformat(),
                }
                logger.debug(f"Fetched user info from API: {user_id} -> {user_data.get('name', 'unknown')}")
                return user_data
            else:
                logger.warning(f"Slack API returned error for user {user_id}: {response.get('error')}")
                return None
        except SlackApiError as e:
            logger.warning(f"Slack API error fetching user {user_id}: {e.response.get('error', str(e))}")
            return None
        except Exception as e:
            logger.warning(f"Error fetching user info for {user_id}: {e}")
            return None
    
    def get_user_info(self, user_id: str) -> Optional[Dict]:
        """
        Get user information, using cache if available.
        
        Args:
            user_id: Slack user ID
            
        Returns:
            User data dictionary or None if not found
        """
        if not user_id:
            return None
        
        # Check cache first
        if user_id in self._cache:
            cached_data = self._cache[user_id]
            if self._is_cache_valid(cached_data):
                logger.debug(f"Using cached user info for {user_id}: {cached_data.get('name', 'unknown')}")
                return cached_data
            else:
                logger.debug(f"Cache expired for user {user_id}, fetching from API")
                # Remove expired entry
                del self._cache[user_id]
        
        # Fetch from API
        user_data = self._get_user_from_api(user_id)
        if user_data:
            # Store in cache
            self._cache[user_id] = user_data
            self._save_cache()
            return user_data
        
        # If API fetch failed but we have stale cache, use it
        if user_id in self._cache:
            logger.debug(f"API fetch failed, using stale cache for {user_id}")
            return self._cache[user_id]
        
        return None
    
    def get_user_display_name(self, user_id: str) -> str:
        """
        Get display name for a user ID.
        
        Priority:
        1. display_name (if available)
        2. real_name
        3. name
        4. user_id (fallback)
        
        Args:
            user_id: Slack user ID
            
        Returns:
            Display name string
        """
        user_info = self.get_user_info(user_id)
        if not user_info:
            return user_id
        
        # Try display_name first
        display_name = user_info.get("display_name")
        if display_name:
            return display_name
        
        # Try real_name
        real_name = user_info.get("real_name")
        if real_name:
            return real_name
        
        # Try name
        name = user_info.get("name")
        if name:
            return name
        
        # Fallback to user_id
        return user_id
    
    def extract_mention_ids(self, text: str) -> Set[str]:
        """
        Extract all user mention IDs from text.
        
        Slack mention format: <@USER_ID> or <@USER_ID|display_name>
        
        Args:
            text: Message text
            
        Returns:
            Set of user IDs found in text
        """
        # Pattern: <@USER_ID> or <@USER_ID|display_name>
        mention_pattern = re.compile(r'<@([A-Z0-9]+)(?:\|[^>]+)?>')
        matches = mention_pattern.findall(text)
        return set(matches)
    
    def replace_mentions(self, text: str) -> str:
        """
        Replace all user mentions in text with display names.
        
        Examples:
        - "<@U049JMSATU7>" -> "@John Doe"
        - "<@U049JMSATU7|john>" -> "@John Doe"
        
        Args:
            text: Message text containing mentions
            
        Returns:
            Text with mentions replaced by display names
        """
        if not text:
            return text
        
        # Find all mentions
        mention_ids = self.extract_mention_ids(text)
        if not mention_ids:
            return text
        
        # Replace each mention
        result = text
        for user_id in mention_ids:
            display_name = self.get_user_display_name(user_id)
            # Replace both formats: <@USER_ID> and <@USER_ID|display_name>
            mention_pattern = re.compile(rf'<@{re.escape(user_id)}(?:\|[^>]+)?>')
            result = mention_pattern.sub(f"@{display_name}", result)
            logger.debug(f"Replaced mention <@{user_id}> with @{display_name}")
        
        return result
    
    def get_cache_stats(self) -> Dict:
        """
        Get statistics about the user cache.
        
        Returns:
            Dictionary with cache statistics
        """
        total_users = len(self._cache)
        valid_users = sum(1 for u in self._cache.values() if self._is_cache_valid(u))
        expired_users = total_users - valid_users
        
        return {
            "total_cached": total_users,
            "valid": valid_users,
            "expired": expired_users,
            "cache_file": str(self.cache_file),
        }