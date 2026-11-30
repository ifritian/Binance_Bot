import time

import config
import main

DAY = 1_796_000_000 - 1_796_000_000 % 86400          # начало суток UTC


def _h(h, m=0):
    return DAY + h * 3600 + m * 60


def _freeze(monkeypatch, now):
    real_gmtime = time.gmtime
    monkeypatch.setattr(time, "time", lambda: now)
    monkeypatch.setattr(time, "gmtime", lambda s=None: real_gmtime(now if s is None else s))


def test_cap_counts_only_todays_posts_inside_window(monkeypatch):
    monkeypatch.setattr(config, "SQUARE_ACTIVE_HOUR_START_UTC", 5)
    monkeypatch.setattr(config, "SQUARE_ACTIVE_HOUR_END_UTC", 11)
    monkeypatch.setattr(config, "SQUARE_MAX_POSTS_PER_DAY", 4)
    monkeypatch.setattr(config, "MIN_SQUARE_POST_SPACING_MINUTES", 90)
    log = [{"ts": _h(-24 + 9), "fmt": "digest"}, {"ts": _h(-24 + 10, 46), "fmt": "breaking_news"},      # вчера утром
           {"ts": _h(-24 + 13, 43), "fmt": "quick_setup"}, {"ts": _h(-1, -18), "fmt": "hot_mover"},       # вчера днём, ночью
           {"ts": _h(4, 51), "fmt": "breaking_news"},                                                       # сегодня до окна
           {"ts": _h(5, 41), "fmt": "quick_setup"}]                                                          # сегодня в окне
    now = _h(8, 57)
    assert main._posts_counted_today(log, now) == 1
    monkeypatch.setattr(main.queue_manager, "_get", lambda k, d=None: log if k == "square_post_log" else d)
    monkeypatch.setattr(main.queue_manager, "seconds_since_last_post", lambda k: 10_000)
    monkeypatch.setattr(main.peer, "seconds_since_last_post", lambda: 10 ** 9)
    _freeze(monkeypatch, now)
    assert main._square_slot_available() is True


def test_cap_reached_inside_window_blocks(monkeypatch):
    monkeypatch.setattr(config, "SQUARE_ACTIVE_HOUR_START_UTC", 5)
    monkeypatch.setattr(config, "SQUARE_ACTIVE_HOUR_END_UTC", 11)
    monkeypatch.setattr(config, "SQUARE_MAX_POSTS_PER_DAY", 4)
    monkeypatch.setattr(config, "MIN_SQUARE_POST_SPACING_MINUTES", 90)
    log = [{"ts": _h(5 + i, 5), "fmt": "quick_setup"} for i in range(4)]
    now = _h(10, 30)
    monkeypatch.setattr(main.queue_manager, "_get", lambda k, d=None: log if k == "square_post_log" else d)
    monkeypatch.setattr(main.queue_manager, "seconds_since_last_post", lambda k: 10_000)
    monkeypatch.setattr(main.peer, "seconds_since_last_post", lambda: 10 ** 9)
    _freeze(monkeypatch, now)
    assert main._square_slot_available() is False
    log.pop()                                                          # на один пост меньше - слот есть
    assert main._square_slot_available() is True


def test_video_and_article_do_not_count():
    now = _h(9)
    log = [{"ts": _h(6), "fmt": "video"}, {"ts": _h(7), "fmt": "article"}, {"ts": _h(8), "fmt": "digest"}]
    assert main._posts_counted_today(log, now) == 1
