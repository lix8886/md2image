# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a **Markdown-to-image renderer** written in pure Python using PIL. It parses and renders Markdown text (including headings, lists, tables, code blocks, blockquotes) into PNG images, and supports composing multiple images with Markdown panels and description bars.

**Main file:** `md_image_renderer.py` (~1070 lines)

## Commands

```bash
# Run the demo (generates example images in output/)
python demo.py

# Open the Jupyter notebook demo
jupyter notebook test.ipynb
```

**Dependencies:** Pillow >= 9.0

**Font:** Uses `./fonts/AlibabaPuHuiTi-3-35-Thin.ttf` — the project will fall back to a default font if the custom font is not found.

## Architecture

The module has 10 numbered sections:

1. **THEMES** — Three built-in themes (`default`, `dark`, `warm`) with full color/font/spacing configurations
2. **Font management** — `get_font()`, `fh()`, `fw()` with an in-memory cache
3. **Inline parsing** — `Span`, `parse_inline()`, `Token`, `_spans_to_tokens()`, `_wrap_tokens()`, `render_inline()`
4. **Block types** — `Block` base class with subclasses: `HeadingBlock`, `ParagraphBlock`, `HRBlock`, `CodeBlock`, `ListBlock`, `BlockquoteBlock`, `TableBlock`
5. **Markdown parser** — `MarkdownParser` class that tokenizes markdown into block trees
6. **Markdown renderer** — `MarkdownRenderer` class that measures and renders blocks to a PIL Image
7. **Description bar** — `make_desc_bar()` for colored text bars
8. **Image compositor** — `ImageCompositor` class with `compose_horizontal()` and `compose_vertical()` layout methods
9. **Utilities** — `_scale_h()`, `_scale_w()`, `_vstack()`
10. **Public API** — `render_md()`, `compose_h()`, `compose_v()`

## Public API

```python
from md_image_renderer import render_md, compose_h, compose_v, THEMES

# Render markdown to image
img = render_md(markdown_text, width=800, theme="dark", padding=40)

# Horizontal composition (images side-by-side with optional MD/desc panels)
img = compose_h(images, top_md="...", bottom_desc="...", theme="default")

# Vertical composition (images stacked with optional side MD/desc panels)
img = compose_v(images, left_md="...", md_panel_width=280, theme="dark")
```
