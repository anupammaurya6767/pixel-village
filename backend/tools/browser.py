from playwright.async_api import async_playwright
from typing import Optional
import re


async def scrape_url(
    url: str,
    wait_for_selector: Optional[str] = None,
    extract_text: bool = True,
    timeout_ms: int = 15000,
) -> dict:
    """
    Visit a URL with a headless Chromium browser and return page content.
    Handles JavaScript-rendered pages.
    """

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-setuid-sandbox']
        )

        context = await browser.new_context(
            viewport={'width': 1280, 'height': 800},
            user_agent='Mozilla/5.0 (compatible; PixelVillageBot/1.0)'
        )

        page = await context.new_page()

        try:
            # Navigate to page
            await page.goto(url, timeout=timeout_ms, wait_until='domcontentloaded')

            # Optional wait for element (useful for dynamic sites)
            if wait_for_selector:
                await page.wait_for_selector(wait_for_selector, timeout=timeout_ms)

            # Get title
            title = await page.title()

            # Extract content
            if extract_text:
                content = await page.evaluate("""() => {
                    const elements = document.querySelectorAll('script, style, nav, footer, noscript');
                    elements.forEach(el => el.remove());
                    return document.body ? document.body.innerText : '';
                }""")

                # Clean text
                content = re.sub(r'\n{3,}', '\n\n', content).strip()
                content = content[:8000]  # limit for LLM context

            else:
                content = (await page.content())[:8000]

            return {
                'url': url,
                'title': title,
                'content': content,
                'success': True
            }

        except Exception as e:
            return {
                'url': url,
                'title': '',
                'content': '',
                'success': False,
                'error': str(e)
            }

        finally:
            await browser.close()


import subprocess

def _get_identity_token(audience: str) -> str:
    """Get GCE identity token for authenticated Cloud Run access."""
    try:
        result = subprocess.run(
            ["gcloud", "auth", "print-identity-token",
             f"--audiences={audience}"],
            capture_output=True, text=True, timeout=10
        )
        return result.stdout.strip()
    except Exception:
        return ""


def scrape_url_authenticated(url: str, **kwargs) -> dict:
    """scrape_url but auto-adds identity token for *.run.app URLs."""
    if ".run.app" in url:
        token = _get_identity_token(url.split("?")[0].rstrip("/"))
        if token:
            # inject auth header via playwright
            kwargs["extra_headers"] = {"Authorization": f"Bearer {token}"}
    return scrape_url(url, **kwargs)
