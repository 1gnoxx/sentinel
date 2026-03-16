from playwright.async_api import async_playwright, Browser, Page
import re
import httpx
import urllib.parse

# Global state for the persistent browser session and DOM mapping
DOM_MAPPING: dict = {}
_browser: Browser | None = None
_page: Page | None = None


async def web_search(query: str) -> str:
    """Searches the web using DuckDuckGo's HTML interface and returns
    cleaned text results. This is reliable and doesn't require Playwright."""
    try:
        search_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        async with httpx.AsyncClient(follow_redirects=True, timeout=15.0) as client:
            resp = await client.get(search_url, headers=headers)
            resp.raise_for_status()
            html = resp.text

        # Extract result snippets from the HTML
        results = []
        # DuckDuckGo HTML results are in <a class="result__a"> and <a class="result__snippet">
        import re as _re

        # Extract titles and URLs
        titles = _re.findall(r'class="result__a"[^>]*>(.*?)</a>', html, _re.DOTALL)
        snippets = _re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, _re.DOTALL)
        urls = _re.findall(r'class="result__url"[^>]*>(.*?)</a>', html, _re.DOTALL)

        for i in range(min(len(titles), 8)):
            title = _re.sub(r'<[^>]+>', '', titles[i]).strip()
            snippet = _re.sub(r'<[^>]+>', '', snippets[i]).strip() if i < len(snippets) else ""
            url = urls[i].strip() if i < len(urls) else ""
            url = _re.sub(r'<[^>]+>', '', url).strip()
            results.append(f"{i+1}. {title}\n   {url}\n   {snippet}")

        if results:
            return f"Search results for '{query}':\n\n" + "\n\n".join(results)
        else:
            # Fallback: return raw text from the page
            raw_text = _re.sub(r'<[^>]+>', ' ', html)
            raw_text = _re.sub(r'\s+', ' ', raw_text).strip()
            return f"Search results for '{query}':\n\n{raw_text[:3000]}"

    except Exception as e:
        return f"ERROR: Web search failed for '{query}': {str(e)}"




async def _get_page() -> Page:
    """Returns the persistent browser page, launching one if needed."""
    global _browser, _page
    if _browser is None or not _browser.is_connected():
        pw = await async_playwright().start()
        _browser = await pw.chromium.launch(headless=True)
        _page = await _browser.new_page()
    if _page is None or _page.is_closed():
        _page = await _browser.new_page()
    return _page


async def analyze_page(page: Page) -> str:
    """Injects JS to find all interactive elements, assigns IDs, and returns
    a simplified string map for the LLM along with updating DOM_MAPPING."""
    global DOM_MAPPING

    js_script = """
    () => {
        const selectors = [];
        const elements = document.querySelectorAll('a, button, input, select, textarea');
        let id = 0;
        for (const el of elements) {
            // Skip hidden elements
            if (el.offsetParent === null && el.type !== 'hidden') continue;

            const tag = el.tagName.toLowerCase();
            let label = '';

            if (tag === 'a') {
                label = (el.innerText || el.getAttribute('aria-label') || el.href || '').trim().substring(0, 80);
                if (!label) continue;
            } else if (tag === 'button') {
                label = (el.innerText || el.getAttribute('aria-label') || el.value || '').trim().substring(0, 80);
                if (!label) continue;
            } else if (tag === 'input') {
                const inputType = el.type || 'text';
                label = el.getAttribute('placeholder') || el.getAttribute('aria-label') || el.name || inputType;
                label = `type=${inputType}, ${label}`;
            } else if (tag === 'select') {
                label = el.getAttribute('aria-label') || el.name || 'dropdown';
            } else if (tag === 'textarea') {
                label = el.getAttribute('placeholder') || el.getAttribute('aria-label') || el.name || 'textarea';
            }

            // Build a unique CSS selector for this element
            let cssSelector = '';
            if (el.id) {
                cssSelector = '#' + CSS.escape(el.id);
            } else {
                // Build nth-of-type selector
                const parent = el.parentElement;
                if (parent) {
                    const siblings = Array.from(parent.querySelectorAll(':scope > ' + tag));
                    const idx = siblings.indexOf(el) + 1;
                    // Build a path from parent
                    let parentSel = '';
                    if (parent.id) {
                        parentSel = '#' + CSS.escape(parent.id);
                    } else {
                        parentSel = tag;
                    }
                    cssSelector = parentSel + ' > ' + tag + ':nth-of-type(' + idx + ')';
                } else {
                    cssSelector = tag;
                }
            }

            selectors.push({
                id: id,
                tag: tag,
                label: label,
                selector: cssSelector
            });
            id++;
        }
        return selectors;
    }
    """

    elements = await page.evaluate(js_script)

    # Build the DOM_MAPPING and the simplified text map
    DOM_MAPPING = {}
    lines = []
    for el in elements:
        eid = el["id"]
        tag = el["tag"].capitalize()
        label = el["label"]
        selector = el["selector"]
        DOM_MAPPING[eid] = selector
        lines.append(f"[{eid}] {tag}: \"{label}\"")

    # Also grab a text snapshot of the page for context
    body_text = await page.locator("body").inner_text()
    body_text = re.sub(r'\n{3,}', '\n', body_text)
    body_text = re.sub(r'[ \t]{2,}', ' ', body_text)
    body_text = body_text.strip()

    # Truncate body text
    if len(body_text) > 2000:
        body_text = body_text[:2000] + "\n... [Page text truncated]"  # type: ignore

    interactive_map = "\n".join(lines) if lines else "(No interactive elements found)"

    return f"--- Page Text ---\n{body_text}\n\n--- Interactive Elements ---\n{interactive_map}"


async def maps(url: str) -> str:
    """Navigates to a URL, analyzes the page, and returns a simplified map
    of the page text and interactive elements for the LLM."""
    try:
        page = await _get_page()
        await page.goto(url, wait_until="networkidle", timeout=20000)
        return await analyze_page(page)
    except Exception as e:
        return f"ERROR: Failed to navigate to {url}: {str(e)}"


async def click_element(element_id: int) -> str:
    """Clicks an interactive element by its ID from the DOM mapping,
    waits for the page to settle, and returns a new page map."""
    global DOM_MAPPING
    try:
        if element_id not in DOM_MAPPING:
            return f"ERROR: Element ID {element_id} not found in current DOM mapping. Use 'maps' to navigate to a page first."

        selector = DOM_MAPPING[element_id]
        page = await _get_page()
        await page.click(selector, timeout=5000)

        # Wait for navigation/network activity to settle
        try:
            await page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass  # Page may not navigate, that's OK

        return await analyze_page(page)
    except Exception as e:
        return f"ERROR: Failed to click element {element_id}: {str(e)}"


async def type_text(element_id: int, text: str) -> str:
    """Types text into an input/textarea element identified by its DOM mapping ID."""
    global DOM_MAPPING
    try:
        if element_id not in DOM_MAPPING:
            return f"ERROR: Element ID {element_id} not found in current DOM mapping. Use 'maps' to navigate to a page first."

        selector = DOM_MAPPING[element_id]
        page = await _get_page()
        await page.fill(selector, text, timeout=5000)
        return f"Successfully typed '{text}' into element [{element_id}]."
    except Exception as e:
        return f"ERROR: Failed to type into element {element_id}: {str(e)}"
