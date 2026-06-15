# -*- coding: utf-8 -*-
import sys
import json
import markdown
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QListWidget, QListWidgetItem, QTextEdit, QPushButton, QLabel,
    QMessageBox, QSplitter, QGroupBox, QProgressBar, QInputDialog,
    QFrame
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from db import init_db, get_all_books, get_book_chapters, get_rank_books, clean_all_data, clear_rank_by_source, get_book_info, save_chat, get_chat_history, clear_chat_history as db_clear_chat
from crawler import crawl_rank_list, crawl_book_detail
from crawlers.feilu import crawl_rank_list as feilu_rank_list, crawl_book_detail as feilu_book_detail
from crawlers.qimao import crawl_rank_list as qimao_rank_list, crawl_book_detail as qimao_book_detail
from llm_client import chat_stream, has_api_key, save_api_key
from rag import index_book, search as rag_search, delete_book as rag_delete_book


# ==================== 排行榜爬取线程 ====================

class FanqieRankThread(QThread):
    """番茄新书榜爬取线程"""
    progress = pyqtSignal(str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self):
        try:
            self.progress.emit("正在抓取番茄新书榜，请耐心等待...")
            books = crawl_rank_list()
            self.finished.emit(books)
        except Exception as e:
            self.error.emit(f"番茄榜单抓取出错: {str(e)}")


class FeiluRankThread(QThread):
    """飞卢排行榜爬取线程"""
    progress = pyqtSignal(str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self):
        try:
            self.progress.emit("正在抓取飞卢排行榜，请耐心等待...")
            books = feilu_rank_list()
            self.finished.emit(books)
        except Exception as e:
            self.error.emit(f"飞卢榜单抓取出错: {str(e)}")


class QimaoRankThread(QThread):
    """七猫排行榜爬取线程"""
    progress = pyqtSignal(str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self):
        try:
            self.progress.emit("正在抓取七猫排行榜...")
            books = qimao_rank_list()
            self.finished.emit(books)
        except Exception as e:
            self.error.emit(f"七猫榜单抓取出错: {str(e)}")


class CrawlBookThread(QThread):
    """单本书爬取线程（适配多平台）"""
    progress = pyqtSignal(str)
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, book_url, source="fanqie"):
        super().__init__()
        self.book_url = book_url
        self.source = source

    def run(self):
        try:
            self.progress.emit("正在抓取书籍详情与前10章...")
            if self.source == "feilu":
                book_info = feilu_book_detail(self.book_url, chapter_limit=10)
            elif self.source == "qimao":
                book_info = qimao_book_detail(self.book_url, chapter_limit=10)
            else:
                book_info = crawl_book_detail(self.book_url, chapter_limit=10)
            self.finished.emit(book_info)
        except Exception as e:
            self.error.emit(f"书籍抓取出错: {str(e)}")


