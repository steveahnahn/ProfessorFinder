"""Playwright browser context factory and utilities."""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from ..config import (
    PAGE_LOAD_TIMEOUT,
    PLAYWRIGHT_HEADLESS,
    USER_AGENT,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def browser_context(
    headless: bool = PLAYWRIGHT_HEADLESS,
    user_agent: str = USER_AGENT,
    viewport_width: int = 1280,
    viewport_height: int = 720,
) -> AsyncGenerator[BrowserContext, None]:
    """Create a browser context with standard settings."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        try:
            context = await browser.new_context(
                user_agent=user_agent,
                viewport={"width": viewport_width, "height": viewport_height},
                # Disable images for faster loading
                permissions=[],
                # Block unnecessary resources
                extra_http_headers={
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.5",
                    "Accept-Encoding": "gzip, deflate",
                    "DNT": "1",
                    "Connection": "keep-alive",
                    "Upgrade-Insecure-Requests": "1",
                },
            )
            yield context
        finally:
            await browser.close()


@asynccontextmanager
async def new_page(
    context: BrowserContext,
    timeout: int = PAGE_LOAD_TIMEOUT,
) -> AsyncGenerator[Page, None]:
    """Create a new page with standard timeouts."""
    page = await context.new_page()
    page.set_default_timeout(timeout)
    try:
        yield page
    finally:
        await page.close()


async def navigate_with_retry(
    page: Page,
    url: str,
    max_retries: int = 3,
    wait_until: str = "domcontentloaded",
) -> bool:
    """Navigate to URL with retry logic."""
    for attempt in range(max_retries):
        try:
            await page.goto(url, wait_until=wait_until)
            return True
        except Exception as e:
            logger.warning(f"Navigation attempt {attempt + 1} failed for {url}: {e}")
            if attempt < max_retries - 1:
                await asyncio.sleep(2**attempt)  # Exponential backoff
            else:
                logger.error(f"Failed to navigate to {url} after {max_retries} attempts")
                return False
    return False


async def wait_for_stable_dom(page: Page, timeout: int = 5000) -> None:
    """Wait for DOM to stabilize (no mutations for 1 second)."""
    try:
        await page.wait_for_function(
            """
            () => {
                return new Promise(resolve => {
                    let timeoutId;
                    const observer = new MutationObserver(() => {
                        clearTimeout(timeoutId);
                        timeoutId = setTimeout(() => {
                            observer.disconnect();
                            resolve(true);
                        }, 1000);
                    });
                    observer.observe(document.body, {
                        childList: true,
                        subtree: true,
                        attributes: true
                    });
                    // Initial timeout in case no mutations occur
                    timeoutId = setTimeout(() => {
                        observer.disconnect();
                        resolve(true);
                    }, 1000);
                });
            }
            """,
            timeout=timeout,
        )
    except Exception as e:
        logger.debug(f"DOM stabilization wait timed out: {e}")


async def block_resources(page: Page, resource_types: list[str] = None) -> None:
    """Block unnecessary resource types for faster loading."""
    if resource_types is None:
        resource_types = ["image", "media", "font", "stylesheet"]

    await page.route(
        "**/*",
        lambda route: (
            route.abort() if route.request.resource_type in resource_types else route.continue_()
        ),
    )


async def handle_cookie_banner(page: Page) -> bool:
    """Attempt to dismiss common cookie banners."""
    cookie_selectors = [
        'button:has-text("Accept")',
        'button:has-text("Accept All")',
        'button:has-text("OK")',
        'button:has-text("Agree")',
        'button:has-text("Close")',
        '[id*="cookie"] button',
        '[class*="cookie"] button',
        '[data-testid*="cookie"] button',
    ]

    for selector in cookie_selectors:
        try:
            element = await page.query_selector(selector)
            if element and await element.is_visible():
                await element.click()
                logger.debug(f"Clicked cookie banner: {selector}")
                await asyncio.sleep(0.5)  # Brief pause
                return True
        except Exception:
            continue

    return False
