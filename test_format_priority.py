import time

import config
import format_priority as fp


def _at(hour):
    return time.mktime(time.strptime(f"2026-12-11 {hour:02d}:00", "%Y-%m-%d %H:%M")) - time.timezone


def test_tiers():
    assert fp.tier("news_explainer") == 1 and fp.tier("quick_setup") == 2 and fp.tier("wry") == 3


def test_tier1_never_blocked():
    assert fp.allowed("news_explainer", [], 1, _at(6))


def test_lower_tiers_wait_while_reserved(monkeypatch):
    monkeypatch.setattr(config, "SQUARE_ACTIVE_HOUR_END_UTC", 11)
    t = _at(6)
    # 4 слота, ничего не опубликовано: резерв tier1 = 2
    assert fp.allowed("quick_setup", [], 4, t)          # осталось 4 > 2
    assert fp.allowed("wry", [], 4, t)                  # 4 > 2 + 1
    # осталось 3: wry (резерв 3) стоп, quick_setup (резерв 2) проходит
    assert not fp.allowed("wry", [], 3, t)                # резерв 2 + 1 = 3, осталось 3
    assert fp.allowed("wry", [{"fmt": "quick_setup"}], 3, t)   # квота tier2 закрыта
    assert fp.allowed("quick_setup", [{"fmt": "wry"}], 3, t)
    # осталось 2 и tier1 ещё ни одного: quick_setup стоп
    assert not fp.allowed("quick_setup", [{"fmt": "digest"}, {"fmt": "fear_greed"}], 2, t)
    # tier1 выложил обе квоты - резерв снят
    log = [{"fmt": "news_explainer"}, {"fmt": "story_card"}]
    assert fp.allowed("quick_setup", log, 2, t)


def test_reserve_released_near_window_end(monkeypatch):
    monkeypatch.setattr(config, "SQUARE_ACTIVE_HOUR_END_UTC", 11)
    assert fp.allowed("wry", [], 1, _at(10))


def test_can_be_disabled(monkeypatch):
    monkeypatch.setattr(config, "PRIORITY_ENABLED", False)
    assert fp.allowed("wry", [], 1, _at(6))
