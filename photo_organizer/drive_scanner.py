"""Drive scanning functionality for photo organizer."""

import hashlib
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional, List, Dict

from .logger import setup_logger


class DriveScanner:
    """Scans drives and manages file information in database"""

    def __init__(self, logger=None):
        self.logger = logger or setup_logger()
        self._cancelled = threading.Event()

    def cancel_scan(self):
        """Cancel ongoing scan operation"""
        self._cancelled.set()

    def _get_file_checksum(self, file_path: Path) -> str:
        """Calculate SHA-256 checksum of file"""
        hash_sha256 = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    if self._cancelled.is_set():
                        return ""
                    hash_sha256.update(chunk)
            return hash_sha256.hexdigest()
        except Exception as e:
            self.logger.warning(f"Could not calculate checksum for {file_path}: {e}")
            return ""

    def _create_db_tables(self, conn: sqlite3.Connection) -> None:
        """Create necessary database tables"""
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS drive_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                drive_path TEXT NOT NULL,
                relative_path TEXT NOT NULL,
                full_path TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                modified_time REAL NOT NULL,
                checksum TEXT,
                scanned_at REAL NOT NULL,
                UNIQUE(drive_path, relative_path)
            )
        """
        )

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_drive_files_drive_path
            ON drive_files(drive_path)
        """
        )

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_drive_files_relative_path
            ON drive_files(relative_path)
        """
        )

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_drive_files_checksum
            ON drive_files(checksum)
        """
        )

    def _batch_insert_files(
        self, conn: sqlite3.Connection, batch_data: List[tuple]
    ) -> None:
        """Insert batch of file data into database"""
        if not batch_data:
            return

        conn.executemany(
            """
            INSERT OR REPLACE INTO drive_files
            (drive_path, relative_path, full_path, file_size, modified_time,
             checksum, scanned_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
            batch_data,
        )

    def _prepare_file_batches(
        self, files_to_scan: List[Path], drive_path: Path
    ) -> List[List[Path]]:
        """Split files into batches for processing"""
        batch_size = 100
        return [
            files_to_scan[i : i + batch_size]
            for i in range(0, len(files_to_scan), batch_size)
        ]

    def _process_file_batch(
        self, file_batch: List[Path], drive_path: Path
    ) -> List[tuple]:
        """Process a batch of files and return data for database insertion"""
        batch_data = []
        scan_time = time.time()

        for file_path in file_batch:
            if self._cancelled.is_set():
                break

            try:
                # Get file stats
                stat = file_path.stat()
                relative_path = str(file_path.relative_to(drive_path))

                # Calculate checksum
                checksum = self._get_file_checksum(file_path)
                if not checksum:  # Skip if checksum calculation failed
                    continue

                batch_data.append(
                    (
                        str(drive_path),
                        relative_path,
                        str(file_path),
                        stat.st_size,
                        stat.st_mtime,
                        checksum,
                        scan_time,
                    )
                )

            except Exception as e:
                self.logger.warning(f"Error processing {file_path}: {e}")
                continue

        return batch_data

    def scan_drive_to_db(self, drive_path: Path, db_path: Optional[Path] = None) -> int:
        """Scan a drive and store file info in database"""
        if db_path is None:
            db_path = drive_path / "drive_scan.db"

        self.logger.info(f"Scanning drive: {drive_path}")
        self.logger.info(f"Database: {db_path}")

        # Reset cancellation flag
        self._cancelled.clear()

        try:
            conn = sqlite3.connect(db_path)
            self._create_db_tables(conn)

            # Get list of image files
            image_extensions = {
                ".jpg",
                ".jpeg",
                ".png",
                ".tiff",
                ".raw",
                ".cr2",
                ".nef",
                ".arw",
            }
            all_files = []

            for ext in image_extensions:
                if self._cancelled.is_set():
                    break
                all_files.extend(drive_path.rglob(f"*{ext}"))
                all_files.extend(drive_path.rglob(f"*{ext.upper()}"))

            if self._cancelled.is_set():
                self.logger.info("Scan cancelled")
                return 0

            self.logger.info(f"Found {len(all_files)} image files")

            # Check which files need to be scanned (new or modified)
            files_to_scan = self._get_files_to_scan(conn, all_files, drive_path)

            if not files_to_scan:
                self.logger.info("No files need scanning")
                conn.close()
                return 0

            self.logger.info(f"Scanning {len(files_to_scan)} files")

            # Process files in batches
            file_batches = self._prepare_file_batches(files_to_scan, drive_path)
            processed_files = 0

            start_time = time.time()

            for batch_idx, file_batch in enumerate(file_batches):
                if self._cancelled.is_set():
                    break

                batch_data = self._process_file_batch(file_batch, drive_path)

                if batch_data:
                    self._batch_insert_files(conn, batch_data)
                    conn.commit()
                    processed_files += len(batch_data)

                # Progress reporting
                if (batch_idx + 1) % 10 == 0 or batch_idx == len(file_batches) - 1:
                    elapsed = time.time() - start_time
                    if elapsed > 0:
                        rate = processed_files / elapsed
                        self.logger.info(
                            f"Processed batch {batch_idx + 1}/{len(file_batches)} "
                            f"({processed_files}/{len(files_to_scan)} files, "
                            f"{rate:.1f} files/sec)"
                        )

            conn.close()

            if self._cancelled.is_set():
                self.logger.info("Scan cancelled")
            else:
                self.logger.info(f"Scan complete: {processed_files} files processed")

            return processed_files

        except Exception as e:
            self.logger.error(f"Error during drive scan: {e}")
            return 0

    def _get_files_to_scan(
        self, conn: sqlite3.Connection, all_files: List[Path], drive_path: Path
    ) -> List[Path]:
        """Determine which files need to be scanned (new or modified)"""
        # Get existing file info from database
        existing_files = {}
        cursor = conn.execute(
            "SELECT full_path, file_size, scanned_at FROM drive_files "
            "WHERE drive_path = ?",
            (str(drive_path),),
        )

        for row in cursor:
            full_path, file_size, scanned_at = row
            existing_files[full_path] = {"size": file_size, "scanned_at": scanned_at}

        # Determine which files need scanning
        files_to_scan = []
        files_skipped = 0

        for file_path in all_files:
            if self._cancelled.is_set():
                break

            try:
                file_path_str = str(file_path)
                current_stat = file_path.stat()

                if file_path_str in existing_files:
                    existing_info = existing_files[file_path_str]
                    # Skip if file hasn't changed
                    if (
                        existing_info["size"] == current_stat.st_size
                        and existing_info["scanned_at"] >= current_stat.st_mtime
                    ):
                        files_skipped += 1
                        continue

                files_to_scan.append(file_path)

            except Exception as e:
                self.logger.warning(f"Error checking {file_path}: {e}")
                continue

        self.logger.info(
            f"Skipping {files_skipped} unchanged files, "
            f"scanning {len(files_to_scan)} files"
        )

        return files_to_scan

    def get_drive_files(
        self, db_path_or_drive_path: Path, db_path: Optional[Path] = None
    ) -> Dict[str, tuple]:
        """Get all files from database for a drive

        Args:
            db_path_or_drive_path: Either the database path directly, or the drive path
            db_path: Optional database path (when first arg is drive path)

        Returns:
            Dict mapping relative_path -> (file_size, checksum)
        """
        # Handle both calling conventions for backward compatibility
        if db_path is None:
            # Called with just db_path (legacy test interface)
            actual_db_path = db_path_or_drive_path
            drive_path_str = None
        else:
            # Called with drive_path and db_path (new interface)
            drive_path_str = str(db_path_or_drive_path)
            actual_db_path = db_path

        if not actual_db_path.exists():
            return {}

        try:
            conn = sqlite3.connect(actual_db_path)

            if drive_path_str:
                # Filter by drive path
                cursor = conn.execute(
                    "SELECT relative_path, file_size, checksum FROM drive_files "
                    "WHERE drive_path = ?",
                    (drive_path_str,),
                )
            else:
                # Get all files (legacy test interface)
                cursor = conn.execute(
                    "SELECT relative_path, file_size, checksum FROM drive_files"
                )

            files = {}
            for row in cursor:
                relative_path, file_size, checksum = row
                files[relative_path] = (file_size, checksum)

            conn.close()
            return files

        except Exception as e:
            self.logger.error(f"Error reading drive database {actual_db_path}: {e}")
            return {}
