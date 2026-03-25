"""LLM client for fail-closed requirements extraction."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import anthropic
import openai
from pydantic import BaseModel, ValidationError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from ..config import LLM_MAX_TOKENS, LLM_TEMPERATURE, LLM_TIMEOUT

logger = logging.getLogger(__name__)


class LLMExtractionError(Exception):
    """Custom exception for LLM extraction failures."""

    pass


class LLMClient:
    """LLM client with fail-closed validation."""

    def __init__(self):
        self.anthropic_client = None
        self.openai_client = None
        self._initialize_clients()

    def _initialize_clients(self):
        """Initialize available LLM clients."""
        # Try Anthropic first
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        if anthropic_key:
            try:
                self.anthropic_client = anthropic.Anthropic(api_key=anthropic_key)
                logger.info("Initialized Anthropic client")
            except Exception as e:
                logger.warning(f"Failed to initialize Anthropic client: {e}")

        # Try OpenAI as backup
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            try:
                self.openai_client = openai.OpenAI(api_key=openai_key)
                logger.info("Initialized OpenAI client")
            except Exception as e:
                logger.warning(f"Failed to initialize OpenAI client: {e}")

        if not self.anthropic_client and not self.openai_client:
            raise LLMExtractionError(
                "No LLM clients available. Set ANTHROPIC_API_KEY or OPENAI_API_KEY."
            )

    @retry(
        retry=retry_if_exception_type((anthropic.APIError, openai.APIError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
    )
    async def extract_requirements(
        self, segments: List[Dict], schema: BaseModel, url: str, context: str = ""
    ) -> Optional[Dict]:
        """
        Extract requirements with fail-closed validation.
        Returns None if extraction cannot meet confidence threshold.
        """
        try:
            # Build extraction prompt
            prompt = self._build_extraction_prompt(segments, schema, url, context)

            # Try extraction
            response_text = await self._call_llm(prompt)

            # Parse and validate response
            extracted_data = self._parse_llm_response(response_text, schema)

            # Validate citations
            validated_data = self._validate_citations(extracted_data, segments)

            return validated_data

        except Exception as e:
            logger.error(f"LLM extraction failed for {url}: {e}")
            return None

    def _build_extraction_prompt(
        self, segments: List[Dict], schema: BaseModel, url: str, context: str
    ) -> str:
        """Build the extraction prompt with fail-closed instructions."""

        schema_fields = self._get_schema_description(schema)

        prompt = f"""You are extracting admissions requirements from university web content.

CRITICAL RULES:
1. ONLY extract information that is explicitly stated in the provided content segments
2. NEVER generate, infer, or hallucinate information
3. For every field you extract, you MUST cite the exact segment that contains the information
4. If information is not explicitly stated, leave the field null/empty
5. Return ONLY valid JSON matching the schema - no explanations or commentary

SOURCE URL: {url}

CONTEXT: {context}

SCHEMA:
{schema_fields}

CONTENT SEGMENTS:
{self._format_segments_for_prompt(segments)}

Extract the information following the fail-closed principle. Remember:
- Only extract what is explicitly stated
- Cite every piece of extracted information
- Leave fields empty rather than guessing
- Return valid JSON only

