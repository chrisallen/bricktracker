import uuid
from datetime import datetime

from pydantic import BaseModel


class BricksetConnectRequest(BaseModel):
    username: str
    password: str


class SyncAccountOut(BaseModel):
    id: uuid.UUID
    provider: str
    external_username: str | None
    sync_mode: str
    connected_at: datetime

    model_config = {'from_attributes': True}
