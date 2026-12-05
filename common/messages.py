"""Every message that goes through the hub, as a pydantic model.

The important one is FlowReport. It is the only traffic data the optimizer
ever gets, and it can only hold numbers: extra="forbid" makes the hub reject
anything with a field we didn't list (a photo, a track ID, a plate), and
strict=True stops sneaky things like a string where a number should be.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Lamp = Literal["G", "Y", "R"]
Approach = Literal["N", "E", "S", "W"]
APPROACHES = ("N", "E", "S", "W")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ApproachFlow(Strict):
    count: int = Field(ge=0, le=100)
    queue_cm: float = Field(ge=0, le=1000)
    max_wait_s: float = Field(ge=0, le=3600)


class FlowReport(Strict):
    t: float
    approaches: dict[Approach, ApproachFlow]


class SignalState(Strict):
    t: float
    mode: Literal["FIXED", "AUTO", "FB", "MANUAL", "FAULT", "OFFLINE"]
    ns: Lamp
    ew: Lamp
    step_s: float = Field(ge=0)
    reason: str = Field(default="", max_length=160)
    source: Literal["arduino", "model"] = "arduino"


class LampUpdate(Strict):
    """What the enforcement lens is told: the colour for its one approach."""
    approach: Approach
    lamp: Lamp
    since: float


class ViolationEvent(Strict):
    id: int = Field(ge=1)
    t: float
    approach: Approach
    track: int
    photo: str = Field(pattern=r"^[A-Za-z0-9_\-]+\.jpg$", max_length=80)


class RunMetrics(Strict):
    t: float
    run: Literal["auto", "fixed"]
    elapsed_s: float = Field(ge=0)
    vehicle_idle_s: float = Field(ge=0)
    fuel_ml: float = Field(ge=0)
    co2_g: float = Field(ge=0)


class Heartbeat(Strict):
    service: Literal["flow", "enforcement", "simulator"]
    t: float
