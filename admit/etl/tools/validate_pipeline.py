#!/usr/bin/env python3
"""Pipeline validation and health check tool."""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List

from rich.console import Console
from rich.table import Table
from rich.panel import Panel

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from config import CONFIDENCE_THRESHOLD, FEE_MAX, FEE_MIN
from utils.io import read_jsonl
from validation.rules import BusinessRuleValidator

console = Console()


def validate_installation() -> bool:
    """Validate that all required dependencies are installed."""
    console.print("[yellow]Checking installation...[/yellow]")

    required_modules = [
        "playwright",
        "beautifulsoup4",
        "lxml",
        "selectolax",
        "pdfplumber",
        "pymupdf",
        "pydantic",
        "anthropic",
        "openai",
        "tenacity",
        "structlog",
        "rich",
        "httpx",
        "aiohttp",
    ]

    missing_modules = []
    for module in required_modules:
        try:
            __import__(module.replace("-", "_"))
        except ImportError:
            missing_modules.append(module)

    if missing_modules:
        console.print(f"[red]Missing modules: {', '.join(missing_modules)}[/red]")
        console.print("Run: pip install -e .")
        return False

    # Check Playwright browsers
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser_types = [p.chromium, p.firefox, p.webkit]
            installed_browsers = []
            for browser_type in browser_types:
                try:
                    browser_type.launch(headless=True).close()
                    installed_browsers.append(browser_type.name)
                except Exception:
                    pass

            if not installed_browsers:
                console.print("[red]No Playwright browsers installed[/red]")
                console.print("Run: playwright install chromium")
                return False
            else:
                console.print(f"[green]Browsers installed: {', '.join(installed_browsers)}[/green]")

    except Exception as e:
        console.print(f"[red]Playwright check failed: {e}[/red]")
        return False

    console.print("[green]Installation check passed![/green]")
    return True


