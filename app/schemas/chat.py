from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

class ChatRequest(BaseModel):
    message: str = Field(..., description="The user's query or instruction for the agent.")
    conversation_id: Optional[str] = Field(None, description="Session ID. If not provided, a new one is generated.")

class MessageResponse(BaseModel):
    role: str
    content: str
    timestamp: datetime

    class Config:
        from_attributes = True

class ChatResponse(BaseModel):
    conversation_id: str
    response: str
    plan: List[str]
    tool_calls: List[Dict[str, Any]]
    messages: List[MessageResponse]
