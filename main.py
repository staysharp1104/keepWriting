# -*- coding: utf-8 -*-
import sys
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QListWidget, QListWidgetItem, QTextEdit, QPushButton, QLabel,
    QMessageBox, QSplitter, QGroupBox, QProgressBar, QInputDialog,
    QFrame
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from db import init_db, get_all_books, get_book_chapters, get_rank_books, clean_all_data, get_book_info
from crawler import crawl_rank_list, crawl_book_detail
from llm_client import chat_stream, has_api_key, save_api_key


class CrawlRankThread(QThread):
    """榜单爬取线程"""
    progress = pyqtSignal(str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self):
        try:
            self.progress.emit("正在抓取新书榜，请耐心等待...")
            books = crawl_rank_list()
            self.finished.emit(books)
        except Exception as e:
            self.error.emit(f"榜单抓取出错: {str(e)}")


class CrawlBookThread(QThread):
    """单本书爬取线程"""
    progress = pyqtSignal(str)
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, book_url):
        super().__init__()
        self.book_url = book_url

    def run(self):
        try:
            self.progress.emit("正在抓取书籍详情与前10章...")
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

        # 主布局
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)

        # ========== 左面板 ==========
        left_splitter = QSplitter(Qt.Vertical)

        # 排行榜面板
        rank_group = QGroupBox("📊 新书排行榜")
        rank_layout = QVBoxLayout(rank_group)

        self.btn_crawl_rank = QPushButton("🔄 抓取番茄新书榜")
        self.btn_crawl_rank.clicked.connect(self.start_crawl_rank)

        self.rank_progress = QLabel("")
        self.rank_progress.setStyleSheet("color: #666; font-size: 12px;")

        self.rank_list = QListWidget()
        self.rank_list.itemDoubleClicked.connect(self.on_rank_book_selected)
        self.rank_list.setStyleSheet("""
            QListWidget::item { padding: 6px; border-bottom: 1px solid #eee; }
            QListWidget::item:hover { background: #f0f0ff; }
        """)

        rank_layout.addWidget(self.btn_crawl_rank)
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
            "操作说明：\n"
            "1. 点击上方「抓取番茄新书榜」获取最新新书排行\n"
            "2. 双击排行榜中的书籍即可拆书（抓取详情+前10章）\n"
            "3. 已拆完的书籍可在下方「已拆书籍」列表中双击查看"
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

        # 自动清除旧数据并重新抓取
        self.detail_text.setText("⏳ 正在清除旧数据并重新抓取排行榜...")
        self.start_crawl_rank()

    def load_rank_books(self):
        """加载排行榜缓存"""
        self.rank_list.clear()
        books = get_rank_books()
        for b in books:
            display = f"[{b['category_label']}] {b['rank']}. {b['title']} - {b['author']}"
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, b)
            self.rank_list.addItem(item)

    def load_saved_books(self):
        """加载本地已拆书籍"""
        self.saved_list.clear()
        books = get_all_books()
        for book_id, title, author in books:
            item = QListWidgetItem(f"{title} - {author}")
            item.setData(Qt.UserRole, book_id)
            self.saved_list.addItem(item)

    def start_crawl_rank(self):
        # 清理旧数据
        clean_all_data()
        self.rank_list.clear()
        self.saved_list.clear()
        self.btn_crawl_rank.setEnabled(False)
        self.btn_crawl_rank.setText("⏳ 抓取中...")
        self.rank_progress.setText("正在抓取全部分类新书榜...")
        self.detail_text.setText("正在抓取排行榜数据，请稍候...\n\n提示：首次运行需要下载渲染页面，约需10-30秒。")

        self.rank_thread = CrawlRankThread()
        self.rank_thread.progress.connect(self.rank_progress.setText)
        self.rank_thread.finished.connect(self.on_rank_finished)
        self.rank_thread.error.connect(self.on_crawl_error)
        self.rank_thread.start()

    def on_rank_finished(self, book_list):
        self.rank_progress.setText(f"✅ 抓取完成，共 {len(book_list)} 本书")
        self.btn_crawl_rank.setEnabled(True)
        self.btn_crawl_rank.setText("🔄 抓取番茄新书榜")
        self.load_rank_books()
        self.detail_text.setText(f"新书榜抓取完成！\n共获取 {len(book_list)} 本书。\n\n双击任意书籍开始拆书。")

    def on_crawl_error(self, msg):
        QMessageBox.warning(self, "抓取出错", msg)
        self.btn_crawl_rank.setEnabled(True)
        self.btn_crawl_rank.setText("🔄 抓取番茄新书榜")
        self.rank_progress.setText("❌ 抓取失败")

    def on_rank_book_selected(self, item):
        """双击排行榜书籍 -> 开始拆书"""
        book_data = item.data(Qt.UserRole)
        book_url = book_data["book_url"]

        self.content_title.setText(f"📖 正在拆书: {book_data['title']}")
        self.detail_text.setText(
            f"📖 {book_data['title']}\n"
            f"✍️ 作者: {book_data['author']}\n"
            f"📂 分类: {book_data['category_label']}\n"
            f"🏆 排行: {book_data['rank']}\n"
            f"📊 状态: {book_data['status']} | {book_data['reader_count']}\n"
            f"🔗 链接: {book_url}\n\n"
            f"⏳ 正在抓取详情与前10章内容，请耐心等待（约需30-60秒）..."
        )

        self.book_thread = CrawlBookThread(book_url)
        self.book_thread.progress.connect(lambda msg: self.detail_text.append(f"\n{msg}"))
        self.book_thread.finished.connect(self.on_book_crawled)
        self.book_thread.error.connect(self.on_crawl_error)
        self.book_thread.start()

    def on_saved_book_selected(self, item):
        """双击已拆书籍 -> 查看内容"""
        book_id = item.data(Qt.UserRole)
        self.current_book_id = book_id
        self.show_book_content(book_id)

    def on_book_crawled(self, book_info):
        self.load_saved_books()
        self.show_book_content(book_info["book_id"])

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
        for bid, t, a in books:
            if bid == book_id:
                title = f"📖 {t} - {a}"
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

    def build_book_context(self):
        """构建当前书籍的上下文（整本书内容）"""
        if not self.current_book_id:
            return None

        book_info = get_book_info(self.current_book_id)
        chapters = get_book_chapters(self.current_book_id)

        if not book_info or not chapters:
            return None

        context = f"书籍：《{book_info['title']}》 - {book_info['author']}\n\n"
        context += "以下是本书前{}章的全部内容：\n\n".format(len(chapters))
        for idx, ct, content in chapters:
            context += f"--- 第{idx}章 {ct} ---\n{content}\n\n"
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

        # 追加用户消息
        self.append_chat_message("user", text)

        # 构建上下文
        context = self.build_book_context()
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
        """根据 _chat_messages 列表重建聊天显示区"""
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
                prefix = role
                color = "#999"
            html = f'<p style="margin:8px 0;"><b style="color:{color};">{prefix}:</b> {text}</p>'
            self.chat_history.append(html)
        # 自动滚动到底部
        scrollbar = self.chat_history.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def on_chat_finished(self):
        """LLM 响应完成"""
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
        """快捷按钮点击处理"""
        if not has_api_key():
            QMessageBox.warning(self, "未配置 API Key",
                                "请先点击「设置 API Key」按钮输入你的 DeepSeek 密钥。")
            return

        if not self.current_book_id:
            QMessageBox.warning(self, "未选择书籍",
                                "请先在左侧双击一本已拆书籍后再使用快捷分析。")
            return

        prompts = {
            "总结全书": "请对本书进行全面的总结，包括主要情节、核心冲突、故事走向和主题思想。",
            "分析角色": "请分析本书中的主要角色，列出每个角色的性格特点、动机、成长变化及其在故事中的作用。",
            "提取大纲": "请提取本书的章节大纲和情节发展脉络，按时间线梳理故事结构。",
            "拆书报告": "请生成一份完整的拆书报告，包含：1)书籍概要 2)主题分析 3)角色分析 4)情节结构分析 5)写作特点 6)核心价值。",
        }
        prompt = prompts.get(action, f"请分析本书，{action}")
        self.chat_input.setText(prompt)
        self.on_send_message()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
