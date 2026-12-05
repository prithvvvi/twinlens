from common.config import settings
from controller.optimizer import Optimizer

OPT = Optimizer(settings()["optimizer"])


def flow(n=0, s=0, e=0, w=0, wait=0.0):
    def one(c):
        return {"count": c, "queue_cm": c * 8.5, "max_wait_s": wait if c else 0.0}
    return {"N": one(n), "S": one(s), "E": one(e), "W": one(w)}


def test_holds_green_when_other_road_is_empty():
    d = OPT.decide(flow(e=4, w=3), "R", "G", 25.0)
    assert d.phase == "EW" and d.amount == "REST"


def test_switches_when_green_road_empties():
    d = OPT.decide(flow(n=1, wait=3), "R", "G", 6.0)
    assert d.phase == "NS"


def test_switches_for_much_bigger_queue():
    d = OPT.decide(flow(n=5, s=3, e=1, wait=2), "R", "G", 6.0)
    assert d.phase == "NS"


def test_extends_while_busy_road_is_busier():
    d = OPT.decide(flow(n=1, e=4, w=4, wait=2), "R", "G", 6.0)
    assert d.phase == "EW" and d.amount == "9"


def test_extension_never_asks_past_max_green():
    d = OPT.decide(flow(n=1, e=6, w=6, wait=2), "R", "G", 19.0)
    assert int(d.amount) <= OPT.max_green


def test_starvation_guard():
    d = OPT.decide(flow(n=1, e=10, w=10, wait=31), "R", "G", 15.0)
    assert d.phase == "NS"


def test_waits_during_yellow_and_all_red():
    assert OPT.decide(flow(n=3), "Y", "R", 1.0) is None
    assert OPT.decide(flow(n=3), "R", "R", 0.5) is None


def test_command_text():
    d = OPT.decide(flow(e=4), "R", "G", 25.0)
    assert d.command == "REQ EW REST"
