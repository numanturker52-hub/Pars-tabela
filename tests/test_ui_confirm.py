import threading

from agent.ui_confirm import ConfirmBridge, try_typed_confirm


def test_not_pending_before_begin():
    bridge = ConfirmBridge()
    assert bridge.is_pending() is False
    assert try_typed_confirm(bridge, "evet") is None
    assert try_typed_confirm(bridge, "chrome ac") is None


def test_complete_true():
    bridge = ConfirmBridge()
    bridge.begin()
    assert bridge.is_pending() is True
    assert bridge.complete(True) is True
    assert bridge.wait(timeout=1) is True
    assert bridge.is_pending() is False


def test_x_close_without_complete_is_false():
    bridge = ConfirmBridge()
    bridge.begin()
    assert bridge.is_pending() is True
    assert bridge.wait(timeout=0.05) is False
    assert bridge.is_pending() is False


def test_complete_from_worker_thread():
    bridge = ConfirmBridge()
    bridge.begin()

    def worker() -> None:
        bridge.complete(True)

    t = threading.Thread(target=worker)
    t.start()
    try:
        assert bridge.wait(timeout=2) is True
    finally:
        t.join(timeout=2)


def test_first_complete_wins():
    bridge = ConfirmBridge()
    bridge.begin()
    assert bridge.complete(True) is True
    assert bridge.complete(False) is False
    assert bridge.wait(timeout=1) is True


def test_typed_confirm_yes_no_and_ignore():
    yes = ConfirmBridge()
    yes.begin()
    assert try_typed_confirm(yes, "evet") is True
    assert yes.wait(timeout=1) is True

    no = ConfirmBridge()
    no.begin()
    assert try_typed_confirm(no, "hayir") is False
    assert no.wait(timeout=1) is False

    other = ConfirmBridge()
    other.begin()
    assert try_typed_confirm(other, "chrome ac") is None
    assert other.is_pending() is True
    assert try_typed_confirm(other, "onayla") is True
    assert other.wait(timeout=1) is True
