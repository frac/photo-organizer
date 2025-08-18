"""High-level drive operations for photo organizer."""

import concurrent.futures
from pathlib import Path
from typing import Dict, Any, Optional, List

from .drive_scanner import DriveScanner
from .drive_synchronizer import DriveSynchronizer
from .logger import setup_logger


def compare_backup_drives(
    drive1_path: Path, drive2_path: Path, logger=None, force_rescan: bool = False
) -> None:
    """Compare two backup drives and show differences"""
    logger = logger or setup_logger()

    logger.info("=== Backup Drive Comparison ===")
    logger.info(f"Drive 1: {drive1_path}")
    logger.info(f"Drive 2: {drive2_path}")

    # Validate drives exist
    if not _validate_drive_paths(drive1_path, drive2_path, logger):
        return

    # Setup database paths
    db1_path = drive1_path / "drive_scan.db"
    db2_path = drive2_path / "drive_scan.db"

    # Check if we need to scan
    if force_rescan or not db1_path.exists() or not db2_path.exists():
        logger.info("Scanning drives for file information...")
        _scan_drives_parallel(drive1_path, drive2_path, logger, force_rescan)
    else:
        logger.info("Using existing scan data. Use --rescan to force fresh scan.")

    # Get file lists
    scanner = DriveScanner(logger)
    files1 = scanner.get_drive_files(drive1_path, db1_path)
    files2 = scanner.get_drive_files(drive2_path, db2_path)

    # Convert to the format expected by other functions
    files1_dict = {
        path: {"size": size, "checksum": checksum}
        for path, (size, checksum) in files1.items()
    }
    files2_dict = {
        path: {"size": size, "checksum": checksum}
        for path, (size, checksum) in files2.items()
    }

    if not files1_dict and not files2_dict:
        logger.error("No files found on either drive")
        return

    # Analyze differences
    _analyze_drive_differences(files1_dict, files2_dict, logger)


def sync_backup_drives(
    drive1_path: Path,
    drive2_path: Path,
    logger=None,
    force_rescan: bool = False,
    dry_run: bool = False,
) -> bool:
    """Synchronize two backup drives by copying missing files"""
    logger = logger or setup_logger()

    logger.info("=== Backup Drive Synchronization ===")
    logger.info(f"Drive 1: {drive1_path}")
    logger.info(f"Drive 2: {drive2_path}")

    if dry_run:
        logger.info("DRY RUN MODE - No files will be copied")

    # Validate drives exist
    if not _validate_drive_paths(drive1_path, drive2_path, logger):
        return False

    # Setup database paths
    db1_path = drive1_path / "drive_scan.db"
    db2_path = drive2_path / "drive_scan.db"

    # Scan drives if needed
    if force_rescan or not db1_path.exists() or not db2_path.exists():
        logger.info("Scanning drives for file information...")
        scan_success = _scan_drives_parallel(
            drive1_path, drive2_path, logger, force_rescan
        )
        if not scan_success:
            return False

    # Get file lists
    scanner = DriveScanner(logger)
    files1 = scanner.get_drive_files(drive1_path, db1_path)
    files2 = scanner.get_drive_files(drive2_path, db2_path)

    # Convert to the format expected by synchronizer
    files1_dict = {
        path: {"size": size, "checksum": checksum}
        for path, (size, checksum) in files1.items()
    }
    files2_dict = {
        path: {"size": size, "checksum": checksum}
        for path, (size, checksum) in files2.items()
    }

    if not files1_dict and not files2_dict:
        logger.error("No files found on either drive")
        return False

    # Perform synchronization
    synchronizer = DriveSynchronizer(logger)
    sync_stats = synchronizer.sync_drives(
        drive1_path, drive2_path, files1_dict, files2_dict, dry_run
    )

    if not sync_stats:
        logger.error("Synchronization failed")
        return False

    # Report results
    _report_sync_results(sync_stats, logger, dry_run)
    return True


