import uuid
from typing import Literal

from pydantic import BaseModel, Field


class RefreshSession(BaseModel):
    user_id: uuid.UUID
    family_id: uuid.UUID
    status: Literal["active", "consumed"] = "active"
    expires_at: int = Field(gt=0)
