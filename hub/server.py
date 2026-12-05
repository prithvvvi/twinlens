"""The hub: every program talks through here, and it decides who hears what.

Run:  python -m hub.server        (then open http://127.0.0.1:8000)

Who gets what:
  /ws/controller   -> queue numbers (FlowReport) ONLY
  /ws/enforcement  -> the light colour for the one approach Lens 1 watches ONLY
  /ws/dashboard    -> everything, 5 times a second

Every message is checked against common/messages.py before it's accepted.
A flow report with any extra field (a photo, a car ID...) is refused with 422.
It only listens on 127.0.0.1, so nothing outside this laptop can reach it.
"""

import asyncio
import json
import re
import time
from collections import deque
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from common.config import ROOT, settings
from common.messages import FlowReport, Heartbeat, LampUpdate, RunMetrics, SignalState, ViolationEvent

EVIDENCE_DIR = ROOT / "enforcement" / "evidence"
DASHBOARD_DIR = ROOT / "dashboard" / "dist"
COMPARISON_FILE = ROOT / "metrics" / "latest_comparison.json"
PHOTO_NAME = re.compile(r"^[A-Za-z0-9_\-]+\.jpg$")


class State:
    def __init__(self):
        cfg = settings()
        self.approach_phase = cfg["approach_phase"]
        self.watched = cfg["enforcement"]["approach"]
        self.flow = None
        self.flow_t = 0.0
        self.signal = None
        self.signal_t = 0.0
        self.violations = deque(maxlen=50)
        self.metrics = None
        self.heartbeats = {}
        self.enforcement_lamp = None   # (lamp, since) last sent to Lens 1
        self.controller_ws = set()
        self.enforcement_ws = set()
        self.dashboard_ws = set()

    def lamp_for(self, approach):
        if not self.signal:
            return None
        return self.signal["ns"] if self.approach_phase[approach] == "NS" else self.signal["ew"]

    def comparison(self):
        if COMPARISON_FILE.exists():
            try:
                return json.loads(COMPARISON_FILE.read_text())
            except ValueError:
                return None
        return None

    def bundle(self):
        now = time.time()
        return {
            "t": now,
            "signal": self.signal,
            "flow": self.flow,
            "violations": list(self.violations)[::-1][:20],
            "violation_total": len(self.violations),
            "metrics": self.metrics,
            "comparison": self.comparison(),
            "watched_approach": self.watched,
            "health": {
                "flow_age_s": round(now - self.flow_t, 1) if self.flow_t else None,
                "signal_age_s": round(now - self.signal_t, 1) if self.signal_t else None,
                "enforcement_age_s": round(now - self.heartbeats["enforcement"], 1)
                if "enforcement" in self.heartbeats else None,
            },
        }


state = None


async def send_all(sockets, message):
    dead = []
    for ws in list(sockets):
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        sockets.discard(ws)


async def dashboard_loop():
    while True:
        if state.dashboard_ws:
            await send_all(state.dashboard_ws, state.bundle())
        await asyncio.sleep(0.2)


@asynccontextmanager
async def lifespan(app):
    global state
    state = State()
    task = asyncio.create_task(dashboard_loop())
    yield
    task.cancel()


app = FastAPI(title="TwinLens hub", lifespan=lifespan)


# ---- things programs send in ----

@app.post("/api/flow")
async def post_flow(report: FlowReport):
    # report has already been checked: numbers only, nothing extra
    state.flow = report.model_dump()
    state.flow_t = time.time()
    await send_all(state.controller_ws, state.flow)
    return {"ok": True}


@app.post("/api/signal")
async def post_signal(signal: SignalState):
    state.signal = signal.model_dump()
    state.signal_t = time.time()
    lamp = state.lamp_for(state.watched)
    if state.enforcement_lamp is None or state.enforcement_lamp[0] != lamp:
        state.enforcement_lamp = (lamp, time.time())
        update = LampUpdate(approach=state.watched, lamp=lamp, since=state.enforcement_lamp[1])
        await send_all(state.enforcement_ws, update.model_dump())
    return {"ok": True}


@app.post("/api/violation")
async def post_violation(event: ViolationEvent):
    # goes to the dashboard only, never to the controller
    state.violations.append(event.model_dump())
    return {"ok": True}


@app.post("/api/metrics")
async def post_metrics(metrics: RunMetrics):
    state.metrics = metrics.model_dump()
    return {"ok": True}


@app.post("/api/heartbeat")
async def post_heartbeat(beat: Heartbeat):
    state.heartbeats[beat.service] = time.time()
    return {"ok": True}


# ---- things you can look at ----

@app.get("/api/state")
async def get_state():
    return state.bundle()


@app.get("/evidence/{name}")
async def get_evidence(name: str):
    if not PHOTO_NAME.match(name):
        raise HTTPException(status_code=404)
    path = EVIDENCE_DIR / name
    if not path.exists():
        raise HTTPException(status_code=404)
    return FileResponse(path)


# ---- live connections ----

async def hold_open(ws, sockets, first_message=None):
    await ws.accept()
    sockets.add(ws)
    try:
        if first_message is not None:
            await ws.send_json(first_message)
        while True:
            await ws.receive_text()  # we don't expect anything, this just waits for a disconnect
    except WebSocketDisconnect:
        pass
    finally:
        sockets.discard(ws)


@app.websocket("/ws/controller")
async def ws_controller(ws: WebSocket):
    await hold_open(ws, state.controller_ws, state.flow)


@app.websocket("/ws/enforcement")
async def ws_enforcement(ws: WebSocket):
    first = None
    if state.enforcement_lamp and state.enforcement_lamp[0]:
        first = LampUpdate(approach=state.watched, lamp=state.enforcement_lamp[0],
                           since=state.enforcement_lamp[1]).model_dump()
    await hold_open(ws, state.enforcement_ws, first)


@app.websocket("/ws/dashboard")
async def ws_dashboard(ws: WebSocket):
    await hold_open(ws, state.dashboard_ws, state.bundle())


# the built dashboard (npm run build) is served at http://127.0.0.1:8000/
if DASHBOARD_DIR.exists():
    app.mount("/", StaticFiles(directory=DASHBOARD_DIR, html=True), name="dashboard")
else:
    @app.get("/")
    async def no_dashboard():
        return HTMLResponse("<p>The hub is running. Build the dashboard with "
                            "<code>cd dashboard && npm install && npm run build</code>, then restart the hub.</p>")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