def backup_archive_to_drives(
    archive_path: Path,
    drive_paths: List[Path],
    logger=None,
    dry_run: bool = False,
    rescan: bool = False,
) -> bool:
    """Backup local archive to multiple backup drives"""
    logger = logger or setup_logger()

    logger.info("=== Archive Backup Operation ===")
    logger.info(f"Archive: {archive_path}")
    logger.info(f"Target drives: {[str(p) for p in drive_paths]}")

    if dry_run:
        logger.info("DRY RUN MODE - No files will be copied")

    # Validate archive exists
    if not archive_path.exists():
        logger.error(f"Archive path does not exist: {archive_path}")
        return False

    success = True

    for drive_path in drive_paths:
        logger.info(f"\n--- Processing drive: {drive_path} ---")

        if not drive_path.exists():
            logger.error(f"Drive path does not exist: {drive_path}")
            success = False
            continue

        # Find or create backup directory on drive
        backup_dir = _find_backup_directory(drive_path, archive_path, logger)
        if not backup_dir:
            success = False
            continue

        # Backup archive to this drive
        drive_success = _backup_to_single_drive(
            archive_path, backup_dir, logger, dry_run, rescan
        )
        if not drive_success:
            success = False

    return success


def _validate_drive_paths(drive1_path: Path, drive2_path: Path, logger) -> bool:
    """Validate that drive paths exist and are accessible"""
    if not drive1_path.exists():
        logger.error(f"Drive 1 path does not exist: {drive1_path}")
        return False

    if not drive2_path.exists():
        logger.error(f"Drive 2 path does not exist: {drive2_path}")
        return False

    if drive1_path == drive2_path:
        logger.error("Drive paths cannot be the same")
        return False

    return True


def _scan_drives_parallel(
    drive1_path: Path, drive2_path: Path, logger, force_rescan: bool
) -> bool:
    """Scan two drives in parallel"""

    def scan_drive(drive_path: Path, scanner: DriveScanner) -> int:
        """Scan a single drive"""
        return scanner.scan_drive_to_db(drive_path)

    scanner1 = DriveScanner(logger)
    scanner2 = DriveScanner(logger)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        # Submit both scan tasks
        future1 = executor.submit(scan_drive, drive1_path, scanner1)
        future2 = executor.submit(scan_drive, drive2_path, scanner2)

        # Wait for completion
        try:
            files1 = future1.result(timeout=3600)  # 1 hour timeout
            files2 = future2.result(timeout=3600)

            if not scanner1._cancelled.is_set():
                logger.info(
                    f"Parallel scan completed: Drive 1: {files1} files, "
                    f"Drive 2: {files2} files"
                )
            return True

        except Exception as e:
            logger.error(f"Drive scanning failed: {e}")
            # Cancel any ongoing scans
            scanner1.cancel_scan()
            scanner2.cancel_scan()
            return False


def _analyze_drive_differences(
    files1: Dict[str, Any], files2: Dict[str, Any], logger
) -> None:
    """Analyze and report differences between drives"""

    # Find missing files
    missing_in_drive2 = set(files1.keys()) - set(files2.keys())
    missing_in_drive1 = set(files2.keys()) - set(files1.keys())

    # Find files with different checksums
    different_files = {}
    common_files = set(files1.keys()) & set(files2.keys())

    for path in common_files:
        checksum1 = files1[path].get("checksum", "")
        checksum2 = files2[path].get("checksum", "")

        if checksum1 and checksum2 and checksum1 != checksum2:
            different_files[path] = {"drive1": files1[path], "drive2": files2[path]}

    # Report summary
    logger.info("\n=== COMPARISON SUMMARY ===")
    logger.info(f"Files on Drive 1: {len(files1)}")
    logger.info(f"Files on Drive 2: {len(files2)}")
    logger.info(f"Files missing from Drive 1: {len(missing_in_drive1)}")
    logger.info(f"Files missing from Drive 2: {len(missing_in_drive2)}")
    logger.info(f"Files with different content: {len(different_files)}")

    # Detailed reporting
    if missing_in_drive1:
        logger.info(f"\n=== FILES MISSING FROM DRIVE 1 ({len(missing_in_drive1)}) ===")
        for path in sorted(missing_in_drive1):
            size = files2[path].get("size", 0)
            logger.info(f"  {path} ({size:,} bytes)")

    if missing_in_drive2:
        logger.info(f"\n=== FILES MISSING FROM DRIVE 2 ({len(missing_in_drive2)}) ===")
        for path in sorted(missing_in_drive2):
            size = files1[path].get("size", 0)
            logger.info(f"  {path} ({size:,} bytes)")

    if different_files:
        logger.info(f"\n=== FILES WITH DIFFERENT CONTENT ({len(different_files)}) ===")
        for path, diff in different_files.items():
            checksum1 = str(diff["drive1"]["checksum"])  # type: ignore[index]
            checksum2 = str(diff["drive2"]["checksum"])  # type: ignore[index]
            logger.info(f"  {path}")
            logger.info(
                f"    Drive 1: {diff['drive1']['size']:,} bytes, "
                f"checksum: {checksum1[:16]}..."
            )
            logger.info(
                f"    Drive 2: {diff['drive2']['size']:,} bytes, "
                f"checksum: {checksum2[:16]}..."
            )


