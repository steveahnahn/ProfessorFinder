#!/usr/bin/env python3
"""
Agent-Based Intelligent Extractor
Integrates discovery engine with multi-LLM extraction
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import time

from discovery.unified_engine import UnifiedDiscoveryEngine, DiscoveredURL
from extractor.multi_llm_extractor import MultiLLMExtractor, ExtractionResult, ExtractionMethod

logger = logging.getLogger(__name__)

@dataclass
class ExtractionJob:
    """Single extraction job combining discovery and extraction"""
    university_name: str
    discovered_url: DiscoveredURL
    program_info: Dict[str, Any]
    extraction_result: Optional[ExtractionResult] = None
    completed: bool = False
    error_message: Optional[str] = None

@dataclass
class AgentReport:
    """Complete agent extraction report"""
    university_name: str
    total_urls_discovered: int
    successful_extractions: int
    failed_extractions: int
    extraction_jobs: List[ExtractionJob]
    total_processing_time: float
    total_cost_estimate: float
    best_extraction: Optional[ExtractionJob]

class AgentExtractor:
    """Agent-based extractor combining discovery and multi-LLM extraction"""

    def __init__(self, max_concurrent_extractions: int = 3):
        self.discovery_engine = None
        self.llm_extractor = MultiLLMExtractor()
        self.max_concurrent = max_concurrent_extractions

    async def __aenter__(self):
        """Async context manager entry"""
        self.discovery_engine = UnifiedDiscoveryEngine(cache_enabled=True)
        await self.discovery_engine.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.discovery_engine:
            await self.discovery_engine.__aexit__(exc_type, exc_val, exc_tb)

    async def extract_university_requirements(
        self,
        university_name: str,
        max_discovery_urls: int = 25,
        max_extraction_attempts: int = 10,
        focus_on_admissions: bool = True
    ) -> AgentReport:
        """
        Complete university requirements extraction process

        Args:
            university_name: Name of university to process
            max_discovery_urls: Maximum URLs to discover
            max_extraction_attempts: Maximum extractions to attempt
            focus_on_admissions: Prioritize admissions pages

        Returns:
            AgentReport with all extraction results
        """
        start_time = time.time()

        logger.info(f"Starting agent extraction for {university_name}")

        # Phase 1: Discovery
        logger.info(f"🔍 Phase 1: Discovering URLs for {university_name}")
        try:
            discovered_urls = await self.discovery_engine.discover_university(
                university_name,
                max_urls=max_discovery_urls,
                max_depth=2
            )

            logger.info(f"✅ Discovered {len(discovered_urls)} URLs")

        except Exception as e:
            logger.error(f"❌ Discovery failed for {university_name}: {e}")
            return AgentReport(
                university_name=university_name,
                total_urls_discovered=0,
                successful_extractions=0,
                failed_extractions=0,
                extraction_jobs=[],
                total_processing_time=time.time() - start_time,
                total_cost_estimate=0.0,
                best_extraction=None
            )

        # Phase 2: Prioritize URLs for extraction
        logger.info(f"🎯 Phase 2: Prioritizing URLs for extraction")
        prioritized_urls = self._prioritize_urls_for_extraction(
            discovered_urls,
            focus_on_admissions,
            max_extraction_attempts
        )

        logger.info(f"Selected {len(prioritized_urls)} URLs for extraction")

        # Phase 3: Parallel extraction
        logger.info(f"🧠 Phase 3: Extracting requirements from {len(prioritized_urls)} pages")
        extraction_jobs = await self._extract_from_urls(prioritized_urls, university_name)

        # Phase 4: Analysis and reporting
        processing_time = time.time() - start_time
        successful_jobs = [job for job in extraction_jobs if job.completed and job.extraction_result.success]
        failed_jobs = [job for job in extraction_jobs if not job.completed or not job.extraction_result.success]

        total_cost = sum(
            job.extraction_result.cost_estimate
            for job in extraction_jobs
            if job.extraction_result
        )

        # Find best extraction (highest confidence)
        best_job = None
        if successful_jobs:
            best_job = max(successful_jobs, key=lambda j: j.extraction_result.confidence)

        logger.info(f"✅ Agent extraction complete: {len(successful_jobs)}/{len(extraction_jobs)} successful")

        return AgentReport(
            university_name=university_name,
            total_urls_discovered=len(discovered_urls),
            successful_extractions=len(successful_jobs),
            failed_extractions=len(failed_jobs),
            extraction_jobs=extraction_jobs,
            total_processing_time=processing_time,
            total_cost_estimate=total_cost,
            best_extraction=best_job
        )

    def _prioritize_urls_for_extraction(
        self,
        discovered_urls: List[DiscoveredURL],
        focus_on_admissions: bool,
        max_attempts: int
    ) -> List[DiscoveredURL]:
        """Prioritize URLs for extraction based on relevance and confidence"""

        # Sort by priority: admissions first, then by confidence
        if focus_on_admissions:
            # Admissions pages get highest priority
            admissions_urls = [url for url in discovered_urls if url.page_type == "admissions"]
            program_urls = [url for url in discovered_urls if url.page_type == "program"]
            other_urls = [url for url in discovered_urls if url.page_type not in ["admissions", "program"]]

            # Sort each category by confidence
            admissions_urls.sort(key=lambda x: x.confidence, reverse=True)
            program_urls.sort(key=lambda x: x.confidence, reverse=True)
            other_urls.sort(key=lambda x: x.confidence, reverse=True)

            # Combine: prioritize admissions, then programs, then others
            prioritized = admissions_urls + program_urls + other_urls
        else:
            # Sort all by confidence
            prioritized = sorted(discovered_urls, key=lambda x: x.confidence, reverse=True)

        # Remove duplicates and limit to max attempts
        seen_urls = set()
        unique_prioritized = []

        for url_obj in prioritized:
            if url_obj.url not in seen_urls:
                seen_urls.add(url_obj.url)
                unique_prioritized.append(url_obj)

                if len(unique_prioritized) >= max_attempts:
                    break

        return unique_prioritized

    async def _extract_from_urls(
        self,
        prioritized_urls: List[DiscoveredURL],
        university_name: str
    ) -> List[ExtractionJob]:
        """Extract requirements from prioritized URLs with concurrency control"""

        jobs = []
        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def extract_single_url(discovered_url: DiscoveredURL) -> ExtractionJob:
            """Extract from a single URL with semaphore control"""
            async with semaphore:
                job = ExtractionJob(
                    university_name=university_name,
                    discovered_url=discovered_url,
                    program_info={
                        "institution": university_name,
                        "program_name": "Unknown",  # Could be inferred from URL/title
                        "degree": "Graduate",
                        "page_type": discovered_url.page_type
                    }
                )

                try:
                    logger.info(f"Extracting from {discovered_url.url}")

                    # Fetch the HTML content
                    html_content = await self._fetch_html_content(discovered_url.url)

                    if not html_content:
                        job.error_message = "Failed to fetch HTML content"
                        return job

                    # Perform LLM extraction
                    extraction_result = await self.llm_extractor.extract_requirements(
                        url=discovered_url.url,
                        html_content=html_content,
                        program_info=job.program_info,
                        use_fallback=True
                    )

                    job.extraction_result = extraction_result
                    job.completed = True

                    if extraction_result.success:
                        logger.info(f"✅ Extraction successful: {discovered_url.url} (confidence: {extraction_result.confidence:.2f})")
                    else:
                        logger.warning(f"❌ Extraction failed: {discovered_url.url} - {extraction_result.error_message}")

                except Exception as e:
                    logger.error(f"❌ Extraction error for {discovered_url.url}: {e}")
                    job.error_message = str(e)

                return job

        # Execute all extractions concurrently
        tasks = [extract_single_url(url) for url in prioritized_urls]
        jobs = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle any exceptions in results
        valid_jobs = []
        for job in jobs:
            if isinstance(job, Exception):
                logger.error(f"Task failed with exception: {job}")
            else:
                valid_jobs.append(job)

        return valid_jobs

    async def _fetch_html_content(self, url: str) -> Optional[str]:
        """Fetch HTML content for a URL (reuse discovery engine's session)"""

        try:
            # Use discovery engine's session if available
            if hasattr(self.discovery_engine, 'session') and self.discovery_engine.session:
                async with self.discovery_engine.session.get(url) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        logger.warning(f"HTTP {response.status} for {url}")
                        return None
            else:
                logger.error("No session available for fetching content")
                return None

        except Exception as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None

    def print_agent_report(self, report: AgentReport) -> None:
        """Print comprehensive agent extraction report"""

        print(f"\n🤖 AGENT EXTRACTION REPORT: {report.university_name}")
        print("=" * 60)

        print(f"\n📊 SUMMARY:")
        print(f"  URLs Discovered: {report.total_urls_discovered}")
        print(f"  Successful Extractions: {report.successful_extractions}")
        print(f"  Failed Extractions: {report.failed_extractions}")
        print(f"  Success Rate: {(report.successful_extractions / len(report.extraction_jobs) * 100):.1f}%" if report.extraction_jobs else "0%")
        print(f"  Processing Time: {report.total_processing_time:.1f}s")
        print(f"  Estimated Cost: ${report.total_cost_estimate:.4f}")

        if report.best_extraction:
            print(f"\n🏆 BEST EXTRACTION:")
            best = report.best_extraction
            print(f"  URL: {best.discovered_url.url}")
            print(f"  Page Type: {best.discovered_url.page_type}")
            print(f"  Method: {best.extraction_result.method.value}")
            print(f"  Provider: {best.extraction_result.provider}")
            print(f"  Confidence: {best.extraction_result.confidence:.2f}")

            if best.extraction_result.extracted_data:
                data = best.extraction_result.extracted_data
                print(f"\n  📋 Extracted Requirements:")

                # Show test requirements
                tests = data.get("tests", {})
                if tests:
                    print(f"    Tests:")
                    if tests.get("toefl_min"):
                        print(f"      TOEFL: {tests['toefl_min']}")
                    if tests.get("ielts_min"):
                        print(f"      IELTS: {tests['ielts_min']}")
                    if tests.get("gre_status"):
                        print(f"      GRE: {tests['gre_status']}")
                    if tests.get("gmat_status"):
                        print(f"      GMAT: {tests['gmat_status']}")

                # Show application components
                components = data.get("components", {})
                if components:
                    print(f"    Components:")
                    if components.get("rec_min"):
                        print(f"      Recommendations: {components['rec_min']}")
                    if components.get("fee_amount"):
                        print(f"      Application Fee: ${components['fee_amount']}")
                    if components.get("gpa_min"):
                        print(f"      GPA Minimum: {components['gpa_min']}")

                # Show deadlines
                deadlines = data.get("deadlines", [])
                if deadlines:
                    print(f"    Deadlines:")
                    for deadline in deadlines:
                        print(f"      {deadline.get('type', 'Unknown')}: {deadline.get('date', 'TBD')}")

        print(f"\n📋 ALL EXTRACTION ATTEMPTS:")
        for i, job in enumerate(report.extraction_jobs, 1):
            status = "✅" if job.completed and job.extraction_result.success else "❌"
            confidence = f"{job.extraction_result.confidence:.2f}" if job.extraction_result else "N/A"
            method = job.extraction_result.method.value if job.extraction_result else "N/A"

            print(f"  {i:2d}. {status} [{job.discovered_url.page_type}] {job.discovered_url.url}")
            print(f"      Confidence: {confidence} | Method: {method}")

            if job.error_message:
                print(f"      Error: {job.error_message}")
            elif job.extraction_result and not job.extraction_result.success:
                print(f"      Failed: {job.extraction_result.error_message}")