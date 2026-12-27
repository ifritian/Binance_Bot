"""Мгновенный алерт в Telegram: часовой RSI(14) у ликвидной монеты почти на пределе.

Отдельно от формата Square «Экстремальный RSI» (rsi_alert.py): здесь нет слотов Square и случайной задержки кросспоста,
сообщение уходит сразу, как только монета найдена. RSI говорит о скорости движения, а не о развороте: прогноза нет.
Чистые функции (без сети), всё сетевое и состояние в main.try_send_rsi_telegram.
"""
import rsi_alert

KEY = "rsi_tg_log"


def detect(bars: list, high: float, low: float, sides: set) -> dict | None:
    """bars: [(t,o,h,l,c,v)] 1ч. -> {'rsi','kind','since_h','hours'} если последний RSI экстремален и сторона разрешена."""
    closes = [b[4] for b in bars]
    rs = rsi_alert.rsi_series(closes)
    cur = rs[-1] if rs else None
    if cur is None:
        return None
    if cur >= high and "high" in sides:
        kind = "high"
    elif cur <= low and "low" in sides:
        kind = "low"
    else:
        return None
    vals = [r for r in rs[:-1] if r is not None]
    back = next((i for i, r in enumerate(reversed(vals), 1) if (r >= cur if kind == "high" else r <= cur)), None)
    return {"rsi": cur, "kind": kind, "since_h": back, "hours": len(vals)}


def pick_candidates(rows: list, allowed: set, log: dict, now: float, *, min_volume: float, min_move: float,
                    cooldown_s: float, sides: set, limit: int) -> list:
    """[(sort_key, ticker, pct24, price, volume)] - монеты из белого списка с нужным движением, вне кулдауна.
    Для 'high' ищем рост, для 'low' падение; самые сильные движения первыми."""
    out = []
    for r in rows:
        s = r.get("symbol", "")
        try:
            vol, pct, px = float(r["quoteVolume"]), float(r["priceChangePercent"]), float(r["lastPrice"])
        except (KeyError, ValueError, TypeError):
            continue
        t = s[:-4]
        if not s.endswith("USDT") or t not in allowed or vol < min_volume:
            continue
        if now - log.get(t, 0) < cooldown_s:
            continue
        if (pct >= min_move and "high" in sides) or (pct <= -min_move and "low" in sides):
            out.append((abs(pct), t, pct, px, vol))
    out.sort(reverse=True)
    return out[:limit]


def _money(v: float) -> str:
    return f"${v / 1e9:.1f}B" if v >= 1e9 else f"${v / 1e6:.0f}M"


def build_text(t: str, d: dict, price: float, pct24: float, volume: float, rsi15: float | None, px) -> str:
    high = d["kind"] == "high"
    head = f"{'🔥' if high else '🧊'} ${t}: hourly RSI {d['rsi']:.0f}, {'very overbought' if high else 'very oversold'}"
    line2 = f"Price {px(price)} ({pct24:+.1f}% in 24h)"
    if rsi15 is not None:
        line2 += f" · 15m RSI {rsi15:.0f}"
    lines = [head, line2, f"24h volume {_money(volume)}"]
    if d["since_h"] is None:
        lines.append(f"The most extreme hourly reading in {d['hours'] // 24} days.")
    elif d["since_h"] >= 24:
        lines.append(f"Last this {'high' if high else 'low'}: {d['since_h'] // 24} days ago.")
    lines += ["", "RSI shows speed, not direction. It can stay extreme for hours.", "Not financial advice.", "", f"#{t} #RSI"]
    return "\n".join(lines)
