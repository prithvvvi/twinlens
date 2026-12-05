"""The privacy wall: the optimizer can only ever receive numbers."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from common.messages import FlowReport
from hub import server

GOOD_FLOW = {"t": 1.0, "approaches": {"N": {"count": 2, "queue_cm": 17.0, "max_wait_s": 4.5}}}


def test_good_flow_report_is_accepted():
    FlowReport.model_validate(GOOD_FLOW)


@pytest.mark.parametrize("bad", [
    {"t": 1.0, "approaches": {"N": {"count": 2, "queue_cm": 17.0, "max_wait_s": 4.5, "photo": "car.jpg"}}},
    {"t": 1.0, "approaches": {"N": {"count": 2, "queue_cm": 17.0, "max_wait_s": 4.5}}, "track_ids": [4, 7]},
    {"t": 1.0, "approaches": {"N": {"count": "2", "queue_cm": 17.0, "max_wait_s": 4.5}}},
    {"t": 1.0, "approaches": {"X": {"count": 2, "queue_cm": 17.0, "max_wait_s": 4.5}}},
    {"t": 1.0, "approaches": {"N": {"count": -1, "queue_cm": 17.0, "max_wait_s": 4.5}}},
    {"t": 1.0, "approaches": {"N": {"count": 2, "queue_cm": 17.0, "max_wait_s": 4.5, "plate": "ABCD123"}}},
])
def test_anything_but_numbers_is_refused(bad):
    with pytest.raises(ValidationError):
        FlowReport.model_validate(bad)


def test_hub_refuses_extra_fields():
    with TestClient(server.app) as client:
        bad = {"t": 1.0, "approaches": {"N": {"count": 1, "queue_cm": 8.0, "max_wait_s": 1.0, "photo": "x.jpg"}}}
        assert client.post("/api/flow", json=bad).status_code == 422
        assert client.post("/api/flow", json=GOOD_FLOW).status_code == 200


def test_violations_never_reach_the_controller():
    with TestClient(server.app) as client:
        with client.websocket_connect("/ws/controller") as ws:
            violation = {"id": 1, "t": 2.0, "approach": "W", "track": 9, "photo": "20261205_120000_9.jpg"}
            assert client.post("/api/violation", json=violation).status_code == 200
            assert client.post("/api/flow", json=GOOD_FLOW).status_code == 200
            first = ws.receive_json()
            # if the violation had leaked through, it would have arrived first
            assert first == GOOD_FLOW
            assert "photo" not in str(first) and "track" not in str(first)


def test_enforcement_only_hears_its_own_lamp():
    with TestClient(server.app) as client:
        with client.websocket_connect("/ws/enforcement") as ws:
            signal = {"t": 3.0, "mode": "AUTO", "ns": "G", "ew": "R", "step_s": 1.0, "reason": "test"}
            assert client.post("/api/signal", json=signal).status_code == 200
            msg = ws.receive_json()
            assert set(msg) == {"approach", "lamp", "since"}
            assert msg["approach"] == "W" and msg["lamp"] == "R"
