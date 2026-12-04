"""Формат "Quick setup": короткий пост-мини: одна строка введения, вход, стоп, цель, дисклеймер, ссылка-тикер и хэштеги.

Частый формат (до нескольких в день), срабатывает на любом заметном движении ликвидной монеты или мем-коина, а не только на
экстремумах. График - с пометками "от руки" (стрелки, кружок на входе, подписи) и строкой с доп. информацией (24ч, RSI).
Каждая идея ведётся в трекере вместе с теневыми вариантами стопа/цели (mover_setups), итоги публикуются, убытки тоже.
Честная оговорка: по годовому бэктесту такие идеи на небольших движениях в среднем не прибыльны, поэтому формат помечен
отдельным вариантом (q...) и его результат считается отдельно - по накопленной статистике решаем, оставлять ли его."""
import config
import random

import mover_setups as ms
import trade_idea

QUICK_MOMENTUM = {"stop_atr": 2.0, "rr": 1.0, "hold_h": 12, "name": "q2.0/1.0/12h"}
QUICK_FADE = {"stop_atr": 3.0, "rr": 2.0, "hold_h": 72, "name": "qf3.0/2.0/72h"}
MIN_MOVE = 6.0            # резкое движение за 24ч у ЛЮБОЙ монеты
MIN_MOVE_RSI = 3.0        # при RSI-экстремуме достаточно меньшего движения
RSI_HIGH, RSI_LOW = 80.0, 20.0
SKIP_BASES = frozenset({"USDC", "FDUSD", "TUSD", "USDP", "DAI", "USD1", "EUR", "EURI", "AEUR", "BFUSD", "USDE", "XUSD", "PAXG", "XAUT", "WBTC", "WBETH", "BNSOL"})


def threshold(ticker: str, rsi: float | None = None) -> float:
    return MIN_MOVE_RSI if (rsi is not None and (rsi >= RSI_HIGH or rsi <= RSI_LOW)) else MIN_MOVE


def build(ticker: str, price: float, pct24: float, bars_1h: list, rsi: float | None) -> dict | None:
    """Идея за движением; если часовой RSI в экстремуме (>=80 / <=20) - идея против движения.
    None, если движение мало или нет ATR."""
    if abs(pct24) < threshold(ticker, rsi):
        return None
    extreme = rsi is not None and (rsi >= RSI_HIGH or rsi <= RSI_LOW)
    if extreme:
        side = "short" if rsi >= RSI_HIGH else "long"
        return ms.build_setup(ticker, price, pct24, bars_1h, side=side, mode="fade", variant=QUICK_FADE)
    return ms.build_setup(ticker, price, pct24, bars_1h, mode="momentum", variant=QUICK_MOMENTUM)


def rsi_info(rsi: float | None) -> dict | None:
    if rsi is None or not (rsi >= RSI_HIGH or rsi <= RSI_LOW):
        return None
    return {"rsi": rsi, "kind": "high" if rsi >= RSI_HIGH else "low"}


def hook(ticker: str, pct: float, rsi: float | None, vol_x: float | None, rng) -> str:
    """Нейтральный заход: что случилось с монетой за период, без призыва к действию."""
    t = ticker
    word = "jumped" if pct > 0 else "dropped"
    if rsi is not None and rsi >= RSI_HIGH:
        pool = [f"🔥 Wow, what is going on with ${t}? {pct:+.1f}% in 24h, hourly RSI at {rsi:.0f}.",
                f"👀 ${t} just spiked {pct:+.1f}% in 24h and RSI is {rsi:.0f}. What happened here?"]
    elif rsi is not None and rsi <= RSI_LOW:
        pool = [f"😳 Wow, what is going on with ${t}? {pct:+.1f}% in 24h, hourly RSI down to {rsi:.0f}.",
                f"👀 ${t} just sold off {pct:+.1f}% in 24h and RSI is {rsi:.0f}. What happened here?"]
    else:
        pool = [f"👀 Wow, what is going on with ${t}? {pct:+.1f}% in 24h.",
                f"🔥 ${t} just {word} {pct:+.1f}% in 24h. What is happening with this coin?"]
    if config.PROFILE == "b":
        e = "📈" if pct > 0 else "📉"
        pool = [f"{e} Unusual move on ${t}: {pct:+.1f}% in 24h" + (f", hourly RSI {rsi:.0f}" if rsi is not None and (rsi >= RSI_HIGH or rsi <= RSI_LOW) else "") + ".",
                f"{e} ${t} is making noise: {pct:+.1f}% over the last 24h. Here is what the chart says."]
    line = rng.choice(pool)
    if vol_x is not None and vol_x >= 2.0:
        line += f" Volume is {vol_x:.0f}x its usual level."
    return line


