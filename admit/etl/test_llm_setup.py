#!/usr/bin/env python3
"""
Test Multi-LLM Setup and API Validation
Tests OpenAI, Grok, and local model access
"""

import asyncio
import json
from typing import Dict, Any
import time
import openai
import httpx
from config.llm_config import get_llm_manager, LLMProvider

async def test_openai_access(config) -> Dict[str, Any]:
    """Test OpenAI API access"""
    if not config.api_key:
        return {"status": "disabled", "reason": "no_api_key"}

    try:
        client = openai.AsyncOpenAI(api_key=config.api_key)

        start_time = time.time()
        response = await client.chat.completions.create(
            model=config.model,
            messages=[{"role": "user", "content": "Test: What is 2+2?"}],
            max_tokens=10,
            temperature=0.0
        )
        latency = time.time() - start_time

        return {
            "status": "success",
            "model": config.model,
            "response": response.choices[0].message.content.strip(),
            "latency_seconds": round(latency, 2),
            "tokens_used": response.usage.total_tokens,
            "estimated_cost": round(response.usage.total_tokens * config.cost_per_1k_tokens / 1000, 4)
        }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "error_type": type(e).__name__
        }

async def test_grok_access(config) -> Dict[str, Any]:
    """Test xAI Grok API access"""
    if not config.api_key:
        return {"status": "disabled", "reason": "no_api_key"}

    try:
        headers = {
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": config.model,
            "messages": [{"role": "user", "content": "Test: What is 2+2?"}],
            "max_tokens": 10,
            "temperature": 0.0
        }

        start_time = time.time()
        async with httpx.AsyncClient(timeout=config.timeout) as client:
            response = await client.post(
                f"{config.base_url}/chat/completions",
                headers=headers,
                json=payload
            )
        latency = time.time() - start_time

        if response.status_code == 200:
            data = response.json()
            return {
                "status": "success",
                "model": config.model,
                "response": data["choices"][0]["message"]["content"].strip(),
                "latency_seconds": round(latency, 2),
                "tokens_used": data.get("usage", {}).get("total_tokens", 0),
                "estimated_cost": round(data.get("usage", {}).get("total_tokens", 0) * config.cost_per_1k_tokens / 1000, 4)
            }
        else:
            return {
                "status": "error",
                "http_status": response.status_code,
                "error": response.text
            }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "error_type": type(e).__name__
        }

async def test_ollama_access(config) -> Dict[str, Any]:
    """Test Ollama local model access"""
    try:
        # Check if Ollama is running
        async with httpx.AsyncClient(timeout=5) as client:
            health_response = await client.get(f"{config.base_url}/api/tags")

        if health_response.status_code != 200:
            return {
                "status": "error",
                "error": "Ollama server not accessible",
                "base_url": config.base_url
            }

        # Test model generation
        payload = {
            "model": config.model,
            "prompt": "Test: What is 2+2?",
            "stream": False,
            "options": {
                "temperature": config.temperature,
                "num_predict": 10
            }
        }

        start_time = time.time()
        async with httpx.AsyncClient(timeout=config.timeout) as client:
            response = await client.post(
                f"{config.base_url}/api/generate",
                json=payload
            )
        latency = time.time() - start_time

        if response.status_code == 200:
            data = response.json()
            return {
                "status": "success",
                "model": config.model,
                "response": data.get("response", "").strip(),
                "latency_seconds": round(latency, 2),
                "tokens_used": "unknown",  # Ollama doesn't always provide token counts
                "estimated_cost": 0.0  # Free local model
            }
        else:
            return {
                "status": "error",
                "http_status": response.status_code,
                "error": response.text
            }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "error_type": type(e).__name__
        }

