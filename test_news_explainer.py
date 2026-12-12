import config
import news_explainer as ne

SRC = ("Bitcoin fell 17% on Thursday as liquidations passed 2 billion dollars. Analysts say the sell-off was driven by leverage, "
       "not by a protocol problem, and the required quantum computer does not exist yet.")
GOOD = """Bitcoin slides 17%: panic or protocol?

BTC dropped sharply as forced liquidations piled up across exchanges.

• Liquidations passed 2 billion dollars during the drop
• Analysts point to leverage as the driver of the sell-off
• A quantum machine able to break the network is not built yet

Bottom line: this looks like a leverage flush, not a failure of the network."""


def test_validate_ok():
    assert ne.validate(GOOD, SRC) == (True, "")


def test_validate_rejects_invented_number_call_and_copy():
    assert not ne.validate(GOOD.replace("2 billion", "5 billion"), SRC)[0]
    assert not ne.validate(GOOD.replace("Bottom line: this", "Bottom line: buy now, this"), SRC)[0]
    copied = GOOD.replace("• Analysts point to leverage as the driver of the sell-off",
                          "• the sell-off was driven by leverage, not by a protocol problem, and the required quantum computer")
    assert not ne.validate(copied, SRC)[0]
    assert not ne.validate(GOOD.replace("• A quantum", "A quantum"), SRC)[0]


def test_voice_differs_by_profile(monkeypatch):
    monkeypatch.setattr(config, "PROFILE", "")
    a = ne.system_prompt()
    monkeypatch.setattr(config, "PROFILE", "b")
    b = ne.system_prompt()
    assert "analytical" in a and "emotional" in b and a != b


def test_build_post_tail(monkeypatch):
    monkeypatch.setattr(config, "PROFILE", "")
    t = ne.build_post(GOOD, ["BTC"])
    assert t.endswith("#CryptoNews") and "$BTC" in t and "Not financial advice." in t
    monkeypatch.setattr(config, "PROFILE", "b")
    assert ne.build_post(GOOD, ["BTC"]).endswith("#Altcoins")


def test_generate_uses_groq_and_validates(monkeypatch):
    store = {}
    monkeypatch.setattr(ne.queue_manager, "_get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(ne.queue_manager, "_set", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(ne.style_guide, "pick_skeleton", lambda last, rng=None: "bullets")
    monkeypatch.setattr(ne, "call_groq", lambda *a, **k: GOOD)
    assert ne.generate({"title": "Bitcoin fell 17%"}, SRC) == GOOD
    assert store["news_explainer_skeleton"] == "bullets"
    monkeypatch.setattr(ne, "call_groq", lambda *a, **k: "no structure")
    assert ne.generate({"title": "x"}, SRC) is None


def test_pick_skips_seen_and_repeats():
    news = [{"id": "1", "title": "Bitcoin ETF approved by SEC"}, {"id": "2", "title": "Solana outage halts network"}]
    got = ne.pick(news, {"1"}, [], lambda t: True)
    assert got and got[0]["id"] == "2" and got[1] == "SOL"
    assert ne.pick(news, {"1", "2"}, [], lambda t: True) is None


def test_pick_prefers_urgent():
    news = [{"id": "1", "title": "Bitcoin ETF approved by SEC"}, {"id": "2", "title": "Exchange hacked, funds stolen"}]
    got = ne.pick(news, set(), [], lambda t: True)
    assert got[0]["id"] == "2" and got[1] == "BTC"
