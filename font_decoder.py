# -*- coding: utf-8 -*-
"""
字体内码解码器

用法:
    from font_decoder import decode_pua_text

    text = ""  # 包含 PUA 乱码的文本
    decoded = decode_pua_text(text)
    print(decoded)  # 输出: 以他对那个
"""
import json
import os

FONT_MAP_PATH = os.path.join(os.path.dirname(__file__), "font_map.json")

_font_map = None


def load_font_map():
    """加载字体映射表（懒加载，只加载一次）"""
    global _font_map
    if _font_map is not None:
        return _font_map
    if not os.path.exists(FONT_MAP_PATH):
        print(f"[WARN] 字体映射文件不存在: {FONT_MAP_PATH}")
        _font_map = {}
        return _font_map
    with open(FONT_MAP_PATH, "r", encoding="utf-8") as f:
        _font_map = json.load(f)
    print(f"[INFO] 已加载字体映射表: {len(_font_map)} 个字符")
    return _font_map


def decode_pua_text(text):
    """
    将包含 PUA 乱码的文本解码为正常汉字

    PUA (Private Use Area) 是 U+E000~U+F8FF 范围内的 Unicode 码位，
    番茄小说用这些码位编码实际汉字来防爬虫。

    此函数逐字符查表，将 PUA 字符替换为对应的正常汉字，
    非 PUA 字符（标点、英文字母、已匹配的汉字等）保持不变。
    """
    if not text:
        return text
    mapping = load_font_map()
    if not mapping:
        return text

    # 逐字符替换
    result = []
    for ch in text:
        decoded = mapping.get(ch)
        if decoded is not None:
            result.append(decoded)
        else:
            result.append(ch)
    return "".join(result)
