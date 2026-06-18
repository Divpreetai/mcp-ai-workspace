from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime, timezone
from app.database import Base

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    api_key = Column(String, index=True, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    tool_name = Column(String, index=True)
    arguments = Column(String)  # JSON serialized string
    result = Column(String)     # JSON serialized or text result
    status = Column(String)     # "success" or "error"
