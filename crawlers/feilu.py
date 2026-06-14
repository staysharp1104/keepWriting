# -*- coding: utf-8 -*-
"""
飞卢小说网爬虫
排行榜: https://b.faloo.com/Rank_{1-4}.html
详情页: https://b.faloo.com/{bookId}.html
阅读页: https://b.faloo.com/{bookId}_{chapterId}.html
"""
import re
import json
from playwright.sync_api import sync_playwright
from db import save_book, save_chapter, save_rank_book

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
BASE_URL = "https://b.faloo.com"
SOURCE = "feilu"

# ==================== 排行榜分类 ====================
FEILU_RANK_CATEGORIES = [
    ("标新榜", "/Rank_1.html"),
    ("总榜", "/Rank_2.html"),
    ("分类榜", "/Rank_3.html"),
    ("女生榜", "/Rank_4.html"),
]


def _get_chromium_path():
    import sys
    if getattr(sys, "frozen", False):
        import os
        chromium_exec = os.path.join(
            sys._MEIPASS, "chromium", "Chromium.app", "Contents", "MacOS", "Chromium"
        )
        if os.path.exists(chromium_exec):
            return chromium_exec
    return None


def _extract_book_id(url):
    match = re.search(r"b\.faloo\.com/(\d+)", url)
    return match.group(1) if match else None


def crawl_rank_list(categories=None):
    """爬取飞卢排行榜"""
    if categories is None:
        categories = FEILU_RANK_CATEGORIES

    all_books = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=_get_chromium_path())
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        for cat_label, cat_path in categories:
            url = BASE_URL + cat_path
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(5000)

                books = page.evaluate("""
                    () => {
                        const items = document.querySelectorAll('.c_de_rk_c_data');
                        const results = [];
                        items.forEach(item => {
                            const titleEl = item.querySelector('a.c_de_rk_c_d_title');
                            if (!titleEl) return;

                            const href = titleEl.getAttribute('href') || '';
                            let bookUrl;
                            if (href.startsWith('http')) {
                                bookUrl = href;
                            } else if (href.startsWith('//')) {
                                bookUrl = 'https:' + href;
                            } else {
                                bookUrl = 'https://b.faloo.com' + (href.startsWith('/') ? '' : '/') + href;
                            }

                            // 排名
                            const number1 = item.querySelector('.c_de_rk_c_d_number1');
                            const number2 = item.querySelector('.c_de_rk_c_d_number2');
                            const number3 = item.querySelector('.c_de_rk_c_d_number3');
                            const number4 = item.querySelector('.c_de_rk_c_d_number4');
                            let rank = '';
                            if (number1) rank = '1';
                            else if (number2) rank = '2';
                            else if (number3) rank = '3';
                            else if (number4) rank = number4.textContent.trim();

                            // 封面
                            const imgEl = item.querySelector('.c_de_rk_c_d_img img');
                        
                            results.push({
                                rank: rank,
                                title: titleEl.textContent.trim(),
                                author: '',
                                book_url: bookUrl,
                                book_id: bookUrl.match(/b\.faloo\.com\/(\d+)/)?.[1] || '',
                                description: imgEl ? imgEl.getAttribute('title') || '' : '',
                                status: '',
                                reader_count: '',
                            });
                        });
                                                
                        // 也抓取列表形式的排行项（第7名之后）
                        const listItems = document.querySelectorAll('.c_de_rk_c_d_list, .list-item');
                        return results.slice(0, 30);
                    }
                """)

                for book in books:
                    book["category_label"] = cat_label
                    book["source"] = SOURCE
                    save_rank_book(book)

                all_books.extend(books)
                print(f"[飞卢 OK] {cat_label}: 获取 {len(books)} 本书")

            except Exception as e:
                print(f"[飞卢 ERR] {cat_label}: {e}")
                continue

        browser.close()

    # 去重
    seen = set()
    unique_books = []
    for b in all_books:
        if b["book_id"] not in seen:
            seen.add(b["book_id"])
            unique_books.append(b)

    return unique_books


