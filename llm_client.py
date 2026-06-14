# -*- coding: utf-8 -*-
"""
DeepSeek API 客户端

支持流式对话请求，用于拆书 AI 分析功能。
"""
import json
import os
from openai import OpenAI

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def load_config():
    """加载 API 配置"""
    if not os.path.exists(CONFIG_PATH):
        return {"deepseek_api_key": ""}
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_api_key(api_key):
    """保存 API Key 到配置文件"""
    config = load_config()
    config["deepseek_api_key"] = api_key.strip()
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=4)


def get_api_key():
    """获取 API Key"""
    return load_config().get("deepseek_api_key", "")


def has_api_key():
    """检查是否已配置 API Key"""
    key = get_api_key()
    return bool(key and len(key) > 10)


def chat_stream(messages):
    """
    流式调用 DeepSeek API

    :param messages: 消息列表，格式：[{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]
    :yield: 逐块返回生成的文本
    """
    key = get_api_key()
    if not key:
        yield "错误：未配置 DeepSeek API Key，请先点击「设置 API Key」按钮输入密钥。"
        return

    client = OpenAI(
        api_key=key,
        base_url="https://api.deepseek.com"
    )

    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=messages,
            stream=True,
            temperature=0.7,
            max_tokens=4096,
        )

        for chunk in response:
            if chunk.choices and len(chunk.choices) > 0:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    yield delta.content

    except Exception as e:
        yield f"\n\n[API 调用出错] {str(e)}"