def _report_sync_results(sync_stats: Dict[str, Any], logger, dry_run: bool) -> None:
    """Report synchronization results"""
    mode = "DRY RUN" if dry_run else "ACTUAL"

    logger.info(f"\n=== SYNCHRONIZATION RESULTS ({mode}) ===")
    logger.info(f"Files copied to Drive 1: {sync_stats['files_copied_to_drive1']}")
    logger.info(f"Files copied to Drive 2: {sync_stats['files_copied_to_drive2']}")
    logger.info(f"Bytes copied to Drive 1: {sync_stats['bytes_copied_to_drive1']:,}")
    logger.info(f"Bytes copied to Drive 2: {sync_stats['bytes_copied_to_drive2']:,}")
    logger.info(f"Files skipped (conflicts): {sync_stats['files_skipped']}")
    logger.info(f"Errors: {sync_stats['errors']}")


def _find_backup_directory(
    drive_path: Path, archive_path: Path, logger
) -> Optional[Path]:
    """Find or create backup directory on drive"""
    # Strategy: Look for existing archive directory or create one
    potential_dirs = [
        drive_path / "archive",
        drive_path / "backup" / "archive",
        drive_path / archive_path.name,
        drive_path / "photos" / "archive",
    ]

    # Check if any existing directory has photo files
    for potential_dir in potential_dirs:
        if potential_dir.exists():
            # Check if it contains photo files
            photo_files = list(potential_dir.rglob("*.jpg"))
            photo_files.extend(list(potential_dir.rglob("*.jpeg")))
            if photo_files:
                logger.info(f"Found existing backup directory: {potential_dir}")
                return potential_dir

    # Create new backup directory
    backup_dir = drive_path / "archive"
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Created backup directory: {backup_dir}")
        return backup_dir
    except Exception as e:
        logger.error(f"Failed to create backup directory {backup_dir}: {e}")
        return None


def _backup_to_single_drive(
    archive_path: Path, backup_dir: Path, logger, dry_run: bool, rescan: bool
) -> bool:
    """Backup archive to a single drive"""

    # Scan both directories
    scanner = DriveScanner(logger)

    if rescan or not (backup_dir / "drive_scan.db").exists():
        logger.info(f"Scanning backup directory: {backup_dir}")
        scanner.scan_drive_to_db(backup_dir)

    # For archive, we'll scan in memory rather than to disk
    logger.info(f"Analyzing archive: {archive_path}")
    archive_scanner = DriveScanner(logger)
    archive_files_raw = archive_scanner.get_drive_files(archive_path)
    backup_files_raw = scanner.get_drive_files(backup_dir)

    # Convert to the format expected by synchronizer
    archive_files = {
        path: {"size": size, "checksum": checksum}
        for path, (size, checksum) in archive_files_raw.items()
    }
    backup_files = {
        path: {"size": size, "checksum": checksum}
        for path, (size, checksum) in backup_files_raw.items()
    }

    # Perform sync
    synchronizer = DriveSynchronizer(logger)
    sync_stats = synchronizer.sync_drives(
        archive_path, backup_dir, archive_files, backup_files, dry_run
    )

    if sync_stats:
        _report_sync_results(sync_stats, logger, dry_run)
        return sync_stats.get("errors", 1) == 0

    return False
