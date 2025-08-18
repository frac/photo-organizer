"""
Drive comparison and synchronization for photo organizer.

This module provides high-level functions for comparing and synchronizing
backup drives. The actual implementation has been split into separate modules:

- drive_scanner.py: DriveScanner class for scanning drives and managing file info
- drive_synchronizer.py: DriveSynchronizer class for copying files between drives
- drive_operations.py: High-level operations combining scanner and synchronizer

This file now serves as a compatibility layer for existing imports.
"""

# Re-export all the main functionality for backward compatibility
from .drive_scanner import DriveScanner
from .drive_synchronizer import DriveSynchronizer
from .drive_operations import (
    compare_backup_drives,
    sync_backup_drives,
    backup_archive_to_drives,
)

__all__ = [
    "DriveScanner",
    "DriveSynchronizer",
    "compare_backup_drives",
    "sync_backup_drives",
    "backup_archive_to_drives",
]
