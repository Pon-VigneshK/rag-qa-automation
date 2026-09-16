"""Ingest the Enterprise Knowledge Layer sources into the vector store."""
# Import argparse for the command line interface
import argparse
# Import sys for exit codes and path setup
import sys
# Import Path for path handling
from pathlib import Path

# Add the project root to the import path so this runs as a script
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import the knowledge layer
from knowledge.enterprise_knowledge import enterprise_knowledge
# Import the logger factory
from utils.logger import get_logger

# Get a logger for this module
logger = get_logger(__name__)


def ingest_source(source_key: str, directory: str = None) -> dict:
    """
    Ingest one knowledge source from disk.

    Args:
        source_key: Source key such as "api_specs"
        directory: Directory to read (defaults to the source's default)

    Returns:
        Ingestion summary
    """
    # Log what is being ingested
    source = enterprise_knowledge.get_source(source_key)
    logger.info(f"Ingesting {source.label} from {directory or source.default_dir}")

    # Walk the directory and write everything found
    result = enterprise_knowledge.ingest_directory(source_key, directory)

    # Report the outcome
    if result.get("error"):
        logger.warning(f"{source.label}: {result['error']}")
    else:
        logger.info(f"{source.label}: {result['files']} file(s) -> {result['chunks']} chunk(s)")

    # Surface anything that was skipped so it is not silently lost
    for skipped in result.get("skipped", []):
        logger.warning(f"{source.label}: skipped {skipped}")

    return result


def ingest_all() -> list:
    """
    Ingest every knowledge source from its default directory.

    Returns:
        List of ingestion summaries
    """
    # Walk each configured source in turn
    return [ingest_source(key) for key in enterprise_knowledge.sources]


def main():
    """Command line entry point."""
    # Describe the available sources in the help text
    known = ", ".join(sorted(enterprise_knowledge.sources))

    parser = argparse.ArgumentParser(
        description="Ingest enterprise knowledge sources into the vector store."
    )
    parser.add_argument(
        "--source",
        help=f"Source to ingest ({known}). Omit to ingest every source.",
    )
    parser.add_argument(
        "--dir",
        help="Directory to read from (defaults to the source's configured directory).",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List the configured sources and their document counts, then exit.",
    )
    args = parser.parse_args()

    # Listing is a read-only operation that helps before ingesting
    if args.list:
        for row in enterprise_knowledge.stats():
            print(f"{row['key']:<20} {row['count']:>6} docs  {row['default_dir']}")
            print(f"{'':<20}        {row['purpose']}")
        return 0

    # --dir only makes sense together with --source
    if args.dir and not args.source:
        parser.error("--dir requires --source")

    # Run the requested ingestion
    results = [ingest_source(args.source, args.dir)] if args.source else ingest_all()

    # Print a summary table
    total_chunks = sum(result["chunks"] for result in results)
    print("\nIngestion summary")
    print("-" * 60)
    for result in results:
        print(f"{result['source']:<20} {result['files']:>4} files  {result['chunks']:>5} chunks")
    print("-" * 60)
    print(f"{'TOTAL':<20} {'':>4}        {total_chunks:>5} chunks")

    # A run that wrote nothing at all is worth a non-zero exit for CI
    return 0 if total_chunks else 1


# Allow running this module directly
if __name__ == "__main__":
    sys.exit(main())
