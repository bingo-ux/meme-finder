#!/usr/bin/env python3
"""用 Pillow 按实际界面样式生成 README 截图（本环境 Chrome headless 无法出图）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SHOT = ROOT / "screenshots"

PAPER = (243, 236, 216)
INK = (22, 20, 16)
INK_SOFT = (90, 83, 72)
CARD = (255, 250, 241)
ACCENT = (226, 60, 29)
CHIP = (255, 226, 122)
DOT = (22, 20, 16, 28)

CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
CJK_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
LATIN = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
LATIN_NARROW = "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf"

# Noto Sans CJK TTC: 0 JP, 1 KR, 2 SC, 3 TC, 4 HK (typical order)
SC = 2

CARDS = [
    ("#2b2118", "#f3ecd8", "MONDAY", "又是周一", "Monday Mood GIF"),
    ("#1a1a1a", "#f0e6c8", "DEAD INSIDE", "生无可恋", "Dead Inside Stare"),
    ("#16332a", "#d7f5e6", "AT WORK", "人在工位", "Office Tired"),
    ("#4a2a12", "#ffe0c2", "NEED COFFEE", "先喝一口", "Need Coffee First"),
    ("#3b1020", "#ffd0dc", "CRINGE", "社死现场", "Socially Awkward Moment"),
    ("#102033", "#d6e8ff", "HIDING", "钻进地缝", "Want To Disappear"),
    ("#7a2a12", "#ffe27a", "YAY", "心花怒放", "Overjoyed Happy Dance"),
    ("#1c3a12", "#e3f7c8", "WEEKEND?", "周末呢", "Where Is The Weekend"),
]


def font(path: str, size: int, index: int | None = None) -> ImageFont.FreeTypeFont:
    kwargs = {"size": size}
    if index is not None:
        kwargs["index"] = index
    return ImageFont.truetype(path, **kwargs)


def f_cjk_b(size: int) -> ImageFont.FreeTypeFont:
    return font(CJK_BOLD, size, SC)


def f_cjk(size: int) -> ImageFont.FreeTypeFont:
    return font(CJK_REG, size, SC)


def f_latin(size: int) -> ImageFont.FreeTypeFont:
    try:
        return font(LATIN_NARROW, size)
    except OSError:
        return font(LATIN, size)


def dotted_bg(w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w, h), PAPER)
    px = img.load()
    for y in range(8, h, 18):
        for x in range(8, w, 18):
            px[x, y] = (226, 220, 200)
    return img


def shadow_rect(draw: ImageDraw.ImageDraw, box, fill, outline=INK, width=3, shadow=5, radius=8):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow), radius=radius, fill=INK)
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def text_size(draw, text, font_obj):
    box = draw.textbbox((0, 0), text, font=font_obj)
    return box[2] - box[0], box[3] - box[1]


def wrap_center(draw, xy, text, font_obj, fill, stroke_width=0, stroke_fill=None):
    draw.text(xy, text, font=font_obj, fill=fill, anchor="mm", stroke_width=stroke_width, stroke_fill=stroke_fill)


def meme_thumb(size: int, bg, fg, top: str, bottom: str) -> Image.Image:
    img = Image.new("RGB", (size, size), bg)
    d = ImageDraw.Draw(img)
    # shrink english if long
    size_top = 42 if len(top) > 10 else 50
    wrap_center(d, (size // 2, int(size * 0.42)), top, f_latin(size_top), fg, 3, (0, 0, 0))
    wrap_center(d, (size // 2, int(size * 0.66)), bottom, f_cjk_b(36), fg, 2, (0, 0, 0))
    return img


def draw_chrome(draw: ImageDraw.ImageDraw, w: int, include_results: bool) -> int:
    """Draw header + search. Returns y after the search block."""
    # stamp
    cx, cy, r = 120, 118, 32
    draw.ellipse((cx - r + 3, cy - r - 6, cx + r + 3, cy + r - 6), outline=ACCENT, width=3)
    draw.text((cx, cy - 4), "MEME", font=f_latin(15), fill=ACCENT, anchor="mm")

    draw.text((168, 86), "梗图助手", font=f_cjk_b(64), fill=INK, anchor="lm")
    draw.text((168, 150), "说出心情或场景，找到对味的那张图。", font=f_cjk(18), fill=INK_SOFT, anchor="lm")

    status = "未配置大模型 key，将用内置词典把心情转成搜索词。配上 DeepSeek 等兼容接口后，关键词会更准。"
    if include_results:
        status = "未配置大模型 key，将用内置词典把心情转成搜索词。配上 DeepSeek 等兼容接口后，关键词会更准。"
    draw.text((80, 196), status, font=f_cjk(14), fill=INK_SOFT, anchor="lm")

    # search box
    box = (80, 230, 980, 318)
    shadow_rect(draw, box, CARD, radius=6, shadow=5)
    placeholder = "周一上班，生无可恋" if include_results else "例如：周一上班，生无可恋……"
    color = INK if include_results else (140, 133, 118)
    draw.text((100, 274), placeholder, font=f_cjk(18), fill=color, anchor="lm")

    btn = (1000, 230, 1200, 318)
    shadow_rect(draw, btn, ACCENT, radius=6, shadow=5)
    draw.text((1100, 274), "找梗图", font=f_cjk_b(20), fill=CARD, anchor="mm")

    chips = ["周一上班，生无可恋", "被夸奖后心花怒放", "社死，想钻地缝", "weekend is over", "今天也要加油鸭", "deadline 将至，开始摸鱼"]
    x, y = 80, 350
    for label in chips:
        tw, th = text_size(draw, label, f_cjk(13))
        pad_x, pad_y = 14, 8
        wbox = (x, y, x + tw + pad_x * 2, y + th + pad_y * 2)
        # chip shadow 2px
        draw.rounded_rectangle((wbox[0] + 2, wbox[1] + 2, wbox[2] + 2, wbox[3] + 2), radius=20, fill=INK)
        fill = (255, 212, 77) if include_results and label.startswith("周一") else CHIP
        draw.rounded_rectangle(wbox, radius=20, fill=fill, outline=INK, width=2)
        draw.text((x + pad_x, y + pad_y - 1), label, font=f_cjk(13), fill=INK)
        x = wbox[2] + 12
    return 410


def draw_footer(draw, w, y):
    draw.text((80, y), "图片来自 GIPHY，请遵守其使用条款。Powered by GIPHY.", font=f_cjk(13), fill=INK_SOFT, anchor="lm")
    draw.text((80, y + 24), "本地运行的小工具，不会保存你的搜索记录。", font=f_cjk(13), fill=(140, 133, 118), anchor="lm")


def make_home() -> Image.Image:
    img = dotted_bg(1280, 900)
    draw = ImageDraw.Draw(img)
    y = draw_chrome(draw, 1280, include_results=False)
    draw_footer(draw, 1280, 780)
    return img


def make_results() -> Image.Image:
    img = dotted_bg(1280, 1680)
    draw = ImageDraw.Draw(img)
    y = draw_chrome(draw, 1280, include_results=True)

    # meta
    meta = (80, y + 16, 1200, y + 110)
    draw.rounded_rectangle(meta, radius=6, outline=INK, width=2)
    # dashed-like by overlay is hard; a light card is fine
    draw.rounded_rectangle(meta, radius=6, fill=CARD, outline=INK, width=2)
    draw.text((96, y + 38), "内置词典生成的搜索词  ·  共 8 张", font=f_cjk_b(14), fill=INK, anchor="lm")
    tags = ["周一上班，生无可恋", "monday blues", "dead inside at work", "don't want to work"]
    tx = 96
    ty = y + 70
    for t in tags:
        tw, th = text_size(draw, t, f_cjk(12))
        box = (tx, ty, tx + tw + 16, ty + th + 8)
        draw.rounded_rectangle(box, radius=12, fill=INK)
        draw.text((tx + 8, ty + 3), t, font=f_cjk(12), fill=PAPER)
        tx = box[2] + 8

    # cards 4x2
    grid_y = y + 140
    cols = 4
    gap = 20
    left = 80
    right = 1200
    card_w = (right - left - gap * (cols - 1)) // cols
    thumb_h = card_w
    body_h = 118
    card_h = thumb_h + body_h

    for i, (bg, fg, top, bottom, title) in enumerate(CARDS):
        c, r = i % cols, i // cols
        x0 = left + c * (card_w + gap)
        y0 = grid_y + r * (card_h + gap)
        x1, y1 = x0 + card_w, y0 + card_h
        shadow_rect(draw, (x0, y0, x1, y1), CARD, radius=8, shadow=5)
        thumb = meme_thumb(thumb_h, bg, fg, top, bottom)
        # place thumb, then cover any overflow with a line
        img.paste(thumb, (x0, y0))
        # redraw right/bottom border over thumb edges
        d2 = ImageDraw.Draw(img)
        d2.rectangle((x0, y0 + thumb_h, x1, y0 + thumb_h + 3), fill=INK)
        d2.rectangle((x0, y0, x0 + 3, y0 + thumb_h), fill=INK)
        d2.rectangle((x1 - 3, y0, x1, y0 + thumb_h), fill=INK)
        d2.rectangle((x0, y0, x1, y0 + 3), fill=INK)
        d2.text((x0 + 12, y0 + thumb_h + 16), title, font=f_cjk(13), fill=INK_SOFT)
        # action buttons
        labels = ["复制图片", "复制链接", "下载"]
        bw = (card_w - 24 - 12) // 3
        by = y0 + thumb_h + 52
        for j, lab in enumerate(labels):
            bx = x0 + 12 + j * (bw + 6)
            d2.rounded_rectangle((bx, by, bx + bw, by + 32), radius=4, fill=(255, 255, 255), outline=INK, width=2)
            d2.text((bx + bw / 2, by + 16), lab, font=f_cjk_b(11), fill=INK, anchor="mm")

    footer_y = grid_y + 2 * (card_h + gap) + 24
    draw_footer(ImageDraw.Draw(img), 1280, footer_y)
    # crop extra whitespace if footer sits high
    bottom = min(img.height, footer_y + 80)
    return img.crop((0, 0, 1280, bottom))


def main() -> None:
    SHOT.mkdir(exist_ok=True)
    home = make_home()
    results = make_results()
    home_path = SHOT / "home.png"
    results_path = SHOT / "results.png"
    home.save(home_path, "PNG", optimize=True)
    results.save(results_path, "PNG", optimize=True)
    print(f"wrote {home_path} {home.size} {home_path.stat().st_size} bytes")
    print(f"wrote {results_path} {results.size} {results_path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
