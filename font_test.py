from playwright.sync_api import sync_playwright
import json

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto('https://fanqienovel.com/reader/7636349074341380670', wait_until='networkidle')
    page.wait_for_timeout(3000)

    result = page.evaluate("""() => {
        return JSON.stringify(performance.getEntriesByType("resource")
            .filter(r => r.name.includes("woff2") || r.name.includes("ttf"))
            .map(r => r.name));
    }""")
    print('Font URLs:', result)

    # 获取页面中PUA字符的样本
    sample = page.evaluate("""() => {
        const el = document.querySelector('.muye-reader-content');
        if (!el) return '[]';
        const text = el.textContent;
        const puaChars = [...new Set([...text].filter(c => c.charCodeAt(0) >= 0xE000 && c.charCodeAt(0) <= 0xF8FF))];
        return JSON.stringify(puaChars.slice(0, 30));
    }""")
    print('PUA chars:', sample)
    browser.close()
