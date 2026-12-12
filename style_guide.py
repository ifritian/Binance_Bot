"""Единый свод стиля для текстов, которые пишет модель: меньше "ИИ-вида", больше живого ритма и конкретики.

Три части: правила для запроса (RULES), проверка результата кодом (check: чёрный список оборотов, ритм, эмодзи, тире) и
ротация "скелетов" поста, чтобы подряд не выходили две одинаковые формы. Проверка дешёвая и не зависит от модели."""
import random
import re

BANNED = [
    "it's worth noting", "it is worth noting", "worth noting", "in the ever-evolving", "ever-evolving", "let's dive", "dive into",
    "here's the thing", "game-changer", "game changer", "navigate the", "landscape", "delve", "testament to", "in conclusion",
    "at the end of the day", "buckle up", "unlock", "revolutionary", "paradigm", "tapestry", "in today's fast-paced",
    "it's important to note", "it is important to note", "moreover", "furthermore", "not just", "stay tuned",
]

RULES = """Style rules (strict):
- Sound like one specific person writing quickly, not a press release. Plain words, concrete numbers from the facts, no filler.
- Vary sentence length on purpose: after a long sentence, put a very short one (2-5 words). Never write three sentences of similar length in a row.
- Allowed once at most: a rhetorical question that you answer yourself right after.
- First person ("I", "my read") is welcome when it is natural; an honest "not sure" beats fake certainty.
- No stock phrases (for example: "worth noting", "game-changer", "navigate", "landscape", "dive into", "moreover"). No "not X, but Y" more than once.
- At most one emoji in the whole text. At most one dash used as punctuation."""

# скелеты новостного разбора: имя -> подсказка по форме
SKELETONS = {
    "bullets": "Shape: hook, one-sentence summary, exactly three '• ' fact lines, then a 'Bottom line:' line.",
    "story": "Shape: hook, then one tight paragraph of 3-4 sentences telling what happened and why it matters (no bullets), then a 'Bottom line:' line.",
    "qa": "Shape: hook as a question, then 'Short answer:' with one sentence, then two '• ' lines of evidence, then a 'Bottom line:' line.",
}


def pick_skeleton(last: str | None, rng=random) -> str:
    return rng.choice([k for k in SKELETONS if k != last] or list(SKELETONS))


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 2]


def check(text: str) -> tuple[bool, str]:
    low = text.lower()
    for b in BANNED:
        if b in low:
            return False, f"шаблонный оборот: {b}"
    emoji = re.findall(r"[\U0001F300-\U0001FAFF☀-➿]", text)
    if len(emoji) > 1:
        return False, "больше одного эмодзи"
    if len(re.findall(r"\s[—–-]\s|—", text)) > 1:
        return False, "много тире"
    lens = [len(s.split()) for s in _sentences(text) if not s.startswith("•") and ":" not in s[:12]]
    for i in range(len(lens) - 2):
        a, b, c = lens[i:i + 3]
        if min(a, b, c) >= 8 and max(a, b, c) - min(a, b, c) <= 3:
            return False, "три предложения одной длины подряд"
    return True, ""
