#!/usr/bin/env python3
"""
Main entry point for photo organizer
"""

import click
import logging
from pathlib import Path
from typing import List, Optional

from .organizer import PhotoOrganizer
from .config import Config
from .logger import setup_logger
from .directory_config import DirectoryConfigManager, DirectoryConfig


@click.group()
@click.pass_context
def cli(ctx):
    """Photo organizer - Safely organize photos by EXIF date with backup
    drive management.

    Use 'photo-organizer organize --help' for photo processing operations.
    Use 'photo-organizer config --help' for configuration management.
    """
    ctx.ensure_object(dict)


@cli.command("organize")
@click.argument(
    "input_dir",
    type=click.Path(exists=True, path_type=Path),
    required=False,
)
@click.option(
    "-o",
    "--output",
    "--archive",
    "-a",
    type=click.Path(path_type=Path),
    default="archive",
    help="Output/archive directory or path to local archive for backup "
         "(default: archive). For backup operations, can be relative "
         "(e.g., '.' from ~/pics will use ~/pics/archive)",
)
@click.option("-v", "--verbose", is_flag=True, help="Enable verbose logging")
@click.option(
    "--dry-run", is_flag=True, help="Show what would be done without actually doing it"
)
@click.option(
    "-e",
    "--extensions",
    multiple=True,
    default=["JPG", "JPEG", "PNG", "TIFF", "jpg", "jpeg", "png", "tiff"],
    help="File extensions to process (can be specified multiple times)",
)
@click.option(
    "--copy",
    is_flag=True,
    default=False,
    help="Copy files instead of moving them (safer)",
)
@click.option(
    "--rename-only",
    is_flag=True,
    default=False,
    help="Only rename files in place without moving to date folders",
)
@click.option(
    "--compare-drives",
    nargs=2,
    metavar="DRIVE1 DRIVE2",
    help="Compare files between two backup drives",
)
@click.option(
    "--sync-drives",
    nargs=2,
    metavar="DRIVE1 DRIVE2",
    help="Compare and automatically synchronize two backup drives",
)
@click.option(
    "--rescan",
    is_flag=True,
    default=False,
    help="Force rescan of drives (ignore existing scan data)",
)
@click.option(
    "--backup-to-drives",
    multiple=True,
    metavar="DRIVE_PATH",
    help="Backup local archive to one or more backup drives. Specify drive "
         "root paths (e.g., /media/drive1, /mnt/backup), not subdirectories. "
         "The tool will automatically detect existing archive directories or "
         "create them. Can be specified multiple times.",
)
def organize(
    input_dir: Optional[Path],
    output: Path,
    verbose: bool,
    dry_run: bool,
    extensions: List[str],
    copy: bool,
    rename_only: bool,
    compare_drives: tuple,
    sync_drives: tuple,
    rescan: bool,
    backup_to_drives: List[str],
) -> int:
    """Organize photos by renaming based on EXIF data and optionally moving
    to date-based folders.

    This tool safely processes photos by:
    - Reading EXIF creation date from photos
    - Renaming to YYYY-MM-DD_HH-MM-SS format
    - Either renaming in place (--rename-only) or moving to
      archive/YEAR/YEAR-MM/ folder structure
    - Never overwriting existing files
    - Supporting dry-run mode for preview

    Drive Management:
    - Use --compare-drives to analyze differences between backup drives
    - Use --sync-drives to automatically copy missing files between drives
    - Use --backup-to-drives to backup local archive to one or more backup drives
    - Use --rescan to force fresh scanning of drives

    Use 'photo-organizer config --help' to manage per-directory configurations.
    """
    # Setup logging
    log_level = logging.DEBUG if verbose else logging.INFO
    logger = setup_logger(level=log_level)

    # Handle drive comparison
    if compare_drives:
        from .drive_comparison import compare_backup_drives

        drive1, drive2 = compare_drives
        compare_backup_drives(Path(drive1), Path(drive2), logger, force_rescan=rescan)
        return 0

    # Handle drive synchronization
    if sync_drives:
        from .drive_comparison import sync_backup_drives

        drive1, drive2 = sync_drives
        success = sync_backup_drives(
            Path(drive1), Path(drive2), logger, force_rescan=rescan, dry_run=dry_run
        )
        return 0 if success else 1

    # Handle backup to drives
    if backup_to_drives:
        from .drive_comparison import backup_archive_to_drives

        drive_paths = [Path(drive) for drive in backup_to_drives]
        success = backup_archive_to_drives(
            archive_path=output,
            drive_paths=drive_paths,
            logger=logger,
            dry_run=dry_run,
            rescan=rescan,
        )
        return 0 if success else 1

    # Check if input directory is required for photo organization
    if input_dir is None:
        logger.error("Input directory is required for photo organization operations.")
        logger.error(
            "Use --compare-drives, --sync-drives, or --backup-to-drives for "
            "drive management operations."
        )
        return 1

    # Create configuration
    config = Config(
        output_dir=output,
        extensions=(
            list(extensions)
            if extensions
            else ["JPG", "JPEG", "PNG", "TIFF", "jpg", "jpeg", "png", "tiff"]
        ),
        dry_run=dry_run,
        copy_mode=copy,
        rename_only=rename_only,
    )

    # Initialize organizer
    organizer = PhotoOrganizer(config, logger)

    try:
        # Process photos
        logger.info(f"Processing photos in: {input_dir}")
        logger.info(f"Output directory: {output}")
        mode = (
            "DRY RUN"
            if dry_run
            else "RENAME ONLY" if rename_only else "COPY" if copy else "MOVE"
        )
        logger.info(f"Mode: {mode}")

        result = organizer.process_directory(input_dir)

        logger.info("=== Processing Complete ===")
        logger.info(f"Files processed: {result['processed']}")
        logger.info(f"Files skipped: {result['skipped']}")
        logger.info(f"Duplicates handled: {result['duplicates']}")
        logger.info(f"Errors: {result['errors']}")

        if result["errors"] > 0:
            logger.warning("Some files had errors. Check the log above for details.")
            return 1

    except KeyboardInterrupt:
        logger.info("Operation cancelled by user")
        return 1
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        if verbose:
            import traceback

            logger.error(traceback.format_exc())
        return 1

    return 0


