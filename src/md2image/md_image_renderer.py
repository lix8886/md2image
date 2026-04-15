#!/usr/bin/env python3
"""
md_image_renderer.py
====================
将 Markdown 文本渲染为 PIL 图片，并支持灵活的图片合成布局。

Markdown 支持：
  H1–H6 标题 | 粗体 | 斜体 | 粗斜体 | 行内代码 | 围栏代码块
  无序/有序列表（嵌套）| 引用块 | 水平线 | 表格（含对齐）| 段落

合成布局：
  • 横向拼接 + 顶部/底部 Markdown 文本 + 顶部/底部图片描述
  • 竖向拼接 + 左侧/右侧 Markdown 文本 + 左侧/右侧图片描述

依赖：Pillow >= 9.0
"""

from __future__ import annotations

import os
import re
import sys
from importlib.resources import files
from typing import List, Optional, Tuple, Dict, Union

from PIL import Image, ImageDraw, ImageFont

# ═══════════════════════════════════════════════════════════════
# 1. THEMES
# ═══════════════════════════════════════════════════════════════

_FONT_NAMES = [
    "AlibabaPuHuiTi-3-35-Light.ttf",
]

_font_module = "md2image.fonts"

THEMES: Dict[str, dict] = {
    "default": dict(
        bg="#FFFFFF", text="#24292E",
        h1="#0D1117", h2="#0D1117", h3="#1A1A2E",
        h4="#24292E", h5="#24292E", h6="#6A737D",
        code_bg="#F6F8FA", code_text="#24292E", code_border="#D1D5DA",
        quote_bar="#0366D6", quote_text="#6A737D", quote_bg="#F6F8FA",
        hr="#E1E4E8", link="#0366D6",
        table_border="#DFE2E5", table_head_bg="#F6F8FA", table_alt="#FAFBFC",
        desc_bg="#2D3748", desc_text="#FFFFFF", bullet="#586069",
        padding=40, font_size=16, line_height_ratio=1.75,
        h_sizes={1: 36, 2: 28, 3: 22, 4: 18, 5: 16, 6: 14},
        h_top={1: 24, 2: 20, 3: 16, 4: 12, 5: 10, 6: 8},
        h_bot={1: 12, 2: 10, 3: 8, 4: 6, 5: 4, 6: 4},
        code_size=14, para_gap=14, list_indent=22, quote_pad=14,
    ),
    "dark": dict(
        bg="#0D1117", text="#C9D1D9",
        h1="#FFFFFF", h2="#E6EDF3", h3="#E6EDF3",
        h4="#C9D1D9", h5="#C9D1D9", h6="#8B949E",
        code_bg="#161B22", code_text="#E6EDF3", code_border="#30363D",
        quote_bar="#3B82F6", quote_text="#8B949E", quote_bg="#161B22",
        hr="#30363D", link="#58A6FF",
        table_border="#30363D", table_head_bg="#161B22", table_alt="#0D1117",
        desc_bg="#1C2128", desc_text="#E6EDF3", bullet="#8B949E",
        padding=40, font_size=16, line_height_ratio=1.75,
        h_sizes={1: 36, 2: 28, 3: 22, 4: 18, 5: 16, 6: 14},
        h_top={1: 24, 2: 20, 3: 16, 4: 12, 5: 10, 6: 8},
        h_bot={1: 12, 2: 10, 3: 8, 4: 6, 5: 4, 6: 4},
        code_size=14, para_gap=14, list_indent=22, quote_pad=14,
    ),
    "warm": dict(
        bg="#FDF6E3", text="#4A3728",
        h1="#2C1810", h2="#3D2314", h3="#4A2C1A",
        h4="#5C3317", h5="#6B3A1F", h6="#8B4513",
        code_bg="#EEE8D5", code_text="#657B83", code_border="#C8B89A",
        quote_bar="#CB4B16", quote_text="#839496", quote_bg="#EEE8D5",
        hr="#D4C4A8", link="#268BD2",
        table_border="#C8B89A", table_head_bg="#EEE8D5", table_alt="#F5EDDA",
        desc_bg="#4A3728", desc_text="#FDF6E3", bullet="#8B4513",
        padding=40, font_size=16, line_height_ratio=1.75,
        h_sizes={1: 36, 2: 28, 3: 22, 4: 18, 5: 16, 6: 14},
        h_top={1: 24, 2: 20, 3: 16, 4: 12, 5: 10, 6: 8},
        h_bot={1: 12, 2: 10, 3: 8, 4: 6, 5: 4, 6: 4},
        code_size=14, para_gap=14, list_indent=22, quote_pad=14,
    ),
}


# ═══════════════════════════════════════════════════════════════
# 2. FONT MANAGEMENT
# ═══════════════════════════════════════════════════════════════