def validate_api_keys() -> bool:
    """Validate API key configuration."""
    console.print("[yellow]Checking API keys...[/yellow]")

    import os

    anthropic_key = os.getenv("ANTHROPIC_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    if not anthropic_key and not openai_key:
        console.print("[red]No API keys found![/red]")
        console.print("Set one of: ANTHROPIC_API_KEY, OPENAI_API_KEY")
        return False

    if anthropic_key:
        console.print("[green]Anthropic API key found[/green]")
    if openai_key:
        console.print("[green]OpenAI API key found[/green]")

    return True


def validate_config() -> bool:
    """Validate configuration values."""
    console.print("[yellow]Checking configuration...[/yellow]")

    # Import all config values
    from ..config import (
        CONFIDENCE_THRESHOLD,
        FEE_MIN,
        FEE_MAX,
        MAX_CANDIDATES_PER_DIRECTORY,
        SCORING_WEIGHTS,
        URL_ADMISSIONS_TOKENS,
        URL_PROGRAM_TOKENS,
    )

    issues = []

    # Validate ranges
    if not (0.0 <= CONFIDENCE_THRESHOLD <= 1.0):
        issues.append(f"CONFIDENCE_THRESHOLD ({CONFIDENCE_THRESHOLD}) not in range [0, 1]")

    if FEE_MIN >= FEE_MAX:
        issues.append(f"FEE_MIN ({FEE_MIN}) >= FEE_MAX ({FEE_MAX})")

    if MAX_CANDIDATES_PER_DIRECTORY <= 0:
        issues.append(f"MAX_CANDIDATES_PER_DIRECTORY ({MAX_CANDIDATES_PER_DIRECTORY}) <= 0")

    # Validate scoring weights
    total_weight = sum(SCORING_WEIGHTS.values())
    if not (0.8 <= total_weight <= 1.2):
        issues.append(f"SCORING_WEIGHTS sum ({total_weight:.2f}) not close to 1.0")

    if any(w <= 0 for w in SCORING_WEIGHTS.values()):
        issues.append("Some SCORING_WEIGHTS are <= 0")

    # Validate token sets
    if not URL_ADMISSIONS_TOKENS:
        issues.append("URL_ADMISSIONS_TOKENS is empty")

    if not URL_PROGRAM_TOKENS:
        issues.append("URL_PROGRAM_TOKENS is empty")

    if issues:
        for issue in issues:
            console.print(f"[red]Config issue: {issue}[/red]")
        return False

    console.print("[green]Configuration validation passed![/green]")
    return True


def validate_seeds_file(seeds_file: str) -> bool:
    """Validate seeds file format and content."""
    console.print(f"[yellow]Checking seeds file: {seeds_file}[/yellow]")

    seeds_path = Path(seeds_file)
    if not seeds_path.exists():
        console.print(f"[red]Seeds file not found: {seeds_file}[/red]")
        return False

    try:
        with open(seeds_path, "r") as f:
            lines = f.readlines()

        urls = []
        for line_num, line in enumerate(lines, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            if not line.startswith(("http://", "https://")):
                console.print(f"[red]Line {line_num}: Invalid URL format: {line}[/red]")
                return False

            urls.append(line)

        if not urls:
            console.print("[red]No valid URLs found in seeds file[/red]")
            return False

        console.print(f"[green]Seeds file valid: {len(urls)} URLs found[/green]")
        return True

    except Exception as e:
        console.print(f"[red]Error reading seeds file: {e}[/red]")
        return False


def validate_output_files(pages_file: str = None, requirements_file: str = None) -> bool:
    """Validate output file formats and content."""
    console.print("[yellow]Validating output files...[/yellow]")

    valid = True

    # Validate pages file
    if pages_file and Path(pages_file).exists():
        console.print(f"Checking pages file: {pages_file}")
        pages = read_jsonl(pages_file)

        if not pages:
            console.print("[red]Pages file is empty[/red]")
            valid = False
        else:
            # Check page structure
            required_fields = ["url", "page_type", "confidence", "signals"]
            for i, page in enumerate(pages):
                missing = [f for f in required_fields if f not in page]
                if missing:
                    console.print(f"[red]Page {i}: Missing fields: {missing}[/red]")
                    valid = False

            console.print(f"[green]Pages file valid: {len(pages)} pages[/green]")

    # Validate requirements file
    if requirements_file and Path(requirements_file).exists():
        console.print(f"Checking requirements file: {requirements_file}")
        requirements = read_jsonl(requirements_file)

        if not requirements:
            console.print("[red]Requirements file is empty[/red]")
            valid = False
        else:
            # Check requirement structure
            validator = BusinessRuleValidator()
            valid_count = 0
            error_count = 0

            for i, req_set in enumerate(requirements):
                result = validator.validate_requirement_set(req_set)
                if result["is_valid"]:
                    valid_count += 1
                else:
                    error_count += 1
                    console.print(f"[yellow]Requirement set {i} has validation issues[/yellow]")

            console.print(
                f"[green]Requirements file: {valid_count} valid, {error_count} with issues[/green]"
            )

    return valid


def run_system_check() -> bool:
    """Run comprehensive system health check."""
    console.print(Panel.fit("[bold blue]ETL Pipeline System Check[/bold blue]", style="blue"))

    checks = [
        ("Installation", validate_installation),
        ("API Keys", validate_api_keys),
        ("Configuration", validate_config),
    ]

    all_passed = True
    for name, check_func in checks:
        console.print(f"\n[bold]{name}:[/bold]")
        try:
            passed = check_func()
            all_passed = all_passed and passed
        except Exception as e:
            console.print(f"[red]Check failed with exception: {e}[/red]")
            all_passed = False

    return all_passed


def analyze_pipeline_results(pages_file: str, requirements_file: str):
    """Analyze and report on pipeline results."""
    console.print(Panel.fit("[bold green]Pipeline Results Analysis[/bold green]", style="green"))

    # Load data
    pages = read_jsonl(pages_file) if Path(pages_file).exists() else []
    requirements = read_jsonl(requirements_file) if Path(requirements_file).exists() else []

    # Discovery analysis
    if pages:
        console.print(f"\n[bold]Discovery Results:[/bold]")

        page_confidences = [p.get("confidence", 0) for p in pages]
        avg_confidence = sum(page_confidences) / len(page_confidences)
        high_conf = sum(1 for c in page_confidences if c >= 0.8)

        discovery_table = Table()
        discovery_table.add_column("Metric", style="cyan")
        discovery_table.add_column("Value", style="green")

        discovery_table.add_row("Total Pages", str(len(pages)))
        discovery_table.add_row("Average Confidence", f"{avg_confidence:.2f}")
        discovery_table.add_row("High Confidence (≥0.8)", f"{high_conf}/{len(pages)}")

        # Institution breakdown
        institutions = {}
        for page in pages:
            inst = page.get("institution", "Unknown")
            institutions[inst] = institutions.get(inst, 0) + 1

        for inst, count in sorted(institutions.items()):
            discovery_table.add_row(f"  {inst}", str(count))

        console.print(discovery_table)

    # Extraction analysis
    if requirements:
        console.print(f"\n[bold]Extraction Results:[/bold]")

        req_confidences = [r.get("confidence", 0) for r in requirements]
        avg_req_confidence = sum(req_confidences) / len(req_confidences)
        high_conf_reqs = sum(1 for c in req_confidences if c >= 0.8)

        # Field extraction success rates
        fields = {
            "toefl_min": "TOEFL Scores",
            "ielts_min": "IELTS Scores",
            "gre_status": "GRE Status",
            "fee_amount": "Application Fees",
            "deadlines": "Deadlines",
        }

        extraction_table = Table()
        extraction_table.add_column("Metric", style="cyan")
        extraction_table.add_column("Value", style="green")

        extraction_table.add_row("Total Extractions", str(len(requirements)))
        extraction_table.add_row("Average Confidence", f"{avg_req_confidence:.2f}")
        extraction_table.add_row("High Confidence (≥0.8)", f"{high_conf_reqs}/{len(requirements)}")

        for field_key, field_name in fields.items():
            if field_key == "deadlines":
                count = sum(1 for r in requirements if r.get("deadlines", []))
            else:
                count = sum(
                    1
                    for r in requirements
                    if (
                        r.get("tests", {}).get(field_key) is not None
                        or r.get("components", {}).get(field_key) is not None
                    )
                )

            success_rate = (count / len(requirements)) * 100
            extraction_table.add_row(
                field_name, f"{count}/{len(requirements)} ({success_rate:.1f}%)"
            )

        console.print(extraction_table)

    # Validation analysis
    if requirements:
        console.print(f"\n[bold]Validation Analysis:[/bold]")

        validator = BusinessRuleValidator()
        report = validator.get_validation_report(requirements)

        validation_table = Table()
        validation_table.add_column("Metric", style="cyan")
        validation_table.add_column("Value", style="green")

        validation_table.add_row("Valid Sets", f"{report['valid_sets']}/{report['total_sets']}")
        validation_table.add_row("Validation Rate", f"{report['validation_rate']:.1f}%")
        validation_table.add_row("Total Errors", str(report["total_errors"]))
        validation_table.add_row("Total Warnings", str(report["total_warnings"]))

        console.print(validation_table)

        # Most common issues
        if report.get("most_common_rule_failures"):
            console.print(f"\n[bold]Most Common Issues:[/bold]")
            for rule_id, count in report["most_common_rule_failures"][:5]:
                console.print(f"  {rule_id}: {count} occurrences")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(description="Validate ETL pipeline installation and results")

    parser.add_argument(
        "--system-check", action="store_true", help="Run complete system health check"
    )

    parser.add_argument("--seeds", help="Validate seeds file format")

    parser.add_argument("--pages", help="Validate pages output file")

    parser.add_argument("--requirements", help="Validate requirements output file")

    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Analyze pipeline results (requires --pages and --requirements)",
    )

    args = parser.parse_args()

    if not any([args.system_check, args.seeds, args.pages, args.requirements, args.analyze]):
        parser.print_help()
        sys.exit(1)

    success = True

    if args.system_check:
        success = success and run_system_check()

    if args.seeds:
        success = success and validate_seeds_file(args.seeds)

    if args.pages or args.requirements:
        success = success and validate_output_files(args.pages, args.requirements)

    if args.analyze and args.pages and args.requirements:
        analyze_pipeline_results(args.pages, args.requirements)

    if success:
        console.print(f"\n[bold green]✅ All validations passed![/bold green]")
        sys.exit(0)
    else:
        console.print(f"\n[bold red]❌ Some validations failed![/bold red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
