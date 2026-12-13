"""Request and response models for the API.

extra="forbid" rejects identifiers and unknown fields, and every number has an allowed range.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Weekday = Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
Flag = Field(ge=0, le=1, description="0 = no, 1 = yes")

EXAMPLE = {"age": 19, "gender": "M", "neighbourhood": "JARDIM CAMBURI", "scholarship": 1, "hypertension": 0,
           "diabetes": 0, "alcoholism": 0, "handicap": 0, "sms_received": 0, "lead_days": 30,
           "appointment_weekday": "Monday", "prev_appointments": 2, "prev_no_shows": 1}


class AppointmentIn(BaseModel):
    """One appointment, described only by the same columns the model was trained on (no identifiers!)."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [EXAMPLE]})

    age: int = Field(ge=0, le=110, description="Patient age in years at the appointment (0-110)")
    gender: Literal["F", "M"] = Field(description="F or M, as recorded in the source data")
    neighbourhood: str = Field(min_length=1, max_length=60, description="Neighbourhood of the CLINIC (as in the training data)")
    scholarship: int = Flag
    hypertension: int = Flag
    diabetes: int = Flag
    alcoholism: int = Flag
    handicap: int = Field(ge=0, le=4, description="Handicap level 0-4 (0 = none)")
    sms_received: int = Field(ge=0, le=1, description="1 if a reminder SMS was sent for this appointment")
    lead_days: int = Field(ge=0, le=365, description="Days between booking and the appointment (0 = booked same day)")
    appointment_weekday: Weekday = Field(description="Weekday of the appointment (the data has no Sundays)")
    prev_appointments: int = Field(ge=0, le=1000, description="Earlier appointments of this patient on EARLIER days")
    prev_no_shows: int = Field(ge=0, le=1000, description="How many of those earlier appointments were missed")

    @model_validator(mode="after")
    def history_is_consistent(self):
        if self.prev_no_shows > self.prev_appointments:
            raise ValueError("prev_no_shows cannot be larger than prev_appointments")
        return self


class PredictionOut(BaseModel):
    risk_tier: Literal["Low", "Medium", "High"] = Field(description="Relative risk: High = riskiest 20% of appointments in the training data")
    risk_score: float = Field(description="Ranking score (higher = riskier). NOT a probability.")
    score_is_probability: bool = Field(False, description="Always false: the score only ranks appointments")
    suggested_action: str = Field(description="What the score may be used for")
    warnings: list[str] = Field(default_factory=list, description="Things that make this particular score less reliable")
    use_policy: str


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    appointments: list[AppointmentIn] = Field(min_length=1, max_length=100, description="1 to 100 appointments per request")


class BatchOut(BaseModel):
    predictions: list[PredictionOut]
    count: int