_fcache: Dict[tuple, ImageFont.FreeTypeFont] = {}


def _find_font(style: str) -> Optional[str]:
    # Try package fonts first (works when installed as a package)
    for name in _FONT_NAMES:
        try:
            path = str(files(_font_module).joinpath(name))
            if os.path.exists(path):
                return path
        except Exception:
            pass
    # Fallback: try relative path (for development / direct script usage)
    for name in _FONT_NAMES:
        p = os.path.join(os.path.dirname(__file__), "fonts", name)
        if os.path.exists(p):
            return p
    return None


def get_font(style: str = "regular", size: int = 16) -> ImageFont.FreeTypeFont:
    key = (style, size)
    if key not in _fcache:
        path = _find_font(style)
        if path:
            try:
                _fcache[key] = ImageFont.truetype(path, size)
                return _fcache[key]
            except Exception:
                pass
        _fcache[key] = ImageFont.load_default()
    return _fcache[key]


def fh(font: ImageFont.FreeTypeFont) -> int:
    """Font line height in pixels."""
    try:
        bb = font.getbbox("Ag|Q")
        return bb[3] - bb[1]
    except Exception:
        return font.getsize("A")[1]


def fw(font: ImageFont.FreeTypeFont, text: str) -> float:
    """Text pixel width."""
    if not text:
        return 0.0
    try:
        return font.getlength(text)
    except Exception:
        return float(font.getsize(text)[0])


def hex2rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# ═══════════════════════════════════════════════════════════════
# 3. INLINE PARSING & RENDERING
# ═══════════════════════════════════════════════════════════════

class Span:
    __slots__ = ("text", "bold", "italic", "code", "link")

    def __init__(self, text: str, bold: bool = False, italic: bool = False,
                 code: bool = False, link: str = ""):
        self.text = text
        self.bold = bold
        self.italic = italic
        self.code = code
        self.link = link


_INLINE_RE = re.compile(
    r'(\*\*\*|___)(.+?)\1'
    r'|(\*\*|__)(.+?)\3'
    r'|(\*|_)(.+?)\5'
    r'|`(.+?)`'
    r'|\[([^\]]+)\]\(([^)]+)\)'
    r'|(\\\*|\\_|\\`|\\\\)'
    r'|([^`*_\[\\]+|\[(?!\w)|\\.)',
    re.DOTALL,
)


def parse_inline(raw: str) -> List[Span]:
    spans: List[Span] = []
    for m in _INLINE_RE.finditer(raw):
        g = m.groups()
        if   g[1]  is not None: spans.append(Span(g[1],  bold=True, italic=True))
        elif g[3]  is not None: spans.append(Span(g[3],  bold=True))
        elif g[5]  is not None: spans.append(Span(g[5],  italic=True))
        elif g[6]  is not None: spans.append(Span(g[6],  code=True))
        elif g[7]  is not None: spans.append(Span(g[7],  link=g[8]))
        elif g[9]  is not None: spans.append(Span(g[9][1:]))
        elif g[10] is not None: spans.append(Span(g[10]))
    return spans


class Token:
    __slots__ = ("text", "font", "color", "code_bg", "link")

    def __init__(self, text: str, font, color: str,
                 code_bg: bool = False, link: str = ""):
        self.text = text
        self.font = font
        self.color = color
        self.code_bg = code_bg
        self.link = link


def _spans_to_tokens(spans: List[Span], base_size: int, theme: dict,
                     color_override: Optional[str] = None) -> List[Token]:
    tokens: List[Token] = []
    for sp in spans:
        if sp.code:
            f = get_font("mono", base_size - 2)
            c = theme["code_text"]
        elif sp.bold and sp.italic:
            f = get_font("bold_italic", base_size)
            c = color_override or theme["text"]
        elif sp.bold:
            f = get_font("bold", base_size)
            c = color_override or theme["text"]
        elif sp.italic:
            f = get_font("italic", base_size)
            c = color_override or theme["text"]
        elif sp.link:
            f = get_font("regular", base_size)
            c = theme["link"]
        else:
            f = get_font("regular", base_size)
            c = color_override or theme["text"]
        tokens.append(Token(sp.text, f, c, code_bg=sp.code, link=sp.link))
    return tokens


def _wrap_tokens(tokens: List[Token], max_w: int) -> List[List[Token]]:
    lines: List[List[Token]] = []
    cur: List[Token] = []
    cur_w = 0.0

    def flush():
        nonlocal cur, cur_w
        if cur:
            lines.append(cur)
        cur, cur_w = [], 0.0

    for tok in tokens:
        segs = re.split(r'(\s+)', tok.text)
        for seg in segs:
            if not seg:
                continue
            is_space = bool(re.match(r'^\s+$', seg))
            w = fw(tok.font, seg)
            if not is_space and cur_w + w > max_w and cur:
                if cur and re.match(r'^\s+$', cur[-1].text):
                    cur.pop()
                flush()
            if is_space and not cur:
                continue
            cur.append(Token(seg, tok.font, tok.color, tok.code_bg, tok.link))
            cur_w += w

    flush()
    return lines


