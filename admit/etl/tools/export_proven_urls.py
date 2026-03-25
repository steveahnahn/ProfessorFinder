#!/usr/bin/env python3
"""Export proven URLs from cache as seed files for future runs."""

import argparse
import sys
from pathlib import Path

# Add project paths
current_dir = Path(__file__).parent.parent
sys.path.insert(0, str(current_dir))

from utils.url_cache import get_url_cache
from rich.console import Console

console = Console()


def main():
    parser = argparse.ArgumentParser(description="Export proven URLs from cache")
    parser.add_argument("output", help="Output seeds file path")
    parser.add_argument("--institution", help="Filter by institution name")
    parser.add_argument(
        "--min-confidence", type=float, default=0.8, help="Minimum confidence threshold"
    )
    parser.add_argument(
        "--extraction-success-only",
        action="store_true",
        help="Only URLs with successful extraction",
    )

    args = parser.parse_args()

    # Get cached URLs
    url_cache = get_url_cache()
    cached_urls = url_cache.get_cached_urls(
        institution=args.institution,
        min_confidence=args.min_confidence,
        extraction_success_only=args.extraction_success_only,
    )

    console.print(f"Found {len(cached_urls)} cached URLs matching criteria")

    # Export to file
    url_cache.export_proven_seeds(args.output, institution=args.institution)

    console.print(f"✅ Exported {len(cached_urls)} proven URLs to {args.output}")

    # Show statistics
    stats = url_cache.get_cache_stats()
    console.print(f"\n[bold]Cache Statistics:[/bold]")
    console.print(f"Total cached URLs: {stats['total_cached']}")
    console.print(f"Successful extractions: {stats['successful_extractions']}")
    console.print(f"High confidence pages: {stats['high_confidence_pages']}")
    console.print(f"Institutions: {stats['institutions_count']}")
    console.print(f"Average confidence: {stats['avg_confidence']:.2f}")


if __name__ == "__main__":
    main()
