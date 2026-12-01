import random

import pytest

import config
import story_card as sc


def _mk(drop=True, vol_mult=6, pct=None, daily_vol=(2e7, 3e7), seed=3):
    random.seed(seed)
    bars, p, t0 = [], 0.87, 1_700_000_000_000
    for i in range(120):
        if i < 108:
            p *= 1 + random.gauss(0, 0.004)
        elif i < 112:
            p *= 1 + (-1 if drop else 1) * abs(random.gauss(0.012, 0.004))
        else:
            p *= 1 + random.gauss(0, 0.004)
        o, c = p * (1 + random.gauss(0, 0.002)), p
        h, lo = max(o, c) * (1 + abs(random.gauss(0, 0.003))), min(o, c) * (1 - abs(random.gauss(0, 0.003)))
        bars.append((t0 + i * 3600_000, o, h, lo, c, random.uniform(2e5, 4e5) * (vol_mult if 108 <= i < 113 else 1)))
    daily = [(t0 + i * 86400_000, 1, 1.1, 0.9, 0.85 + random.gauss(0, 0.03), random.uniform(*daily_vol)) for i in range(45)]
    pct = pct if pct is not None else (-7.6 if drop else 9.2)
    row = {"lastPrice": str(bars[-1][4]), "priceChangePercent": str(pct), "quoteVolume": str(sum(b[5] * b[4] for b in bars[-24:]) * 40)}
    return row, bars, daily


def test_analyze_down_and_up():
    row, bars, daily = _mk(True)
    a = sc.analyze("DEMO", row, bars, daily, -3.4)
    assert a["down"] and a["vol_x"] > 2.5 and 3 <= len(a["facts"]) <= 4
    assert any("Volume is" in f and "14-day average" in f for f in a["facts"])
    assert any("BTC is" in f for f in a["facts"])
    row, bars, daily = _mk(False)
    a = sc.analyze("DEMO", row, bars, daily, 0.4)
    assert not a["down"] and len(a["facts"]) == 4


def test_analyze_rejects_weak_volume_move_and_short_history():
    row, bars, daily = _mk(True)
    row["quoteVolume"] = "1000000"                                       # объём не аномален
    assert sc.analyze("DEMO", row, bars, daily, 0.0) is None
    row, bars, daily = _mk(True, pct=-2.0)                               # движение мало
    assert sc.analyze("DEMO", row, bars, daily, 0.0) is None
    row, bars, daily = _mk(True)
    assert sc.analyze("DEMO", row, bars[:30], daily, 0.0) is None        # мало свечей
    assert sc.analyze("DEMO", row, bars, daily[:5], 0.0) is None         # мало дневных


def test_text_is_honest_and_complete():
    row, bars, daily = _mk(True)
    a = sc.analyze("DEMO", row, bars, daily, -3.4)
    t = sc.build_text(a)
    assert t.startswith("🔻 $DEMO dropped") and "My take:" in t and "👇" in t and "Not financial advice." in t
    assert "http" not in t and t.rstrip().endswith("$DEMO #DEMO #Crypto")
    assert "because" not in t.lower()                                    # причин не выдумываем
    row, bars, daily = _mk(False)
    up = sc.build_text(sc.analyze("DEMO", row, bars, daily, 0.4))
    assert up.startswith("🔺 $DEMO jumped") and "hold" in up


def test_shortlist_filters():
    rows = [{"symbol": "AAAUSDT", "quoteVolume": "5e7", "priceChangePercent": "-9"},
            {"symbol": "USDCUSDT", "quoteVolume": "9e9", "priceChangePercent": "-9"},
            {"symbol": "SMALLUSDT", "quoteVolume": "1e6", "priceChangePercent": "-20"},
            {"symbol": "FLATUSDT", "quoteVolume": "9e8", "priceChangePercent": "1"},
            {"symbol": "RECENTUSDT", "quoteVolume": "5e7", "priceChangePercent": "12"},
            {"symbol": "COOLUSDT", "quoteVolume": "5e7", "priceChangePercent": "12"}]
    out = sc.shortlist(rows, "earlier $RECENT post", {"COOL": 1e9 - 1000.0}, now=1e9)
    assert [t for t, _r in out] == ["AAA"]


def test_render_creates_image(tmp_path):
    from PIL import Image
    row, bars, daily = _mk(True)
    a = sc.analyze("DEMO", row, bars, daily, -3.4)
    p = sc.render(a, tmp_path / "x.png")
    assert Image.open(p).size == (sc.W, sc.H)


def test_indicators():
    assert sc.rsi([1.0] * 5) == [None] * 5
    up = sc.rsi([float(i) for i in range(1, 40)])
    assert up[-1] == 100.0
    assert sc.ema([2.0, 2.0, 2.0], 3) == [2.0, 2.0, 2.0]


def test_hot_mover_uses_story_card(monkeypatch, tmp_path):
    import main
    row, bars, daily = _mk(True)
    row["symbol"] = "DEMOUSDT"
    posts = []
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    monkeypatch.setattr(main.queue_manager, "_get", lambda k: {"hot_mover_log": {}, "price_snaps": [], "story_card_probe": 0}.get(k) or ([] if k == "square_post_log" else None))
    monkeypatch.setattr(main.queue_manager, "_set", lambda k, v: None)
    monkeypatch.setattr(main.queue_manager, "set_last_post_time", lambda k: None)
    monkeypatch.setattr(main.mover_setups, "fetch_klines", lambda t, i, n, **k: bars if i == "1h" else daily)
    monkeypatch.setattr(main, "_post", lambda fmt, text, **k: posts.append((fmt, text, k)) or {"status": "ok"})
    log = {}
    ok = main._try_story_card([row, {"symbol": "BTCUSDT", "priceChangePercent": "-1.0", "quoteVolume": "1e10"}], log, 5_000_000.0)
    assert ok and posts and posts[0][0] == "story_card" and "DEMO" in log and posts[0][2]["image_paths"]


def test_plain_chart_style_has_no_handwriting_and_uses_green_red(monkeypatch, tmp_path):
    import chart_generator as cg
    monkeypatch.setattr(config, "CHART_STYLE", "plain")
    monkeypatch.setattr(cg, "_CHARTS_DIR", tmp_path)
    called = []
    import hand_draw
    monkeypatch.setattr(hand_draw, "annotate_setup", lambda *a, **k: called.append(1))
    assert cg._up_color() == "#2EBD85" and cg._down_color() == "#E5484D"
    cs = [{"open_time": 1_700_000_000_000 + i * 3600_000, "open": 5.0 + i * 0.01, "high": 5.2 + i * 0.01, "low": 4.9 + i * 0.01,
           "close": 5.05 + i * 0.01, "volume": 1000.0} for i in range(40)]
    assert cg.generate_trade_chart("DEMO", cs, entry=5.4, stop=5.2, target=5.8, title="t", suffix="_x", tf_label="1h", sketch_side="long")
    assert not called
    monkeypatch.setattr(config, "CHART_STYLE", "")
    assert cg._up_color() == cg._UP_COLOR
