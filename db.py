# -*- coding: utf-8 -*-
import sqlite3
import os
from datetime import datetime

# ========== Mac 专属可写路径 ==========
APP_NAME = "BookAnalyzer"
APP_SUPPORT_DIR = os.path.join(
    os.path.expanduser("~"), "Library", "Application Support", APP_NAME
)
os.makedirs(APP_SUPPORT_DIR, exist_ok=True)
DB_PATH = os.path.join(APP_SUPPORT_DIR, "book_analyzer.db")
# ======================================


def init_db():
    """初始化数据库：书籍表 + 章节表 + 排行榜缓存表"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 书籍表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS books (
        book_id TEXT PRIMARY KEY,
        title TEXT,
        author TEXT,
        book_url TEXT,
        intro TEXT,
        category TEXT,
        word_count TEXT,
        source TEXT DEFAULT 'fanqie',
        create_time TEXT
    )
    """)

    # 章节表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chapters (
        chapter_id TEXT PRIMARY KEY,
        book_id TEXT,
        chapter_index INTEGER,
        chapter_title TEXT,
        content TEXT,
        chapter_url TEXT,
        create_time TEXT,
        FOREIGN KEY (book_id) REFERENCES books(book_id)
    )
    """)

    # 排行榜缓存表（存储从榜单抓取的书籍列表，方便展示）
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rank_books (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_id TEXT,
        rank TEXT,
        title TEXT,
        author TEXT,
        book_url TEXT,
        description TEXT,
        status TEXT,
        reader_count TEXT,
        category_label TEXT,
        source TEXT DEFAULT 'fanqie',
        create_time TEXT
    )
    """)

    # 对话历史表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chat_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_id TEXT,
        role TEXT,
        content TEXT,
        create_time TEXT
    )
    """)

    # 兼容旧表：尝试添加 source 列（如果已存在则忽略）
    try:
        cursor.execute("ALTER TABLE books ADD COLUMN source TEXT DEFAULT 'fanqie'")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE rank_books ADD COLUMN source TEXT DEFAULT 'fanqie'")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


def save_book(book_info):
    """保存/更新书籍信息"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    book_info["create_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if "source" not in book_info:
        book_info["source"] = "fanqie"

    cursor.execute("""
    REPLACE INTO books
    (book_id, title, author, book_url, intro, category, word_count, source, create_time)
    VALUES (:book_id, :title, :author, :book_url, :intro, :category, :word_count, :source, :create_time)
    """, book_info)
    conn.commit()
    conn.close()


def save_chapter(chapter_info):
    """保存单章正文"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    chapter_info["create_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("""
    REPLACE INTO chapters
    (chapter_id, book_id, chapter_index, chapter_title, content, chapter_url, create_time)
    VALUES (:chapter_id, :book_id, :chapter_index, :chapter_title, :content, :chapter_url, :create_time)
    """, chapter_info)
    conn.commit()
    conn.close()


def save_rank_book(book_info):
    """保存排行榜书籍记录（缓存）"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    book_info["create_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if "source" not in book_info:
        book_info["source"] = "fanqie"

    # 先删除同来源同本书的旧记录
    cursor.execute(
        "DELETE FROM rank_books WHERE book_id = ? AND source = ?",
        (book_info["book_id"], book_info["source"])
    )

    cursor.execute("""
    INSERT INTO rank_books
    (book_id, rank, title, author, book_url, description, status, reader_count, category_label, source, create_time)
    VALUES (:book_id, :rank, :title, :author, :book_url, :description, :status, :reader_count, :category_label, :source, :create_time)
    """, book_info)
    conn.commit()
    conn.close()


def get_rank_books(source=None):
    """获取排行榜书籍列表（按id降序即最新抓取排前面）"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if source:
        cursor.execute("""
            SELECT book_id, rank, title, author, book_url, description, status, reader_count, category_label, source
            FROM rank_books
            WHERE source = ?
            ORDER BY id DESC
        """, (source,))
    else:
        cursor.execute("""
            SELECT book_id, rank, title, author, book_url, description, status, reader_count, category_label, source
            FROM rank_books
            ORDER BY id DESC
        """)
    rows = cursor.fetchall()
    conn.close()

    books = []
    for row in rows:
        books.append({
            "book_id": row[0],
            "rank": row[1],
            "title": row[2],
            "author": row[3],
            "book_url": row[4],
            "description": row[5],
            "status": row[6],
            "reader_count": row[7],
            "category_label": row[8],
            "source": row[9],
        })
    return books


def get_all_books():
    """获取所有已保存书籍列表"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT book_id, title, author, source FROM books ORDER BY create_time DESC")
    result = cursor.fetchall()
    conn.close()
    return result


def clean_all_data():
    """清理所有旧数据（书籍、章节、排行榜缓存）"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM chapters")
    cursor.execute("DELETE FROM books")
    cursor.execute("DELETE FROM rank_books")
    conn.commit()
    conn.close()


def clear_rank_by_source(source):
    """按来源清理排行榜缓存数据"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM rank_books WHERE source = ?", (source,))
    conn.commit()
    conn.close()


def get_book_info(book_id):
    """获取单本书的信息（书名+作者）"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT title, author FROM books WHERE book_id=?", (book_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"title": row[0], "author": row[1]}
    return None


def get_book_chapters(book_id):
    """获取某本书的全部章节"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT chapter_index, chapter_title, content FROM chapters WHERE book_id = ? ORDER BY chapter_index",
        (book_id,),
    )
    result = cursor.fetchall()
    conn.close()
    return result


def save_chat(book_id, role, content):
    """保存一条对话记录"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO chat_history (book_id, role, content, create_time) VALUES (?, ?, ?, ?)",
        (book_id, role, content, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    )
    conn.commit()
    conn.close()


def get_chat_history(book_id):
    """获取某本书的对话历史"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT role, content FROM chat_history WHERE book_id = ? ORDER BY id",
        (book_id,)
    )
    result = cursor.fetchall()
    conn.close()
    return [(row[0], row[1]) for row in result]


def clear_chat_history(book_id):
    """清除某本书的对话历史"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM chat_history WHERE book_id = ?", (book_id,))
    conn.commit()
    conn.close()
