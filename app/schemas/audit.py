from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class AuditLogResponse(BaseModel):
    id: int
    api_key: Optional[str] = None
    timestamp: datetime
    tool_name: str
    arguments: str
    result: str
    status: str

    class Config:
        from_attributes = True
