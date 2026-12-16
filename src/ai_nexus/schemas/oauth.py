from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OAuthAuthorizeResponse(BaseModel):
    authorization_url: str


class OAuthConnectionResponse(BaseModel):
    provider: str
    provider_account_id: str
    scopes: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
