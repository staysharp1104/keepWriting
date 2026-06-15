from playwright.sync_api import sync_playwright
from fontTools.ttLib import TTFont
import io, json, os

OUTPUT_PATH = os.path.join(os.path.dirname(__file__), "font_map.json")

# 下载自定义字体
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto("https://fanqienovel.com/reader/7636349074341380670", wait_until="networkidle")
    page.wait_for_timeout(3000)
    chapter_text = page.evaluate("""() => { const el = document.querySelector('.muye-reader-content'); return el ? el.textContent : ''; }""")
    font_urls = page.evaluate("""() => performance.getEntriesByType("resource").filter(r => r.name.includes("woff2")).map(r => r.name)""")
    target_url = [u for u in font_urls if "-500" in u][0]
    print(f"字体: {target_url.split('/')[-1]}")
    data = page.evaluate("""async (url) => { const r = await fetch(url); return [...new Uint8Array(await r.arrayBuffer())] }""", target_url)
    browser.close()

custom = TTFont(io.BytesIO(bytes(data)))
noto = TTFont("/tmp/NotoSansSC-Bold.woff2")

c_cs = custom["CFF "].cff.topDictIndex[0].CharStrings
n_cs = noto["CFF "].cff.topDictIndex[0].CharStrings

cmap = custom.getBestCmap()
n_cmap = noto.getBestCmap()
pua_mappings = {k: v for k, v in cmap.items() if 0xE000 <= k <= 0xF8FF}

print(f"自定义 PUA: {len(pua_mappings)}")
print(f"Noto CJK: {len([k for k in n_cmap if 0x4E00 <= k <= 0x9FFF])}")

print("\n构建Noto反向索引 (解压charstring)...")
noto_by_program = {}
# 只处理CJK字符
for code in range(0x4E00, 0x9FFF + 1):
    if code in n_cmap:
        glyph_name = n_cmap[code]
        if glyph_name in n_cs:
            try:
                n_cs[glyph_name].decompile()
                # 用bytecode作为key（已经decompile后包含了所有subroutine展开）
                prog = n_cs[glyph_name].getBytes()
                if prog not in noto_by_program:
                    noto_by_program[prog] = []
                noto_by_program[prog].append(code)
            except:
                pass

print(f"Noto 唯一程序: {len(noto_by_program)}")

print("\n开始PUA匹配...")
pua_to_cjk = {}
for pua_code, glyph_name in pua_mappings.items():
    if glyph_name in c_cs:
        try:
            c_cs[glyph_name].decompile()
            prog = c_cs[glyph_name].getBytes()
            if prog in noto_by_program:
                pua_to_cjk[pua_code] = noto_by_program[prog][0]
        except:
            pass

print(f"匹配: {len(pua_to_cjk)} / {len(pua_mappings)}")

if len(pua_to_cjk) > 0:
    mapping = {chr(pua): chr(cjk) for pua, cjk in pua_to_cjk.items()}

    test = "故纯属虚构"
    decoded = ''.join(mapping.get(c, c) for c in test)
    print(f"\n测试: {test} -> {decoded}")

    decoded_chapter = ''.join(mapping.get(c, c) for c in chapter_text)
    print(f"\n章节 (前300字):")
    print(decoded_chapter[:300])

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)
    print(f"\n✅ 已保存: {OUTPUT_PATH} ({len(mapping)} 个)")
else:
    print("\n❌ 未匹配")

custom.close()
noto.close()
