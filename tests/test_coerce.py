from agent.coerce import clamp_int


def test_clamp_int_string():
    assert clamp_int("4", 5) == 4


def test_clamp_int_none():
    assert clamp_int(None, 5) == 5


def test_clamp_int_invalid():
    assert clamp_int("abc", 3) == 3


def test_clamp_int_bounds():
    assert clamp_int(99, 5, lo=1, hi=10) == 10
