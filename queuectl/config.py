"""Configuration management for QueueCTL"""

import json
import os
from .constants import DEFAULT_MAX_RETRIES, DEFAULT_BACKOFF_BASE, CONFIG_FILE


class Config:
    """Configuration manager with persistent storage"""

    def __init__(self):
        self.config_file = CONFIG_FILE
        self.config = self.load_config()

    def load_config(self):
        """Load configuration from file or create default"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return self._default_config()
        return self._default_config()

    def _default_config(self):
        """Return default configuration"""
        return {
            'max_retries': DEFAULT_MAX_RETRIES,
            'backoff_base': DEFAULT_BACKOFF_BASE
        }

    def save_config(self):
        """Save configuration to file"""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=2)
        except IOError as e:
            print(f"Error saving configuration: {e}")

    def get(self, key, default=None):
        """Get configuration value"""
        return self.config.get(key, default)

    def set(self, key, value):
        """Set configuration value and persist"""
        self.config[key] = value
        self.save_config()

    def reset(self):
        """Reset to default configuration"""
        self.config = self._default_config()
        self.save_config()
