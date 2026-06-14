# -*- coding: utf-8 -*-
from playwright.sync_api import sync_playwright
import re
import os
import sys
import json
from db import save_book, save_chapter, save_rank_book
from font_decoder import decode_pua_text

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"


def get_chromium_path():
    if getattr(sys, "frozen", False):
        chromium_exec = os.path.join(
            sys._MEIPASS, "chromium", "Chromium.app", "Contents", "MacOS", "Chromium"
        )
        if os.path.exists(chromium_exec):
            return chromium_exec
    return None


def extract_book_id(url):
    match = re.search(r"page/(\d+)", url)
    return match.group(1) if match else url


# ==================== 新书榜分类配置 ====================
NEW_BOOK_CATEGORIES = [
    # (排名分类标签, URL后缀)
    ("男频·都市日常", "/rank/1_1_261"),
    ("男频·传统玄幻", "/rank/1_1_258"),
    ("男频·科幻末世", "/rank/1_1_8"),
    ("男频·都市修真", "/rank/1_1_124"),
    ("男频·东方仙侠", "/rank/1_1_1140"),
    ("男频·西方奇幻", "/rank/1_1_1141"),
    ("女频·古风世情", "/rank/0_1_1139"),
    ("女频·玄幻言情", "/rank/0_1_248"),
    ("女频·现代言情", "/rank/0_1_267"),
    ("女频·种田", "/rank/0_1_23"),
]


def crawl_rank_list(categories=None, limit_per_category=10):
    """
    爬取新书榜书籍列表
    :param categories: 要爬的分类列表,默认爬全部
    :param limit_per_category: 每类取前N本
    """
    if categories is None:
        categories = NEW_BOOK_CATEGORIES

    all_books = []
    base_url = "https://fanqienovel.com"

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True, executable_path=get_chromium_path()
        )
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        for cat_label, cat_path in categories:
            url = base_url + cat_path
            try:
                page.goto(url, wait_until="networkidle")
                page.wait_for_timeout(3000)

                books = page.evaluate(
                    """
                    (limit) => {
                        const items = document.querySelectorAll('.rank-book-item');
                        const results = [];
                        const maxCount = Math.min(items.length, limit);
                        for (let i = 0; i < maxCount; i++) {
                            const item = items[i];
                            const titleEl = item.querySelector('.title a');
                            const authorEl = item.querySelector('.author a');
                            const descEl = item.querySelector('.desc');
                            const statusEl = item.querySelector('.book-item-footer-status');
                            const countEl = item.querySelector('.book-item-count');
                            const indexEl = item.querySelector('.book-item-index h1');

                            if (titleEl) {
                                const href = titleEl.getAttribute('href');
                                const bookUrl = href.startsWith('http') ? href : 'https://fanqienovel.com' + href;
                                results.push({
                                    rank: indexEl ? indexEl.textContent.trim() : '',
                                    title: titleEl.textContent.trim(),
                                    author: authorEl ? authorEl.textContent.trim() : '',
                                    book_url: bookUrl,
                                    book_id: bookUrl.match(/page\\/(\\d+)/)?.[1] || '',
                                    description: descEl ? descEl.textContent.trim().substring(0, 300) : '',
                                    status: statusEl ? statusEl.textContent.trim() : '',
                                    reader_count: countEl ? countEl.textContent.trim() : ''
                                });
                            }
                        }
                        return results;
                    }
                """,
                    limit_per_category,
                )

                for book in books:
                    book["category_label"] = cat_label
                    # 解码排行榜数据中的 PUA 乱码（入库前转换）
                    book["title"] = decode_pua_text(book["title"])
                    book["author"] = decode_pua_text(book["author"])
                    book["description"] = decode_pua_text(book.get("description", ""))
                    # 存储到数据库
                    save_rank_book(book)

                all_books.extend(books)
                print(f"[OK] {cat_label}: 获取 {len(books)} 本书")

            except Exception as e:
                print(f"[ERR] {cat_label}: {e}")
                continue

        browser.close()

    # 去重（按book_id）
    seen = set()
    unique_books = []
    for b in all_books:
        if b["book_id"] not in seen:
            seen.add(b["book_id"])
            unique_books.append(b)

    return unique_books


