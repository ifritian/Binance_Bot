import pytest

import coin_whitelist
import config
import main
import market_digest
import mover_setups
import rsi_alert
import rsi_telegram


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))


def _bars(closes):
    return [(i * 3600_000, c, c * 1.005, c * 0.995, c, 1000.0) for i, c in enumerate(closes)]


RISING = _bars([100 + i * 1.5 + (i % 3) * 0.2 for i in range(150)])
FALLING = _bars([300 - i * 1.5 - (i % 3) * 0.2 for i in range(150)])
FLAT = _bars([100 + (i % 2) for i in range(150)])


def test_detect_sides():
    d = rsi_telegram.detect(RISING, 80, 20, {"high"})
    assert d and d["kind"] == "high" and d["rsi"] >= 80
    assert rsi_telegram.detect(RISING, 80, 20, {"low"}) is None
    assert rsi_telegram.detect(FALLING, 80, 20, {"high"}) is None
    d = rsi_telegram.detect(FALLING, 80, 20, {"high", "low"})
    assert d and d["kind"] == "low" and d["rsi"] <= 20
    assert rsi_telegram.detect(FLAT, 80, 20, {"high", "low"}) is None
    assert rsi_telegram.detect(_bars([1, 2, 3]), 80, 20, {"high"}) is None


def _r(t, p, c, v="500000000"):
    return {"symbol": f"{t}USDT", "lastPrice": str(p), "priceChangePercent": str(c), "quoteVolume": v}


def test_pick_candidates_filters_and_cooldown():
    rows = [_r("SUI", 2.5, 12), _r("SOL", 150, -15), _r("FAKE", 1, 90), _r("ADA", .5, 30, "1000"), _r("DOGE", .1, 1.0), _r("XRP", .6, 5)]
    allowed = {"SUI", "SOL", "ADA", "DOGE", "XRP"}
    kw = dict(min_volume=30e6, min_move=3.0, cooldown_s=6 * 3600, limit=15)
    got = rsi_telegram.pick_candidates(rows, allowed, {}, 1e6, sides={"high"}, **kw)
    assert [c[1] for c in got] == ["SUI", "XRP"]                      # SOL падает, FAKE вне списка, ADA мал по объёму, DOGE почти не двигался
    got = rsi_telegram.pick_candidates(rows, allowed, {}, 1e6, sides={"high", "low"}, **kw)
    assert [c[1] for c in got] == ["SOL", "SUI", "XRP"]
    got = rsi_telegram.pick_candidates(rows, allowed, {"SUI": 1e6 - 60}, 1e6, sides={"high"}, **kw)
    assert [c[1] for c in got] == ["XRP"]                              # SUI в кулдауне


def test_build_text():
    d = {"rsi": 87.4, "kind": "high", "since_h": 80, "hours": 140}
    t = rsi_telegram.build_text("SUI", d, 2.5, 18.4, 152e6, 79.0, mover_setups._px)
    assert "$SUI" in t and "RSI 87" in t and "+18.4%" in t and "15m RSI 79" in t and "$152M" in t
    assert "3 days ago" in t and "Not financial advice" in t and "#SUI" in t and "{" not in t
    d = {"rsi": 12.0, "kind": "low", "since_h": None, "hours": 140}
    t = rsi_telegram.build_text("SOL", d, 150.0, -15.0, 2.4e9, None, mover_setups._px)
    assert "very oversold" in t and "$2.4B" in t and "15m" not in t and "5 days" in t


def _wire(monkeypatch, sent):
    monkeypatch.setattr(config, "RSI_TG_ENABLED", True)
    monkeypatch.setattr(config, "SQUARE_TEMPLATE_LANG", "en")
    monkeypatch.setattr(config, "RSI_TG_SIDES", {"high"})
    monkeypatch.setattr(main.telegram_publisher, "is_configured", lambda: True)
    monkeypatch.setattr(main.telegram_publisher, "publish_post", lambda text, image=None: sent.append(text) or {})
    monkeypatch.setattr(market_digest, "fetch_ticker_rows", lambda: [_r("SUI", 2.5, 12), _r("XRP", .6, 5)])
    monkeypatch.setattr(coin_whitelist, "allowed_tickers", lambda: {"SUI", "XRP"})
    monkeypatch.setattr(mover_setups, "fetch_klines", lambda t, i, n, start_ms=None: RISING if i == "1h" else _bars([1 + k * 0.01 for k in range(60)]))
    monkeypatch.setattr(rsi_alert, "chart", lambda *a, **k: None)


def test_sends_instantly_then_cooldown_then_next_coin(monkeypatch):
    sent = []
    _wire(monkeypatch, sent)
    main.try_send_rsi_telegram()
    assert len(sent) == 1 and "$SUI" in sent[0] and "RSI" in sent[0]
    main.try_send_rsi_telegram()                      # интервал между проходами ещё не прошёл
    assert len(sent) == 1
    monkeypatch.setattr(config, "RSI_TG_SCAN_GAP_SECONDS", 0)
    main.try_send_rsi_telegram()                      # SUI в кулдауне, берём следующую
    assert len(sent) == 2 and "$XRP" in sent[1]
    main.try_send_rsi_telegram()
    assert len(sent) == 2                             # обе монеты в кулдауне


def test_daily_cap_and_disabled(monkeypatch):
    sent = []
    _wire(monkeypatch, sent)
    monkeypatch.setattr(config, "RSI_TG_SCAN_GAP_SECONDS", 0)
    monkeypatch.setattr(config, "RSI_TG_MAX_PER_DAY", 1)
    main.try_send_rsi_telegram()
    main.try_send_rsi_telegram()
    assert len(sent) == 1
    sent.clear()
    monkeypatch.setattr(config, "RSI_TG_ENABLED", False)
    main.try_send_rsi_telegram()
    assert sent == []


def test_telegram_error_does_not_break_tick(monkeypatch):
    sent = []
    _wire(monkeypatch, sent)
    def boom(text, image=None):
        raise RuntimeError("telegram down")
    monkeypatch.setattr(main.telegram_publisher, "publish_post", boom)
    main.try_send_rsi_telegram()                      # не падает
    assert sent == [] and not main.queue_manager._get(rsi_telegram.KEY)


def test_rsi_extreme_crosspost_skips_delayed_telegram(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "_schedule_crossposts", lambda *a, **k: calls.append(k))
    monkeypatch.setattr(config, "RSI_TG_ENABLED", True)
    main._maybe_crosspost("rsi_extreme", "$SUI text", None)
    main._maybe_crosspost("digest", "$SUI digest", None)
    assert calls[0]["skip_telegram"] is True and calls[1]["skip_telegram"] is False
    calls.clear()
    monkeypatch.setattr(config, "RSI_TG_ENABLED", False)
    main._maybe_crosspost("rsi_extreme", "$SUI text", None)
    assert calls[0]["skip_telegram"] is False
