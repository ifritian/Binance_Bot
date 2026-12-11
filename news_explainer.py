"""Формат "News explained": свежая новость крупного англоязычного СМИ, разобранная по пунктам.

Заголовок-зацепка, одна строка сути, три фактических пункта, короткий вывод, кэштеги монет и два графика (2 дня и 7 дней).
У основного аккаунта тон спокойный и аналитический, у второго (PROFILE b) эмоциональнее, но факты те же.
Защита: все числа в тексте должны быть в источнике (нет выдуманных цифр), нет призывов купить/продать, нет длинных дословных
кусков источника, пост оканчивается дисклеймером. При любой ошибке сети/модели формат просто пропускает окно."""
import html
import logging
import re

import requests

import config
import news_radar
from groq_client import call_groq

logger = logging.getLogger(__name__)

MIN_BULLETS, MAX_BULLETS = 3, 3
MAX_LEN = 900
_OVERLAP_WORDS = 8
_CALL_RE = re.compile(r"\b(buy now|sell now|you should (?:buy|sell)|go long|go short|must buy|don't miss|guaranteed|to the moon)\b", re.IGNORECASE)
_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

_COMMON = """You write one structured Binance Square post about a news item that was just published.
Use ONLY facts that are in the source text below. Never add numbers, names, dates or quotes that are not in the source.
Format, exactly:
Line 1: a short headline-hook (max 12 words, no hashtags, may end with ? or !).
Line 2: blank.
Line 3: one sentence saying what happened (a concrete fact).
Line 4: blank.
Then exactly three lines, each starting with "• ", each one concrete fact or implication from the source (max 22 words each).
Then a blank line, then one line starting with "Bottom line:" with your measured conclusion (max 28 words). No buy or sell calls, no price targets.
Do not name the outlet. Retell in your own words, never copy 6+ words in a row from the source. No emojis except at most one in the headline.
Reply with the post only."""

VOICE_MAIN = "Voice: calm, analytical, precise. Like an experienced market analyst: separates fact from speculation, no hype, no exclamation marks." 
VOICE_B = "Voice: warmer and more emotional, personal reactions allowed (\"honestly, this one caught my eye\"), exclamation marks allowed, but still factual and never a call to buy or sell."


def system_prompt() -> str:
    return _COMMON + "\n" + (VOICE_B if config.PROFILE == "b" else VOICE_MAIN)


def _strip_tags(t: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def fetch_article(link: str, fallback: str = "", limit: int = 3500) -> str:
    """Текст статьи (абзацы <p>); при сбое - описание из RSS."""
    try:
        r = requests.get(link, headers=news_radar.HEADERS, timeout=15)
        r.raise_for_status()
        paras = [_strip_tags(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", r.text, flags=re.S | re.I)]
        text = " ".join(p for p in paras if len(p) > 50)
        if len(text) > 300:
            return text[:limit]
    except requests.RequestException as e:
        logger.warning("Статья недоступна (%s): %s", link, e)
    return _strip_tags(fallback)[:limit]


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUM_RE.findall(text)}


def _has_overlap(text: str, source: str) -> bool:
    w = re.findall(r"[a-z0-9']+", text.lower())
    src = " " + " ".join(re.findall(r"[a-z0-9']+", source.lower())) + " "
    return any(" " + " ".join(w[i:i + _OVERLAP_WORDS]) + " " in src for i in range(len(w) - _OVERLAP_WORDS + 1))


def validate(text: str, source: str) -> tuple[bool, str]:
    lines = [ln for ln in text.strip().split("\n")]
    bullets = [ln for ln in lines if ln.startswith("• ")]
    if len(bullets) != 3:
        return False, f"нужно 3 пункта, есть {len(bullets)}"
    if not any(ln.startswith("Bottom line:") for ln in lines):
        return False, "нет строки Bottom line"
    if len(text) > MAX_LEN or len(lines[0]) < 8:
        return False, "слишком длинно или нет заголовка"
    if _CALL_RE.search(text):
        return False, "призыв к сделке"
    extra = _numbers(text) - _numbers(source)
    if extra:
        return False, f"числа не из источника: {sorted(extra)[:4]}"
    if _has_overlap(text, source):
        return False, "дословный кусок источника"
    return True, ""


def clean_output(raw: str) -> str:
    out = raw.strip().strip('"')
    out = re.sub(r"^#+\s*", "", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return "\n".join(ln.rstrip() for ln in out.split("\n"))


def generate(item: dict, article: str) -> str | None:
    source = f"{item['title']}. {article}"
    raw = call_groq(system_prompt(), f"Source text:\n{source}\n\nWrite the post.", max_tokens=450, temperature=0.8,
                    model=config.GROQ_MODEL_SECONDARY)
    text = clean_output(raw)
    ok, why = validate(text, source)
    if not ok:
        logger.warning("News explained не прошёл проверку: %s", why)
        return None
    return text


def pick(news: list[dict], seen: set[str], recent_texts: list[str], coin_ok) -> tuple[dict, str] | None:
    """(новость, тикер) - первая свежая новость про разрешённую монету или про рынок в целом (тогда BTC)."""
    fresh = [n for n in news if n["id"] not in seen and not news_radar.is_repeat(n["title"], recent_texts)]
    fresh.sort(key=lambda n: not news_radar._URGENT_RE.search(n["title"]))   # срочные (взлом, иск, депег) - первыми
    for n in fresh:
        t = news_radar.coin_in_headline(n["title"])
        if t and coin_ok(t):
            return n, t
        if news_radar._MARKET_RE.search(n["title"]) or news_radar._URGENT_RE.search(n["title"]):
            return n, t if t else "BTC"
    return None


def build_post(text: str, tickers: list[str]) -> str:
    tags = " ".join(f"${t}" for t in tickers)
    tail = "#CryptoNews" if config.PROFILE != "b" else "#CryptoNews #Altcoins"
    return f"{text}\n\n{tags}\n\nNot financial advice.\n\n{tail}"
