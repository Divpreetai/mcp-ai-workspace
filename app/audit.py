import json
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.models.audit import AuditLog

def log_tool_execution(
    db: Session,
    tool_name: str,
    arguments: dict,
    result: str,
    status: str,
    api_key: str = None
) -> AuditLog:
    """
    Inserts a tool execution entry into the audit log database table.
    """
    try:
        args_str = json.dumps(arguments)
    except Exception:
        args_str = str(arguments)

    # Safe serialization of results
    if isinstance(result, (dict, list)):
        try:
            result_str = json.dumps(result)
        except Exception:
            result_str = str(result)
    else:
        result_str = str(result)

    audit_entry = AuditLog(
        api_key=api_key,
        timestamp=datetime.now(timezone.utc),
        tool_name=tool_name,
        arguments=args_str,
        result=result_str,
        status=status
    )
    db.add(audit_entry)
    db.commit()
    db.refresh(audit_entry)
    return audit_entry
