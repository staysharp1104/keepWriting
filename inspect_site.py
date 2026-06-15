# -*- coding: utf-8 -*-
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    
    # === 书籍详情页 ===
    print("=" * 60)
    print("书籍详情页")
    print("=" * 60)
    page.goto("https://fanqienovel.com/page/7635966607537212440", wait_until="networkidle")
    page.wait_for_timeout(3000)
    
    # 检查第一个章节项的HTML
    chapter_html = page.evaluate("""
    () => {
        const items = document.querySelectorAll('.chapter-item');
        if (items.length > 0) {
            // 查看第一个chapter-item的完整外HTML
            const first = items[0];
            const html = first.outerHTML;
            // 获取所有属性
            const attrs = {};
            for (const attr of first.attributes) {
                attrs[attr.name] = attr.value;
            }
            return {html: html.substring(0, 500), attrs: attrs, tag: first.tagName};
        }
        return 'No items';
    }
    """)
    print("First chapter-item:")
    print(f"  Tag: {chapter_html.get('tag')}")
    print(f"  Attributes: {chapter_html.get('attrs')}")
    print(f"  HTML: {chapter_html.get('html')}")
    
    # 查看页面中所有a标签的链接方式
    links_info = page.evaluate("""
    () => {
        const links = document.querySelectorAll('.chapter-item');
        const result = [];
        for (const link of links) {
            const attrs = {};
            for (const attr of link.attributes) {
                attrs[attr.name] = attr.value;
            }
            // 检查是否有onclick
            const onClick = link.getAttribute('onclick');
            result.push({
                attrs: attrs,
                text: link.innerText.trim().substring(0, 30),
                onclick: onClick ? onClick.substring(0, 100) : null
            });
            if (result.length >= 3) break;
        }
        return result;
    }
    """)
    print("\nFirst 3 chapter items attributes:")
    for item in links_info:
        print(f"  [{item['text']}]")
        print(f"    attrs: {item['attrs']}")
        if item.get('onclick'):
            print(f"    onclick: {item['onclick']}")
    
    # 获取作者信息
    author_info = page.evaluate("""
    () => {
        // 查找作者信息
        const all = document.querySelectorAll('*');
        const results = [];
        for (const el of all) {
            const text = (el.innerText || '').trim();
            if (text.includes('作者') && text.length < 30) {
                results.push({tag: el.tagName, class: el.className || '', text: text});
            }
        }
        // 也查找author-page链接
        const authorLinks = document.querySelectorAll('a[href*=\"author\"]');
        const authLinks = Array.from(authorLinks).map(a => ({
            href: a.href,
            text: a.innerText.trim()
        }));
        return {authorText: results.slice(0, 5), authorLinks: authLinks};
    }
    """)
    print("\nAuthor info:")
    print(f"  Author texts: {author_info.get('authorText')}")
    print(f"  Author links: {author_info.get('authorLinks')}")
    
    # === 检查阅读页（先尝试通过首次打开页获取链接）===
    # 直接用已知的reader链接测试
    print("\n" + "=" * 60)
    print("阅读页测试")
    print("=" * 60)
    page.goto("https://fanqienovel.com/reader/7636349074341380670", wait_until="networkidle")
    page.wait_for_timeout(3000)
    
    reader_info = page.evaluate("""
    () => {
        // 获取章节标题
        const title = document.title;
        
        // 查找正文
        const allDivs = document.querySelectorAll('div');
        let maxLen = 0;
        let maxDiv = null;
        for (const div of allDivs) {
            const text = (div.innerText || '').trim();
            const cls = div.className || '';
            const clsStr = typeof cls === 'string' ? cls : '';
            if (text.length > maxLen && text.length < 50000) {
                maxLen = text.length;
                maxDiv = {class: clsStr.substring(0, 80), textLen: text.length, text: text.substring(0, 150)};
            }
        }
        
        // 查找所有直接包含大量文本的div
        const textDivs = [];
        for (const div of allDivs) {
            const text = (div.innerText || '').trim();
            const cls = div.className || '';
            const clsStr = typeof cls === 'string' ? cls : '';
            if (text.length > 500 && text.length < 50000) {
                textDivs.push({class: clsStr.substring(0, 60), textLen: text.length});
            }
        }
        textDivs.sort((a, b) => b.textLen - a.textLen);
        
        return {
            title: title,
            maxContent: maxDiv,
            textDivs: textDivs.slice(0, 5)
        };
    }
    """)
    print("Reader page:")
    print(f"  Title: {reader_info.get('title')}")
    print(f"  Max content: {reader_info.get('maxContent')}")
    print(f"  Text divs: {reader_info.get('textDivs')}")
    
    browser.close()