def crawl_book_chapters(book_url, chapter_limit=10):
    """爬取飞卢书籍详情页，获取前N章链接"""
    book_id = _extract_book_id(book_url)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=_get_chromium_path())
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        page.goto(book_url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        book_info = page.evaluate("""
            () => {
                const titleEl = document.querySelector('h1#novelName');
                const authorEl = document.querySelector('a[href*="k="][title]');
                const title = titleEl ? titleEl.textContent.trim() : document.title || '';
                const author = authorEl ? authorEl.getAttribute('title') : '';
                return { title, author };
            }
        """)

        chapters = page.evaluate("""
            (limit) => {
                const links = document.querySelectorAll('a');
                const results = [];
                for (const link of links) {
                    const text = link.textContent.trim();
                    const href = link.href || '';
                    if (!text || !href) continue;
                    // 匹配 {bookId}_{chapterId}.html 格式
                    const match = href.match(/\/\d+_(\d+)\.html/);
                    if (match && (text.includes('\u7b2c') || text.includes('\u7ae0'))) {
                        const url = href.startsWith('http') ? href : 'https://b.faloo.com' + href;
                        results.push({
                            title: text,
                            url: url,
                            chapter_num: parseInt(match[1], 10)
                        });
                    }
                }
                // 按章节编号排序
                results.sort((a, b) => a.chapter_num - b.chapter_num);
                return results.slice(0, limit).map(r => ({title: r.title, url: r.url}));
            }
        """, chapter_limit)

        browser.close()

    return {
        "book_id": book_id,
        "book_url": book_url,
        "title": book_info["title"],
        "author": book_info["author"],
        "chapter_list": chapters,
    }


def crawl_chapter_content(chapter_url):
    """爬取飞卢单章正文内容"""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=_get_chromium_path())
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        page.goto(chapter_url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        content = page.evaluate("""
            () => {
                // 章节标题
                const titleEl = document.querySelector('div.c_l_title h1');
                const chapterTitle = titleEl ? titleEl.textContent.trim() : '';

                // 正文 - .noveContent.readline 内的 <p>
                const contentDiv = document.querySelector('.noveContent');
                let text = '';
                if (contentDiv) {
                    const paragraphs = contentDiv.querySelectorAll('p');
                    const texts = [];
                    paragraphs.forEach(p => {
                        const t = p.textContent.trim();
                        if (t) texts.push(t);
                    });
                    text = texts.join('\\n');
                }

                return JSON.stringify({ chapter_title: chapterTitle, content: text });
            }
        """)

        browser.close()

    return json.loads(content)


def crawl_book_detail(book_url, chapter_limit=10):
    """
    完整流程: 获取书籍信息 + 前N章正文，自动存入数据库
    """
    book_id = _extract_book_id(book_url)

    book_data = crawl_book_chapters(book_url, chapter_limit)

    book_info = {
        "book_id": book_id,
        "title": book_data["title"],
        "author": book_data["author"],
        "book_url": book_url,
        "intro": "",
        "category": "",
        "word_count": "",
        "source": SOURCE,
    }
    save_book(book_info)

    for idx, chap in enumerate(book_data["chapter_list"]):
        try:
            content_data = crawl_chapter_content(chap["url"])
            chapter_info = {
                "chapter_id": f"feilu_{book_id}_{idx + 1}",
                "book_id": book_id,
                "chapter_index": idx + 1,
                "chapter_title": content_data.get("chapter_title", chap["title"]),
                "content": content_data.get("content", ""),
                "chapter_url": chap["url"],
            }
            save_chapter(chapter_info)
            print(f"  [飞卢 OK] 第{idx+1}章: {chapter_info['chapter_title'][:30]}...")
        except Exception as e:
            print(f"  [飞卢 ERR] 第{idx+1}章抓取失败: {e}")
            continue

    return book_info
