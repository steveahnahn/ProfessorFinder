#!/usr/bin/env python3
"""
Multi-LLM Intelligent Extractor
Agent-based extraction with fallback support across providers
"""

import asyncio
import json
import time
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum
import logging

import openai
import httpx
from config.llm_config import get_llm_manager, LLMProvider, LLMConfig

logger = logging.getLogger(__name__)

class ExtractionMethod(Enum):
    """Extraction method used"""
    PRIMARY_LLM = "primary_llm"
    FALLBACK_LLM = "fallback_llm"
    HYBRID = "hybrid"
    RULE_BASED = "rule_based"

@dataclass
class ExtractionResult:
    """Result from LLM extraction"""
    success: bool
    extracted_data: Optional[Dict[str, Any]]
    method: ExtractionMethod
    provider: Optional[str]
    confidence: float
    processing_time: float
    cost_estimate: float
    error_message: Optional[str]
    citations: List[Dict[str, Any]]
    raw_response: Optional[str]

class MultiLLMExtractor:
    """Multi-provider LLM extractor with intelligent fallback"""

    def __init__(self):
        self.llm_manager = get_llm_manager()
        self.extraction_cache = {}  # Simple in-memory cache

    async def extract_requirements(
        self,
        url: str,
        html_content: str,
        program_info: Dict[str, Any],
        use_fallback: bool = True
    ) -> ExtractionResult:
        """
        Extract admissions requirements using multi-LLM approach

        Args:
            url: Source URL
            html_content: Raw HTML content
            program_info: Program information for context
            use_fallback: Whether to use fallback provider on failure

        Returns:
            ExtractionResult with extracted data
        """
        start_time = time.time()

        # Try primary provider first
        try:
            primary_config = self.llm_manager.get_primary_config()
            logger.info(f"Attempting extraction with primary provider: {primary_config.provider.value}")

            result = await self._extract_with_provider(
                primary_config,
                url,
                html_content,
                program_info
            )

            if result.success:
                result.method = ExtractionMethod.PRIMARY_LLM
                return result

            logger.warning(f"Primary provider failed: {result.error_message}")

        except Exception as e:
            logger.error(f"Primary provider error: {str(e)}")

        # Try fallback provider if enabled
        if use_fallback:
            try:
                fallback_config = self.llm_manager.get_fallback_config()
                if fallback_config:
                    logger.info(f"Attempting extraction with fallback provider: {fallback_config.provider.value}")

                    result = await self._extract_with_provider(
                        fallback_config,
                        url,
                        html_content,
                        program_info
                    )

                    if result.success:
                        result.method = ExtractionMethod.FALLBACK_LLM
                        return result

                    logger.warning(f"Fallback provider failed: {result.error_message}")

            except Exception as e:
                logger.error(f"Fallback provider error: {str(e)}")

        # Fall back to rule-based extraction as last resort
        logger.info("Attempting rule-based extraction as final fallback")
        return await self._rule_based_extraction(url, html_content, program_info, time.time() - start_time)

    async def _extract_with_provider(
        self,
        config: LLMConfig,
        url: str,
        html_content: str,
        program_info: Dict[str, Any]
    ) -> ExtractionResult:
        """Extract using a specific LLM provider"""

        start_time = time.time()

        try:
            # Prepare extraction prompt
            prompt = self._create_extraction_prompt(html_content, program_info, url)

            # Call appropriate provider
            if config.provider == LLMProvider.OPENAI:
                response_data = await self._call_openai(config, prompt)
            elif config.provider == LLMProvider.GROK:
                response_data = await self._call_grok(config, prompt)
            elif config.provider == LLMProvider.OLLAMA:
                response_data = await self._call_ollama(config, prompt)
            else:
                raise ValueError(f"Unsupported provider: {config.provider}")

            processing_time = time.time() - start_time

            # Parse and validate response
            extracted_data, citations = self._parse_llm_response(response_data["content"], url)

            # Calculate confidence and cost
            confidence = self._calculate_confidence(extracted_data, html_content)
            cost = response_data.get("tokens_used", 0) * config.cost_per_1k_tokens / 1000

            return ExtractionResult(
                success=True,
                extracted_data=extracted_data,
                method=ExtractionMethod.PRIMARY_LLM,  # Will be updated by caller
                provider=config.provider.value,
                confidence=confidence,
                processing_time=processing_time,
                cost_estimate=cost,
                error_message=None,
                citations=citations,
                raw_response=response_data["content"]
            )

        except Exception as e:
            return ExtractionResult(
                success=False,
                extracted_data=None,
                method=ExtractionMethod.PRIMARY_LLM,
                provider=config.provider.value,
                confidence=0.0,
                processing_time=time.time() - start_time,
                cost_estimate=0.0,
                error_message=str(e),
                citations=[],
                raw_response=None
            )

    def _create_extraction_prompt(
        self,
        html_content: str,
        program_info: Dict[str, Any],
        url: str
    ) -> str:
        """Create optimized extraction prompt for LLM"""

        # Extract relevant segments from HTML (simplified)
        relevant_content = self._extract_relevant_segments(html_content)

        prompt = f"""
You are an expert at extracting graduate admissions requirements from university websites.

TASK: Extract structured admissions requirements from the provided content.

PROGRAM CONTEXT:
- Institution: {program_info.get('institution', 'Unknown')}
- Program: {program_info.get('program_name', 'Unknown')}
- Degree: {program_info.get('degree', 'Unknown')}
- Source URL: {url}

CONTENT TO ANALYZE:
{relevant_content[:4000]}  # Limit content to avoid token limits

EXTRACTION REQUIREMENTS:
1. Extract ONLY graduate-level requirements (ignore undergraduate)
2. Focus on test scores, application components, deadlines, and fees
3. Provide exact citations for each extracted field
4. Use null for missing or unclear information
5. Return valid JSON matching the schema below

OUTPUT SCHEMA:
{{
    "program_info": {{
        "institution": "{program_info.get('institution', '')}",
        "program_name": "{program_info.get('program_name', '')}",
        "degree": "{program_info.get('degree', '')}"
    }},
    "requirements": {{
        "tests": {{
            "toefl_min": null,
            "ielts_min": null,
            "gre_status": null,
            "gmat_status": null,
            "duolingo_min": null
        }},
        "components": {{
            "sop_required": null,
            "rec_min": null,
            "rec_max": null,
            "resume_required": null,
            "portfolio_required": null,
            "fee_amount": null,
            "gpa_min": null
        }},
        "deadlines": [
            {{
                "type": "application|priority|final",
                "date": "YYYY-MM-DD",
                "description": "brief description"
            }}
        ]
    }},
    "citations": [
        {{
            "field": "field_name",
            "text": "exact text from content",
            "confidence": "high|medium|low"
        }}
    ]
}}

CRITICAL: Return ONLY valid JSON. No explanatory text before or after.
"""

        return prompt

    def _extract_relevant_segments(self, html_content: str) -> str:
        """Extract relevant content segments from HTML (simplified version)"""

        # Simple text extraction - in production, use the existing HTML segmenter
        from bs4 import BeautifulSoup

        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # Remove script and style elements
            for script in soup(["script", "style", "nav", "footer"]):
                script.decompose()

            # Look for admission-related content
            admission_keywords = [
                'admission', 'requirement', 'application', 'toefl', 'ielts',
                'gre', 'gmat', 'deadline', 'fee', 'graduate'
            ]

            relevant_sections = []

            # Find sections with admission keywords
            for element in soup.find_all(['div', 'section', 'article', 'main']):
                text = element.get_text().lower()
                if any(keyword in text for keyword in admission_keywords):
                    relevant_sections.append(element.get_text())

            # If no specific sections found, return first part of page
            if not relevant_sections:
                return soup.get_text()[:3000]

            return ' '.join(relevant_sections)[:4000]

        except Exception as e:
            logger.warning(f"HTML parsing failed: {e}")
            return html_content[:3000]  # Fallback to raw HTML snippet

    async def _call_openai(self, config: LLMConfig, prompt: str) -> Dict[str, Any]:
        """Call OpenAI API"""
        if not config.api_key:
            raise ValueError("OpenAI API key not configured")

        client = openai.AsyncOpenAI(api_key=config.api_key)

        response = await client.chat.completions.create(
            model=config.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=config.max_tokens,
            temperature=config.temperature,
            timeout=config.timeout,
            response_format={"type": "json_object"}
        )

        return {
            "content": response.choices[0].message.content,
            "tokens_used": response.usage.total_tokens
        }

    async def _call_grok(self, config: LLMConfig, prompt: str) -> Dict[str, Any]:
        """Call xAI Grok API"""
        if not config.api_key:
            raise ValueError("Grok API key not configured")

        headers = {
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": config.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": config.max_tokens,
            "temperature": config.temperature
        }

        async with httpx.AsyncClient(timeout=config.timeout) as client:
            response = await client.post(
                f"{config.base_url}/chat/completions",
                headers=headers,
                json=payload
            )

        if response.status_code != 200:
            raise ValueError(f"Grok API error: {response.status_code} - {response.text}")

        data = response.json()
        return {
            "content": data["choices"][0]["message"]["content"],
            "tokens_used": data.get("usage", {}).get("total_tokens", 0)
        }

    async def _call_ollama(self, config: LLMConfig, prompt: str) -> Dict[str, Any]:
        """Call Ollama local API"""
        payload = {
            "model": config.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": config.temperature,
                "num_predict": config.max_tokens
            }
        }

        async with httpx.AsyncClient(timeout=config.timeout) as client:
            response = await client.post(
                f"{config.base_url}/api/generate",
                json=payload
            )

        if response.status_code != 200:
            raise ValueError(f"Ollama API error: {response.status_code} - {response.text}")

        data = response.json()
        return {
            "content": data.get("response", ""),
            "tokens_used": 0  # Ollama doesn't provide token counts
        }

    def _parse_llm_response(
        self,
        response_content: str,
        source_url: str
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Parse LLM response into structured data and citations"""

        try:
            # Parse structured JSON response
            parsed_data = json.loads(response_content)

            # Extract main requirements
            requirements = parsed_data.get("requirements", {})

            # Extract citations
            citations = parsed_data.get("citations", [])

            # Add source URL to citations
            for citation in citations:
                citation["source_url"] = source_url

            return requirements, citations

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Failed to parse LLM response as JSON: {e}")
            logger.debug(f"Raw LLM response (first 500 chars): {response_content[:500]}")

            # Fallback: try to extract basic information with regex
            return self._regex_fallback_extraction(response_content), []

    def _regex_fallback_extraction(self, content: str) -> Dict[str, Any]:
        """Fallback extraction using regex patterns"""
        import re

        extracted = {
            "tests": {},
            "components": {},
            "deadlines": []
        }

        # Simple regex patterns for common requirements
        toefl_match = re.search(r'toefl[:\s]*(\d+)', content, re.IGNORECASE)
        if toefl_match:
            extracted["tests"]["toefl_min"] = int(toefl_match.group(1))

        ielts_match = re.search(r'ielts[:\s]*(\d+\.?\d*)', content, re.IGNORECASE)
        if ielts_match:
            extracted["tests"]["ielts_min"] = float(ielts_match.group(1))

        fee_match = re.search(r'\$(\d+)', content)
        if fee_match:
            extracted["components"]["fee_amount"] = int(fee_match.group(1))

        return extracted

    def _calculate_confidence(
        self,
        extracted_data: Dict[str, Any],
        html_content: str
    ) -> float:
        """Calculate confidence score for extracted data"""

        confidence = 0.5  # Base confidence

        # Check for key fields
        tests = extracted_data.get("tests", {})
        components = extracted_data.get("components", {})

        # Bonus for test requirements
        if tests.get("toefl_min"):
            confidence += 0.1
        if tests.get("ielts_min"):
            confidence += 0.1
        if tests.get("gre_status"):
            confidence += 0.1

        # Bonus for application components
        if components.get("fee_amount"):
            confidence += 0.1
        if components.get("rec_min"):
            confidence += 0.1

        # Bonus for deadlines
        if extracted_data.get("deadlines"):
            confidence += 0.1

        # Ensure confidence stays within bounds
        return min(1.0, max(0.1, confidence))

    async def _rule_based_extraction(
        self,
        url: str,
        html_content: str,
        program_info: Dict[str, Any],
        elapsed_time: float
    ) -> ExtractionResult:
        """Rule-based extraction as final fallback"""

        try:
            # Simple rule-based extraction
            extracted_data = self._regex_fallback_extraction(html_content)

            return ExtractionResult(
                success=bool(extracted_data.get("tests") or extracted_data.get("components")),
                extracted_data=extracted_data,
                method=ExtractionMethod.RULE_BASED,
                provider="rule_based",
                confidence=0.3,  # Low confidence for rule-based
                processing_time=elapsed_time,
                cost_estimate=0.0,
                error_message=None,
                citations=[],
                raw_response=None
            )

        except Exception as e:
            return ExtractionResult(
                success=False,
                extracted_data=None,
                method=ExtractionMethod.RULE_BASED,
                provider="rule_based",
                confidence=0.0,
                processing_time=elapsed_time,
                cost_estimate=0.0,
                error_message=f"Rule-based extraction failed: {str(e)}",
                citations=[],
                raw_response=None
            )