async def test_extraction_capability(config, provider: LLMProvider) -> Dict[str, Any]:
    """Test extraction capability with a realistic admissions prompt"""

    test_content = """
    <div class="admissions-requirements">
        <h2>Graduate Admission Requirements</h2>
        <ul>
            <li>TOEFL minimum score: 100 (iBT)</li>
            <li>IELTS minimum score: 7.0</li>
            <li>GRE required for all applicants</li>
            <li>Three letters of recommendation</li>
            <li>Statement of Purpose</li>
            <li>Application deadline: January 15, 2025</li>
            <li>Application fee: $125</li>
        </ul>
    </div>
    """

    extraction_prompt = f"""
    Extract admissions requirements from this HTML content and return valid JSON:

    {test_content}

    Return JSON with this structure:
    {{
        "tests": {{
            "toefl_min": null,
            "ielts_min": null,
            "gre_status": null
        }},
        "components": {{
            "rec_min": null,
            "fee_amount": null
        }},
        "deadlines": []
    }}

    Only extract information explicitly stated. Use null for missing data.
    """

    try:
        if provider == LLMProvider.OPENAI:
            result = await test_openai_extraction(config, extraction_prompt)
        elif provider == LLMProvider.GROK:
            result = await test_grok_extraction(config, extraction_prompt)
        elif provider == LLMProvider.OLLAMA:
            result = await test_ollama_extraction(config, extraction_prompt)
        else:
            return {"status": "error", "error": "Unknown provider"}

        if result["status"] == "success":
            # Try to parse the extracted JSON
            try:
                extracted_data = json.loads(result["response"])

                # Validate extraction accuracy
                accuracy_score = 0
                expected = {
                    "toefl_min": 100,
                    "ielts_min": 7.0,
                    "gre_status": "required",
                    "rec_min": 3,
                    "fee_amount": 125
                }

                tests = extracted_data.get("tests", {})
                components = extracted_data.get("components", {})

                if tests.get("toefl_min") == expected["toefl_min"]:
                    accuracy_score += 20
                if tests.get("ielts_min") == expected["ielts_min"]:
                    accuracy_score += 20
                if "required" in str(tests.get("gre_status", "")).lower():
                    accuracy_score += 20
                if components.get("rec_min") == expected["rec_min"]:
                    accuracy_score += 20
                if components.get("fee_amount") == expected["fee_amount"]:
                    accuracy_score += 20

                result["extraction_test"] = {
                    "json_valid": True,
                    "accuracy_score": accuracy_score,
                    "extracted_data": extracted_data
                }

            except json.JSONDecodeError:
                result["extraction_test"] = {
                    "json_valid": False,
                    "accuracy_score": 0,
                    "raw_response": result["response"][:200]
                }

        return result

    except Exception as e:
        return {
            "status": "error",
            "error": f"Extraction test failed: {str(e)}"
        }

async def test_openai_extraction(config, prompt):
    """Test OpenAI extraction"""
    client = openai.AsyncOpenAI(api_key=config.api_key)

    response = await client.chat.completions.create(
        model=config.model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=500,
        temperature=0.0
    )

    return {
        "status": "success",
        "response": response.choices[0].message.content.strip(),
        "tokens_used": response.usage.total_tokens
    }

async def test_grok_extraction(config, prompt):
    """Test Grok extraction"""
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": config.model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 500,
        "temperature": 0.0
    }

    async with httpx.AsyncClient(timeout=config.timeout) as client:
        response = await client.post(
            f"{config.base_url}/chat/completions",
            headers=headers,
            json=payload
        )

    if response.status_code == 200:
        data = response.json()
        return {
            "status": "success",
            "response": data["choices"][0]["message"]["content"].strip(),
            "tokens_used": data.get("usage", {}).get("total_tokens", 0)
        }
    else:
        return {
            "status": "error",
            "http_status": response.status_code,
            "error": response.text
        }

