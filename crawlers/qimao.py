# -*- coding: utf-8 -*-
"""
七猫中文网爬虫（待完善）
排行榜: https://www.qimao.com/rank/ (Vue SPA, 需 API 逆向)
"""
import re
import json
from playwright.sync_api import sync_playwright
from db import save_book, save_chapter, save_rank_book

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
BASE_URL = "https://www.qimao.com"
SOURCE = "qimao"


# ==================== 排行榜分类（预留） ====================
QIMAO_RANK_CATEGORIES = [
    ("热门榜", "/rank/"),
    ("新书榜", "/rank/"),
    ("完结榜", "/rank/"),
]


def _get_chromium_path():
    import sys, os
    if getattr(sys, "frozen", False):
        chromium_exec = os.path.join(
            sys._MEIPASS, "chromium", "Chromium.app", "Contents", "MacOS", "Chromium"
        )
        if os.path.exists(chromium_exec):
            return chromium_exec
    return None


def _extract_book_id(url):
    """从七猫URL提取book_id"""
    match = re.search(r"/rank/(\d+)", url) or re.search(r"/book/(\d+)", url)
    return match.group(1) if match else None


def crawl_rank_list(categories=None):
    """
    七猫排行榜爬取（TODO: 需要逆向API）
    目前占位，抛出明确提示
    """
    raise NotImplementedError(
        "七猫排行榜功能待完善。\n"
        "七猫使用 Vue SPA + 客户端渲染，排行内容通过API动态加载，\n"
        "需要逆向分析接口后实现。"
    )


def crawl_book_chapters(book_url, chapter_limit=10):
    """爬取七猫书籍详情页章节列表（TODO）"""
    raise NotImplementedError("七猫拆书功能待完善")


def crawl_chapter_content(chapter_url):
    """爬取七猫单章正文（TODO）"""
    raise NotImplementedError("七猫章节正文功能待完善")


def crawl_book_detail(book_url, chapter_limit=10):
    """七猫完整爬书流程（TODO）"""
    raise NotImplementedError("七猫拆书功能待完善")
