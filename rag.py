# -*- coding: utf-8 -*-
"""
轻量 RAG 模块：基于 TF-IDF + 余弦相似度的段落检索
将书本章节按块索引，支持语义检索相关段落。
"""
import os
import pickle
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

RAG_CACHE_DIR = os.path.join(
    os.path.expanduser("~"), "Library", "Application Support", "BookAnalyzer", "rag_cache"
)
os.makedirs(RAG_CACHE_DIR, exist_ok=True)

CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def _chunk_text(text, chapter_index, chapter_title):
    """将文本按固定大小分块，带重叠"""
    chunks = []
    start = 0
    idx = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        chunk = text[start:end]
        chunks.append({
            "text": chunk,
            "chapter_index": chapter_index,
            "chapter_title": chapter_title,
        })
        idx += 1
        start += CHUNK_SIZE - CHUNK_OVERLAP
        if start >= len(text):
            break
    return chunks


def _book_cache_path(book_id):
    """获取书籍索引的缓存路径"""
    safe_id = re.sub(r'[^\w]', '_', str(book_id))
    return os.path.join(RAG_CACHE_DIR, f"{safe_id}.pkl")


def index_book(book_id, chapters):
    """
    将书的章节分块并建立 TF-IDF 索引，保存到磁盘缓存。

    参数:
        book_id: 书籍 ID
        chapters: [(chapter_index, chapter_title, content), ...]
    """
    all_chunks = []
    for idx, title, content in chapters:
        header = f"第{idx}章 {title}"
        text = f"{header}\n\n{content}"
        chunks = _chunk_text(text, idx, title)
        all_chunks.extend(chunks)

    if not all_chunks:
        return

    # 训练 TF-IDF
    texts = [c["text"] for c in all_chunks]
    vectorizer = TfidfVectorizer(
        max_features=5000,
        stop_words=None,
        analyzer="char_wb",
        ngram_range=(2, 4),
    )
    tfidf_matrix = vectorizer.fit_transform(texts)

    # 保存到磁盘
    cache = {
        "chunks": all_chunks,
        "vectorizer": vectorizer,
        "matrix": tfidf_matrix,
    }
    with open(_book_cache_path(book_id), "wb") as f:
        pickle.dump(cache, f)

    print(f"[RAG] 已索引 {book_id}: {len(all_chunks)} 个段落")


def search(book_id, query, top_k=3):
    """
    在书的索引中检索与查询最相关的段落。

    参数:
        book_id: 书籍 ID
        query: 用户问题
        top_k: 返回 top-k 个段落

    返回:
        [(文本, 章节号, 章节标题, 相似度分数), ...]
    """
    cache_path = _book_cache_path(book_id)
    if not os.path.exists(cache_path):
        return None

    with open(cache_path, "rb") as f:
        cache = pickle.load(f)

    chunks = cache["chunks"]
    vectorizer = cache["vectorizer"]
    matrix = cache["matrix"]

    # 向量化查询
    query_vec = vectorizer.transform([query])
    scores = cosine_similarity(query_vec, matrix).flatten()

    # 取 top_k
    top_indices = scores.argsort()[-top_k:][::-1]
    results = []
    for idx in top_indices:
        results.append((
            chunks[idx]["text"],
            chunks[idx]["chapter_index"],
            chunks[idx]["chapter_title"],
            float(scores[idx]),
        ))

    return results


def delete_book(book_id):
    """删除书籍索引"""
    cache_path = _book_cache_path(book_id)
    if os.path.exists(cache_path):
        os.remove(cache_path)