class LLMChatThread(QThread):
    """LLM 对话线程（流式响应）"""
    chunk_received = pyqtSignal(str)
    finished = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, messages):
        super().__init__()
        self.messages = messages

    def run(self):
        try:
            for chunk in chat_stream(self.messages):
                self.chunk_received.emit(chunk)
            self.finished.emit()
        except Exception as e:
            self.error.emit(f"LLM 调用出错: {str(e)}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("番茄小说拆书工具")
        self.resize(1300, 850)
        init_db()
        self.current_book_id = None
        self._chat_messages = []  # [(role, text), ...]
        self._prompts = self._load_prompts()

        # 主布局
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)

        # ========== 左面板 ==========
        left_splitter = QSplitter(Qt.Vertical)

        # 排行榜面板
        rank_group = QGroupBox("排行榜")
        rank_layout = QVBoxLayout(rank_group)

        # 平台按钮行
        btn_layout = QHBoxLayout()
        self.btn_crawl_fanqie = QPushButton("番茄新书榜")
        self.btn_crawl_feilu = QPushButton("飞卢排行榜")
        self.btn_crawl_qimao = QPushButton("七猫排行榜")

        for btn in [self.btn_crawl_fanqie, self.btn_crawl_feilu, self.btn_crawl_qimao]:
            btn.setStyleSheet("""
                QPushButton {
                    padding: 6px 8px;
                    background: #f0f4ff;
                    border: 1px solid #c0d0ff;
                    border-radius: 4px;
                    font-size: 12px;
                }
                QPushButton:hover { background: #dde6ff; }
                QPushButton:disabled { background: #eee; color: #999; }
            """)
            btn_layout.addWidget(btn)

        self.btn_crawl_fanqie.clicked.connect(self.start_crawl_fanqie)
        self.btn_crawl_feilu.clicked.connect(self.start_crawl_feilu)
        self.btn_crawl_qimao.clicked.connect(self.start_crawl_qimao)

        self.rank_progress = QLabel("")
        self.rank_progress.setStyleSheet("color: #666; font-size: 12px;")

        self.rank_list = QListWidget()
        self.rank_list.itemDoubleClicked.connect(self.on_rank_book_selected)
        self.rank_list.setStyleSheet("""
            QListWidget::item { padding: 6px; border-bottom: 1px solid #eee; }
            QListWidget::item:hover { background: #f0f0ff; }
        """)

        rank_layout.addLayout(btn_layout)
        rank_layout.addWidget(self.rank_progress)
        rank_layout.addWidget(self.rank_list)

        # 已拆书籍面板
        saved_group = QGroupBox("📚 已拆书籍")
        saved_layout = QVBoxLayout(saved_group)

        self.saved_list = QListWidget()
        self.saved_list.itemDoubleClicked.connect(self.on_saved_book_selected)

        saved_layout.addWidget(self.saved_list)

        left_splitter.addWidget(rank_group)
        left_splitter.addWidget(saved_group)
        left_splitter.setSizes([500, 200])
        left_splitter.setFixedWidth(360)

        # ========== 右侧内容面板 ==========
        right_splitter = QSplitter(Qt.Vertical)

        # 上半：书籍内容
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)

        self.content_title = QLabel("书籍内容预览")
        self.content_title.setStyleSheet("font-size: 16px; font-weight: bold; padding: 5px;")

        self.detail_text = QTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setPlaceholderText(
            "\u64cd\u4f5c\u8bf4\u660e\uff1a\n"
            "1. \u70b9\u51fb\u4e0a\u65b9\u6309\u94ae\u6293\u53d6\u5404\u5e73\u53f0\u6392\u884c\u699c\n"
            "2. \u53cc\u51fb\u6392\u884c\u699c\u4e2d\u7684\u4e66\u7c4d\u5373\u53ef\u62c6\u4e66\uff08\u6293\u53d6\u8be6\u60c5+\u524d10\u7ae0\uff09\n"
            "3. \u5df2\u62c6\u5b8c\u7684\u4e66\u7c4d\u53ef\u5728\u4e0b\u65b9\u300c\u5df2\u62c6\u4e66\u7c4d\u300d\u5217\u8868\u4e2d\u53cc\u51fb\u67e5\u770b"
        )

        content_layout.addWidget(self.content_title)
        content_layout.addWidget(self.detail_text)

        # 下半：AI 聊天面板
        chat_widget = QWidget()
        chat_layout = QVBoxLayout(chat_widget)
        chat_layout.setContentsMargins(5, 5, 5, 5)

        # AI 聊天标题栏（含设置 API Key 按钮）
        chat_header = QHBoxLayout()
        chat_title = QLabel("AI 拆书助手")
        chat_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #333;")
        self.btn_set_key = QPushButton("设置 API Key")
        self.btn_set_key.setFixedWidth(120)
        self.btn_set_key.clicked.connect(self.on_set_api_key)
        chat_header.addWidget(chat_title)
        chat_header.addStretch()
        chat_header.addWidget(self.btn_set_key)
        chat_layout.addLayout(chat_header)

        # 快捷按钮栏
        quick_actions = QHBoxLayout()
        self.btn_summary = QPushButton("总结全书")
        self.btn_characters = QPushButton("分析角色")
        self.btn_outline = QPushButton("提取大纲")
        self.btn_report = QPushButton("拆书报告")

        for btn in [self.btn_summary, self.btn_characters, self.btn_outline, self.btn_report]:
            btn.setStyleSheet("""
                QPushButton {
                    padding: 5px 12px;
                    background: #f0f4ff;
                    border: 1px solid #c0d0ff;
                    border-radius: 4px;
                    font-size: 12px;
                }
                QPushButton:hover { background: #dde6ff; }
                QPushButton:disabled { background: #eee; color: #999; }
            """)
            quick_actions.addWidget(btn)

        self.btn_summary.clicked.connect(lambda: self.on_quick_action("总结全书"))
        self.btn_characters.clicked.connect(lambda: self.on_quick_action("分析角色"))
        self.btn_outline.clicked.connect(lambda: self.on_quick_action("提取大纲"))
        self.btn_report.clicked.connect(lambda: self.on_quick_action("拆书报告"))
        chat_layout.addLayout(quick_actions)

        # 对话历史
        self.chat_history = QTextEdit()
        self.chat_history.setReadOnly(True)
        self.chat_history.setStyleSheet("""
            QTextEdit {
                background: #fafafa;
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px;
                font-size: 13px;
            }
        """)
        self.chat_history.setPlaceholderText(
            "AI 拆书助手已就绪\n\n"
            "使用方式:\n"
            "  1. 先双击排行榜书籍拆书（右侧上半会显示书籍内容）\n"
            "  2. 点击上方快捷按钮快速分析\n"
            "  3. 或在下方输入框自由提问\n\n"
            "提示：首次使用请先点击「设置 API Key」输入 DeepSeek 密钥"
        )

        # 输入区域
        input_layout = QHBoxLayout()
        self.chat_input = QTextEdit()
        self.chat_input.setMaximumHeight(80)
        self.chat_input.setPlaceholderText("输入你的问题...（Enter 发送，Shift+Enter 换行）")
        self.chat_input.setStyleSheet("""
            QTextEdit {
                border: 1px solid #ccc;
                border-radius: 4px;
                padding: 6px;
                font-size: 13px;
            }
        """)

        self.btn_send = QPushButton("发送")
        self.btn_send.setFixedSize(80, 36)
        self.btn_send.setStyleSheet("""
            QPushButton {
                background: #4a7cff;
                color: white;
                border: none;
                border-radius: 4px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover { background: #3a66ff; }
            QPushButton:disabled { background: #ccc; }
        """)
        self.btn_send.clicked.connect(self.on_send_message)

        input_layout.addWidget(self.chat_input)
        input_layout.addWidget(self.btn_send)

        chat_layout.addWidget(self.chat_history)
        chat_layout.addLayout(input_layout)

        right_splitter.addWidget(content_widget)
        right_splitter.addWidget(chat_widget)
        right_splitter.setSizes([400, 300])

        main_layout.addWidget(left_splitter)
        main_layout.addWidget(right_splitter, 1)

        # 自动清除旧数据并重新抓取（默认抓取番茄）
        self.detail_text.setText("⏳ 正在清除旧数据并重新抓取排行榜...")
        self.start_crawl_fanqie()

    @staticmethod
    def _load_prompts():
        """从 prompts.json 加载可配置 Prompt"""
        try:
            with open("prompts.json", "r", encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {
                "summary": "请对本书进行全面的总结，包括主要情节、核心冲突、故事走向和主题思想。",
                "characters": "请分析本书中的主要角色，列出每个角色的性格特点、动机、成长变化及其在故事中的作用。",
                "outline": "请提取本书的章节大纲和情节发展脉络，按时间线梳理故事结构。",
                "report": "请生成一份完整的拆书报告，包含：1)书籍概要 2)主题分析 3)角色分析 4)情节结构分析 5)写作特点 6)核心价值。",
            }

    def load_rank_books(self, source="fanqie"):
        """加载指定来源的排行榜缓存"""
        self.rank_list.clear()
        books = get_rank_books(source=source)
        for b in books:
            display = f"[{b['category_label']}] {b['rank']}. {b['title']} - {b['author']}"
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, b)
            self.rank_list.addItem(item)

    def load_saved_books(self):
        """加载本地已拆书籍"""
        self.saved_list.clear()
        books = get_all_books()
        for row in books:
            book_id = row[0]
            title = row[1]
            author = row[2]
            source = row[3] if len(row) > 3 else ""
            tag = {"fanqie": "番茄", "feilu": "飞卢", "qimao": "七猫"}.get(source, source)
            item = QListWidgetItem(f"[{tag}] {title} - {author}")
            item.setData(Qt.UserRole, book_id)
            self.saved_list.addItem(item)

    def _set_buttons_enabled(self, enabled):
        """启用/禁用排行榜所有按钮"""
        self.btn_crawl_fanqie.setEnabled(enabled)
        self.btn_crawl_feilu.setEnabled(enabled)
        self.btn_crawl_qimao.setEnabled(enabled)

    def start_crawl_fanqie(self):
        """抓取番茄新书榜"""
        clear_rank_by_source("fanqie")
        self.rank_list.clear()
        self._set_buttons_enabled(False)
        self.btn_crawl_fanqie.setText("⏳ 抓取中...")
        self.rank_progress.setText("正在抓取番茄新书榜...")
        self.detail_text.setText("正在抓取番茄新书榜数据，请稍候...")

        self._current_rank_source = "fanqie"
        self.rank_thread = FanqieRankThread()
        self.rank_thread.progress.connect(self.rank_progress.setText)
        self.rank_thread.finished.connect(self.on_rank_finished)
        self.rank_thread.error.connect(self.on_crawl_error)
        self.rank_thread.start()

    def start_crawl_feilu(self):
        """抓取飞卢排行榜"""
        clear_rank_by_source("feilu")
        self.rank_list.clear()
        self._set_buttons_enabled(False)
        self.btn_crawl_feilu.setText("⏳ 抓取中...")
        self.rank_progress.setText("正在抓取飞卢排行榜...")
        self.detail_text.setText("正在抓取飞卢排行榜数据，请稍候...")

        self._current_rank_source = "feilu"
        self.rank_thread = FeiluRankThread()
        self.rank_thread.progress.connect(self.rank_progress.setText)
        self.rank_thread.finished.connect(self.on_rank_finished)
        self.rank_thread.error.connect(self.on_crawl_error)
        self.rank_thread.start()

    def start_crawl_qimao(self):
        """抓取七猫排行榜"""
        clear_rank_by_source("qimao")
        self.rank_list.clear()
        self._set_buttons_enabled(False)
        self.btn_crawl_qimao.setText("⏳ 抓取中...")
        self.rank_progress.setText("正在抓取七猫排行榜...")
        self.detail_text.setText("正在抓取七猫排行榜数据，请稍候...")

        self._current_rank_source = "qimao"
        self.rank_thread = QimaoRankThread()
        self.rank_thread.progress.connect(self.rank_progress.setText)
        self.rank_thread.finished.connect(self.on_rank_finished)
        self.rank_thread.error.connect(self.on_crawl_error)
        self.rank_thread.start()

    def on_rank_finished(self, book_list):
        source = self._current_rank_source
        names = {"fanqie": "番茄新书榜", "feilu": "飞卢排行榜", "qimao": "七猫排行榜"}
        self.rank_progress.setText(f"\u2705 {names.get(source, source)} 抓取完成，共 {len(book_list)} 本书")
        self._set_buttons_enabled(True)
        if source == "fanqie":
            self.btn_crawl_fanqie.setText("\u91cd\u65b0\u6293\u53d6")
        elif source == "feilu":
            self.btn_crawl_feilu.setText("\u91cd\u65b0\u6293\u53d6")
        elif source == "qimao":
            self.btn_crawl_qimao.setText("\u91cd\u65b0\u6293\u53d6")
        self.load_rank_books(source=source)
        self.detail_text.setText(f"{names.get(source, source)} \u6293\u53d6\u5b8c\u6210\uff01\n\u5171\u83b7\u53d6 {len(book_list)} \u672c\u4e66\u3002\n\n\u53cc\u51fb\u4efb\u610f\u4e66\u7c4d\u5f00\u59cb\u62c6\u4e66\u3002")

    def on_crawl_error(self, msg):
        QMessageBox.warning(self, "\u6293\u53d6\u51fa\u9519", msg)
        self._set_buttons_enabled(True)
        source = getattr(self, '_current_rank_source', 'fanqie')
        if source == "fanqie":
            self.btn_crawl_fanqie.setText("\u756a\u8304\u65b0\u4e66\u5e2e")
        elif source == "feilu":
            self.btn_crawl_feilu.setText("\u98de\u5362\u6392\u884c\u699c")
        elif source == "qimao":
            self.btn_crawl_qimao.setText("\u4e03\u732b\u6392\u884c\u699c")
        self.rank_progress.setText("\u274c \u6293\u53d6\u5931\u8d25")

    def on_rank_book_selected(self, item):
        """双击排行榜书籍 -> 开始拆书"""
        book_data = item.data(Qt.UserRole)
        book_url = book_data["book_url"]
        source = book_data.get("source", "fanqie")
        tag = {"fanqie": "番茄", "feilu": "飞卢", "qimao": "七猫"}.get(source, source)

        self.content_title.setText(f"\ud83d\udcd6 \u6b63\u5728\u62c6\u4e66: [{tag}] {book_data['title']}")
        self.detail_text.setText(
            f"\ud83d\udcd6 [{tag}] {book_data['title']}\n"
            f"\u270d\ufe0f \u4f5c\u8005: {book_data['author']}\n"
            f"\ud83d\udcc2 \u5206\u7c7b: {book_data['category_label']}\n"
            f"\ud83c\udfc6 \u6392\u884c: {book_data['rank']}\n"
            f"\ud83d\udd17 \u94fe\u63a5: {book_url}\n\n"
            f"\u23f3 \u6b63\u5728\u6293\u53d6\u8be6\u60c5\u4e0e\u524d10\u7ae0\u5185\u5bb9\uff0c\u8bf7\u8010\u5fc3\u7b49\u5f85\uff08\u7ea6\u970930-60\u79d2\uff09..."
        )

        self.book_thread = CrawlBookThread(book_url, source=source)
        self.book_thread.progress.connect(lambda msg: self.detail_text.append(f"\n{msg}"))
        self.book_thread.finished.connect(self.on_book_crawled)
        self.book_thread.error.connect(self.on_crawl_error)
        self.book_thread.start()

    def on_saved_book_selected(self, item):
        """双击已拆书籍 -> 查看内容"""
        book_id = item.data(Qt.UserRole)
        self.current_book_id = book_id
        self.show_book_content(book_id)
        # 从数据库恢复对话历史
        self._chat_messages = get_chat_history(book_id)
        self._rebuild_chat_display()

    def on_book_crawled(self, book_info):
        book_id = book_info["book_id"]
        self.load_saved_books()
        self.show_book_content(book_id)
        # 清除旧对话历史并建立 RAG 索引
        db_clear_chat(book_id)
        rag_delete_book(book_id)
        chapters = get_book_chapters(book_id)
        if chapters:
            index_book(book_id, chapters)
        self._chat_messages = []

    def show_book_content(self, book_id):
        """展示书籍全部章节内容"""
        chapters = get_book_chapters(book_id)
        if not chapters:
            self.content_title.setText("📖 书籍内容")
            self.detail_text.setText("暂无章节内容")
            return

        # 获取书籍信息
        books = get_all_books()
        title = "书籍内容"
        for row in books:
            bid = row[0]
            if bid == book_id:
                t = row[1]
                a = row[2]
                s = row[3] if len(row) > 3 else ""
                tag = {"fanqie": "\u756a\u8304", "feilu": "\u98de\u5362", "qimao": "\u4e03\u732b"}.get(s, s)
                title = f"\ud83d\udcd6 [{tag}] {t} - {a}"
                break

        self.content_title.setText(title)

        text_parts = []
        for idx, chap_title, content in chapters:
            text_parts.append(f"【第{idx}章】{chap_title}\n")
            text_parts.append("=" * 60 + "\n")
            text_parts.append(content + "\n")
            text_parts.append("\n" + "—" * 60 + "\n\n")

        self.detail_text.setText("".join(text_parts))

    # ========== AI 对话功能 ==========

    def on_set_api_key(self):
        """弹窗设置 DeepSeek API Key"""
        key, ok = QInputDialog.getText(
            self, "设置 DeepSeek API Key",
            "请输入你的 DeepSeek API Key：\n(可在 https://platform.deepseek.com 获取)",
            text=""
        )
        if ok and key:
            save_api_key(key)
            QMessageBox.information(self, "设置成功", "DeepSeek API Key 已保存！")
            self.append_chat_message("系统", "API Key 已配置，可以开始使用了。")

    def build_book_context(self, query=""):
        """基于 RAG 检索构建上下文（只包含相关段落，非全本）"""
        if not self.current_book_id:
            return None

        book_info = get_book_info(self.current_book_id)
        if not book_info:
            return None

        context = f"书籍：《{book_info['title']}》 - {book_info['author']}\n\n"

        # 尝试 RAG 检索
        if query:
            results = rag_search(self.current_book_id, query, top_k=3)
            if results:
                context += "以下是书中与问题相关的段落：\n\n"
                for text, chap_idx, chap_title, score in results:
                    context += f"[第{chap_idx}章 {chap_title}] (相关度: {score:.2f})\n{text}\n\n"
                return context

        # 回退：书短时返回全文
        chapters = get_book_chapters(self.current_book_id)
        if not chapters:
            return None

        if len(chapters) <= 3:
            context += "以下是本书全部内容：\n\n"
            for idx, ct, content in chapters:
                context += f"--- 第{idx}章 {ct} ---\n{content}\n\n"
        else:
            context += "本书共 {} 章，请基于全书内容回答。".format(len(chapters))
        return context

    def append_chat_message(self, role, text):
        """在聊天区追加一条消息（同时添加到消息列表）"""
        self._chat_messages.append((role, text))
        self._rebuild_chat_display()

    def on_send_message(self):
        """发送用户消息到 LLM"""
        text = self.chat_input.toPlainText().strip()
        if not text:
            return

        if not has_api_key():
            QMessageBox.warning(self, "未配置 API Key",
                                "请先点击「设置 API Key」按钮输入你的 DeepSeek 密钥。")
            return

        if not self.current_book_id:
            QMessageBox.warning(self, "未选择书籍",
                                "请先在左侧双击一本已拆书籍，然后再提问。")
            return

        # 清空输入
        self.chat_input.clear()

        # 保存用户消息到数据库
        save_chat(self.current_book_id, "user", text)
        # 追加用户消息
        self.append_chat_message("user", text)

        # 基于 RAG 构建上下文（传入用户问题）
        context = self.build_book_context(query=text)
        if not context:
            self.append_chat_message("系统", "无法获取书籍内容，请确认已成功拆书。")
            return

        # 构建 messages
        messages = [
            {"role": "system", "content": f"你是一个专业的拆书助手。请基于以下书籍内容回答用户的问题，给出深入、有条理的分析。\n\n{context}"},
            {"role": "user", "content": text}
        ]

        # 禁用发送和快捷按钮
        self.set_chat_buttons_enabled(False)

        # 启动 LLM 线程
        self.chat_thread = LLMChatThread(messages)
        self.chat_thread.chunk_received.connect(self.on_chunk_received)
        self.chat_thread.finished.connect(self.on_chat_finished)
        self.chat_thread.error.connect(self.on_chat_error)
        self.chat_thread.start()

        # 占位，准备流式追加
        self._current_response = ""
        # 记录 assistant 消息索引
        self._chat_messages.append(("assistant", ""))
        self._rebuild_chat_display()

    def on_chunk_received(self, chunk):
        """处理 LLM 流式响应的每个 chunk"""
        self._current_response += chunk
        # 更新最后一条 assistant 消息
        if self._chat_messages and self._chat_messages[-1][0] == "assistant":
            self._chat_messages[-1] = ("assistant", self._current_response)
        self._rebuild_chat_display()

    def _rebuild_chat_display(self):
        """根据 _chat_messages 列表重建聊天显示区（Markdown 渲染）"""
        self.chat_history.clear()
        for role, text in self._chat_messages:
            if role == "user":
                prefix = "🧑 你"
                color = "#333"
            elif role == "assistant":
                prefix = "🤖 AI"
                color = "#1a6bff"
                if not text:
                    text = "思考中..."
                else:
                    # Markdown 渲染
                    text = markdown.markdown(text, extensions=["fenced_code", "codehilite"])
            else:
                prefix = role
                color = "#999"
            if role == "assistant" and text and text != "思考中...":
                html = f'<div style="margin:8px 0;padding:8px;background:#f8f9ff;border-radius:6px;"><b style="color:{color};">{prefix}:</b><br>{text}</div>'
            else:
                html = f'<div style="margin:8px 0;"><b style="color:{color};">{prefix}:</b> {text}</div>'
            self.chat_history.append(html)
        # 自动滚动到底部
        scrollbar = self.chat_history.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def on_chat_finished(self):
        """LLM 响应完成 - 保存到数据库"""
        if self.current_book_id and self._current_response:
            save_chat(self.current_book_id, "assistant", self._current_response)
        self.set_chat_buttons_enabled(True)

    def on_chat_error(self, msg):
        """LLM 调用出错"""
        self.append_chat_message("系统", f"❌ {msg}")
        self.set_chat_buttons_enabled(True)

    def set_chat_buttons_enabled(self, enabled):
        """启用/禁用聊天相关按钮"""
        self.btn_send.setEnabled(enabled)
        self.btn_summary.setEnabled(enabled)
        self.btn_characters.setEnabled(enabled)
        self.btn_outline.setEnabled(enabled)
        self.btn_report.setEnabled(enabled)
        self.chat_input.setEnabled(enabled)

    def on_quick_action(self, action):
        """快捷按钮点击处理（从 prompts.json 加载）"""
        if not has_api_key():
            QMessageBox.warning(self, "未配置 API Key",
                                "请先点击「设置 API Key」按钮输入你的 DeepSeek 密钥。")
            return

        if not self.current_book_id:
            QMessageBox.warning(self, "未选择书籍",
                                "请先在左侧双击一本已拆书籍后再使用快捷分析。")
            return

        # 从 prompts.json 获取模板（支持用户自定义）
        action_key = {"总结全书": "summary", "分析角色": "characters",
                       "提取大纲": "outline", "拆书报告": "report"}.get(action, "summary")
        prompt = self._prompts.get(action_key, action)
        self.chat_input.setText(prompt)
        self.on_send_message()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
