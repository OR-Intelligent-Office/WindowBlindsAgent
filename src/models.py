"""
Modele danych dla symulatora budynku.
Modele dla zarządzania roletami okiennymi.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class BlindsState(str, Enum):
    """Stan rolet."""
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class LightState(str, Enum):
    """Stan światła."""
    ON = "ON"
    OFF = "OFF"


class Light(BaseModel):
    """Model światła w pokoju."""
    id: str
    room_id: str = Field(alias="roomId")
    state: LightState
    brightness: int = Field(ge=0, le=100)

    class Config:
        populate_by_name = True


class Blinds(BaseModel):
    """Model rolet w pokoju."""
    id: str
    room_id: str = Field(alias="roomId")
    state: BlindsState

    class Config:
        populate_by_name = True


class MotionSensor(BaseModel):
    """Czujnik ruchu."""
    id: str
    room_id: str = Field(alias="roomId")
    motion_detected: bool = Field(alias="motionDetected")
    last_motion_time: datetime = Field(alias="lastMotionTime")

    class Config:
        populate_by_name = True


class TemperatureSensor(BaseModel):
    """Czujnik temperatury."""
    id: str
    room_id: str = Field(alias="roomId")
    temperature: float

    class Config:
        populate_by_name = True


class Room(BaseModel):
    """Model pokoju - rolety, sensory, liczba osób."""
    id: str
    name: str
    blinds: Optional[Blinds] = None
    lights: list[Light] = []
    people_count: int = Field(default=0, alias="peopleCount")
    motion_sensor: Optional[MotionSensor] = Field(default=None, alias="motionSensor")
    temperature_sensor: Optional[TemperatureSensor] = Field(default=None, alias="temperatureSensor")

    class Config:
        populate_by_name = True


class SimulatorState(BaseModel):
    """Pełny stan symulatora."""
    simulation_time: datetime = Field(alias="simulationTime")
    rooms: list[Room]
    power_outage: bool = Field(alias="powerOutage")
    daylight_intensity: float = Field(alias="daylightIntensity", ge=0.0, le=1.0)
    external_temperature: float = Field(alias="externalTemperature")

    class Config:
        populate_by_name = True