def render_inline(
    draw: Optional[ImageDraw.ImageDraw],
    tokens: List[Token],
    x: int, y: int, max_w: int, line_h: int,
    theme: dict, align: str = "left",
) -> int:
    """Render (or measure if draw=None) inline tokens. Returns pixel height."""
    lines = _wrap_tokens(tokens, max_w)
    if not lines:
        return line_h

    start_y = y
    for line in lines:
        line_w = sum(fw(t.font, t.text) for t in line)
        if align == "center":
            cx = x + (max_w - line_w) / 2
        elif align == "right":
            cx = x + max_w - line_w
        else:
            cx = float(x)

        if draw is not None:
            for tok in line:
                tw = fw(tok.font, tok.text)
                if tok.code_bg:
                    th = fh(tok.font)
                    draw.rectangle(
                        [int(cx) - 2, y, int(cx + tw) + 2, y + th + 4],
                        fill=theme["code_bg"], outline=theme["code_border"],
                    )
                draw.text((int(cx), y), tok.text, font=tok.font, fill=tok.color)
                if tok.link:
                    draw.line(
                        [int(cx), y + fh(tok.font) + 1,
                         int(cx + tw), y + fh(tok.font) + 1],
                        fill=tok.color, width=1,
                    )
                cx += tw
        y += line_h

    return y - start_y


# ═══════════════════════════════════════════════════════════════
# 4. BLOCK TYPES
# ═══════════════════════════════════════════════════════════════

class Block:
    def height(self, w: int, theme: dict) -> int:
        raise NotImplementedError

    def render(self, draw: ImageDraw.ImageDraw,
               x: int, y: int, w: int, theme: dict) -> int:
        raise NotImplementedError


class HeadingBlock(Block):
    def __init__(self, level: int, spans: List[Span]):
        self.level = level
        self.spans = spans

    def _setup(self, theme: dict):
        sz = theme["h_sizes"][self.level]
        color = theme[f"h{self.level}"]
        font = get_font("bold", sz)
        lh = int(fh(font) * theme["line_height_ratio"])
        tokens = _spans_to_tokens(self.spans, sz, theme, color_override=color)
        for t in tokens:
            if not t.code_bg:
                t.font = font
                t.color = color
        return lh, tokens

    def height(self, w: int, theme: dict) -> int:
        lh, tokens = self._setup(theme)
        lines = _wrap_tokens(tokens, w)
        top = theme["h_top"][self.level]
        bot = theme["h_bot"][self.level]
        extra = 6 if self.level <= 2 else 0
        return top + max(1, len(lines)) * lh + bot + extra

    def render(self, draw, x, y, w, theme) -> int:
        lh, tokens = self._setup(theme)
        top = theme["h_top"][self.level]
        bot = theme["h_bot"][self.level]
        h = render_inline(draw, tokens, x, y + top, w, lh, theme)
        extra = 0
        if self.level <= 2:
            ry = y + top + h + 4
            draw.line([x, ry, x + w, ry], fill=theme["hr"], width=1)
            extra = 6
        return top + h + bot + extra


class ParagraphBlock(Block):
    def __init__(self, spans: List[Span]):
        self.spans = spans

    def _setup(self, theme: dict):
        sz = theme["font_size"]
        lh = int(fh(get_font("regular", sz)) * theme["line_height_ratio"])
        return sz, lh, _spans_to_tokens(self.spans, sz, theme)

    def height(self, w: int, theme: dict) -> int:
        sz, lh, tokens = self._setup(theme)
        lines = _wrap_tokens(tokens, w)
        return max(1, len(lines)) * lh + theme["para_gap"]

    def render(self, draw, x, y, w, theme) -> int:
        sz, lh, tokens = self._setup(theme)
        h = render_inline(draw, tokens, x, y, w, lh, theme)
        return h + theme["para_gap"]


class HRBlock(Block):
    def height(self, w, theme) -> int:
        return 28

    def render(self, draw, x, y, w, theme) -> int:
        draw.line([x, y + 12, x + w, y + 12], fill=theme["hr"], width=2)
        return 28


