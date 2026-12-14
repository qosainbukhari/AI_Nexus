from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(gt=0)


class TokenPairResponse(TokenResponse):
    refresh_token: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(
        min_length=43,
        max_length=43,
    )

    model_config = ConfigDict(extra="forbid")


class LogoutRequest(RefreshTokenRequest):
    pass
