"""Main discovery engine for finding admissions pages."""

import asyncio
import logging
from collections import defaultdict, deque
from typing import Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse

from playwright.async_api import BrowserContext

from ..config import (
    MAX_ADMISSIONS_PAGES_PER_PROGRAM,
    MAX_CANDIDATES_PER_DIRECTORY,
    REQUEST_DELAY_SECONDS,
)
from ..utils.dom import extract_visible_text_segments
from ..utils.expanders import expand_all_collapsible_content, expand_specific_sections
from ..utils.io import append_jsonl, ensure_output_dirs
from ..utils.playwright import navigate_with_retry, new_page, wait_for_stable_dom
from .classifier import ClassifiedPage, PageClassifier

logger = logging.getLogger(__name__)


class DiscoveryEngine:
    """Main engine for discovering admissions pages from seed URLs."""

    def __init__(self, context: BrowserContext, output_path: str = "out/admissions_pages.jsonl"):
        self.context = context
        self.classifier = PageClassifier()
        self.output_path = output_path
        self.visited_urls: Set[str] = set()
        self.discovered_pages: List[ClassifiedPage] = []

        # Rate limiting
        self.host_delays: Dict[str, float] = defaultdict(float)

        # Ensure output directory exists
        ensure_output_dirs("out", "out/screenshots")

    async def discover_from_seeds(
        self,
        seed_urls: List[str],
        max_depth: int = 3,
        take_screenshots: bool = False,
    ) -> List[ClassifiedPage]:
        """
        Discover admissions pages from seed URLs using breadth-first search.

        Args:
            seed_urls: Starting URLs for discovery
            max_depth: Maximum crawl depth from seeds
            take_screenshots: Whether to capture screenshots of pages

        Returns:
            List of classified admissions pages
        """
        logger.info(f"Starting discovery from {len(seed_urls)} seed URLs, max_depth={max_depth}")

        # Initialize BFS queue with seeds
        queue = deque()
        for seed_url in seed_urls:
            queue.append((seed_url, 0, ""))  # (url, depth, anchor_text)

        depth_counts = defaultdict(int)

        while queue:
            url, depth, anchor_text = queue.popleft()

            # Skip if already visited
            if url in self.visited_urls:
                continue

            # Skip if exceeded max depth
            if depth > max_depth:
                continue

            depth_counts[depth] += 1
            logger.info(f"Processing depth {depth} URL {depth_counts[depth]}: {url}")

            try:
                # Crawl the page
                page_result = await self._crawl_page(
                    url=url,
                    anchor_text=anchor_text,
                    seed_url=seed_urls[0] if seed_urls else url,
                    take_screenshot=take_screenshots,
                )

                if not page_result:
                    continue

                classified_page, candidate_urls = page_result

                # Add to results if it's an admissions page
                if classified_page.page_type == "admissions":
                    self.discovered_pages.append(classified_page)

                    # Save incrementally
                    await append_jsonl(classified_page.to_dict(), self.output_path)

                    logger.info(
                        f"Found admissions page (score={classified_page.signals.total_score:.2f}): {url}"
                    )

                # Add candidates to queue for next depth level
                if depth < max_depth:
                    for candidate in candidate_urls:
                        candidate_url = candidate["url"]
                        candidate_anchor = candidate.get("anchor_text", "")

                        if candidate_url not in self.visited_urls:
                            queue.append((candidate_url, depth + 1, candidate_anchor))

            except Exception as e:
                logger.error(f"Error crawling {url}: {e}")
                continue

            # Rate limiting
            await self._apply_rate_limit(url)

        logger.info(f"Discovery complete. Found {len(self.discovered_pages)} admissions pages.")
        return self.discovered_pages

    async def _crawl_page(
        self,
        url: str,
        anchor_text: str = "",
        seed_url: str = "",
        take_screenshot: bool = False,
    ) -> Optional[tuple[ClassifiedPage, List[Dict]]]:
        """
        Crawl a single page and classify it.

        Returns:
            Tuple of (classified_page, candidate_urls) or None if failed
        """
        self.visited_urls.add(url)

        async with new_page(self.context) as page:
            # Navigate to page
            if not await navigate_with_retry(page, url):
                logger.warning(f"Failed to navigate to {url}")
                return None

            try:
                # Wait for page to stabilize
                await wait_for_stable_dom(page)

                # Expand collapsible content
                await expand_all_collapsible_content(page)

                # Specifically expand admissions-related sections
                await expand_specific_sections(
                    page,
                    [
                        "admissions",
                        "admission",
                        "requirements",
                        "apply",
                        "application",
                        "deadlines",
                        "eligibility",
                        "how to apply",
                    ],
                )

                # Get page content
                html = await page.content()

                # Extract text segments
                segments = extract_visible_text_segments(html)

                # Take screenshot if requested
                screenshot_path = None
                if take_screenshot:
                    screenshot_path = await self._take_screenshot(page, url)

                # Classify the page
                classified_page = self.classifier.classify_page(
                    url=url,
                    html=html,
                    segments=segments,
                    anchor_text=anchor_text,
                    seed_url=seed_url,
                    screenshot_path=screenshot_path,
                )

                # Find candidate URLs for further crawling
                candidate_urls = self.classifier.find_candidate_urls(html, url)

                # Limit candidates to prevent explosion
                candidate_urls = candidate_urls[:MAX_CANDIDATES_PER_DIRECTORY]

                return classified_page, candidate_urls

            except Exception as e:
                logger.error(f"Error processing page {url}: {e}")
                return None

    async def _take_screenshot(self, page, url: str) -> Optional[str]:
        """Take a screenshot of the page."""
        try:
            # Generate safe filename
            parsed = urlparse(url)
            filename = f"{parsed.netloc}_{parsed.path}".replace("/", "_").replace("?", "_")
            filename = filename[:100] + ".png"  # Limit length

            screenshot_path = f"out/screenshots/{filename}"
            await page.screenshot(path=screenshot_path, full_page=True)

            return screenshot_path

        except Exception as e:
            logger.warning(f"Failed to take screenshot of {url}: {e}")
            return None

    async def _apply_rate_limit(self, url: str) -> None:
        """Apply rate limiting per host."""
        parsed = urlparse(url)
        host = parsed.netloc

        last_request = self.host_delays.get(host, 0)
        elapsed = asyncio.get_event_loop().time() - last_request

        if elapsed < REQUEST_DELAY_SECONDS:
            delay = REQUEST_DELAY_SECONDS - elapsed
            await asyncio.sleep(delay)

        self.host_delays[host] = asyncio.get_event_loop().time()

    def get_admissions_pages(self) -> List[ClassifiedPage]:
        """Get discovered admissions pages, filtered and sorted."""
        return self.classifier.filter_admissions_pages(self.discovered_pages)

    async def discover_program_hierarchy(
        self,
        seed_url: str,
        take_screenshots: bool = False,
    ) -> List[ClassifiedPage]:
        """
        Deep discovery following university hierarchy:
        University → School → Department → Program → Track

        This method attempts to find all programs systematically.
        """
        logger.info(f"Starting hierarchical discovery from: {seed_url}")

        # Start with seed URL
        async with new_page(self.context) as page:
            if not await navigate_with_retry(page, seed_url):
                logger.error(f"Cannot access seed URL: {seed_url}")
                return []

            # Get initial page content
            html = await page.content()
            segments = extract_visible_text_segments(html)

            # Find directory/program listing pages
            directory_urls = await self._find_directory_pages(html, seed_url)
            logger.info(f"Found {len(directory_urls)} potential directory pages")

            all_programs = []

            # Process each directory
            for dir_url in directory_urls:
                programs = await self._crawl_directory_recursively(
                    dir_url, seed_url, take_screenshots
                )
                all_programs.extend(programs)

            # Deduplicate by URL
            seen_urls = set()
            unique_programs = []
            for program in all_programs:
                if program.url not in seen_urls:
                    unique_programs.append(program)
                    seen_urls.add(program.url)

            logger.info(
                f"Hierarchical discovery complete. Found {len(unique_programs)} unique programs."
            )
            return unique_programs

    async def _find_directory_pages(self, html: str, base_url: str) -> List[str]:
        """Find directory/listing pages that likely contain program links."""
        links = self.classifier.find_candidate_urls(html, base_url)

        directory_keywords = {
            "programs",
            "degrees",
            "academics",
            "schools",
            "departments",
            "graduate",
            "masters",
            "doctoral",
            "majors",
            "areas",
        }

        directory_urls = []
        for link in links:
            url_lower = link["url"].lower()
            anchor_lower = link["anchor_text"].lower()

            # Check if URL or anchor text suggests directory
            if any(kw in url_lower for kw in directory_keywords) or any(
                kw in anchor_lower for kw in directory_keywords
            ):
                directory_urls.append(link["url"])

        return directory_urls[:10]  # Limit to prevent explosion

    async def _crawl_directory_recursively(
        self,
        directory_url: str,
        seed_url: str,
        take_screenshots: bool,
        depth: int = 0,
        max_depth: int = 2,
    ) -> List[ClassifiedPage]:
        """Recursively crawl a directory to find all programs."""

        if depth > max_depth or directory_url in self.visited_urls:
            return []

        self.visited_urls.add(directory_url)
        programs_found = []

        async with new_page(self.context) as page:
            if not await navigate_with_retry(page, directory_url):
                return []

            try:
                # Expand all content to reveal programs
                await expand_all_collapsible_content(page)

                html = await page.content()
                segments = extract_visible_text_segments(html)

                # Classify this page
                classified = self.classifier.classify_page(
                    url=directory_url,
                    html=html,
                    segments=segments,
                    seed_url=seed_url,
                    screenshot_path=await self._take_screenshot(page, directory_url)
                    if take_screenshots
                    else None,
                )

                # If this is an admissions page, include it
                if classified.page_type == "admissions":
                    programs_found.append(classified)

                # Find all program-related links
                candidates = self.classifier.find_candidate_urls(html, directory_url)

                # Process each candidate
                for candidate in candidates[:MAX_CANDIDATES_PER_DIRECTORY]:
                    candidate_url = candidate["url"]

                    # Skip if already visited
                    if candidate_url in self.visited_urls:
                        continue

                    # Crawl the candidate page
                    result = await self._crawl_page(
                        url=candidate_url,
                        anchor_text=candidate.get("anchor_text", ""),
                        seed_url=seed_url,
                        take_screenshot=take_screenshots,
                    )

                    if result:
                        candidate_classified, sub_candidates = result

                        if candidate_classified.page_type == "admissions":
                            programs_found.append(candidate_classified)

                        # If it's a directory, recurse
                        elif candidate_classified.page_type == "directory" and depth < max_depth:
                            sub_programs = await self._crawl_directory_recursively(
                                candidate_url, seed_url, take_screenshots, depth + 1, max_depth
                            )
                            programs_found.extend(sub_programs)

                    # Rate limiting
                    await self._apply_rate_limit(candidate_url)

            except Exception as e:
                logger.error(f"Error crawling directory {directory_url}: {e}")

        return programs_found
