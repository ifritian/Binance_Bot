import math

import config
import news_card as nc
from PIL import Image


def test_mood():
    assert nc.mood("Exchange hacked, funds stolen", 1) == "alarm"
    assert nc.mood("ETF approved", 5) == "up" and nc.mood("Update", -4) == "down" and nc.mood("Update", 0.3) == "calm"


def test_styles_differ_and_render(tmp_path, monkeypatch):
    closes = [100 + 5 * math.sin(i / 5) for i in range(60)]
    monkeypatch.setattr(config, "PROFILE", "")
    a = nc.render("Bitcoin slides 17%: panic or protocol?", "BTC", -17.0, closes, tmp_path / "a.png", "CoinDesk")
    monkeypatch.setattr(config, "PROFILE", "b")
    b = nc.render("Bitcoin slides 17%: panic or protocol?", "BTC", -17.0, closes, tmp_path / "b.png")
    ia, ib = Image.open(a), Image.open(b)
    assert ia.size == ib.size == (1600, 840)
    assert list(ia.getdata()) != list(ib.getdata())
    assert nc.style() == "emotional"


def test_render_without_series(tmp_path):
    assert nc.render("Short", "ETH", 1.0, [], tmp_path / "c.png").exists()
