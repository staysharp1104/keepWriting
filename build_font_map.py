# -*- coding: utf-8 -*-
"""使用fonttools直接比对字体轮廓，建立PUA→Unicode映射"""
from playwright.sync_api import sync_playwright
from fontTools.ttLib import TTFont
import json, io, os

def get_glyph_signature(font, glyph_name):
    """提取glyph的签名（轮廓点哈希），用于比对"""
    glyf = font.get('glyf')
    if not glyf or glyph_name not in glyf:
        return None
    glyph = glyf[glyph_name]
    if glyph.numberOfContours <= 0:
        return None
    
    coords, ends = glyph.getCoordinates(glyf)
    # 归一化坐标
    xs = [p[0] for p in coords]
    ys = [p[1] for p in coords]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w = max_x - min_x or 1
    h = max_y - min_y or 1
    
    # 创建签名：将轮廓点归一化到100x100网格的投影
    nx, ny = 20, 20
    h_proj = [0]*ny
    v_proj = [0]*nx
    for (x, y) in coords:
        ix = int((x - min_x) / w * (nx-1))
        iy = int((y - min_y) / h * (ny-1))
        h_proj[iy] += 1
        v_proj[ix] += 1
    
    return {
        'contours': glyph.numberOfContours,
        'points': len(coords),
        'w': w, 'h': h,
        'h_proj': h_proj,
        'v_proj': v_proj
    }

def signature_distance(s1, s2):
    """计算两个glyph签名的差异"""
    if s1['contours'] != s2['contours']:
        return 999999
    td = abs(s1['points'] - s2['points'])
    if td > max(s1['points'], s2['points']) * 0.3:
        return 999999
        
    hd = sum(abs(h1-h2) for h1, h2 in zip(s1['h_proj'], s2['h_proj']))
    vd = sum(abs(v1-v2) for v1, v2 in zip(s1['v_proj'], s2['v_proj']))
    
    # 宽高比差异
    ar1 = s1['w'] / max(s1['h'], 1)
    ar2 = s2['w'] / max(s2['h'], 1)
    ad = abs(ar1 - ar2) * 100
    
    return td * 5 + hd + vd + ad

def build_mapping(save_path="font_map.json"):
    # 1. 下载自定义字体
    print("下载自定义字体...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("https://fanqienovel.com/reader/7636349074341380670", wait_until="networkidle")
        page.wait_for_timeout(3000)
        
        font_data = page.evaluate("""async () => {
            const e = performance.getEntriesByType('resource').find(u => u.name.includes('.woff2'));
            const r = await fetch(e.name); const b = await r.arrayBuffer();
            return Array.from(new Uint8Array(b));
        }""")
        browser.close()
    
    custom_font = TTFont(io.BytesIO(bytes(font_data)))
    cmap = custom_font.getBestCmap()
    
    # 2. 加载系统PingFang字体作为参考
    pingfang_path = "/System/Library/Fonts/PingFang.ttc"
    if not os.path.exists(pingfang_path):
        # 查找其他系统字体
        import subprocess
        r = subprocess.run(["find", "/System/Library/Fonts", "-name", "*.ttc", "-o", "-name", "*.ttf"], 
                         capture_output=True, text=True)
        fonts = [f for f in r.stdout.strip().split("\n") if f and ("PingFang" in f or "STHeiti" in f)]
        pingfang_path = fonts[0] if fonts else None
    
    if not pingfang_path or not os.path.exists(pingfang_path):
        print("找不到系统字体文件，使用简化的canvas方法...")
        return build_mapping_canvas(save_path)
    
    print(f"加载参考字体: {pingfang_path}")
    ref_font = TTFont(pingfang_path, fontNumber=0)
    ref_cmap = ref_font.getBestCmap()
    ref_glyf = ref_font.get('glyf')
    
    # 3. 提取自定义字体中所有PUA glyph的签名
    pua_signatures = {}
    for code, glyph_name in cmap.items():
        if 0xE000 <= code <= 0xF8FF:
            sig = get_glyph_signature(custom_font, glyph_name)
            if sig:
                pua_signatures[code] = sig
    
    print(f"PUA glyphs: {len(pua_signatures)}")
    
    # 4. 提取参考字体中常用汉字的签名
    common_cjk = list(range(0x4E00, 0x9FFF))
    ref_signatures = {}
    for code in common_cjk:
        if code in ref_cmap:
            glyph_name = ref_cmap[code]
            sig = get_glyph_signature(ref_font, glyph_name)
            if sig:
                ref_signatures[code] = sig
    
    print(f"Reference CJK glyphs: {len(ref_signatures)}")
    
    # 5. 比对建立映射
    mapping = {}
    for pua_code, pua_sig in pua_signatures.items():
        best = None
        best_score = 999999
        for ref_code, ref_sig in ref_signatures.items():
            score = signature_distance(pua_sig, ref_sig)
            if score < best_score:
                best_score = score
                best = ref_code
        if best and best_score < 3000:
            mapping[pua_code] = chr(best)
    
    print(f"建立映射: {len(mapping)}")
    
    for code, char in list(mapping.items())[:15]:
        print(f"  U+{code:04X} -> U+{ord(char):04X} ({char})")
    
    with open(save_path, "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False)
    print(f"已保存到 {save_path}")
    
    custom_font.close()
    ref_font.close()
    return mapping

def build_mapping_canvas(save_path="font_map.json"):
    """备用方案：使用Playwright canvas"""
    print("备用方案暂未实现")
    return {}

if __name__ == "__main__":
    build_mapping()
