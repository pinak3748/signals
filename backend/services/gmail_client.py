"""
Gmail API Client Wrapper

Handles Gmail API authentication, token refresh, and email fetching.

NOTE: OAuth implementation has been temporarily removed.
"""

import os
import base64
import json
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from email import message_from_string

# OAuth imports commented out - removed for now
# from google.auth.transport.requests import Request
# from google.oauth2.credentials import Credentials
# from google_auth_oauthlib.flow import InstalledAppFlow
# from googleapiclient.discovery import build
# from googleapiclient.errors import HttpError

from utils.logger import get_logger

logger = get_logger("gmail_client")

# Gmail API scopes
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']


class GmailClient:
    """
    Wrapper for Gmail API operations.
    
    NOTE: OAuth implementation has been temporarily removed.
    All methods are stubbed and will raise NotImplementedError.
    
    Handles:
    - OAuth2 authentication and token refresh (DISABLED)
    - Fetching emails with query filters (DISABLED)
    - Incremental sync using historyId (DISABLED)
    - Parsing email content (DISABLED)
    """
    
    def __init__(
        self,
        credentials_path: Optional[str] = None,
        token_path: Optional[str] = None,
    ):
        """
        Initialize Gmail client.
        
        NOTE: OAuth authentication is disabled. This is a stub implementation.
        
        Args:
            credentials_path: Path to OAuth2 credentials JSON file (ignored)
            token_path: Path to store/load OAuth2 token (ignored)
        """
        logger.warning("GmailClient initialized but OAuth is disabled. All methods will raise NotImplementedError.")
        self.service = None
        self.creds = None
    
    def _authenticate(self) -> None:
        """Authenticate with Gmail API using OAuth2 - DISABLED."""
        logger.warning("Gmail OAuth authentication is disabled")
        raise NotImplementedError("Gmail OAuth authentication has been temporarily removed")
    
    def get_profile(self) -> Dict[str, Any]:
        """Get Gmail profile information - DISABLED."""
        logger.warning("GmailClient.get_profile() called but OAuth is disabled")
        raise NotImplementedError("Gmail OAuth authentication has been temporarily removed")
    
    def list_messages(
        self,
        query: str,
        max_results: int = 500,
        page_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        List messages matching a query - DISABLED.
        
        Args:
            query: Gmail search query (e.g., "from:client@example.com")
            max_results: Maximum number of messages to return
            page_token: Token for pagination
            
        Returns:
            Dict with 'messages' list and 'nextPageToken' if more pages exist
        """
        logger.warning("GmailClient.list_messages() called but OAuth is disabled")
        raise NotImplementedError("Gmail OAuth authentication has been temporarily removed")
    
    def get_message(self, message_id: str) -> Dict[str, Any]:
        """
        Get full message details - DISABLED.
        
        Args:
            message_id: Gmail message ID
            
        Returns:
            Full message object with headers, body, etc.
        """
        logger.warning("GmailClient.get_message() called but OAuth is disabled")
        raise NotImplementedError("Gmail OAuth authentication has been temporarily removed")
    
    def get_history(
        self,
        start_history_id: str,
        history_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Get history of changes since a historyId - DISABLED.
        
        Args:
            start_history_id: History ID to start from
            history_types: List of history types to fetch (default: ['messageAdded'])
            
        Returns:
            History object with changes
        """
        logger.warning("GmailClient.get_history() called but OAuth is disabled")
        raise NotImplementedError("Gmail OAuth authentication has been temporarily removed")
    
    def parse_email(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse Gmail message into structured format.
        
        Args:
            message: Raw Gmail message object
            
        Returns:
            Parsed email dict with subject, body, from, to, etc.
        """
        payload = message.get('payload', {})
        headers = payload.get('headers', [])
        
        # Extract headers
        header_dict = {h['name']: h['value'] for h in headers}
        
        subject = header_dict.get('Subject', '')
        from_header = header_dict.get('From', '')
        to_header = header_dict.get('To', '')
        date_header = header_dict.get('Date', '')
        
        # Parse from header (name <email> or just email)
        sender_name = from_header
        sender_email = from_header
        if '<' in from_header and '>' in from_header:
            sender_name = from_header.split('<')[0].strip().strip('"')
            sender_email = from_header.split('<')[1].split('>')[0].strip()
        elif '@' in from_header:
            sender_email = from_header.strip()
            sender_name = sender_email.split('@')[0]
        
        # Parse date
        email_date = None
        if date_header:
            try:
                email_date = parsedate_to_datetime(date_header)
            except Exception:
                pass
        
        # Use internalDate as fallback
        if not email_date:
            internal_date = message.get('internalDate')
            if internal_date:
                email_date = datetime.fromtimestamp(int(internal_date) / 1000)
        
        # Extract body
        body_text = self._extract_body(payload)
        
        return {
            'message_id': message['id'],
            'thread_id': message.get('threadId', ''),
            'subject': subject,
            'body': body_text,
            'sender_name': sender_name,
            'sender_email': sender_email,
            'to': to_header,
            'date': email_date.isoformat() if email_date else None,
            'internal_date': message.get('internalDate'),
            'snippet': message.get('snippet', ''),
            'history_id': message.get('historyId', ''),
        }
    
    def _extract_body(self, payload: Dict[str, Any]) -> str:
        """
        Extract text body from email payload.
        
        Handles multipart messages and extracts plain text.
        """
        body_text = ""
        
        # Check if it's a multipart message
        mime_type = payload.get('mimeType', '')
        
        if mime_type == 'text/plain':
            # Simple text message
            body_data = payload.get('body', {}).get('data', '')
            if body_data:
                try:
                    body_text = base64.urlsafe_b64decode(body_data).decode('utf-8')
                except Exception as e:
                    logger.warning(f"Error decoding body: {e}")
        elif mime_type == 'text/html':
            # HTML message - extract text (simple approach)
            body_data = payload.get('body', {}).get('data', '')
            if body_data:
                try:
                    html_text = base64.urlsafe_b64decode(body_data).decode('utf-8')
                    # Simple HTML stripping (can be improved)
                    import re
                    body_text = re.sub(r'<[^>]+>', '', html_text)
                    body_text = body_text.strip()
                except Exception as e:
                    logger.warning(f"Error decoding HTML body: {e}")
        elif mime_type.startswith('multipart/'):
            # Multipart message - find text/plain part
            parts = payload.get('parts', [])
            for part in parts:
                part_mime = part.get('mimeType', '')
                if part_mime == 'text/plain':
                    body_data = part.get('body', {}).get('data', '')
                    if body_data:
                        try:
                            body_text = base64.urlsafe_b64decode(body_data).decode('utf-8')
                            break
                        except Exception as e:
                            logger.warning(f"Error decoding part body: {e}")
                elif part_mime == 'text/html' and not body_text:
                    # Fallback to HTML if no plain text
                    body_data = part.get('body', {}).get('data', '')
                    if body_data:
                        try:
                            html_text = base64.urlsafe_b64decode(body_data).decode('utf-8')
                            import re
                            body_text = re.sub(r'<[^>]+>', '', html_text)
                            body_text = body_text.strip()
                        except Exception as e:
                            logger.warning(f"Error decoding HTML part: {e}")
        
        return body_text.strip()
    
    def build_query(
        self,
        from_addresses: List[str],
        after_date: Optional[datetime] = None,
    ) -> str:
        """
        Build Gmail query string.
        
        Args:
            from_addresses: List of email addresses to filter
            after_date: Only fetch emails after this date
            
        Returns:
            Gmail query string
        """
        # Build from filter
        from_filters = [f"from:{addr}" for addr in from_addresses]
        query = " OR ".join(from_filters)
        
        # Add date filter if provided
        if after_date:
            date_str = after_date.strftime("%Y/%m/%d")
            query += f" after:{date_str}"
        
        return query
