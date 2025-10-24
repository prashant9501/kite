"""
env_loader.py - Environment variable loader

This module loads environment variables from the .env.kite file and provides
functions to access them securely in the application.
"""

import os
from dotenv import load_dotenv
import pathlib

def load_env_vars():
    """
    Load environment variables from .env.kite file.
    
    Returns:
        bool: True if environment variables were loaded successfully, False otherwise
    """
    # Get the directory where the env_loader.py file is located
    base_dir = pathlib.Path(__file__).parent.absolute()
    env_path = os.path.join(base_dir, '.env.kite')
    
    # Load the environment variables
    if os.path.exists(env_path):
        load_dotenv(env_path)
        return True
    else:
        print(f"Warning: .env.kite file not found at {env_path}")
        return False

def get_kite_credentials():
    """
    Get Kite API credentials from environment variables.
    
    Returns:
        dict: Dictionary containing Kite credentials
    """
    return {
        'username': os.getenv('username'),  # Use from environment instead of hardcoding
        'password': os.getenv('password'),
        'totp_key': os.getenv('totp_key'),
        'api_key': os.getenv('api_key'),
        'api_secret': os.getenv('api_secret')
    }

def get_pushover_credentials():
    """
    Get Pushover notification credentials from environment variables.
    
    Returns:
        dict: Dictionary containing Pushover credentials
    """
    return {
        'api_token': os.getenv('pushover_api_token'),
        'user_key': os.getenv('pushover_user_key')
    }

# Load environment variables when the module is imported
load_env_vars() 