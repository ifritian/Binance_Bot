"""Собственные картинки к новостям (без ИИ-генераторов и чужих фото): карточка рисуется кодом.

Два характера, чтобы аккаунты не были на одно лицо:
- analytic (основной): строгая, тонкая сетка, золотая линия, спокойный заголовок, метрики и тонкий график;
- emotional (PROFILE b): крупная цифра изменения, значок настроения, плотная линия с подсветкой, градиентный фон.
Тема второго аккаунта (тёмно-зелёный/бордовый) накладывается позже в _post, поэтому здесь цвета обычные."""
import logging
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config
import story_card as sc

logger = logging.getLogger(__name__)

W, H, SS = 1600, 840, 2
BG, PANEL, GRID = (11, 14, 17), (18, 23, 29), (34, 40, 48)
WHITE, MUTED, GOLD = (234, 236, 239), (132, 142, 156), (240, 185, 11)
UP, DOWN = (46, 189, 133), (246, 70, 93)


def style() -> str:
    return "emotional" if config.PROFILE == "b" else "analytic"


def mood(headline: str, pct: float) -> str:
    """alarm (взлом/обвал/запрет), up, down, calm."""
    h = headline.lower()
    if any(w in h for w in ("hack", "exploit", "stolen", "ban", "lawsuit", "collapse", "bankrupt", "halt", "depeg", "crash", "liquidat")):
        return "alarm"
    if pct >= 2:
        return "up"
    if pct <= -2:
        return "down"
    return "calm"


def _font(size, bold=True):
    return sc._font(size, bold)


def _line_points(closes, x0, y0, x1, y1):
    lo, hi = min(closes), max(closes)
    span = (hi - lo) or 1.0
    n = len(closes)
    return [((x0 + (x1 - x0) * i / max(n - 1, 1)) * SS, (y1 - (y1 - y0) * (c - lo) / span) * SS) for i, c in enumerate(closes)]


def _badge(d, cx, cy, r, kind, col):
    """Значок настроения, нарисованный фигурами."""
    d.ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS], fill=col)
    w = int(r * 0.16 * SS)
    k = r * 0.5
    if kind == "alarm":
        d.rounded_rectangle([(cx - r * .1) * SS, (cy - k) * SS, (cx + r * .1) * SS, (cy + k * .35) * SS], radius=w, fill=BG)
        d.ellipse([(cx - r * .11) * SS, (cy + k * .62) * SS, (cx + r * .11) * SS, (cy + k * .62 + r * .22) * SS], fill=BG)
    elif kind in ("up", "down"):
        s = -1 if kind == "up" else 1
        d.polygon([(cx * SS, (cy + s * k) * SS), ((cx - k) * SS, (cy - s * k * .6) * SS), ((cx + k) * SS, (cy - s * k * .6) * SS)], fill=BG)
    else:
        d.rounded_rectangle([(cx - k) * SS, (cy - r * .08) * SS, (cx + k) * SS, (cy + r * .08) * SS], radius=w, fill=BG)


def _text_block(d, text, font, x, y, width, fill, line_h, max_lines=3):
    lines = sc._wrap(d, text, font, width)[:max_lines]
    for i, ln in enumerate(lines):
        d.text((x * SS, (y + i * line_h) * SS), ln, font=font, fill=fill)
    return y + len(lines) * line_h


def render(headline: str, ticker: str, pct: float, closes: list, out_path, source: str = "") -> Path:
    st = style()
    m = mood(headline, pct)
    accent = {"alarm": GOLD if st == "analytic" else DOWN, "up": UP, "down": DOWN, "calm": GOLD}[m]
    line_col = UP if pct >= 0 else DOWN
    img = Image.new("RGB", (W * SS, H * SS), BG)
    d = ImageDraw.Draw(img, "RGBA")

    if st == "emotional":
        for y in range(H):   # мягкое свечение цвета настроения снизу
            a = int(70 * (y / H) ** 2)
            d.line([(0, y * SS), (W * SS, y * SS)], fill=(60, 72, 90, a), width=SS)
        d.text((70 * SS, 60 * SS), "BREAKING MOOD" if m == "alarm" else "MARKET REACTION", font=_font(24), fill=accent)
        _badge(d, 1450, 110, 56, m, accent)
        y = _text_block(d, headline, _font(66), 70, 130, 1100, WHITE, 82, 3)
        big = f"{pct:+.1f}%"
        d.text((70 * SS, (y + 20) * SS), big, font=_font(150), fill=line_col)
        d.text((70 * SS, (y + 190) * SS), f"${ticker} in 24h", font=_font(30, False), fill=MUTED)
        if len(closes) > 2:
            pts = _line_points(closes, 760, 470, 1530, 780)
            d.line(pts, fill=line_col, width=8 * SS, joint="curve")
            d.ellipse([pts[-1][0] - 14 * SS, pts[-1][1] - 14 * SS, pts[-1][0] + 14 * SS, pts[-1][1] + 14 * SS], fill=line_col)
    else:
        for gx in range(0, W, 80):
            d.line([(gx * SS, 0), (gx * SS, H * SS)], fill=GRID, width=1)
        for gy in range(0, H, 80):
            d.line([(0, gy * SS), (W * SS, gy * SS)], fill=GRID, width=1)
        d.text((110 * SS, 78 * SS), "NEWS · ANALYSIS", font=_font(22), fill=GOLD)
        y = _text_block(d, headline, _font(54), 110, 120, 1180, WHITE, 70, 3)
        cy = y + 40
        chips = [("24H", f"{pct:+.1f}%", line_col), ("COIN", f"${ticker}", WHITE)]
        if len(closes) > 2:
            chips.append(("7D RANGE", f"{(max(closes) / min(closes) - 1) * 100:.1f}%", WHITE))
        if source:
            chips.append(("SOURCE", source, WHITE))
        x = 110
        for lab, val, col in chips:
            wv = max(d.textlength(val, font=_font(40)) / SS, 150) + 50
            d.rounded_rectangle([x * SS, cy * SS, (x + wv) * SS, (cy + 140) * SS], radius=18 * SS, fill=PANEL)
            d.text(((x + 25) * SS, (cy + 20) * SS), lab, font=_font(19, False), fill=MUTED)
            d.text(((x + 25) * SS, (cy + 60) * SS), val, font=_font(40), fill=col)
            x += wv + 24
        d.rectangle([70 * SS, 90 * SS, 78 * SS, (cy + 140) * SS], fill=GOLD)
        if len(closes) > 2:
            top = cy + 190
            pts = _line_points(closes, 110, top, 1490, 790)
            area = pts + [(1490 * SS, 800 * SS), (110 * SS, 800 * SS)]
            d.polygon(area, fill=(*line_col, 28))
            d.line(pts, fill=line_col, width=3 * SS, joint="curve")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.resize((W, H), Image.LANCZOS).save(out)
    return out