class CodeBlock(Block):
    def __init__(self, code: str, lang: str = ""):
        self.code = code
        self.lang = lang
        lines = code.split("\n")
        while lines and not lines[-1].strip():
            lines.pop()
        self.lines = lines

    def _inner_h(self, theme: dict) -> int:
        sz = theme["code_size"]
        lh = int(fh(get_font("mono", sz)) * 1.6)
        return len(self.lines) * lh + 28 + (20 if self.lang else 0)

    def height(self, w, theme) -> int:
        return self._inner_h(theme) + theme["para_gap"]

    def render(self, draw, x, y, w, theme) -> int:
        sz = theme["code_size"]
        font = get_font("mono", sz)
        lh = int(fh(font) * 1.6)
        bh = self._inner_h(theme)
        draw.rectangle([x, y, x + w, y + bh],
                       fill=theme["code_bg"], outline=theme["code_border"])
        ty = y + 14
        if self.lang:
            lf = get_font("mono_bold", sz - 2)
            draw.text((x + 14, ty), self.lang, font=lf, fill=theme["quote_text"])
            ty += 20
        for line in self.lines:
            draw.text((x + 14, ty), line, font=font, fill=theme["code_text"])
            ty += lh
        return bh + theme["para_gap"]


class ListBlock(Block):
    def __init__(self, items, ordered: bool = False, start: int = 1, depth: int = 0):
        self.items = items  # List[Tuple[List[Span], Optional[ListBlock]]]
        self.ordered = ordered
        self.start = start
        self.depth = depth

    def _bullet(self, i: int) -> str:
        if self.ordered:
            return f"{self.start + i}."
        return ("•", "◦", "▪")[min(self.depth, 2)]

    def _lh(self, theme: dict) -> int:
        return int(fh(get_font("regular", theme["font_size"])) * theme["line_height_ratio"])

    def height(self, w: int, theme: dict) -> int:
        sz = theme["font_size"]
        lh = self._lh(theme)
        total = 0
        for i, (spans, child) in enumerate(self.items):
            bul = self._bullet(i)
            bf = get_font("bold" if self.ordered else "regular", sz)
            bw = int(fw(bf, bul)) + 8
            tokens = _spans_to_tokens(spans, sz, theme)
            lines = _wrap_tokens(tokens, w - bw)
            total += max(1, len(lines)) * lh
            if child:
                total += child.height(w - theme["list_indent"], theme)
        return total + theme["para_gap"] // 2

    def render(self, draw, x, y, w, theme) -> int:
        sz = theme["font_size"]
        lh = self._lh(theme)
        total = 0
        for i, (spans, child) in enumerate(self.items):
            bul = self._bullet(i)
            bf = get_font("bold" if self.ordered else "regular", sz)
            bw = int(fw(bf, bul)) + 8
            draw.text((x, y + total), bul, font=bf, fill=theme["bullet"])
            tokens = _spans_to_tokens(spans, sz, theme)
            ih = render_inline(draw, tokens, x + bw, y + total, w - bw, lh, theme)
            total += max(ih, lh)
            if child:
                total += child.render(draw, x + theme["list_indent"],
                                      y + total, w - theme["list_indent"], theme)
        return total + theme["para_gap"] // 2


class BlockquoteBlock(Block):
    BAR = 4  # left colored bar width

    def __init__(self, inner: List[Block]):
        self.inner = inner

    def _inner_theme(self, theme: dict) -> dict:
        return {**theme, "text": theme["quote_text"]}

    def _body_h(self, w: int, theme: dict) -> int:
        pad = theme["quote_pad"]
        iw = w - self.BAR - pad * 3
        ith = self._inner_theme(theme)
        return sum(b.height(iw, ith) for b in self.inner) + pad * 2

    def height(self, w: int, theme: dict) -> int:
        return self._body_h(w, theme) + theme["para_gap"]

    def render(self, draw, x, y, w, theme) -> int:
        pad = theme["quote_pad"]
        bh = self._body_h(w, theme)
        # Background
        draw.rectangle([x, y, x + w, y + bh], fill=theme["quote_bg"])
        # Left bar
        draw.rectangle([x, y, x + self.BAR, y + bh], fill=theme["quote_bar"])
        # Inner content
        ith = self._inner_theme(theme)
        inner_x = x + self.BAR + pad
        inner_w = w - self.BAR - pad * 3
        cy = y + pad
        for b in self.inner:
            cy += b.render(draw, inner_x, cy, inner_w, ith)
        return bh + theme["para_gap"]