def crawl_book_chapters(book_url, chapter_limit=10):
    """爬取书籍详情页，获取前N章链接"""
    chapter_list = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True, executable_path=get_chromium_path()
        )
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        page.goto(book_url, wait_until="networkidle")
        page.wait_for_timeout(3000)

        # 提取书籍信息
        book_info = page.evaluate(
            """
            () => {
                // 作者信息：优先使用详情页的 .author-name，其次页脚的 author-page 链接
                const authorEl = document.querySelector('.author-name, a[href*="/author-page/"]');
                const title = document.title || '';
                // 清理标题: "xxx完整版在线免费阅读_xxx小说_番茄小说官网" -> "xxx"
                let cleanTitle = title.replace(/完整版在线免费阅读.*$/, '').replace(/_番茄小说官网$/, '').trim();

                return {
                    title: cleanTitle || title,
                    author: authorEl ? authorEl.textContent.trim() : ''
                };
            }
        """
        )

        # 提取章节列表
        chapters = page.evaluate(
            """
            (limit) => {
                const links = document.querySelectorAll('a[href*="/reader/"]');
                const results = [];
                let count = 0;
                for (const link of links) {
                    const text = link.textContent.trim();
                    const href = link.getAttribute('href');
                    // 过滤: 跳过"开始阅读"、"最近更新"等非章节链接
                    if (text && href && !text.includes('开始阅读') && !text.includes('最近更新')) {
                        const url = href.startsWith('http') ? href : 'https://fanqienovel.com' + href;
                        results.push({ title: text, url: url });
                        count++;
                        if (count >= limit) break;
                    }
                }
                return results;
            }
        """,
            chapter_limit,
        )

        browser.close()

    book_id = extract_book_id(book_url)

    # 解码书籍信息中的 PUA 乱码
    book_info["title"] = decode_pua_text(book_info["title"])
    book_info["author"] = decode_pua_text(book_info["author"])

    return {
        "book_id": book_id,
        "book_url": book_url,
        "title": book_info["title"],
        "author": book_info["author"],
        "chapter_list": chapters,  # [{"title":"第1章 xxx", "url":"..."}, ...]
    }


def crawl_chapter_content(chapter_url):
    """爬取单章正文内容"""
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True, executable_path=get_chromium_path()
        )
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        page.goto(chapter_url, wait_until="networkidle")
        page.wait_for_timeout(3000)

        content = page.evaluate(
            """
            () => {
                // 章节标题
                const titleEl = document.querySelector('h1.muye-reader-title');
                const chapterTitle = titleEl ? titleEl.textContent.trim() : '';

                // 正文内容
                const contentEl = document.querySelector('.muye-reader-content.noselect');
                let text = '';
                if (contentEl) {
                    const paragraphs = contentEl.querySelectorAll('p');
                    const texts = [];
                    paragraphs.forEach(p => {
                        const t = p.textContent.trim();
                        if (t) texts.push(t);
                    });
                    text = texts.join('\\n');
                }

                return JSON.stringify({ chapter_title: chapterTitle, content: text });
            }
        """
        )

        browser.close()

    result = json.loads(content)
    # 解码 PUA 乱码
    result["chapter_title"] = decode_pua_text(result.get("chapter_title", ""))
    result["content"] = decode_pua_text(result.get("content", ""))
    return result


def crawl_book_detail(book_url, chapter_limit=10):
    """
    完整流程: 获取书籍信息 + 前N章正文, 自动存入数据库
    返回 book_info dict
    """
    book_id = extract_book_id(book_url)

    # 第一步: 获取书籍信息和章节列表
    book_data = crawl_book_chapters(book_url, chapter_limit)

    # 保存书籍信息
    book_info = {
        "book_id": book_id,
        "title": book_data["title"],
        "author": book_data["author"],
        "book_url": book_url,
        "intro": "",
        "category": "",
        "word_count": "",
    }
    save_book(book_info)

    # 第二步: 逐个爬取章节内容
    for idx, chap in enumerate(book_data["chapter_list"]):
        try:
            content_data = crawl_chapter_content(chap["url"])
            chapter_info = {
                "chapter_id": f"{book_id}_{idx + 1}",
                "book_id": book_id,
                "chapter_index": idx + 1,
                "chapter_title": content_data.get("chapter_title", chap["title"]),
                "content": content_data.get("content", ""),
                "chapter_url": chap["url"],
            }
            save_chapter(chapter_info)
            print(f"  [OK] 第{idx+1}章: {chapter_info['chapter_title'][:30]}...")
        except Exception as e:
            print(f"  [ERR] 第{idx+1}章抓取失败: {e}")
            continue

    return book_info
