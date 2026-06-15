# 多平台小说拆书工具

## 简介

一款基于 PyQt5 的桌面拆书工具，支持从多个小说平台抓取排行榜数据、书籍详情和章节内容，并集成 AI 拆书分析功能。

## 已支持平台

| 平台 | 排行榜 | 拆书(详情+章节) | 状态 |
|------|--------|----------------|------|
| 番茄小说 (fanqienovel.com) | 10个分类新书榜 | 完整支持 | 可用 |
| 飞卢小说 (b.faloo.com) | 标新榜/总榜/分类榜/女生榜 | 完整支持 | 可用 |
| 七猫小说 (qimao.com) | — | — | 待完善 |

## 功能特性

- **多平台排行榜** — 独立按钮抓取各平台排行榜数据
- **一键拆书** — 双击排行榜书籍，自动抓取详情 + 前10章
- **字体反爬破解** — 自动解码番茄小说的 PUA 自定义字体映射
- **AI 拆书助手** — 集成 DeepSeek API，支持总结全书/分析角色/提取大纲/拆书报告
- **本地存储** — 所有数据通过 SQLite 本地持久化
- **数据隔离** — 不同平台的数据通过 `source` 字段区分存储

## 项目结构

```
.
├── main.py                 # 主程序入口 (PyQt5 GUI)
├── db.py                   # 数据库操作 (SQLite)
├── crawler.py              # 番茄小说爬虫
├── crawlers/
│   ├── __init__.py
│   ├── feilu.py            # 飞卢小说爬虫
│   └── qimao.py            # 七猫爬虫框架 (待完善)
├── llm_client.py           # DeepSeek API 客户端
├── font_decoder.py         # PUA 字体解码器
├── font_map.json           # 字体映射表 (362个字符)
├── decode_font.py          # 字体指纹映射生成脚本
└── config.json             # API Key 配置 (已 gitignore)
```

## 环境要求

- Python 3.7+
- PyQt5
- Playwright (Chromium)

## 安装与运行

```bash
# 1. 安装依赖
pip install PyQt5 playwright openai fonttools

# 2. 安装 Playwright Chromium 浏览器
python3 -m playwright install chromium

# 3. 启动
python3 main.py
```

## 使用说明

1. **排行榜** — 点击「番茄新书榜」或「飞卢排行榜」按钮抓取对应排行
2. **拆书** — 双击排行榜中的任意书籍，自动抓取详情和前10章
3. **查看** — 拆书完成后在「已拆书籍」列表中双击查看完整内容
4. **AI 分析** — 先设置 DeepSeek API Key，选中书籍后使用快捷按钮或自由提问

## 数据库

数据存储在 `~/Library/Application Support/BookAnalyzer/book_analyzer.db`

### 核心表结构

- `books` — 书籍信息 (含 `source` 字段标识来源平台)
- `chapters` — 章节内容
- `rank_books` — 排行榜缓存

## 注意事项

- 首次启动会自动清除旧数据并抓取番茄新书榜
- API Key 保存在 `config.json`（已被 .gitignore 排除）
- 七猫排行榜需要逆向客户端 API，暂未实现
