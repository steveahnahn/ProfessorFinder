#!/usr/bin/env python3
"""
Unified Discovery Engine
Combines crawler and classifier into a single, simplified component
"""

import asyncio
import logging
from typing import List, Dict, Set, Optional, Any
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse
import json
from pathlib import Path

import aiohttp
from bs4 import BeautifulSoup
import redis.asyncio as redis

logger = logging.getLogger(__name__)

@dataclass
class UniversityTarget:
    """Target university for discovery"""
    name: str
    domain: str
    seed_urls: List[str]
    priority: int = 1

@dataclass
class DiscoveredURL:
    """Discovered URL with classification"""
    url: str
    page_type: str  # 'admissions', 'program', 'school', 'department', 'general'
    confidence: float
    title: str
    anchor_text: str
    parent_url: str
    discovery_method: str
    metadata: Dict[str, Any]

class UnifiedDiscoveryEngine:
    """Simplified discovery engine with integrated classification"""

    def __init__(self, cache_enabled: bool = True):
        self.cache_enabled = cache_enabled
        self.redis_client = None
        self.discovered_urls: Set[str] = set()
        self.session: Optional[aiohttp.ClientSession] = None

        # Classification patterns
        self.classification_patterns = {
            'admissions': [
                'admission', 'admissions', 'apply', 'application',
                'requirements', 'how-to-apply', 'graduate-admission'
            ],
            'program': [
                'program', 'programs', 'degree', 'degrees', 'majors',
                'graduate-programs', 'explore-programs', 'academic-programs'
            ],
            'school': [
                'school', 'college', 'faculty', 'department',
                'engineering', 'business', 'medicine', 'law', 'education'
            ],
            'department': [
                'department', 'dept', 'academics', 'academic-departments'
            ]
        }

        # University seed configuration
        self.university_targets = self._load_university_targets()

    def _load_university_targets(self) -> List[UniversityTarget]:
        """Load university targets from configuration"""

        # Top 25 US universities for initial implementation
        targets = [
            UniversityTarget(
                name="Stanford University",
                domain="stanford.edu",
                seed_urls=[
                    "https://www.stanford.edu",
                    "https://gradadmissions.stanford.edu",
                    "https://www.gsb.stanford.edu"
                ],
                priority=1
            ),
            UniversityTarget(
                name="Harvard University",
                domain="harvard.edu",
                seed_urls=[
                    "https://www.harvard.edu",
                    "https://gsas.harvard.edu",
                    "https://www.hbs.edu"
                ],
                priority=1
            ),
            UniversityTarget(
                name="MIT",
                domain="mit.edu",
                seed_urls=[
                    "https://web.mit.edu",
                    "https://gradadmissions.mit.edu",
                    "https://mitsloan.mit.edu"
                ],
                priority=1
            ),
            UniversityTarget(
                name="University of California Berkeley",
                domain="berkeley.edu",
                seed_urls=[
                    "https://www.berkeley.edu",
                    "https://grad.berkeley.edu",
                    "https://haas.berkeley.edu"
                ],
                priority=1
            ),
            UniversityTarget(
                name="Yale University",
                domain="yale.edu",
                seed_urls=[
                    "https://www.yale.edu",
                    "https://gsas.yale.edu",
                    "https://som.yale.edu"
                ],
                priority=1
            )
        ]

        return targets

    async def __aenter__(self):
        """Async context manager entry"""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            headers={
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
        )

        if self.cache_enabled:
            try:
                self.redis_client = redis.from_url("redis://localhost:6379", decode_responses=True)
                await self.redis_client.ping()
                logger.info("Connected to Redis cache")
            except Exception as e:
                logger.warning(f"Redis cache unavailable: {e}")
                self.cache_enabled = False

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.session:
            await self.session.close()
        if self.redis_client:
            await self.redis_client.close()

    async def discover_university(
        self,
        university_name: str,
        max_urls: int = 50,
        max_depth: int = 2
    ) -> List[DiscoveredURL]:
        """
        Discover admissions-related URLs for a specific university

        Args:
            university_name: Name of university to discover
            max_urls: Maximum URLs to discover
            max_depth: Maximum crawl depth

        Returns:
            List of discovered and classified URLs
        """

        # Find university target
        target = next(
            (t for t in self.university_targets if t.name.lower() == university_name.lower()),
            None
        )

        if not target:
            raise ValueError(f"University '{university_name}' not configured")

        logger.info(f"Starting discovery for {target.name}")

        discovered = []
        self.discovered_urls.clear()

        # Process each seed URL
        for seed_url in target.seed_urls:
            if len(discovered) >= max_urls:
                break

            # Discover from this seed
            seed_results = await self._discover_from_seed(
                seed_url,
                target,
                max_depth,
                max_urls - len(discovered)
            )

            discovered.extend(seed_results)

        # Sort by confidence and priority
        discovered.sort(key=lambda x: (x.confidence, x.page_type == 'admissions'), reverse=True)

        logger.info(f"Discovery complete: {len(discovered)} URLs found for {target.name}")

        return discovered[:max_urls]

    async def _discover_from_seed(
        self,
        seed_url: str,
        target: UniversityTarget,
        max_depth: int,
        max_urls: int
    ) -> List[DiscoveredURL]:
        """Discover URLs starting from a seed URL"""

        discovered = []
        queue = [(seed_url, 0, "", "seed")]  # (url, depth, anchor_text, method)

        while queue and len(discovered) < max_urls:
            url, depth, anchor_text, method = queue.pop(0)

            if url in self.discovered_urls or depth > max_depth:
                continue

            self.discovered_urls.add(url)

            # Check cache first
            if self.cache_enabled:
                cached_result = await self._get_cached_result(url)
                if cached_result:
                    discovered.append(cached_result)
                    continue

            # Fetch and process page
            try:
                page_content = await self._fetch_page(url)
                if not page_content:
                    continue

                # Classify the page
                classified_url = self._classify_url(
                    url, page_content, anchor_text, method, target
                )

                if classified_url:
                    discovered.append(classified_url)

                    # Cache the result
                    if self.cache_enabled:
                        await self._cache_result(classified_url)

                # Extract links for next depth level
                if depth < max_depth:
                    links = self._extract_relevant_links(page_content, url, target.domain)
                    for link_url, link_anchor in links[:10]:  # Limit links per page
                        if link_url not in self.discovered_urls:
                            queue.append((link_url, depth + 1, link_anchor, "crawl"))

            except Exception as e:
                logger.warning(f"Error processing {url}: {e}")
                continue

            # Rate limiting
            await asyncio.sleep(0.5)

        return discovered

    async def _fetch_page(self, url: str) -> Optional[str]:
        """Fetch page content with error handling"""

        try:
            async with self.session.get(url) as response:
                if response.status == 200:
                    content = await response.text()
                    return content
                else:
                    logger.warning(f"HTTP {response.status} for {url}")
                    return None

        except Exception as e:
            logger.warning(f"Failed to fetch {url}: {e}")
            return None

    def _classify_url(
        self,
        url: str,
        content: str,
        anchor_text: str,
        method: str,
        target: UniversityTarget
    ) -> Optional[DiscoveredURL]:
        """Classify URL based on content and patterns"""

        try:
            soup = BeautifulSoup(content, 'html.parser')

            # Get page title
            title_elem = soup.find('title')
            title = title_elem.get_text().strip() if title_elem else ""

            # Get text content for analysis
            text_content = soup.get_text().lower()

            # Calculate classification scores
            classification_scores = {}
            for page_type, patterns in self.classification_patterns.items():
                score = 0

                # URL pattern matching
                url_lower = url.lower()
                for pattern in patterns:
                    if pattern in url_lower:
                        score += 3

                # Content pattern matching
                for pattern in patterns:
                    score += text_content.count(pattern) * 1

                # Title pattern matching
                title_lower = title.lower()
                for pattern in patterns:
                    if pattern in title_lower:
                        score += 2

                # Anchor text pattern matching
                anchor_lower = anchor_text.lower()
                for pattern in patterns:
                    if pattern in anchor_lower:
                        score += 2

                classification_scores[page_type] = score

            # Determine best classification
            if not any(classification_scores.values()):
                page_type = "general"
                confidence = 0.3
            else:
                page_type = max(classification_scores, key=classification_scores.get)
                max_score = classification_scores[page_type]
                confidence = min(0.95, max(0.4, max_score / 10))

            # Boost confidence for admission-related pages
            if page_type == "admissions":
                confidence = min(0.95, confidence + 0.1)

            # Filter out very low relevance pages
            if confidence < 0.3:
                return None

            return DiscoveredURL(
                url=url,
                page_type=page_type,
                confidence=confidence,
                title=title,
                anchor_text=anchor_text,
                parent_url="",  # Could track this if needed
                discovery_method=method,
                metadata={
                    "university": target.name,
                    "domain": target.domain,
                    "content_length": len(content),
                    "classification_scores": classification_scores
                }
            )

        except Exception as e:
            logger.warning(f"Classification failed for {url}: {e}")
            return None

    def _extract_relevant_links(
        self,
        content: str,
        base_url: str,
        target_domain: str
    ) -> List[tuple[str, str]]:
        """Extract relevant links from page content"""

        try:
            soup = BeautifulSoup(content, 'html.parser')
            links = []

            for link in soup.find_all('a', href=True):
                href = link['href']
                anchor_text = link.get_text().strip()

                # Convert relative URLs to absolute
                full_url = urljoin(base_url, href)
                parsed = urlparse(full_url)

                # Only include links from the target domain
                if target_domain not in parsed.netloc:
                    continue

                # Skip certain file types and fragments
                if any(full_url.lower().endswith(ext) for ext in ['.pdf', '.doc', '.jpg', '.png']):
                    continue

                if '#' in parsed.fragment:
                    continue

                # Prioritize links with relevant anchor text
                anchor_lower = anchor_text.lower()
                relevant_keywords = [
                    'admission', 'graduate', 'program', 'requirement',
                    'apply', 'school', 'department', 'degree'
                ]

                if any(keyword in anchor_lower for keyword in relevant_keywords):
                    links.append((full_url, anchor_text))

            return links[:20]  # Limit number of links

        except Exception as e:
            logger.warning(f"Link extraction failed: {e}")
            return []

    async def _get_cached_result(self, url: str) -> Optional[DiscoveredURL]:
        """Get cached discovery result"""

        if not self.redis_client:
            return None

        try:
            cache_key = f"discovery:{url}"
            cached_data = await self.redis_client.get(cache_key)

            if cached_data:
                data = json.loads(cached_data)
                return DiscoveredURL(**data)

        except Exception as e:
            logger.warning(f"Cache retrieval failed: {e}")

        return None

    async def _cache_result(self, discovered_url: DiscoveredURL) -> None:
        """Cache discovery result"""

        if not self.redis_client:
            return

        try:
            cache_key = f"discovery:{discovered_url.url}"
            cache_data = {
                "url": discovered_url.url,
                "page_type": discovered_url.page_type,
                "confidence": discovered_url.confidence,
                "title": discovered_url.title,
                "anchor_text": discovered_url.anchor_text,
                "parent_url": discovered_url.parent_url,
                "discovery_method": discovered_url.discovery_method,
                "metadata": discovered_url.metadata
            }

            # Cache for 7 days
            await self.redis_client.setex(
                cache_key,
                7 * 24 * 3600,
                json.dumps(cache_data)
            )

        except Exception as e:
            logger.warning(f"Cache storage failed: {e}")

    def get_university_list(self) -> List[str]:
        """Get list of configured universities"""
        return [target.name for target in self.university_targets]

    async def discover_multiple_universities(
        self,
        university_names: List[str],
        max_urls_per_university: int = 25
    ) -> Dict[str, List[DiscoveredURL]]:
        """Discover URLs for multiple universities in parallel"""

        tasks = []
        for university_name in university_names:
            task = self.discover_university(university_name, max_urls_per_university)
            tasks.append((university_name, task))

        results = {}
        for university_name, task in tasks:
            try:
                discovered_urls = await task
                results[university_name] = discovered_urls
                logger.info(f"Completed discovery for {university_name}: {len(discovered_urls)} URLs")
            except Exception as e:
                logger.error(f"Discovery failed for {university_name}: {e}")
                results[university_name] = []

        return results

# Global discovery engine instance
_discovery_engine = None

async def get_discovery_engine() -> UnifiedDiscoveryEngine:
    """Get global discovery engine instance"""
    global _discovery_engine
    if _discovery_engine is None:
        _discovery_engine = UnifiedDiscoveryEngine()
        await _discovery_engine.__aenter__()
    return _discovery_engine