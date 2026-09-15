import threading

from agent.ui_confirm import ConfirmBridge


def test_complete_true():
    bridge = ConfirmBridge()
    bridge.begin()
    bridge.complete(True)
    assert bridge.wait(timeout=1) is True


def test_x_close_without_complete_is_false():
    bridge = ConfirmBridge()
    bridge.begin()
    assert bridge.wait(timeout=0.05) is False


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