@cli.group("config")
def config():
    """Manage per-directory configurations for photo organization."""
    pass


@config.command("set")
@click.argument("source_path", type=click.Path(path_type=Path))
@click.option(
    "--output-dir",
    "-o",
    type=click.Path(path_type=Path),
    help="Output/archive directory",
)
@click.option(
    "--extensions",
    "-e",
    multiple=True,
    help="File extensions to process (e.g., jpg, png)",
)
@click.option(
    "--copy-mode/--move-mode", default=False, help="Copy files instead of moving them"
)
@click.option(
    "--rename-only", is_flag=True, help="Only rename files, don't organize into folders"
)
@click.option(
    "--folder-pattern", help="Folder pattern (e.g., {year}/{year}_{month:02d})"
)
@click.option(
    "--rename-pattern",
    help="File rename pattern (e.g., "
         "{year}-{month:02d}-{day:02d}_{hour:02d}-{minute:02d}-{second:02d})",
)
@click.option("--backup-drive-label", help="Add backup drive with label")
@click.option("--backup-drive-path", help="Backup drive mount path")
@click.option("--google-photos-email", help="Google Photos account email")
@click.option(
    "--google-photos-enabled/--google-photos-disabled",
    default=None,
    help="Enable/disable Google Photos integration",
)
def set_config(
    source_path,
    output_dir,
    extensions,
    copy_mode,
    rename_only,
    folder_pattern,
    rename_pattern,
    backup_drive_label,
    backup_drive_path,
    google_photos_email,
    google_photos_enabled,
):
    """Set configuration for a source directory."""
    manager = DirectoryConfigManager()

    # Get existing config or create new one
    existing_config = manager.get_config(str(source_path))
    if existing_config:
        config = existing_config
        click.echo(f"Updating existing configuration for: {source_path}")
    else:
        config = DirectoryConfig(source_path=str(source_path))
        click.echo(f"Creating new configuration for: {source_path}")

    # Update configuration based on provided options
    if output_dir:
        config.output_dir = Path(output_dir)
    if extensions:
        config.extensions = list(extensions)
    if copy_mode is not None:
        config.copy_mode = copy_mode
    if rename_only is not None:
        config.rename_only = rename_only
    if folder_pattern:
        config.folder_pattern = folder_pattern
    if rename_pattern:
        config.rename_pattern = rename_pattern

    # Handle backup drive configuration
    if backup_drive_label or backup_drive_path:
        from .directory_config import BackupDriveConfig

        backup_drive = BackupDriveConfig(
            label=backup_drive_label or "Backup Drive", mount_path=backup_drive_path
        )
        config.backup_drives.append(backup_drive)

    # Handle Google Photos configuration
    if google_photos_email:
        config.google_photos.account_email = google_photos_email
    if google_photos_enabled is not None:
        config.google_photos.enabled = google_photos_enabled

    # Save configuration
    if manager.set_config(config):
        click.echo("✓ Configuration saved successfully")
    else:
        click.echo("✗ Failed to save configuration", err=True)
        exit(1)


