#!/usr/bin/env python3
"""
Multi-LLM Configuration System
Supports OpenAI, xAI Grok, and local models with fallback mechanisms
"""

import os
from enum import Enum
from typing import Dict, Optional, Any
from dataclasses import dataclass
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

class LLMProvider(Enum):
    """Supported LLM providers"""
    OPENAI = "openai"
    GROK = "grok"
    OLLAMA = "ollama"

@dataclass
class LLMConfig:
    """Configuration for a specific LLM provider"""
    provider: LLMProvider
    api_key: Optional[str]
    base_url: Optional[str]
    model: str
    max_tokens: int
    temperature: float
    timeout: int
    cost_per_1k_tokens: float
    enabled: bool

class MultiLLMManager:
    """Manages multiple LLM providers with fallback logic"""

    def __init__(self):
        self.configs: Dict[LLMProvider, LLMConfig] = {}
        self.primary_provider: Optional[LLMProvider] = None
        self.fallback_provider: Optional[LLMProvider] = None
        self._load_configurations()

    def _load_configurations(self):
        """Load LLM configurations from environment variables"""

        # Load environment from .env.local if exists
        env_file = Path(__file__).parent.parent.parent / ".env.local"
        if env_file.exists():
            with open(env_file) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, value = line.split("=", 1)
                        value = value.strip().strip('"').strip("'")
                        os.environ[key] = value

        # OpenAI Configuration
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.configs[LLMProvider.OPENAI] = LLMConfig(
            provider=LLMProvider.OPENAI,
            api_key=openai_key,
            base_url="https://api.openai.com/v1",
            model=os.getenv("OPENAI_MODEL", "gpt-4o"),
            max_tokens=int(os.getenv("OPENAI_MAX_TOKENS", "4000")),
            temperature=float(os.getenv("OPENAI_TEMPERATURE", "0.1")),
            timeout=int(os.getenv("OPENAI_TIMEOUT", "60")),
            cost_per_1k_tokens=0.03,  # Approximate for GPT-4
            enabled=bool(openai_key)
        )

        # xAI Grok Configuration
        grok_key = os.getenv("GROK_API_KEY", "").strip()
        self.configs[LLMProvider.GROK] = LLMConfig(
            provider=LLMProvider.GROK,
            api_key=grok_key,
            base_url=os.getenv("GROK_BASE_URL", "https://api.x.ai/v1"),
            model=os.getenv("GROK_MODEL", "grok-beta"),
            max_tokens=int(os.getenv("GROK_MAX_TOKENS", "4000")),
            temperature=float(os.getenv("GROK_TEMPERATURE", "0.1")),
            timeout=int(os.getenv("GROK_TIMEOUT", "60")),
            cost_per_1k_tokens=0.02,  # Estimate for Grok
            enabled=bool(grok_key)
        )

        # Ollama Configuration (local fallback)
        ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.configs[LLMProvider.OLLAMA] = LLMConfig(
            provider=LLMProvider.OLLAMA,
            api_key=None,  # No API key needed for local
            base_url=ollama_host,
            model=os.getenv("OLLAMA_MODEL", "llama3"),
            max_tokens=int(os.getenv("OLLAMA_MAX_TOKENS", "4000")),
            temperature=float(os.getenv("OLLAMA_TEMPERATURE", "0.1")),
            timeout=int(os.getenv("OLLAMA_TIMEOUT", "120")),
            cost_per_1k_tokens=0.0,  # Free local model
            enabled=True  # Always enabled as fallback
        )

        # Set primary and fallback providers
        primary_str = os.getenv("LLM_PRIMARY", "openai").lower()
        fallback_str = os.getenv("LLM_FALLBACK", "grok").lower()

        try:
            self.primary_provider = LLMProvider(primary_str)
        except ValueError:
            self.primary_provider = LLMProvider.OPENAI
            logger.warning(f"Invalid primary provider '{primary_str}', defaulting to OpenAI")

        try:
            self.fallback_provider = LLMProvider(fallback_str)
        except ValueError:
            self.fallback_provider = LLMProvider.GROK
            logger.warning(f"Invalid fallback provider '{fallback_str}', defaulting to Grok")

    def get_config(self, provider: LLMProvider) -> LLMConfig:
        """Get configuration for a specific provider"""
        return self.configs[provider]

    def get_enabled_providers(self) -> list[LLMProvider]:
        """Get list of enabled providers"""
        return [provider for provider, config in self.configs.items() if config.enabled]

    def get_primary_config(self) -> LLMConfig:
        """Get primary provider configuration"""
        if self.primary_provider and self.configs[self.primary_provider].enabled:
            return self.configs[self.primary_provider]

        # Fallback to first enabled provider
        enabled = self.get_enabled_providers()
        if enabled:
            return self.configs[enabled[0]]

        raise RuntimeError("No enabled LLM providers found")

    def get_fallback_config(self) -> Optional[LLMConfig]:
        """Get fallback provider configuration"""
        if self.fallback_provider and self.configs[self.fallback_provider].enabled:
            return self.configs[self.fallback_provider]

        # Try to find alternative fallback
        enabled = self.get_enabled_providers()
        for provider in enabled:
            if provider != self.primary_provider:
                return self.configs[provider]

        return None

    def validate_configuration(self) -> Dict[str, Any]:
        """Validate all LLM configurations and return status"""
        status = {
            "total_providers": len(self.configs),
            "enabled_providers": len(self.get_enabled_providers()),
            "primary_provider": self.primary_provider.value if self.primary_provider else None,
            "fallback_provider": self.fallback_provider.value if self.fallback_provider else None,
            "providers": {}
        }

        for provider, config in self.configs.items():
            provider_status = {
                "enabled": config.enabled,
                "has_api_key": bool(config.api_key) if config.api_key is not None else "not_required",
                "model": config.model,
                "base_url": config.base_url,
                "estimated_cost": f"${config.cost_per_1k_tokens}/1k tokens"
            }

            if not config.enabled:
                if provider in [LLMProvider.OPENAI, LLMProvider.GROK]:
                    provider_status["disabled_reason"] = "missing_api_key"
                else:
                    provider_status["disabled_reason"] = "not_configured"

            status["providers"][provider.value] = provider_status

        return status

# Global instance
llm_manager = MultiLLMManager()

def get_llm_manager() -> MultiLLMManager:
    """Get the global LLM manager instance"""
    return llm_manager