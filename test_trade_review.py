import config
import trade_review as tr

C = {"ticker": "SOL", "side": "long", "entry": 100.0, "stop": 96.0, "target": 106.0, "pct24": 8.2, "exit": 96.0,
     "net": -4.2, "outcome": "stop", "t0": 1000.0, "closed_t": 1000.0 + 5 * 3600}
G = {"hold_h": 5.0, "btc": -1.9, "coin_news": ["Solana network sees brief slowdown"], "market_news": []}
GOOD = """-4.2% on $SOL. The chart was fine, the market was not.

Not every trade wins, and a stop is a normal part of the process.

What happened:
• Price moved against the plan and hit the stop at 96.
• BTC slid 1.9% over the same window.
• A headline about a brief Solana network slowdown appeared during the idea.

Lesson: size so that a stop is a data point, not a problem."""


def test_facts_contain_numbers():
    f = tr.facts_text(C, G)
    assert "-4.20%" in f and "BTC moved -1.9%" in f and "Solana network" in f


def test_validate():
    f = tr.facts_text(C, G)
    assert tr.validate(GOOD, f)[0]
    assert not tr.validate(GOOD.replace("96.", "97."), f)[0]
    assert not tr.validate(GOOD.replace("Lesson:", "Note:"), f)[0]
    assert not tr.validate(GOOD.replace("hit the stop", "hit the stop, buy now"), f)[0]


def test_build_uses_model_and_falls_back(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "x")
    monkeypatch.setattr(tr, "gather", lambda c: G)
    monkeypatch.setattr(tr, "call_groq", lambda *a, **k: GOOD)
    out = tr.build(C)
    assert out.startswith("-4.2% on $SOL") and "Track record" in out and "Not financial advice." in out
    monkeypatch.setattr(tr, "call_groq", lambda *a, **k: "garbage")
    assert "was stopped out" in tr.build(C)
    monkeypatch.setattr(tr, "call_groq", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    assert "was stopped out" in tr.build(C)