@config.command("show")
@click.argument("source_path", type=click.Path(path_type=Path))
def show_config(source_path):
    """Show configuration for a source directory."""
    manager = DirectoryConfigManager()
    config = manager.get_config(str(source_path))

    if not config:
        click.echo(f"No configuration found for: {source_path}", err=True)
        exit(1)

    click.echo(f"Configuration for: {source_path}")
    click.echo(f"  Output directory: {config.output_dir}")
    click.echo(f"  Extensions: {', '.join(config.extensions)}")
    click.echo(f"  Copy mode: {config.copy_mode}")
    click.echo(f"  Rename only: {config.rename_only}")
    click.echo(f"  Folder pattern: {config.folder_pattern}")
    click.echo(f"  Rename pattern: {config.rename_pattern}")

    if config.backup_drives:
        click.echo("  Backup drives:")
        for drive in config.backup_drives:
            click.echo(f"    - {drive.label}: {drive.mount_path}")

    click.echo("  Google Photos:")
    click.echo(f"    Enabled: {config.google_photos.enabled}")
    if config.google_photos.account_email:
        click.echo(f"    Account: {config.google_photos.account_email}")

    click.echo(f"  Created: {config.created_at}")
    click.echo(f"  Updated: {config.updated_at}")


@config.command("list")
def list_configs():
    """List all configured source directories."""
    manager = DirectoryConfigManager()
    configs = manager.list_configurations()

    if not configs:
        click.echo("No configurations found.")
        click.echo("Use 'photo-organizer config set <path>' to create a configuration.")
        return

    click.echo(f"Found {len(configs)} configuration(s):")
    for source_path, config in configs.items():
        click.echo(f"  {source_path}")
        click.echo(f"    → Output: {config.output_dir}")
        extensions_display = ", ".join(config.extensions[:3])
        if len(config.extensions) > 3:
            extensions_display += "..."
        click.echo(f"    → Extensions: {extensions_display}")
        click.echo(f"    → Backup drives: {len(config.backup_drives)}")
        gp_status = "✓" if config.google_photos.enabled else "✗"
        click.echo(f"    → Google Photos: {gp_status}")


@config.command("remove")
@click.argument("source_path", type=click.Path(path_type=Path))
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation prompt")
def remove_config(source_path, yes):
    """Remove configuration for a source directory."""
    manager = DirectoryConfigManager()

    # Check if config exists
    config = manager.get_config(str(source_path))
    if not config:
        click.echo(f"No configuration found for: {source_path}", err=True)
        exit(1)

    # Confirm removal unless --yes flag is used
    if not yes:
        click.echo(f"This will remove the configuration for: {source_path}")
        if not click.confirm("Are you sure?"):
            click.echo("Cancelled.")
            return

    # Remove configuration
    if manager.remove_config(str(source_path)):
        click.echo("✓ Configuration removed successfully")
    else:
        click.echo("✗ Failed to remove configuration", err=True)
        exit(1)


@config.command("examples")
def show_examples():
    """Show example configurations for common use cases."""
    manager = DirectoryConfigManager()
    examples = manager.create_example_configs()

    click.echo("Example configurations:")
    click.echo()

    for name, config in examples.items():
        click.echo(f"Example: {name}")
        click.echo(f"  Source: {config.source_path}")
        click.echo(f"  Output: {config.output_dir}")
        click.echo(f"  Extensions: {', '.join(config.extensions[:3])}...")
        click.echo(f"  Backup drives: {len(config.backup_drives)}")
        if config.backup_drives:
            for drive in config.backup_drives:
                click.echo(f"    - {drive.label}")
        click.echo(f"  Google Photos: {config.google_photos.enabled}")
        if config.google_photos.enabled:
            click.echo(f"    Account: {config.google_photos.account_email}")
            click.echo(f"    Album pattern: {config.google_photos.album_name_pattern}")
        click.echo()


def main():
    """Main entry point for CLI."""
    cli()


if __name__ == "__main__":
    main()