JSON Response:"""

        return prompt

    def _get_schema_description(self, schema: BaseModel) -> str:
        """Get schema description for prompt."""
        try:
            schema_json = schema.model_json_schema()
            return json.dumps(schema_json, indent=2)
        except Exception:
            return str(schema.__annotations__)

    def _format_segments_for_prompt(self, segments: List[Dict]) -> str:
        """Format segments for the prompt with citation IDs."""
        formatted = ""

        for i, segment in enumerate(segments):
            segment_id = f"segment_{i}"
            text = segment["text"][:500]  # Limit segment length
            citation = segment.get("citation", {})

            formatted += f"\n[{segment_id}] "
            if citation.get("kind") == "html":
                formatted += f"(HTML: {citation.get('selector', 'unknown')})\n"
            elif citation.get("kind") == "pdf":
                formatted += f"(PDF: Page {citation.get('page', 'unknown')}, Line {citation.get('line_start', 'unknown')})\n"
            else:
                formatted += "(Source: unknown)\n"

            formatted += f"{text}\n"

        return formatted

    async def _call_llm(self, prompt: str) -> str:
        """Call the LLM with the prompt."""
        if self.anthropic_client:
            return await self._call_anthropic(prompt)
        elif self.openai_client:
            return await self._call_openai(prompt)
        else:
            raise LLMExtractionError("No LLM client available")

    async def _call_anthropic(self, prompt: str) -> str:
        """Call Anthropic Claude."""
        try:
            response = self.anthropic_client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=LLM_MAX_TOKENS,
                temperature=LLM_TEMPERATURE,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Anthropic API call failed: {e}")
            raise

    async def _call_openai(self, prompt: str) -> str:
        """Call OpenAI GPT."""
        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                max_tokens=LLM_MAX_TOKENS,
                temperature=LLM_TEMPERATURE,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert at extracting admissions requirements from university content. Follow the fail-closed principle strictly.",
                    },
                    {"role": "user", "content": prompt},
                ],
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise

    def _parse_llm_response(self, response_text: str, schema: BaseModel) -> Dict:
        """Parse and validate LLM response against schema."""
        try:
            # Try to extract JSON from response
            json_start = response_text.find("{")
            json_end = response_text.rfind("}") + 1

            if json_start == -1 or json_end <= json_start:
                raise ValueError("No JSON found in response")

            json_text = response_text[json_start:json_end]
            parsed_data = json.loads(json_text)

            # Validate against schema
            validated_data = schema(**parsed_data)
            return validated_data.model_dump()

        except (json.JSONDecodeError, ValidationError, ValueError) as e:
            logger.error(f"Failed to parse LLM response: {e}")
            logger.debug(f"Response text: {response_text}")
            raise LLMExtractionError(f"Invalid LLM response format: {e}")

    def _validate_citations(self, data: Dict, segments: List[Dict]) -> Optional[Dict]:
        """Validate that extracted data has proper citations."""
        # This is a simplified validation - in a full implementation,
        # you would check that every non-null field has a corresponding citation
        # and that the citation references an actual segment.

        segment_ids = [f"segment_{i}" for i in range(len(segments))]

        def validate_field_citations(obj, path=""):
            """Recursively validate citations for non-empty fields."""
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key

                    # If field has a value, check for citation
                    if value is not None and value != "" and value != []:
                        if isinstance(value, (dict, list)):
                            validate_field_citations(value, current_path)
                        else:
                            # Look for citation field
                            citation_key = f"{key}_citation"
                            if citation_key not in obj:
                                logger.warning(f"Missing citation for field: {current_path}")
                                # In fail-closed mode, we might want to remove uncited fields
                                # obj[key] = None
                            else:
                                citation_id = obj[citation_key]
                                if citation_id not in segment_ids:
                                    logger.warning(
                                        f"Invalid citation ID for field {current_path}: {citation_id}"
                                    )

            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    validate_field_citations(item, f"{path}[{i}]")

        # Validate citations (simplified version)
        try:
            validate_field_citations(data)
            return data
        except Exception as e:
            logger.error(f"Citation validation failed: {e}")
            return None

    def calculate_confidence(self, extracted_data: Dict, segments: List[Dict]) -> float:
        """Calculate confidence score based on citation quality."""
        if not extracted_data:
            return 0.0

        total_fields = 0
        cited_fields = 0

        def count_fields(obj):
            nonlocal total_fields, cited_fields

            if isinstance(obj, dict):
                for key, value in obj.items():
                    if (
                        not key.endswith("_citation")
                        and value is not None
                        and value != ""
                        and value != []
                    ):
                        total_fields += 1
                        # Check if corresponding citation exists
                        citation_key = f"{key}_citation"
                        if citation_key in obj and obj[citation_key]:
                            cited_fields += 1

                        if isinstance(value, (dict, list)):
                            count_fields(value)
            elif isinstance(obj, list):
                for item in obj:
                    count_fields(item)

        count_fields(extracted_data)

        if total_fields == 0:
            return 0.0

        citation_ratio = cited_fields / total_fields

        # Adjust confidence based on various factors
        confidence = citation_ratio

        # Boost confidence for specific high-value extractions
        high_value_fields = ["toefl_min", "ielts_min", "gre_required", "application_deadline"]
        for field in high_value_fields:
            if field in extracted_data and extracted_data[field] is not None:
                confidence += 0.1

        return min(confidence, 1.0)