class TableBlock(Block):
    def __init__(self, headers: List[str], rows: List[List[str]], aligns: List[str]):
        self.headers = headers
        self.rows = rows
        self.aligns = aligns

    def _row_h(self, theme: dict) -> int:
        sz = theme["font_size"]
        return int(fh(get_font("bold", sz)) * theme["line_height_ratio"]) + 10

    def _col_widths(self, w: int, theme: dict) -> List[int]:
        sz = theme["font_size"]
        hf = get_font("bold", sz)
        rf = get_font("regular", sz)
        pad = 10
        ncols = len(self.headers)
        cw = [int(fw(hf, h)) + pad * 2 for h in self.headers]
        for row in self.rows:
            for c, cell in enumerate(row[:ncols]):
                cw[c] = max(cw[c], int(fw(rf, cell)) + pad * 2)
        total = sum(cw)
        if total < w:
            ratio = w / total
            cw = [int(x * ratio) for x in cw]
        elif total > w:
            cw = [max(40, int(x * w / total)) for x in cw]
        return cw

    def height(self, w: int, theme: dict) -> int:
        rh = self._row_h(theme)
        return (1 + len(self.rows)) * rh + 2 + theme["para_gap"]

    def render(self, draw, x, y, w, theme) -> int:
        sz = theme["font_size"]
        hf = get_font("bold", sz)
        rf = get_font("regular", sz)
        rh = self._row_h(theme)
        pad = 10
        cw = self._col_widths(w, theme)
        ncols = len(self.headers)

        def tx_offset(text, font, col_w, align):
            tw = fw(font, text)
            if align == "center": return int((col_w - tw) / 2)
            if align == "right":  return int(col_w - tw - pad)
            return pad

        # Header
        cx = x
        for c, (h, col_w) in enumerate(zip(self.headers, cw)):
            draw.rectangle([cx, y, cx + col_w, y + rh],
                           fill=theme["table_head_bg"], outline=theme["table_border"])
            al = self.aligns[c] if c < len(self.aligns) else "left"
            draw.text((cx + tx_offset(h, hf, col_w, al), y + pad // 2),
                      h, font=hf, fill=theme["text"])
            cx += col_w

        # Rows
        for ri, row in enumerate(self.rows):
            ry = y + (ri + 1) * rh
            fill = theme["table_alt"] if ri % 2 else theme["bg"]
            cx = x
            for c, col_w in enumerate(cw):
                cell = row[c] if c < len(row) else ""
                draw.rectangle([cx, ry, cx + col_w, ry + rh],
                               fill=fill, outline=theme["table_border"])
                al = self.aligns[c] if c < len(self.aligns) else "left"
                draw.text((cx + tx_offset(cell, rf, col_w, al), ry + pad // 2),
                          cell, font=rf, fill=theme["text"])
                cx += col_w

        table_h = (1 + len(self.rows)) * rh + 2
        return table_h + theme["para_gap"]


# ═══════════════════════════════════════════════════════════════
# 5. MARKDOWN PARSER
# ═══════════════════════════════════════════════════════════════

class MarkdownParser:

    def parse(self, text: str) -> List[Block]:
        lines = text.expandtabs(4).split("\n")
        blocks, _ = self._parse_lines(lines, 0)
        return blocks

    def _parse_lines(self, lines: List[str], start: int) -> Tuple[List[Block], int]:
        blocks: List[Block] = []
        i = start

        while i < len(lines):
            line = lines[i]

            # Fenced code block
            if re.match(r"^```", line):
                lang = line.strip()[3:].strip()
                code: List[str] = []
                i += 1
                while i < len(lines) and not re.match(r"^```", lines[i]):
                    code.append(lines[i])
                    i += 1
                blocks.append(CodeBlock("\n".join(code), lang))
                i += 1
                continue

            # Horizontal rule
            if re.match(r"^(\s*[-*_]){3,}\s*$", line) and line.strip():
                blocks.append(HRBlock())
                i += 1
                continue

            # ATX heading
            m = re.match(r"^(#{1,6})\s+(.*)", line)
            if m:
                lvl = min(len(m.group(1)), 6)
                blocks.append(HeadingBlock(lvl, parse_inline(m.group(2).strip())))
                i += 1
                continue

            # Setext heading
            if (i + 1 < len(lines) and line.strip()
                    and re.match(r"^=+\s*$", lines[i + 1])):
                blocks.append(HeadingBlock(1, parse_inline(line.strip())))
                i += 2
                continue
            if (i + 1 < len(lines) and line.strip()
                    and re.match(r"^-+\s*$", lines[i + 1])):
                blocks.append(HeadingBlock(2, parse_inline(line.strip())))
                i += 2
                continue

            # Blockquote
            if re.match(r"^>\s?", line):
                q: List[str] = []
                while i < len(lines) and re.match(r"^>\s?", lines[i]):
                    q.append(re.sub(r"^>\s?", "", lines[i]))
                    i += 1
                blocks.append(BlockquoteBlock(MarkdownParser().parse("\n".join(q))))
                continue

            # Table
            if "|" in line and i + 1 < len(lines) and re.match(r"^[\s|:-]+$", lines[i + 1]):
                headers = [c.strip() for c in line.strip().strip("|").split("|")]
                aligns: List[str] = []
                for c in lines[i + 1].strip().strip("|").split("|"):
                    c = c.strip()
                    if c.startswith(":") and c.endswith(":"): aligns.append("center")
                    elif c.endswith(":"): aligns.append("right")
                    else: aligns.append("left")
                rows: List[List[str]] = []
                i += 2
                while i < len(lines) and "|" in lines[i]:
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                    i += 1
                blocks.append(TableBlock(headers, rows, aligns))
                continue

            # List
            if re.match(r"^\s*[-*+]\s", line) or re.match(r"^\s*\d+\.\s", line):
                lb, i = self._parse_list(lines, i)
                blocks.append(lb)
                continue

            # Blank
            if not line.strip():
                i += 1
                continue

            # Paragraph (absorbs consecutive non-special lines)
            para: List[str] = []
            while (i < len(lines) and lines[i].strip()
                   and not re.match(r"^#{1,6}\s", lines[i])
                   and not re.match(r"^```", lines[i])
                   and not re.match(r"^\s*[-*+]\s", lines[i])
                   and not re.match(r"^\s*\d+\.\s", lines[i])
                   and not re.match(r"^>\s?", lines[i])
                   and "|" not in lines[i]
                   and not re.match(r"^(\s*[-*_]){3,}\s*$", lines[i])):
                para.append(lines[i].strip())
                i += 1
            if para:
                blocks.append(ParagraphBlock(parse_inline(" ".join(para))))
            continue

        return blocks, i

    def _parse_list(self, lines: List[str], i: int, depth: int = 0):
        ordered = bool(re.match(r"^\s*\d+\.", lines[i]))
        sm = re.match(r"^\s*(\d+)\.", lines[i])
        start = int(sm.group(1)) if sm else 1
        base_ind = len(lines[i]) - len(lines[i].lstrip())
        items: list = []

        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
                break
            cur_ind = len(line) - len(line.lstrip())
            if cur_ind < base_ind:
                break
            m = re.match(r"^\s*(?:[-*+]|\d+\.)\s+(.*)", line)
            if m and cur_ind == base_ind:
                spans = parse_inline(m.group(1))
                child = None
                i += 1
                if i < len(lines) and lines[i].strip():
                    ni = len(lines[i]) - len(lines[i].lstrip())
                    if ni > base_ind and (
                        re.match(r"^\s*[-*+]\s", lines[i])
                        or re.match(r"^\s*\d+\.\s", lines[i])
                    ):
                        child, i = self._parse_list(lines, i, depth + 1)
                items.append((spans, child))
            else:
                i += 1

        return ListBlock(items, ordered, start, depth), i


# ═══════════════════════════════════════════════════════════════
# 6. MARKDOWN RENDERER
# ═══════════════════════════════════════════════════════════════

class MarkdownRenderer:
    """Render a Markdown string to a PIL Image."""

    def __init__(self, width: int = 800,
                 theme: Union[str, dict] = "default",
                 padding: Optional[int] = None):
        self.width = width
        self.theme = THEMES[theme] if isinstance(theme, str) else theme
        self.padding = padding if padding is not None else self.theme["padding"]
        self.parser = MarkdownParser()

    def render(self, md: str) -> Image.Image:
        blocks = self.parser.parse(md)
        inner_w = self.width - self.padding * 2

        total_h = self.padding * 2
        for b in blocks:
            total_h += b.height(inner_w, self.theme)

        img = Image.new("RGB", (self.width, max(total_h, 40)),
                        hex2rgb(self.theme["bg"]))
        draw = ImageDraw.Draw(img)

        y = self.padding
        for b in blocks:
            h = b.render(draw, self.padding, y, inner_w, self.theme)
            y += h

        return img


# ═══════════════════════════════════════════════════════════════
# 7. DESCRIPTION BAR
# ═══════════════════════════════════════════════════════════════

def make_desc_bar(text: str, width: int, theme: dict,
                  font_size: int = 15, align: str = "center",
                  min_h: int = 0) -> Image.Image:
    """Styled colored bar with wrapped text."""
    font = get_font("bold", font_size)
    lh = int(fh(font) * 1.5)
    pad = 16
    max_tw = width - pad * 4

    words = text.split()
    out_lines: List[str] = []
    cur: List[str] = []
    cur_w = 0.0
    for word in words:
        ww = fw(font, word + " ")
        if cur_w + ww > max_tw and cur:
            out_lines.append(" ".join(cur))
            cur, cur_w = [word], fw(font, word)
        else:
            cur.append(word)
            cur_w += ww
    if cur:
        out_lines.append(" ".join(cur))

    bar_h = max(min_h, len(out_lines) * lh + pad * 2)
    img = Image.new("RGB", (width, bar_h), hex2rgb(theme["desc_bg"]))
    draw = ImageDraw.Draw(img)
    ty = (bar_h - len(out_lines) * lh) // 2
    for line in out_lines:
        lw = fw(font, line)
        if align == "center":  tx = int((width - lw) / 2)
        elif align == "right": tx = int(width - lw - pad)
        else:                  tx = pad
        draw.text((tx, ty), line, font=font, fill=theme["desc_text"])
        ty += lh
    return img


# ═══════════════════════════════════════════════════════════════
# 8. IMAGE COMPOSITOR
# ═══════════════════════════════════════════════════════════════

class ImageCompositor:
    """
    Compose single or multiple images with optional Markdown panels
    and description bars.
    """

    def __init__(self, theme: Union[str, dict] = "default",
                 gap: int = 12, outer_padding: int = 24):
        self.theme = THEMES[theme] if isinstance(theme, str) else theme
        self.gap = gap
        self.pad = outer_padding

    # ─── Horizontal ───────────────────────────────────────────────────────

    def compose_horizontal(
        self,
        images: List[Image.Image],
        *,
        target_height: Optional[int] = None,
        top_md: Optional[str] = None,
        bottom_md: Optional[str] = None,
        top_desc: Optional[str] = None,
        bottom_desc: Optional[str] = None,
        desc_font_size: int = 15,
        align: str = "center",
    ) -> Image.Image:
        """
        Horizontally concatenate images.

        Layout (top → bottom):
            ┌─────────────────────────────┐
            │  top_md    (Markdown panel) │  ← optional
            ├─────────────────────────────┤
            │  top_desc  (colored bar)    │  ← optional
            ├────────┬────────┬───────────┤
            │  img1  │  img2  │   img3    │
            ├────────┴────────┴───────────┤
            │  bottom_desc                │  ← optional
            ├─────────────────────────────┤
            │  bottom_md                  │  ← optional
            └─────────────────────────────┘

        Args:
            images:        PIL Image list.
            target_height: Uniform height for all images (keeps aspect ratio).
            top_md:        Markdown rendered above images.
            bottom_md:     Markdown rendered below images.
            top_desc:      Description bar above images.
            bottom_desc:   Description bar below images.
            desc_font_size:Font size for description bars.
            align:         Text alignment in description bars.
        """
        if not images:
            raise ValueError("At least one image required.")
        h = target_height or max(im.height for im in images)
        scaled = [_scale_h(im, h) for im in images]
        canvas_w = (sum(im.width for im in scaled)
                    + self.gap * (len(scaled) - 1)
                    + self.pad * 2)

        layers: List[Image.Image] = []
        if top_md:
            layers.append(self._md_img(top_md, canvas_w))
        if top_desc:
            layers.append(make_desc_bar(top_desc, canvas_w, self.theme,
                                        font_size=desc_font_size, align=align))

        row_h = max(im.height for im in scaled)
        row = Image.new("RGB", (canvas_w, row_h + self.pad * 2),
                        hex2rgb(self.theme["bg"]))
        cx = self.pad
        for im in scaled:
            row.paste(im, (cx, self.pad + (row_h - im.height) // 2))
            cx += im.width + self.gap
        layers.append(row)

        if bottom_desc:
            layers.append(make_desc_bar(bottom_desc, canvas_w, self.theme,
                                        font_size=desc_font_size, align=align))
        if bottom_md:
            layers.append(self._md_img(bottom_md, canvas_w))

        return _vstack(layers, canvas_w, hex2rgb(self.theme["bg"]))

    # ─── Vertical ─────────────────────────────────────────────────────────

    def compose_vertical(
        self,
        images: List[Image.Image],
        *,
        target_width: Optional[int] = None,
        left_md: Optional[str] = None,
        right_md: Optional[str] = None,
        left_desc: Optional[str] = None,
        right_desc: Optional[str] = None,
        md_panel_width: int = 280,
        desc_font_size: int = 15,
        align: str = "left",
    ) -> Image.Image:
        """
        Vertically stack images.

        Layout:
            ┌──────────┬───────────┬──────────┐
            │ left_desc│           │right_desc│
            │ left_md  │  images   │ right_md │
            └──────────┴───────────┴──────────┘

        Args:
            images:         PIL Image list.
            target_width:   Uniform width for all images (keeps aspect ratio).
            left_md:        Markdown panel on the left.
            right_md:       Markdown panel on the right.
            left_desc:      Description bar on the left.
            right_desc:     Description bar on the right.
            md_panel_width: Width of each side panel.
            desc_font_size: Font size for description bars.
            align:          Text alignment in side panels.
        """
        if not images:
            raise ValueError("At least one image required.")
        iw = target_width or max(im.width for im in images)
        scaled = [_scale_w(im, iw) for im in images]
        imgs_h = (sum(im.height for im in scaled)
                  + self.gap * (len(scaled) - 1)
                  + self.pad * 2)
        imgs_w = iw + self.pad * 2

        left_w = md_panel_width if (left_md or left_desc) else 0
        right_w = md_panel_width if (right_md or right_desc) else 0
        canvas_w = left_w + imgs_w + right_w

        def build_side(desc_text, md_text, pw):
            if not pw:
                return None
            layers: List[Image.Image] = []
            if desc_text:
                layers.append(make_desc_bar(desc_text, pw, self.theme,
                                            font_size=desc_font_size, align=align))
            if md_text:
                layers.append(self._md_img(md_text, pw))
            return _vstack(layers, pw, hex2rgb(self.theme["bg"])) if layers else None

        left_panel = build_side(left_desc, left_md, left_w)
        right_panel = build_side(right_desc, right_md, right_w)

        center = Image.new("RGB", (imgs_w, imgs_h), hex2rgb(self.theme["bg"]))
        cy = self.pad
        for im in scaled:
            center.paste(im, (self.pad + (iw - im.width) // 2, cy))
            cy += im.height + self.gap

        total_h = max(
            imgs_h,
            left_panel.height if left_panel else 0,
            right_panel.height if right_panel else 0,
        )
        canvas = Image.new("RGB", (canvas_w, total_h), hex2rgb(self.theme["bg"]))
        x = 0
        if left_panel:
            canvas.paste(left_panel, (0, 0))
            x += left_w
        canvas.paste(center, (x, (total_h - center.height) // 2))
        x += imgs_w
        if right_panel:
            canvas.paste(right_panel, (x, 0))
        return canvas

    # ─── Internal ─────────────────────────────────────────────────────────

    def _md_img(self, md: str, width: int) -> Image.Image:
        return MarkdownRenderer(width=width, theme=self.theme, padding=self.pad).render(md)


# ═══════════════════════════════════════════════════════════════
# 9. UTILITIES
# ═══════════════════════════════════════════════════════════════

def _scale_h(img: Image.Image, target_h: int) -> Image.Image:
    if img.height == target_h:
        return img
    r = target_h / img.height
    return img.resize((max(1, int(img.width * r)), target_h), Image.LANCZOS)


def _scale_w(img: Image.Image, target_w: int) -> Image.Image:
    if img.width == target_w:
        return img
    r = target_w / img.width
    return img.resize((target_w, max(1, int(img.height * r))), Image.LANCZOS)


def _vstack(layers: List[Image.Image], width: int, bg: tuple) -> Image.Image:
    total_h = sum(im.height for im in layers)
    canvas = Image.new("RGB", (width, total_h), bg)
    y = 0
    for im in layers:
        canvas.paste(im, (0, y))
        y += im.height
    return canvas


# ═══════════════════════════════════════════════════════════════
# 10. PUBLIC API
# ═══════════════════════════════════════════════════════════════

def render_md(
    markdown: str,
    *,
    width: int = 800,
    theme: Union[str, dict] = "default",
    padding: int = 40,
) -> Image.Image:
    """Render a Markdown string to a PIL Image."""
    return MarkdownRenderer(width=width, theme=theme, padding=padding).render(markdown)


def compose_h(
    images: List[Image.Image],
    *,
    theme: Union[str, dict] = "default",
    gap: int = 12,
    outer_padding: int = 24,
    target_height: Optional[int] = None,
    top_md: Optional[str] = None,
    bottom_md: Optional[str] = None,
    top_desc: Optional[str] = None,
    bottom_desc: Optional[str] = None,
) -> Image.Image:
    """Horizontally compose images with optional MD + description panels."""
    return ImageCompositor(theme, gap, outer_padding).compose_horizontal(
        images,
        target_height=target_height,
        top_md=top_md, bottom_md=bottom_md,
        top_desc=top_desc, bottom_desc=bottom_desc,
    )


def compose_v(
    images: List[Image.Image],
    *,
    theme: Union[str, dict] = "default",
    gap: int = 12,
    outer_padding: int = 24,
    target_width: Optional[int] = None,
    left_md: Optional[str] = None,
    right_md: Optional[str] = None,
    left_desc: Optional[str] = None,
    right_desc: Optional[str] = None,
    md_panel_width: int = 280,
) -> Image.Image:
    """Vertically compose images with optional MD + description panels."""
    return ImageCompositor(theme, gap, outer_padding).compose_vertical(
        images,
        target_width=target_width,
        left_md=left_md, right_md=right_md,
        left_desc=left_desc, right_desc=right_desc,
        md_panel_width=md_panel_width,
    )
