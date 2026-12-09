
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class LocationSource(str, Enum):
    GPS = "gps"
    MANUAL = "manual"


class LocationUpdateRequest(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    source: LocationSource
    accuracy_meters: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_accuracy(self):
        if (
            self.source == LocationSource.MANUAL
            and self.accuracy_meters is not None
        ):
            raise ValueError(
                "Manual locations cannot specify GPS accuracy."
            )
        return self


class LocationResponse(BaseModel):
    participant_id: str
    latitude: float
    longitude: float
    source: LocationSource
    accuracy_meters: float | None
    updated_at: datetime
