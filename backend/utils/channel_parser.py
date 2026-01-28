"""
Channel Name Parser

Parses Slack channel names to extract project name and tags.
Handles naming conventions like:
- geoside-general → Project: "geoside", Tags: ["general"]
- ext-geoside-mobile → Project: "geoside", Tags: ["ext", "mobile"]
- client-backend → Project: "client", Tags: ["backend"]
"""

from typing import Tuple, List, Optional


def parse_channel_name(channel_name: str) -> Tuple[Optional[str], List[str]]:
    """
    Parse a Slack channel name to extract project name and tags.
    
    Rules:
    - If channel starts with "ext-", add "ext" tag and remove prefix
    - Split by hyphen to get parts
    - First part = project name
    - Remaining parts = tags (without project name)
    - If no hyphen, treat entire name as project (no tags)
    
    Args:
        channel_name: The Slack channel name (e.g., "geoside-general", "ext-geoside-mobile")
        
    Returns:
        Tuple of (project_name, tags):
        - project_name: Extracted project name or None if can't determine
        - tags: List of tags (e.g., ["general"], ["ext", "mobile"])
        
    Examples:
        "geoside-general" → ("geoside", ["general"])
        "ext-geoside-mobile" → ("geoside", ["ext", "mobile"])
        "client-backend-dev" → ("client", ["backend", "dev"])
        "general" → (None, [])  # No project, no tags
        "ext-client-frontend" → ("client", ["ext", "frontend"])
    """
    if not channel_name:
        return None, []
    
    channel_name = channel_name.strip().lower()
    
    # Check for external channel prefix
    is_external = channel_name.startswith("ext-")
    
    # Remove ext- prefix if present
    if is_external:
        channel_name = channel_name[4:]  # Remove "ext-"
    
    # Split by hyphen
    parts = channel_name.split("-")
    
    # If no hyphen or only one part
    if len(parts) <= 1:
        # If it's just "general", "random", etc., no project
        if channel_name in ["general", "random", "announcements"]:
            tags = ["ext"] if is_external else []
            return None, tags
        
        # Otherwise, treat as project name
        tags = ["ext"] if is_external else []
        return channel_name, tags
    
    # First part is project name
    project_name = parts[0]
    
    # Remaining parts are tags
    tags = parts[1:]
    
    # Add "ext" tag if external
    if is_external:
        tags.insert(0, "ext")
    
    return project_name, tags


def get_project_name(channel_name: str) -> Optional[str]:
    """
    Get just the project name from a channel name.
    
    Args:
        channel_name: The Slack channel name
        
    Returns:
        Project name or None
    """
    project_name, _ = parse_channel_name(channel_name)
    return project_name


def get_channel_tags(channel_name: str) -> List[str]:
    """
    Get just the tags from a channel name.
    
    Args:
        channel_name: The Slack channel name
        
    Returns:
        List of tags
    """
    _, tags = parse_channel_name(channel_name)
    return tags
