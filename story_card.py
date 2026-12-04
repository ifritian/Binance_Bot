"""Формат "Market story card": монета с самым аномальным объёмом разбирается по частям - заголовок, четыре плитки цифр,
четыре факта и график (свечи 1ч, EMA20/EMA50, объём, RSI, ключевой уровень) на одной карточке, плюс короткий пост.

Все числа и факты считаются из данных Binance, объяснение "почему" не выдумывается (причин мы не знаем): пост
говорит только о том, что видно по цене и объёму, и задаёт вопрос читателю про ключевой уровень."""
import logging
import statistics
from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFont

import config
import mover_setups as ms

logger = logging.getLogger(__name__)

MIN_MOVE = 4.0          # |изменение за 24ч|, %
MIN_VOL_X = 2.5         # объём за 24ч / медиана суточных за 14 дней
MIN_VOLUME_USD = 10_000_000
MIN_BASE_DAYS = 8
SKIP_BASES = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "USD1", "EUR", "WBTC", "WBETH"}
BARS = 48               # свечей 1ч на графике

W, H = 1600, 840
SS = 2                  # суперсэмплинг для гладких линий
BG, PANEL, TILE, GRID = (11, 14, 17), (18, 23, 29), (30, 35, 41), (38, 44, 52)
GOLD, GOLD2, RED, WHITE, MUTED = (240, 185, 11), (252, 213, 53), (246, 70, 93), (234, 236, 239), (132, 142, 156)
GREEN = (46, 189, 133)


def _up():
    """Цвет роста: в спокойном стиле (CHART_STYLE=plain) - зелёный, иначе золото."""
    return GREEN if config.CHART_STYLE == "plain" else GOLD
BLUEGREY = (138, 160, 196)
_FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


def _font(size: int, bold: bool = True):
    return ImageFont.truetype(str(_FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), int(size * SS))


# ---------- индикаторы ----------

def ema(values: list, n: int) -> list:
    k, out, cur = 2 / (n + 1), [], None
    for v in values:
        cur = v if cur is None else v * k + cur * (1 - k)
        out.append(cur)
    return out


