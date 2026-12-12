import style_guide as sg


def test_banned_phrase_rejected():
    assert not sg.check("Bitcoin fell. It's worth noting that volume was high.")[0]


def test_one_emoji_max_and_dashes():
    assert not sg.check("Big move 🚀 here 🔥")[0]
    assert not sg.check("Price fell — hard — today")[0]


def test_monotone_rhythm_rejected_and_varied_ok():
    mono = "Bitcoin fell sharply during the morning session today. Ether followed it lower in the afternoon trading. Volume stayed above the weekly average for hours."
    assert not sg.check(mono)[0]
    varied = "Bitcoin fell sharply during the morning session and kept sliding while volume stayed above the weekly average. Ether followed. Why does that matter? Because breadth was wide."
    assert sg.check(varied) == (True, "")


def test_skeleton_rotation_never_repeats():
    import random
    r = random.Random(1)
    last = None
    for _ in range(30):
        nxt = sg.pick_skeleton(last, r)
        assert nxt != last and nxt in sg.SKELETONS
        last = nxt
