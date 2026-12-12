"""Разбор закрытой идеи: честный пост про результат (особенно минус) с хуком и контекстом новостей.

Психология формата: специфичный хук с цифрой и недосказанностью (пробел любопытства), честность о минусе как дорогой сигнал
доверия (pratfall effect: компетентный автор с видимой ошибкой симпатичнее), фокус на процессе, а не на исходе (outcome bias),
короткие факты вместо оправданий. Источники объяснения только проверяемые: движение монеты и BTC за время идеи и свежие
заголовки про монету и рынок. Причины не выдумываются: "в это время вышло ..." вместо "из-за этого упало".
При любой ошибке модели/сети - запасной шаблонный текст без новостей."""
import logging
import re
import time

import config
import mover_setups
import news_radar
import style_guide
from groq_client import call_groq
from news_explainer import _numbers as _num_strings

logger = logging.getLogger(__name__)

_OUT = {"target": "hit the target", "stop": "was stopped out", "time": "closed on the 24h timer"}
def _numbers(t: str) -> set[float]:
    return {round(float(x), 4) for x in _num_strings(t)}


_CALL_RE = re.compile(r"\b(buy now|sell now|you should (?:buy|sell)|guaranteed|can't lose|sure thing)\b", re.IGNORECASE)

_PROMPT = """You write a Binance Square post reviewing a closed trade idea, honestly and with a hook.
Use ONLY the facts provided. Never invent numbers, events or causes. Never claim a headline "caused" a move; say it appeared during the window.
Format, exactly:
Line 1: a specific, curious hook (max 16 words) that includes the result number and leaves a gap the reader wants to close. Examples of the mechanism, not to copy: "-2.1% on $X. The chart was right, the timing wasn't." / "Stopped out on $X in 3 hours. What the news showed afterwards:".
Line 2: blank.
Line 3: {tone_line}
Line 4: blank.
Then "What happened:" and exactly 3 lines starting with "• ": (1) how price moved versus the plan (entry, exit, outcome), (2) the broader market during the idea (BTC move), (3) the most relevant headline from the provided list during that window, or if none, say plainly that no clear news explained it.
Then a blank line and one line starting with "Lesson:" (max 22 words), process-focused (risk, sizing, timing), no excuses.
No buy or sell calls. No emojis except at most one in line 1. Reply with the post only."""
_VOICE_MAIN = "Voice: calm, analytical, matter-of-fact."
_VOICE_B = "Voice: warmer and more personal, a little emotional, still factual."


def _tone_line(c: dict) -> str:
    if c["net"] < 0:
        return "One honest sentence that not every trade wins and that this is a normal part of the process (vary the wording)."
    return "One honest sentence that one win proves little and the process matters more than any single result (vary the wording)."


def gather(c: dict, now: float | None = None) -> dict:
    """Факты: движение монеты, BTC за время идеи, заголовки про монету и рынок."""
    now = now or time.time()
    t0 = c.get("t0") or (c["closed_t"] - 24 * 3600)
    hold_h = max((c["closed_t"] - t0) / 3600, 0.1)
    btc = None
    bars = mover_setups.fetch_klines("BTC", "1h", 72, int((t0 - 3600) * 1000))
    bars = [b for b in bars if b[0] / 1000 >= t0 - 3600 and b[0] / 1000 <= c["closed_t"]]
    if len(bars) >= 2:
        btc = (bars[-1][4] / bars[0][1] - 1) * 100
    news = news_radar.fetch_news(now, max(hold_h + 12, 24))
    coin = [n["title"] for n in news if news_radar.coin_in_headline(n["title"]) == c["ticker"]][:3]
    market = [n["title"] for n in news if news_radar._MARKET_RE.search(n["title"]) and n["title"] not in coin][:3]
    return {"hold_h": hold_h, "btc": btc, "coin_news": coin, "market_news": market}


def facts_text(c: dict, g: dict) -> str:
    move = (c["exit"] / c["entry"] - 1) * 100
    lines = [f"Ticker: {c['ticker']}. Side: {c['side']}. Outcome: {_OUT[c['outcome']]}. Net result after fees: {c['net']:+.2f}%.",
             f"Entry {c['entry']:.6g}, stop {c['stop']:.6g}, target {c['target']:.6g}, exit {c['exit']:.6g}. Raw price move {move:+.2f}%.",
             f"Idea lasted {g['hold_h']:.0f} hours. The coin was {c['pct24']:+.1f}% over 24h when the idea opened."]
    if g["btc"] is not None:
        lines.append(f"BTC moved {g['btc']:+.1f}% during the idea.")
    lines.append("Headlines about this coin: " + (" | ".join(g["coin_news"]) or "none found"))
    lines.append("Market headlines: " + (" | ".join(g["market_news"]) or "none found"))
    return "\n".join(lines)


def validate(text: str, facts: str) -> tuple[bool, str]:
    lines = text.strip().split("\n")
    if len([x for x in lines if x.startswith("• ")]) != 3:
        return False, "нужно 3 пункта"
    if not any(x.startswith("Lesson:") for x in lines) or not any(x.startswith("What happened:") for x in lines):
        return False, "нет Lesson/What happened"
    if len(text) > 900 or _CALL_RE.search(text):
        return False, "длина или призыв"
    extra = _numbers(text) - _numbers(facts)
    if extra:
        return False, f"числа не из фактов: {sorted(extra)[:4]}"
    return style_guide.check(text)


def fallback(c: dict, s: dict | None = None) -> str:
    return mover_setups.build_result_text(c, s)


def build(c: dict, s: dict | None = None) -> str:
    if not config.GROQ_API_KEY or config.SQUARE_TEMPLATE_LANG != "en" or not config.TRADE_REVIEW_ENABLED:
        return fallback(c, s)
    try:
        g = gather(c)
        facts = facts_text(c, g)
        system = _PROMPT.format(tone_line=_tone_line(c)) + "\n" + style_guide.RULES + "\n" + (_VOICE_B if config.PROFILE == "b" else _VOICE_MAIN)
        text = call_groq(system, f"Facts:\n{facts}\n\nWrite the post.", max_tokens=450, temperature=0.8,
                         model=config.GROQ_MODEL_SECONDARY).strip().strip('"')
        ok, why = validate(text, facts)
        if not ok:
            logger.warning("Разбор идеи не прошёл проверку: %s", why)
            return fallback(c, s)
    except Exception:
        logger.exception("Разбор идеи: ошибка, использую шаблон")
        return fallback(c, s)
    return f"{text}\n\n{mover_setups.record_line(s)}\nNot financial advice.\n\n#{c['ticker']} #Crypto"