async def test_ollama_extraction(config, prompt):
    """Test Ollama extraction"""
    payload = {
        "model": config.model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": config.temperature,
            "num_predict": 500
        }
    }

    async with httpx.AsyncClient(timeout=config.timeout) as client:
        response = await client.post(
            f"{config.base_url}/api/generate",
            json=payload
        )

    if response.status_code == 200:
        data = response.json()
        return {
            "status": "success",
            "response": data.get("response", "").strip(),
            "tokens_used": "unknown"
        }
    else:
        return {
            "status": "error",
            "http_status": response.status_code,
            "error": response.text
        }

async def main():
    """Run comprehensive LLM setup tests"""
    print("🧪 TESTING MULTI-LLM SETUP")
    print("=" * 50)

    manager = get_llm_manager()

    # Show configuration status
    config_status = manager.validate_configuration()
    print("\n📋 CONFIGURATION STATUS:")
    print(f"  Primary provider: {config_status['primary_provider']}")
    print(f"  Fallback provider: {config_status['fallback_provider']}")
    print(f"  Enabled providers: {config_status['enabled_providers']}/{config_status['total_providers']}")

    for provider_name, provider_status in config_status["providers"].items():
        status_emoji = "✅" if provider_status["enabled"] else "❌"
        print(f"  {status_emoji} {provider_name.upper()}:")
        print(f"    Model: {provider_status['model']}")
        print(f"    API Key: {provider_status['has_api_key']}")
        print(f"    Cost: {provider_status['estimated_cost']}")
        if not provider_status["enabled"] and "disabled_reason" in provider_status:
            print(f"    Disabled: {provider_status['disabled_reason']}")

    # Test each provider
    print(f"\n🔧 TESTING API ACCESS:")

    test_functions = {
        LLMProvider.OPENAI: test_openai_access,
        LLMProvider.GROK: test_grok_access,
        LLMProvider.OLLAMA: test_ollama_access
    }

    for provider, test_func in test_functions.items():
        config = manager.get_config(provider)
        print(f"\n  🎯 Testing {provider.value.upper()}...")

        # Basic API test
        result = await test_func(config)

        if result["status"] == "success":
            print(f"    ✅ API Access: Working")
            print(f"    Response: {result['response']}")
            print(f"    Latency: {result['latency_seconds']}s")
            print(f"    Cost: ${result['estimated_cost']}")

            # Test extraction capability
            print(f"    🧠 Testing extraction capability...")
            extraction_result = await test_extraction_capability(config, provider)

            if extraction_result["status"] == "success" and "extraction_test" in extraction_result:
                test_data = extraction_result["extraction_test"]
                print(f"    ✅ Extraction: {test_data['accuracy_score']}% accuracy")
                if test_data["json_valid"]:
                    print(f"    📊 JSON valid, structured output working")
                else:
                    print(f"    ⚠️  JSON invalid, needs prompt tuning")
            else:
                print(f"    ❌ Extraction failed: {extraction_result.get('error', 'Unknown error')}")

        elif result["status"] == "disabled":
            print(f"    ⚠️  Disabled: {result['reason']}")
        else:
            print(f"    ❌ Error: {result['error']}")

    # Summary and recommendations
    print(f"\n📊 SUMMARY & RECOMMENDATIONS:")

    enabled_providers = manager.get_enabled_providers()
    if len(enabled_providers) == 0:
        print("  🚨 CRITICAL: No LLM providers enabled!")
        print("  Action: Add API keys to .env.local")
    elif len(enabled_providers) == 1:
        print(f"  ⚠️  Only {enabled_providers[0].value} enabled - no fallback")
        print("  Action: Enable additional provider for redundancy")
    else:
        print(f"  ✅ {len(enabled_providers)} providers enabled - good redundancy")
        print(f"  Primary: {manager.primary_provider.value}")
        print(f"  Fallback: {manager.fallback_provider.value}")

    print(f"\n🎯 NEXT STEPS:")
    print("  1. Fix any failed provider connections")
    print("  2. Run extraction test on real Stanford page")
    print("  3. Implement agent-based extractor with fallback logic")

if __name__ == "__main__":
    asyncio.run(main())