"""终极方案：利用 Playwright + 摄像头渲染 + 字形轮廓比对 解码字体"""
from playwright.sync_api import sync_playwright
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen
import io, json, os, hashlib

OUTPUT_PATH = os.path.join(os.path.dirname(__file__), "font_map.json")

# 1. 下载自定义字体
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto("https://fanqienovel.com/reader/7636349074341380670", wait_until="networkidle")
    page.wait_for_timeout(3000)

    chapter_text = page.evaluate("""() => {
        const el = document.querySelector('.muye-reader-content');
        return el ? el.textContent : '';
    }""")

    font_urls = page.evaluate("""() => performance.getEntriesByType("resource")
        .filter(r => r.name.includes("woff2")).map(r => r.name)""")
    target = [u for u in font_urls if "-700" in u][0]
    data = page.evaluate("""async (url) => {
        const r = await fetch(url); return [...new Uint8Array(await r.arrayBuffer())];
    }""", target)
    browser.close()

# 2. 解析字体 extract glyph轮廓
custom = TTFont(io.BytesIO(bytes(data)))
cmap = custom.getBestCmap()
c_cs = custom["CFF "].cff.topDictIndex[0].CharStrings
pua_mappings = {k: v for k, v in cmap.items() if 0xE000 <= k <= 0xF8FF}

# 3. 用绘制命令做匹配（先decompile展开subroutines）
print("提取所有PUA glyph绘制命令...")
pua_drawings = {}
for pua_code, glyph_name in pua_mappings.items():
    if glyph_name in c_cs:
        try:
            cs = c_cs[glyph_name]
            cs.decompile()
            pen = RecordingPen()
            cs.draw(pen)
            # 用绘制指令的MD5作为唯一指纹
            drawing_str = str(pen.value)
            fp = hashlib.md5(drawing_str.encode()).hexdigest()
            pua_drawings[fp] = (pua_code, glyph_name, drawing_str)
        except:
            pass

print(f"PUA绘制指纹: {len(pua_drawings)}")

# 4. 同样从 Noto 字体提取
noto = TTFont("/tmp/adobe_font/OTF/SimplifiedChinese/SourceHanSansSC-Bold.otf")
n_cs = noto["CFF "].cff.topDictIndex[0].CharStrings
n_cmap = noto.getBestCmap()

print("提取Noto CJK绘制命令...")
noto_drawings = {}
for code in range(0x4E00, 0x9FFF + 1):
    if code in n_cmap:
        gn = n_cmap[code]
        if gn in n_cs:
            try:
                cs = n_cs[gn]
                cs.decompile()
                pen = RecordingPen()
                cs.draw(pen)
                drawing_str = str(pen.value)
                fp = hashlib.md5(drawing_str.encode()).hexdigest()
                if fp not in noto_drawings:
                    noto_drawings[fp] = []
                noto_drawings[fp].append(code)
            except:
                pass

print(f"Noto绘制指纹: {len(noto_drawings)}")

# 5. 匹配
print("\n=== 匹配 ===")
mapping = {}
for fp, (pua_code, glyph_name, drawing) in pua_drawings.items():
    if fp in noto_drawings:
        cjk_code = noto_drawings[fp][0]
        mapping[chr(pua_code)] = chr(cjk_code)

print(f"匹配: {len(mapping)} / {len(pua_drawings)}")

if mapping:
    test = "故纯属虚构"
    decoded = ''.join(mapping.get(c, c) for c in test)
    print(f"\n测试: {test} -> {decoded}")

    decoded_chapter = ''.join(mapping.get(c, c) for c in chapter_text)
    print(f"\n章节 (前300字): {decoded_chapter[:300]}")

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)
    print(f"\n✅ 已保存: {OUTPUT_PATH}")

custom.close()
noto.close()
