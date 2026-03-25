#!/usr/bin/env python3
"""
Test Agent-Based Intelligent Extractor
Full end-to-end test of discovery + multi-LLM extraction
"""

import asyncio
import logging
from agent_extractor import AgentExtractor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def test_agent_extraction():
    """Test complete agent extraction process"""

    print("🤖 TESTING AGENT-BASED INTELLIGENT EXTRACTOR")
    print("=" * 60)

    async with AgentExtractor(max_concurrent_extractions=2) as agent:

        # Test Stanford extraction
        print("\n🎯 Testing Stanford University extraction...")

        try:
            report = await agent.extract_university_requirements(
                university_name="Stanford University",
                max_discovery_urls=15,
                max_extraction_attempts=5,
                focus_on_admissions=True
            )

            # Print comprehensive report
            agent.print_agent_report(report)

            # Additional analysis
            print(f"\n🔍 DETAILED ANALYSIS:")

            successful_jobs = [job for job in report.extraction_jobs if job.completed and job.extraction_result.success]

            if successful_jobs:
                print(f"  🎯 Successfully extracted from {len(successful_jobs)} pages")

                # Analyze extraction methods used
                methods_used = {}
                providers_used = {}

                for job in successful_jobs:
                    method = job.extraction_result.method.value
                    provider = job.extraction_result.provider

                    methods_used[method] = methods_used.get(method, 0) + 1
                    providers_used[provider] = providers_used.get(provider, 0) + 1

                print(f"  📊 Extraction Methods:")
                for method, count in methods_used.items():
                    print(f"    {method}: {count} times")

                print(f"  🔧 LLM Providers Used:")
                for provider, count in providers_used.items():
                    print(f"    {provider}: {count} times")

                # Show unique requirements found
                all_requirements = {}
                for job in successful_jobs:
                    if job.extraction_result.extracted_data:
                        data = job.extraction_result.extracted_data

                        # Collect test requirements
                        tests = data.get("tests", {})
                        for test_name, value in tests.items():
                            if value is not None:
                                if test_name not in all_requirements:
                                    all_requirements[test_name] = set()
                                all_requirements[test_name].add(str(value))

                        # Collect component requirements
                        components = data.get("components", {})
                        for comp_name, value in components.items():
                            if value is not None:
                                if comp_name not in all_requirements:
                                    all_requirements[comp_name] = set()
                                all_requirements[comp_name].add(str(value))

                if all_requirements:
                    print(f"\n  📋 Unique Requirements Found:")
                    for req_type, values in all_requirements.items():
                        values_str = ", ".join(sorted(values))
                        print(f"    {req_type}: {values_str}")
                else:
                    print(f"  ⚠️  No structured requirements extracted")

            else:
                print(f"  ❌ No successful extractions")

                # Analyze failure reasons
                failure_reasons = {}
                for job in report.extraction_jobs:
                    if job.error_message:
                        reason = job.error_message
                    elif job.extraction_result and not job.extraction_result.success:
                        reason = job.extraction_result.error_message or "Unknown LLM error"
                    else:
                        reason = "Unknown failure"

                    failure_reasons[reason] = failure_reasons.get(reason, 0) + 1

                print(f"  🔍 Failure Analysis:")
                for reason, count in failure_reasons.items():
                    print(f"    {reason}: {count} times")

        except Exception as e:
            print(f"❌ Agent extraction failed: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_agent_extraction())