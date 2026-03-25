"""Utilities for expanding collapsible content on web pages."""

import asyncio
import logging
from typing import List, Optional, Set

from playwright.async_api import Page

from ..config import EXPANDABLE_SELECTORS, EXPANDABLE_TEXT_PATTERNS, EXPAND_TIMEOUT

logger = logging.getLogger(__name__)


async def expand_all_collapsible_content(page: Page) -> int:
    """
    Expand all collapsible/accordion content on the page.
    Returns the number of elements expanded.
    """
    expanded_count = 0

    # Expand by selectors
    expanded_count += await _expand_by_selectors(page)

    # Expand by text patterns
    expanded_count += await _expand_by_text_patterns(page)

    # Wait for any dynamic content to load after expansions
    if expanded_count > 0:
        await asyncio.sleep(1)
        await _wait_for_content_stability(page)

    logger.debug(f"Expanded {expanded_count} collapsible elements")
    return expanded_count


async def _expand_by_selectors(page: Page) -> int:
    """Expand elements matching known expandable selectors."""
    expanded_count = 0

    for selector in EXPANDABLE_SELECTORS:
        try:
            elements = await page.query_selector_all(selector)
            for element in elements:
                if await _is_expandable_element(element):
                    try:
                        await element.click(timeout=EXPAND_TIMEOUT)
                        expanded_count += 1
                        await asyncio.sleep(0.2)  # Brief pause between clicks
                    except Exception as e:
                        logger.debug(f"Failed to click expandable element {selector}: {e}")
        except Exception as e:
            logger.debug(f"Error processing selector {selector}: {e}")

    return expanded_count


async def _expand_by_text_patterns(page: Page) -> int:
    """Expand elements containing expandable text patterns."""
    expanded_count = 0

    # Look for buttons, links, or divs with expandable text
    selectors_to_try = [
        "button",
        "a",
        "div[role='button']",
        "[tabindex='0']",
        "[onclick]",
        ".btn",
        ".button",
    ]

    for base_selector in selectors_to_try:
        try:
            elements = await page.query_selector_all(base_selector)
            for element in elements:
                text_content = await element.text_content()
                if text_content and _matches_expandable_pattern(text_content.lower()):
                    try:
                        if await element.is_visible():
                            await element.click(timeout=EXPAND_TIMEOUT)
                            expanded_count += 1
                            await asyncio.sleep(0.2)
                    except Exception as e:
                        logger.debug(f"Failed to click text-based expandable: {e}")
        except Exception as e:
            logger.debug(f"Error processing text selector {base_selector}: {e}")

    return expanded_count


async def _is_expandable_element(element) -> bool:
    """Check if an element appears to be expandable."""
    try:
        # Check if element is visible and clickable
        if not await element.is_visible():
            return False

        # Check for expand/collapse indicators
        aria_expanded = await element.get_attribute("aria-expanded")
        if aria_expanded == "false":
            return True

        # Check for data attributes
        data_toggle = await element.get_attribute("data-toggle")
        if data_toggle in ["collapse", "accordion"]:
            return True

        # Check for CSS classes
        class_name = await element.get_attribute("class") or ""
        expandable_classes = ["accordion", "collaps", "toggle", "expand"]
        if any(cls in class_name.lower() for cls in expandable_classes):
            return True

        # Check text content
        text = await element.text_content() or ""
        if _matches_expandable_pattern(text.lower()):
            return True

        return False

    except Exception:
        return False


def _matches_expandable_pattern(text: str) -> bool:
    """Check if text matches known expandable patterns."""
    text = text.strip().lower()

    # Direct pattern matches
    for pattern in EXPANDABLE_TEXT_PATTERNS:
        if pattern in text:
            return True

    # Common expand/show more patterns
    expand_words = ["show", "view", "expand", "more", "details", "read"]
    action_words = ["more", "all", "details", "full", "complete"]

    words = text.split()
    if len(words) <= 5:  # Only check short text snippets
        text_words = set(words)
        if any(expand in text_words for expand in expand_words) and any(
            action in text_words for action in action_words
        ):
            return True

    return False


async def _wait_for_content_stability(page: Page, timeout: int = 3000) -> None:
    """Wait for page content to stabilize after expansions."""
    try:
        await page.wait_for_function(
            """
            () => {
                return new Promise(resolve => {
                    let lastHeight = document.body.scrollHeight;
                    let stableCount = 0;

                    const checkStability = () => {
                        const currentHeight = document.body.scrollHeight;
                        if (currentHeight === lastHeight) {
                            stableCount++;
                            if (stableCount >= 3) {  // Stable for 3 checks (300ms)
                                resolve(true);
                                return;
                            }
                        } else {
                            stableCount = 0;
                            lastHeight = currentHeight;
                        }
                        setTimeout(checkStability, 100);
                    };

                    checkStability();

                    // Timeout after specified time
                    setTimeout(() => resolve(true), arguments[0]);
                });
            }
            """,
            arg=timeout,
            timeout=timeout + 1000,
        )
    except Exception as e:
        logger.debug(f"Content stability wait timed out: {e}")


async def expand_specific_sections(page: Page, section_keywords: List[str]) -> int:
    """
    Expand sections containing specific keywords.
    Useful for targeting admissions-related accordions.
    """
    expanded_count = 0

    # Look for headings or labels containing keywords
    heading_selectors = ["h1", "h2", "h3", "h4", "h5", "h6", "label", ".heading", ".title"]

    for selector in heading_selectors:
        try:
            headings = await page.query_selector_all(selector)
            for heading in headings:
                text = await heading.text_content() or ""

                # Check if heading contains any of our keywords
                if any(keyword.lower() in text.lower() for keyword in section_keywords):
                    # Look for expandable element near this heading
                    expandable = await _find_nearby_expandable(page, heading)
                    if expandable:
                        try:
                            await expandable.click(timeout=EXPAND_TIMEOUT)
                            expanded_count += 1
                            await asyncio.sleep(0.3)
                        except Exception as e:
                            logger.debug(f"Failed to expand section near '{text}': {e}")

        except Exception as e:
            logger.debug(f"Error processing headings with selector {selector}: {e}")

    return expanded_count


async def _find_nearby_expandable(page, reference_element) -> Optional[any]:
    """Find an expandable element near a reference element."""
    try:
        # Check parent elements
        parent = reference_element
        for _ in range(3):  # Check up to 3 levels up
            parent = await parent.evaluate("el => el.parentElement")
            if not parent:
                break

            # Check if parent itself is expandable
            for selector in EXPANDABLE_SELECTORS:
                try:
                    if await parent.evaluate(f"el => el.matches('{selector}')"):
                        return parent
                except:
                    continue

        # Check sibling elements
        siblings = await reference_element.evaluate("""
            el => {
                const siblings = [];
                let sibling = el.nextElementSibling;
                let count = 0;
                while (sibling && count < 5) {
                    siblings.push(sibling);
                    sibling = sibling.nextElementSibling;
                    count++;
                }
                return siblings;
            }
        """)

        if siblings:
            for sibling in siblings:
                for selector in EXPANDABLE_SELECTORS:
                    try:
                        if await sibling.evaluate(f"el => el.matches('{selector}')"):
                            return sibling
                    except:
                        continue

        return None

    except Exception:
        return None
