"""
Configuration Management

Utilities for loading and managing application configuration.
"""

import json
from pathlib import Path
from typing import List, Dict, Any


def load_external_identifiers(config_path: str = None) -> Dict[str, List[str]]:
    """
    Load external user identifiers configuration.
    
    Args:
        config_path: Path to config file. If None, uses default location.
    
    Returns:
        Dict with 'external_user_ids' and 'external_domains' lists
    """
    if config_path is None:
        config_path = Path(__file__).parent / "external_identifiers.json"
    else:
        config_path = Path(config_path)
    
    if not config_path.exists():
        print(f"Warning: Config file not found at {config_path}")
        return {
            "external_user_ids": [],
            "external_domains": [],
        }
    
    try:
        with open(config_path, "r") as f:
            data = json.load(f)
        
        return {
            "external_user_ids": data.get("external_user_ids", []),
            "external_domains": data.get("external_domains", []),
        }
    except Exception as e:
        print(f"Error loading config: {e}")
        return {
            "external_user_ids": [],
            "external_domains": [],
        }


def save_external_identifiers(
    external_user_ids: List[str],
    external_domains: List[str],
    config_path: str = None,
) -> bool:
    """
    Save external user identifiers configuration.
    
    Args:
        external_user_ids: List of Slack user IDs
        external_domains: List of email domains
        config_path: Path to config file. If None, uses default location.
    
    Returns:
        True if successful, False otherwise
    """
    if config_path is None:
        config_path = Path(__file__).parent / "external_identifiers.json"
    else:
        config_path = Path(config_path)
    
    try:
        # Load existing config to preserve comments/instructions
        existing_data = {}
        if config_path.exists():
            with open(config_path, "r") as f:
                existing_data = json.load(f)
        
        # Update data
        existing_data["external_user_ids"] = external_user_ids
        existing_data["external_domains"] = external_domains
        
        # Save
        with open(config_path, "w") as f:
            json.dump(existing_data, f, indent=2)
        
        return True
    except Exception as e:
        print(f"Error saving config: {e}")
        return False


def load_email_config(config_path: str = None) -> Dict[str, Any]:
    """
    Load email configuration.
    
    Args:
        config_path: Path to config file. If None, uses default location.
    
    Returns:
        Dict with email configuration
    """
    if config_path is None:
        config_path = Path(__file__).parent / "email_config.json"
    else:
        config_path = Path(config_path)
    
    if not config_path.exists():
        print(f"Warning: Email config file not found at {config_path}")
        return {
            "monitored_email_addresses": [],
        }
    
    try:
        with open(config_path, "r") as f:
            data = json.load(f)
        
        return {
            "monitored_email_addresses": data.get("monitored_email_addresses", []),
        }
    except Exception as e:
        print(f"Error loading email config: {e}")
        return {
            "monitored_email_addresses": [],
        }


from .database import DatabaseConfig, get_database_config

__all__ = [
    "load_external_identifiers",
    "save_external_identifiers",
    "load_email_config",
    "DatabaseConfig",
    "get_database_config",
]
