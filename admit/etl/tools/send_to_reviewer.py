#!/usr/bin/env python3
"""
Tool to send low-confidence requirements to the reviewer UI
"""

import argparse
import json
import sys
from pathlib import Path
import httpx
from typing import List, Dict

# Add paths
current_dir = Path(__file__).parent.parent
sys.path.insert(0, str(current_dir))

from rich.console import Console
from rich.panel import Panel

console = Console()


class ReviewerIntegration:
    """Integration with the reviewer UI for low confidence data"""

    def __init__(self, api_base_url: str = "http://localhost:8000"):
        self.api_base_url = api_base_url

    async def send_to_reviewer_queue(
        self, requirements: List[Dict], confidence_threshold: float = 0.8
    ):
        """Send low confidence requirements to reviewer UI"""

        console.print(Panel.fit("[bold blue]Reviewer UI Integration[/bold blue]", style="blue"))

        # Filter low confidence items
        low_confidence = []
        high_confidence = []

        for req in requirements:
            confidence = req.get("confidence", 0.0)
            if confidence < confidence_threshold:
                low_confidence.append(req)
            else:
                high_confidence.append(req)

        console.print(
            f"[green]✅ {len(high_confidence)} high confidence (≥{confidence_threshold})[/green]"
        )
        console.print(
            f"[yellow]⚠️  {len(low_confidence)} low confidence (<{confidence_threshold})[/yellow]"
        )

        if not low_confidence:
            console.print("[green]No low confidence items to review![/green]")
            return

        # Prepare reviewer queue items
        reviewer_items = []
        for req in low_confidence:
            reviewer_item = {
                "program_name": req.get("program_name", "Unknown Program"),
                "institution": req.get("institution", "Unknown Institution"),
                "confidence_score": req.get("confidence", 0.0),
                "extracted_data": req,
                "review_status": "pending",
                "flagged_reason": "low_confidence",
                "priority": self._determine_priority(req),
                "source_url": req.get("provenance", {}).get("source_url", ""),
                "notes": f"Auto-flagged: confidence {req.get('confidence', 0.0):.2f} below threshold {confidence_threshold}",
            }
            reviewer_items.append(reviewer_item)

        # Save locally first
        await self._save_reviewer_queue_locally(reviewer_items)

        # Try to send to API
        await self._send_to_api(reviewer_items)

    def _determine_priority(self, requirement: Dict) -> str:
        """Determine review priority based on confidence and data completeness"""
        confidence = requirement.get("confidence", 0.0)

        if confidence < 0.3:
            return "high"
        elif confidence < 0.6:
            return "medium"
        else:
            return "low"

    async def _save_reviewer_queue_locally(self, items: List[Dict]):
        """Save reviewer queue items locally"""
        queue_file = Path("out/reviewer_queue.jsonl")
        queue_file.parent.mkdir(parents=True, exist_ok=True)

        with open(queue_file, "w") as f:
            for item in items:
                f.write(json.dumps(item) + "\n")

        console.print(f"[green]✅ Saved {len(items)} items to local queue: {queue_file}[/green]")

    async def _send_to_api(self, items: List[Dict]):
        """Send items to reviewer API"""
        try:
            async with httpx.AsyncClient() as client:
                # Check if API is running
                try:
                    response = await client.get(f"{self.api_base_url}/health")
                    if response.status_code != 200:
                        raise Exception("API not healthy")
                except:
                    console.print(
                        f"[yellow]⚠️  Reviewer API not available at {self.api_base_url}[/yellow]"
                    )
                    console.print(
                        f"[blue]💡 Items saved locally. Start reviewer UI and import them manually[/blue]"
                    )
                    return

                # Send each item to the API
                success_count = 0
                for item in items:
                    try:
                        response = await client.post(
                            f"{self.api_base_url}/api/review-queue", json=item
                        )
                        if response.status_code in [200, 201]:
                            success_count += 1
                        else:
                            console.print(f"[red]Failed to send item: {response.status_code}[/red]")
                    except Exception as e:
                        console.print(f"[red]Error sending item: {e}[/red]")

                console.print(
                    f"[green]✅ Successfully sent {success_count}/{len(items)} items to reviewer API[/green]"
                )

        except Exception as e:
            console.print(f"[red]API integration failed: {e}[/red]")
            console.print(f"[blue]Items are saved locally for manual import[/blue]")


async def main():
    parser = argparse.ArgumentParser(description="Send low confidence requirements to reviewer UI")
    parser.add_argument("requirements_file", help="JSONL file with extracted requirements")
    parser.add_argument(
        "--confidence-threshold", type=float, default=0.8, help="Confidence threshold for review"
    )
    parser.add_argument("--api-url", default="http://localhost:8000", help="Reviewer API base URL")

    args = parser.parse_args()

    if not Path(args.requirements_file).exists():
        console.print(f"[red]Requirements file not found: {args.requirements_file}[/red]")
        sys.exit(1)

    # Load requirements
    requirements = []
    with open(args.requirements_file, "r") as f:
        for line in f:
            if line.strip():
                requirements.append(json.loads(line))

    console.print(
        f"[blue]Loaded {len(requirements)} requirements from {args.requirements_file}[/blue]"
    )

    # Send to reviewer
    integration = ReviewerIntegration(args.api_url)
    await integration.send_to_reviewer_queue(requirements, args.confidence_threshold)

    console.print(f"\n[bold green]🎉 Reviewer integration complete![/bold green]")
    console.print(
        f"[blue]💡 Start the reviewer UI at http://localhost:3000 to review flagged items[/blue]"
    )


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