def analysis(setup: dict, rsi: float | None, vol_x: float | None) -> str:
    """Короткий нейтральный разбор по имеющимся данным."""
    up = setup["pct24"] > 0
    parts = []
    if vol_x is not None and vol_x >= 2.0:
        parts.append("the move comes with a real volume surge, so it is not just thin-book noise")
    elif vol_x is not None and vol_x < 1.2:
        parts.append("volume is not confirming the move, which often means it fades")
    if rsi is not None and rsi >= RSI_HIGH:
        parts.append("hourly RSI is overheated, so pullbacks are common after moves like this")
    elif rsi is not None and rsi <= RSI_LOW:
        parts.append("hourly RSI is deeply oversold, so relief bounces are common, though a falling coin can keep falling")
    if not parts:
        parts.append("a sharp one-day {} often continues briefly and then retraces; either path is possible".format("rally" if up else "drop"))
    return "My read: " + "; ".join(parts) + "."


def question(ticker: str, side: str, rng) -> str:
    """Вопрос в конце поста: комментарии - один из главных сигналов охвата в Square. Примерно в половине постов, формулировки меняются."""
    if rng.random() >= 0.5:
        return ""
    opposite = "short" if side == "long" else "long"
    return rng.choice([f"${ticker}: continuation or reversal? Your read below 👇",
                       f"What do you think is behind this move in ${ticker}? 👇",
                       f"Is this {side} scenario too optimistic? Tell me why 👇",
                       "Where would you put the stop instead? 👇"])


def build_text(setup: dict, rsi: float | None = None, vol_x: float | None = None, rng=None) -> str:
    rng = rng or random
    t = setup["ticker"]
    px = ms._px
    risk, rr = setup["dist_pct"], setup.get("rr", 1.0)
    tp_sign, st_sign = ("+", "-") if setup["side"] == "long" else ("-", "+")
    side = "Long" if setup["side"] == "long" else "Short"
    q = question(t, setup["side"], rng)
    if config.PROFILE == "b" and rng.random() < 0.5:      # короткий формат: три строки
        return "\n".join([
            hook(t, setup["pct24"], rsi, vol_x, rng),
            f"{side}: entry {px(setup['entry'])} | stop {px(setup['stop'])} | target {px(setup['target'])}",
            "Not financial advice. Just what the chart shows.", "", f"${t} #{t} #CryptoTrading"])
    if config.PROFILE == "b":      # второй аккаунт: другие подписи, строка риск/прибыль, другие теги
        return "\n".join([
            hook(t, setup["pct24"], rsi, vol_x, rng), "",
            analysis(setup, rsi, vol_x), "",
            f"Scenario map ({side.lower()}):",
            f"Entry zone: {px(setup['entry'])}",
            f"Invalidation: {px(setup['stop'])} ({st_sign}{risk:.1f}%)",
            f"Target: {px(setup['target'])} ({tp_sign}{risk * rr:.1f}%)",
            f"Risk/reward: 1:{rr:g}",
            *(["", q] if q else []),
            "", "Not financial advice. Do your own research.", "", f"${t} #{t} #CryptoTrading"])
    return "\n".join([
        hook(t, setup["pct24"], rsi, vol_x, rng), "",
        analysis(setup, rsi, vol_x), "",
        f"Levels to watch ({side.lower()} scenario):",
        f"Entry: {px(setup['entry'])}",
        f"Stop-loss: {px(setup['stop'])} ({st_sign}{risk:.1f}%)",
        f"Take-profit: {px(setup['target'])} ({tp_sign}{risk * rr:.1f}%)",
        *(["", q] if q else []),
        "", "Not financial advice. Just showing what happened and my analysis.", "", f"${t} #{t} #Crypto"])


def chart_title(setup: dict, rsi: float | None, vol_x: float | None = None) -> str:
    parts = [f"24h {setup['pct24']:+.1f}%"]
    if rsi is not None:
        parts.append(f"RSI {rsi:.0f}")
    if vol_x is not None and vol_x >= 2.0:
        parts.append(f"vol {vol_x:.0f}x")
    return "  |  ".join(parts)


def pick_candidates(rows: list, log: dict, now: float, recent_text: str, min_volume: float, cooldown_h: float = 10.0) -> list:
    """[(-|pct|, тикер, цена, pct24)] по убыванию силы движения. Любая USDT-монета с достаточным объёмом, без белого списка."""
    out = []
    for r in rows:
        sym = r.get("symbol", "")
        if not sym.endswith("USDT"):
            continue
        t = sym[:-4]
        if not t.isascii() or not t.isalnum() or t in SKIP_BASES or t.endswith(("UP", "DOWN", "BULL", "BEAR")):
            continue
        if f"${t}" in recent_text or now - log.get(t, 0) < cooldown_h * 3600:
            continue
        try:
            vol, pct, price = float(r["quoteVolume"]), float(r["priceChangePercent"]), float(r["lastPrice"])
        except (KeyError, ValueError, TypeError):
            continue
        if vol < min_volume or abs(pct) < MIN_MOVE_RSI:
            continue
        out.append((-abs(pct), t, price, pct))
    out.sort()
    return out