def rsi(closes: list, n: int = 14) -> list:
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = [max(closes[i] - closes[i - 1], 0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0) for i in range(1, len(closes))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(closes)):
        ag = (ag * (n - 1) + gains[i - 1]) / n
        al = (al * (n - 1) + losses[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


# ---------- выбор монеты и анализ ----------

def volume_ratio(quote_volume_24h: float, daily_bars: list):
    """Объём за 24ч к медиане суточных объёмов (в долларах) за предыдущие дни. Последняя дневная свеча - текущий день, не берём."""
    prev = [b[5] * b[4] for b in daily_bars[:-1]][-14:]
    if len(prev) < MIN_BASE_DAYS:
        return None
    med = statistics.median(prev)
    return quote_volume_24h / med if med > 0 else None


def shortlist(rows: list, recent_text: str = "", log: dict | None = None, now: float = 0.0, n: int = 8,
              cooldown_h: float = 30.0) -> list:
    """Кандидаты (тикер, строка тикера) по оценке |движение| * объём - дальше для каждого считается объём к норме."""
    out = []
    for r in rows or []:
        sym = r.get("symbol", "")
        if not sym.endswith("USDT"):
            continue
        t = sym[:-4]
        if not t.isascii() or not t.isalnum() or t in SKIP_BASES or t.endswith(("UP", "DOWN", "BULL", "BEAR")):
            continue
        if f"${t}" in recent_text or now - (log or {}).get(t, 0) < cooldown_h * 3600:
            continue
        try:
            vol, pct = float(r["quoteVolume"]), float(r["priceChangePercent"])
        except (KeyError, ValueError, TypeError):
            continue
        if vol < MIN_VOLUME_USD or abs(pct) < MIN_MOVE:
            continue
        out.append((abs(pct) * vol ** 0.5, t, r))
    out.sort(key=lambda x: -x[0])
    return [(t, r) for _s, t, r in out[:n]]


def analyze(ticker: str, row: dict, bars_1h: list, bars_1d: list, btc_pct: float | None) -> dict | None:
    """Факты о монете или None, если истории мало либо объём не аномален."""
    if len(bars_1h) < BARS + 8 or len(bars_1d) < MIN_BASE_DAYS + 1:
        return None
    try:
        price, pct, qv = float(row["lastPrice"]), float(row["priceChangePercent"]), float(row["quoteVolume"])
    except (KeyError, ValueError, TypeError):
        return None
    vol_x = volume_ratio(qv, bars_1d)
    if vol_x is None or vol_x < MIN_VOL_X or abs(pct) < MIN_MOVE:
        return None
    down = pct < 0
    closes = [b[4] for b in bars_1h]
    last24 = bars_1h[-24:]
    lo24, hi24 = min(b[3] for b in last24), max(b[2] for b in last24)
    pre = bars_1h[-BARS:-6]
    floor, ceiling = min(b[3] for b in pre), max(b[2] for b in pre)
    r = rsi(closes)[-1]
    days = len(bars_1d) - 1
    facts = []
    key = lo24 if down else hi24
    if down and price < floor:
        facts.append(f"Broke below the 2-day floor at {ms._px(floor)}")
        key = floor
    elif not down and price > ceiling:
        facts.append(f"Broke above the 2-day ceiling at {ms._px(ceiling)}")
        key = ceiling
    prev_days = bars_1d[:-1]
    if days >= 20 and down and price <= min(b[3] for b in prev_days):
        facts.append(f"Lowest price in {days} days")
    elif days >= 20 and not down and price >= max(b[2] for b in prev_days):
        facts.append(f"Highest price in {days} days")
    facts.append(f"Volume is {vol_x:.1f}x its 14-day average")
    if btc_pct is not None:
        if abs(btc_pct) < 1.5 and abs(pct) >= 5:
            facts.append(_m(f"BTC is only {btc_pct:+.1f}%, so this move is on its own"))
        elif abs(btc_pct) >= 3 and (btc_pct < 0) == down:
            facts.append(_m(f"BTC is {btc_pct:+.1f}% too, so the whole market is moving"))
    if r is not None:
        if r <= 30:
            facts.append(f"RSI on 1h is {r:.0f}, oversold territory")
        elif r >= 70:
            facts.append(f"RSI on 1h is {r:.0f}, overbought territory")
        else:
            facts.append(f"RSI on 1h is {r:.0f}, still neutral")
    facts = facts[:4]
    if len(facts) < 4:
        facts.append(f"24h range {ms._px(lo24)} to {ms._px(hi24)}")
    return {"ticker": ticker, "price": price, "pct": pct, "down": down, "vol_x": vol_x, "rsi": r, "facts": facts[:4],
            "key": key, "lo24": lo24, "hi24": hi24, "bars": bars_1h[-BARS:], "btc_pct": btc_pct,
            # индикаторы считаются по всей истории (прогрев), на график идёт только последняя часть
            "e20": ema(closes, 20)[-BARS:], "e50": ema(closes, 50)[-BARS:], "rsi_series": rsi(closes)[-BARS:]}


# ---------- текст поста ----------

def _m(text: str) -> str:
    """Настоящий минус вместо дефиса в числах (как в постах)."""
    return text.replace("-", "−")


def _vol(x: float) -> str:
    return f"{x:.0f}x" if x >= 10 else f"{x:.1f}x"


def title(a: dict) -> str:
    verb = "drops" if a["down"] else "jumps"
    return f"{a['ticker']} {verb} {abs(a['pct']):.1f}% on {_vol(a['vol_x'])} volume"


def build_text(a: dict) -> str:
    t, down, key, vx = a["ticker"], a["down"], ms._px(a["key"]), a["vol_x"]
    marker = "🔻" if down else "🔺"
    verb = "dropped" if down else "jumped"
    line1 = f"{marker} ${t} {verb} {abs(a['pct']):.1f}% in 24h on {_vol(vx)} its usual volume."
    if down:
        take = "volume this heavy on the way down means real selling, not a thin-book slip." if vx >= 3 else \
               "volume is up, but not enough yet to call it panic."
        ask = f"Is {key} the bottom or just another stop? 👇"
    else:
        take = "volume this heavy behind a jump means many hands changed; what matters now is whether it holds." if vx >= 3 else \
               "volume is up, but not enough yet to call it a breakout."
        ask = f"Does {key} hold as support this time? 👇"
    return "\n".join([line1, f"🎯 My take: {take}", f"💬 {ask}", "", "Not financial advice.", "", f"${t} #{t} #Crypto"])


# ---------- отрисовка ----------

def _scale(v: float, lo: float, hi: float, top: float, bottom: float) -> float:
    return bottom - (v - lo) / (hi - lo or 1) * (bottom - top)


def _wrap(draw, text: str, font, width: float) -> list:
    lines, cur = [], ""
    for w in text.split():
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= width * SS or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def _dashed(d, x0, x1, y, color, width=2, dash=14, gap=9):
    x = x0
    while x < x1:
        d.line([(x, y), (min(x + dash * SS, x1), y)], fill=color, width=width * SS)
        x += (dash + gap) * SS


def render(a: dict, out_path) -> Path:
    img = Image.new("RGB", (W * SS, H * SS), BG)
    d = ImageDraw.Draw(img)
    S = SS
    down = a["down"]
    accent = RED if down else _up()

    # левая панель
    px0, px1 = 36, 640
    d.rounded_rectangle([px0 * S, 30 * S, px1 * S, (H - 30) * S], radius=22 * S, fill=PANEL)
    tf = _font(50)
    y = 62
    for ln in _wrap(d, title(a), tf, px1 - px0 - 56):
        d.text(((px0 + 28) * S, y * S), ln, font=tf, fill=WHITE)
        y += 62
    y += 14
    tiles = [("PRICE", f"${ms._px(a['price'])}", accent), ("24H CHANGE", _m(f"{a['pct']:+.1f}%"), accent),
             ("VOLUME VS NORM", _vol(a["vol_x"]), GOLD2), ("RSI (1H)", f"{a['rsi']:.0f}" if a["rsi"] is not None else "-", WHITE)]
    tw, th, gap = 268, 112, 16
    for i, (lab, val, col) in enumerate(tiles):
        tx = px0 + 28 + (i % 2) * (tw + gap)
        ty = y + (i // 2) * (th + gap)
        d.rounded_rectangle([tx * S, ty * S, (tx + tw) * S, (ty + th) * S], radius=14 * S, fill=TILE)
        d.text(((tx + 20) * S, (ty + 16) * S), lab, font=_font(19, False), fill=MUTED)
        d.text(((tx + 20) * S, (ty + 50) * S), val, font=_font(40), fill=col)
    y += 2 * (th + gap) + 14
    bf = _font(25, False)
    for fact in a["facts"]:
        lines = _wrap(d, fact, bf, px1 - px0 - 100)
        d.ellipse([(px0 + 36) * S, (y + 11) * S, (px0 + 48) * S, (y + 23) * S], fill=accent)
        for ln in lines:
            d.text(((px0 + 66) * S, y * S), ln, font=bf, fill=WHITE)
            y += 34
        y += 12

    wy = H - 30 - 122
    d.rounded_rectangle([(px0 + 28) * S, wy * S, (px1 - 28) * S, (wy + 92) * S], radius=14 * S, outline=accent, width=2 * S)
    d.text(((px0 + 48) * S, (wy + 14) * S), "WATCH", font=_font(18), fill=accent)
    wt = f"{ms._px(a['key'])}: bottom or another stop?" if down else f"Does {ms._px(a['key'])} hold as support?"
    d.text(((px0 + 48) * S, (wy + 46) * S), wt, font=_font(26), fill=WHITE)

    # график
    cx0, cx1 = 676, W - 36
    d.rounded_rectangle([cx0 * S, 30 * S, cx1 * S, (H - 30) * S], radius=22 * S, fill=PANEL)
    d.text(((cx0 + 28) * S, 50 * S), f"{a['ticker']}/USDT  1H", font=_font(28), fill=WHITE)
    d.text(((cx0 + 28) * S, 90 * S), "EMA 20", font=_font(19, False), fill=GOLD2)
    d.text(((cx0 + 120) * S, 90 * S), "EMA 50", font=_font(19, False), fill=BLUEGREY)
    bars = a["bars"]
    n = len(bars)
    L, R = cx0 + 28, cx1 - 150
    top, bot = 140, 500
    vtop, vbot = 556, 646
    rtop, rbot = 690, 768
    e20, e50 = a["e20"], a["e50"]
    lo = min(min(b[3] for b in bars), a["key"]) * 0.995
    hi = max(max(b[2] for b in bars), a["key"]) * 1.005
    step = (R - L) / n
    for g in range(5):
        gy = top + (bot - top) * g / 4
        d.line([(L * S, gy * S), (R * S, gy * S)], fill=GRID, width=S)
        val = hi - (hi - lo) * g / 4
        if abs(gy - _scale(a["key"], lo, hi, top, bot)) > 22 and abs(gy - _scale(a["price"], lo, hi, top, bot)) > 22:
            d.text(((R + 12) * S, (gy - 11) * S), ms._px(val), font=_font(18, False), fill=MUTED)
    vmax = max(b[5] for b in bars) or 1
    for i, b in enumerate(bars):
        x = L + step * (i + 0.5)
        up = b[4] >= b[1]
        col = _up() if up else RED
        yo, yc = _scale(b[1], lo, hi, top, bot), _scale(b[4], lo, hi, top, bot)
        d.line([(x * S, _scale(b[2], lo, hi, top, bot) * S), (x * S, _scale(b[3], lo, hi, top, bot) * S)], fill=col, width=2 * S)
        bw = max(step * 0.62, 3)
        d.rectangle([(x - bw / 2) * S, min(yo, yc) * S, (x + bw / 2) * S, max(max(yo, yc), min(yo, yc) + 1.5) * S], fill=col)
        vh = (vbot - vtop) * b[5] / vmax
        d.rectangle([(x - bw / 2) * S, (vbot - vh) * S, (x + bw / 2) * S, vbot * S], fill=tuple(int(c * 0.62) for c in col))
    for series, col in ((e20, GOLD2), (e50, BLUEGREY)):
        pts = [((L + step * (i + 0.5)) * S, _scale(v, lo, hi, top, bot) * S) for i, v in enumerate(series)]
        d.line(pts, fill=col, width=2 * S, joint="curve")
    # ключевой уровень
    ky = _scale(a["key"], lo, hi, top, bot)
    _dashed(d, L * S, R * S, ky * S, accent)
    tag = f"{ms._px(a['key'])}"
    tw_ = d.textlength(tag, font=_font(20)) / S
    d.rounded_rectangle([(R + 6) * S, (ky - 14) * S, (R + 6 + tw_ + 18) * S, (ky + 14) * S], radius=6 * S, fill=accent)
    d.text(((R + 15) * S, (ky - 11) * S), tag, font=_font(20), fill=BG)
    d.text(((L + 8) * S, (ky - 30) * S), "Key level", font=_font(19), fill=accent)
    # метка последней цены (если рядом с ключевым уровнем - без метки, цена есть в плитке)
    py = _scale(a["price"], lo, hi, top, bot)
    d.line([(L * S, py * S), (R * S, py * S)], fill=WHITE, width=S)
    if abs(py - ky) >= 34:
        ptag = f"Now {ms._px(a['price'])}"
        pw = d.textlength(ptag, font=_font(20)) / S
        d.rounded_rectangle([(R + 6) * S, (py - 14) * S, (R + 6 + pw + 18) * S, (py + 14) * S], radius=6 * S, fill=WHITE)
        d.text(((R + 15) * S, (py - 11) * S), ptag, font=_font(20), fill=BG)
    # объём и RSI
    d.text((L * S, (vtop - 22) * S), "Volume", font=_font(17, False), fill=MUTED)
    d.text((L * S, (rtop - 22) * S), "RSI 14", font=_font(17, False), fill=MUTED)
    rs = a["rsi_series"]
    for lvl in (30, 70):
        yy = _scale(lvl, 0, 100, rtop, rbot)
        d.line([(L * S, yy * S), (R * S, yy * S)], fill=GRID, width=S)
        d.text(((R + 12) * S, (yy - 10) * S), str(lvl), font=_font(16, False), fill=MUTED)
    pts = [((L + step * (i + 0.5)) * S, _scale(v, 0, 100, rtop, rbot) * S) for i, v in enumerate(rs) if v is not None]
    if len(pts) > 1:
        d.line(pts, fill=(176, 132, 255), width=2 * S, joint="curve")
    d.text((L * S, (H - 62) * S), "Binance spot, 1h candles, last 48 hours", font=_font(17, False), fill=MUTED)

    out = img.resize((W, H), Image.LANCZOS)
    out_path = Path(out_path)
    out.save(out_path)
    return out_path
