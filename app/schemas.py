import re
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class ClaimWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(..., min_length=3, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=32)
    policy_number: str = Field(..., min_length=4, max_length=32)
    claim_amount_gbp: float = Field(..., gt=0, le=1_000_000)
    incident_type: Literal["accident", "theft", "natural_disaster", "collision", "other", "weather", "glass"]
    customer_notes: str = Field(..., max_length=2000)
    submitted_at: datetime

    @field_validator("claim_amount_gbp", mode="before")
    @classmethod
    def normalise_dirty_currency(cls, v):
        if isinstance(v, str):
            cleaned = re.sub(r"[£, \s]", "", v)
            try:
                return float(cleaned)
            except ValueError:
                return v
        return v
    