"""Drive synchronization functionality for photo organizer."""

import hashlib
import shutil
from pathlib import Path
from typing import Dict, Any

from .logger import setup_logger


class DriveSynchronizer:
    """Handles synchronization between backup drives"""

    def __init__(self, logger=None):
        self.logger = logger or setup_logger()

    def _get_file_checksum(self, file_path: Path) -> str:
        """Calculate SHA-256 checksum of file"""
        hash_sha256 = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_sha256.update(chunk)
            return hash_sha256.hexdigest()
        except Exception as e:
            self.logger.warning(f"Could not calculate checksum for {file_path}: {e}")
            return ""

    def _calculate_checksum(self, file_path: Path) -> str:
        """Alias for _get_file_checksum for backward compatibility"""
        return self._get_file_checksum(file_path)

    def _safe_copy_file(
        self, source_path: Path, target_path: Path, verify: bool = True
    ) -> bool:
        """Alias for safe_copy_file for backward compatibility"""
        return self.safe_copy_file(source_path, target_path, verify)

    def _check_drive_space(self, drive_path: Path, bytes_needed: int) -> bool:
        """Check if drive has enough free space"""
        try:
            stat = shutil.disk_usage(drive_path)
            free_bytes = stat.free
            return free_bytes >= bytes_needed
        except Exception as e:
            self.logger.error(f"Could not check disk space for {drive_path}: {e}")
            return False

    def safe_copy_file(
        self, source_path: Path, target_path: Path, verify: bool = True
    ) -> bool:
        """Safely copy file with verification"""
        try:
            # Ensure target directory exists
            target_path.parent.mkdir(parents=True, exist_ok=True)

            # Get source checksum if verification requested
            source_checksum = ""
            if verify:
                source_checksum = self._get_file_checksum(source_path)
                if not source_checksum:
                    self.logger.error(
                        f"Failed to calculate source checksum: {source_path}"
                    )
                    return False

            # Copy file
            shutil.copy2(source_path, target_path)

            # Verify copy if requested
            if verify:
                target_checksum = self._get_file_checksum(target_path)
                if source_checksum != target_checksum:
                    self.logger.error(
                        f"Checksum mismatch after copy: {source_path} -> {target_path}"
                    )
                    # Remove corrupted copy
                    if target_path.exists():
                        target_path.unlink()
                    return False

            self.logger.debug(f"Successfully copied: {source_path} -> {target_path}")
            return True

        except Exception as e:
            self.logger.error(f"Failed to copy {source_path} -> {target_path}: {e}")
            return False

    def _calculate_sync_requirements(
        self, missing_files: Dict[str, Any], drive_path: Path
    ) -> int:
        """Calculate total bytes needed for sync operation"""
        total_bytes = 0
        for file_info in missing_files.values():
            if isinstance(file_info, dict):
                total_bytes += file_info.get("size", 0)
            elif isinstance(file_info, tuple) and len(file_info) >= 2:
                total_bytes += file_info[0]  # size is first element
        return total_bytes

    def _find_missing_files(
        self, files1: Dict[str, Any], files2: Dict[str, Any]
    ) -> tuple:
        """Find files missing in each drive"""
        missing_in_drive2 = {}
        missing_in_drive1 = {}

        # Files in drive1 but not in drive2
        for path, info in files1.items():
            if path not in files2:
                missing_in_drive2[path] = info

        # Files in drive2 but not in drive1
        for path, info in files2.items():
            if path not in files1:
                missing_in_drive1[path] = info

        return missing_in_drive1, missing_in_drive2

    def _handle_file_differences(
        self, files1: Dict[str, Any], files2: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Identify files with different content between drives"""
        different_files = {}

        for path in files1:
            if path in files2:
                info1 = files1[path]
                info2 = files2[path]

                # Handle both dict and tuple formats
                if isinstance(info1, dict):
                    checksum1 = info1.get("checksum", "")
                elif isinstance(info1, tuple) and len(info1) >= 2:
                    checksum1 = info1[1]  # checksum is second element
                else:
                    checksum1 = ""

                if isinstance(info2, dict):
                    checksum2 = info2.get("checksum", "")
                elif isinstance(info2, tuple) and len(info2) >= 2:
                    checksum2 = info2[1]  # checksum is second element
                else:
                    checksum2 = ""

                if checksum1 and checksum2 and checksum1 != checksum2:
                    different_files[path] = {"drive1": info1, "drive2": info2}

        return different_files

    def sync_drives(
        self,
        drive1_path: Path,
        drive2_path: Path,
        files1: Dict[str, Any],
        files2: Dict[str, Any],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Synchronize two drives by copying missing files"""

        sync_stats = {
            "files_copied_to_drive1": 0,
            "files_copied_to_drive2": 0,
            "bytes_copied_to_drive1": 0,
            "bytes_copied_to_drive2": 0,
            "files_skipped": 0,
            "errors": 0,
        }

        # Find missing files
        missing_in_drive1, missing_in_drive2 = self._find_missing_files(files1, files2)

        # Calculate space requirements
        space_needed_drive1 = self._calculate_sync_requirements(
            missing_in_drive1, drive1_path
        )
        space_needed_drive2 = self._calculate_sync_requirements(
            missing_in_drive2, drive2_path
        )

        # Check disk space
        if not self._check_drive_space(drive1_path, space_needed_drive1):
            self.logger.error(
                f"Drive 1 ({drive1_path}) doesn't have enough space for "
                f"{space_needed_drive1:,} bytes"
            )
            return {}

        if not self._check_drive_space(drive2_path, space_needed_drive2):
            self.logger.error(
                f"Drive 2 ({drive2_path}) doesn't have enough space for "
                f"{space_needed_drive2:,} bytes"
            )
            return {}

        # Handle files with different content
        different_files = self._handle_file_differences(files1, files2)

        if different_files:
            self.logger.info(
                f"\n=== Handling {len(different_files)} files with "
                f"different content ===="
            )
            self.logger.info(
                "Files with different content will be skipped "
                "(manual intervention required)"
            )
            sync_stats["files_skipped"] = len(different_files)

            for path, diff in different_files.items():
                # Handle both dict and tuple formats
                info1 = diff["drive1"]
                info2 = diff["drive2"]

                if isinstance(info1, dict):
                    checksum1 = str(info1.get("checksum", ""))
                elif isinstance(info1, tuple) and len(info1) >= 2:
                    checksum1 = str(info1[1])
                else:
                    checksum1 = ""

                if isinstance(info2, dict):
                    checksum2 = str(info2.get("checksum", ""))
                elif isinstance(info2, tuple) and len(info2) >= 2:
                    checksum2 = str(info2[1])
                else:
                    checksum2 = ""

                self.logger.warning(f"  {path}")
                self.logger.warning(f"    Drive 1: checksum {checksum1[:16]}...")
                self.logger.warning(f"    Drive 2: checksum {checksum2[:16]}...")

        # Copy missing files to drive1
        if missing_in_drive1:
            self.logger.info(
                f"\n=== Copying {len(missing_in_drive1)} files to Drive 1 ==="
            )
            for rel_path, file_info in missing_in_drive1.items():
                # Handle both dict and tuple formats for file size
                if isinstance(file_info, dict):
                    file_size = file_info.get("size", 0)
                elif isinstance(file_info, tuple) and len(file_info) >= 1:
                    file_size = file_info[0]  # size is first element
                else:
                    file_size = 0

                if dry_run:
                    self.logger.info(f"[DRY RUN] Would copy: {rel_path}")
                    sync_stats["files_copied_to_drive1"] += 1
                    sync_stats["bytes_copied_to_drive1"] += file_size
                else:
                    source_path = drive2_path / rel_path
                    target_path = drive1_path / rel_path

                    if self.safe_copy_file(source_path, target_path):
                        sync_stats["files_copied_to_drive1"] += 1
                        sync_stats["bytes_copied_to_drive1"] += file_size
                        self.logger.info(f"Copied to Drive 1: {rel_path}")
                    else:
                        sync_stats["errors"] += 1
                        self.logger.error(f"Failed to copy to Drive 1: {rel_path}")

        # Copy missing files to drive2
        if missing_in_drive2:
            self.logger.info(
                f"\n=== Copying {len(missing_in_drive2)} files to Drive 2 ==="
            )
            for rel_path, file_info in missing_in_drive2.items():
                # Handle both dict and tuple formats for file size
                if isinstance(file_info, dict):
                    file_size = file_info.get("size", 0)
                elif isinstance(file_info, tuple) and len(file_info) >= 1:
                    file_size = file_info[0]  # size is first element
                else:
                    file_size = 0

                if dry_run:
                    self.logger.info(f"[DRY RUN] Would copy: {rel_path}")
                    sync_stats["files_copied_to_drive2"] += 1
                    sync_stats["bytes_copied_to_drive2"] += file_size
                else:
                    source_path = drive1_path / rel_path
                    target_path = drive2_path / rel_path

                    if self.safe_copy_file(source_path, target_path):
                        sync_stats["files_copied_to_drive2"] += 1
                        sync_stats["bytes_copied_to_drive2"] += file_size
                        self.logger.info(f"Copied to Drive 2: {rel_path}")
                    else:
                        sync_stats["errors"] += 1
                        self.logger.error(f"Failed to copy to Drive 2: {rel_path}")

        return sync_stats
