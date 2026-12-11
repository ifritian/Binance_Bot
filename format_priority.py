"""Приоритеты форматов: "зелёный свет" важным и "стоп" менее важным, когда дневной лимит постов подходит к концу.

Три уровня. Уровень 1 (самые сильные: свежая новость с разбором, карточка движения, шок рынка, срочные новости, итоги идей)
никогда не блокируется. Уровни 2 и 3 пропускаются, если оставшиеся слоты дня нужны для ещё не выложенной квоты уровней выше.
Резерв снимается за час до конца окна: незанятые слоты не пропадают. Названия - и имена функций try_publish_*, и форматы из журнала."""
import time

import config

TIER1 = {"news_explainer", "story_card", "hot_mover", "market_shock", "breaking_news", "binance_breaking",
         "listing_announcement", "announcement", "mover_result", "emergency_post", "trend_breakout"}
TIER3 = {"square_question", "question", "wry", "funding_radar", "funding", "anchor", "momentum", "weekly_brief",
         "mover_followup", "rsi_extreme", "rsi_alert", "volume_alert"}


def tier(fmt: str) -> int:
    if fmt in TIER1:
        return 1
    if fmt in TIER3:
        return 3
    return 2


def _quota(t: int) -> int:
    return {1: config.PRIORITY_TIER1_QUOTA, 2: config.PRIORITY_TIER2_QUOTA}.get(t, 0)


def allowed(fmt: str, counted_log: list, remaining: int, now: float | None = None) -> bool:
    """counted_log - сегодняшние посты окна (записи журнала с ключом fmt); remaining - свободные слоты дня."""
    my = tier(fmt)
    if my == 1 or not config.PRIORITY_ENABLED:
        return True
    hour = time.gmtime(now or time.time()).tm_hour
    if hour >= config.SQUARE_ACTIVE_HOUR_END_UTC - 1:
        return True
    posted = {1: 0, 2: 0, 3: 0}
    for p in counted_log:
        posted[tier(p.get("fmt", ""))] += 1
    reserved = sum(max(0, _quota(t) - posted[t]) for t in range(1, my))
    return remaining > reserved
