import uuid
import json
from typing import List
from fastapi import FastAPI, Depends, HTTPException, Header, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import API_KEY, ensure_workspace_dirs
from app.database import get_db, Base, engine
from app.models.chat import Conversation, Message
from app.models.audit import AuditLog
from app.schemas.chat import ChatRequest, ChatResponse, MessageResponse
from app.schemas.audit import AuditLogResponse
from app.agent.graph import run_agent_graph

# Setup SlowAPI Limiter
limiter = Limiter(key_func=get_remote_address)
app = FastAPI(
    title="MCP AI Workspace API",
    description="Production-style tool-enabled agent workspace using Model Context Protocol.",
    version="1.0.0"
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize DB tables and workspace directories at startup
Base.metadata.create_all(bind=engine)
ensure_workspace_dirs()

# Dependency for API key authentication
async def verify_api_key(x_api_key: str = Header(None, alias="X-API-Key")):
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: Missing X-API-Key header"
        )
    if x_api_key != API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: Invalid API Key"
        )
    return x_api_key

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "mcp-ai-workspace"}

@app.post("/api/v1/chat", response_model=ChatResponse)
@limiter.limit("10/minute")
async def chat_endpoint(
    request: Request,  # required by SlowAPI limiter
    chat_req: ChatRequest,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db)
):
    # Retrieve or create session conversation
    conv_id = chat_req.conversation_id or str(uuid.uuid4())
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        conv = Conversation(id=conv_id)
        db.add(conv)
        db.commit()

    # Save user message to database
    user_msg = Message(
        conversation_id=conv_id,
        role="user",
        content=chat_req.message
    )
    db.add(user_msg)
    db.commit()

    # Load conversation history for agent context (excluding the new message)
    history_messages = db.query(Message)\
        .filter(Message.conversation_id == conv_id)\
        .order_by(Message.timestamp.asc())\
        .all()
    
    chat_history = [
        {"role": msg.role, "content": msg.content} 
        for msg in history_messages[:-1]
    ]

    # Execute the LangGraph Agent loop
    try:
        agent_output = await run_agent_graph(
            query=chat_req.message,
            chat_history=chat_history,
            api_key=api_key,
            db=db
        )
    except Exception as e:
        import traceback
        print("AGENT EXECUTION ERROR:", traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail=f"Agent runtime failure: {str(e)}"
        )

    # Save agent's reply to database
    assistant_msg = Message(
        conversation_id=conv_id,
        role="assistant",
        content=agent_output["response"]
    )
    db.add(assistant_msg)
    db.commit()

    # Load full conversation history to return
    all_history = db.query(Message)\
        .filter(Message.conversation_id == conv_id)\
        .order_by(Message.timestamp.asc())\
        .all()
    
    messages_resp = [
        MessageResponse(
            role=msg.role,
            content=msg.content,
            timestamp=msg.timestamp
        )
        for msg in all_history
    ]

    return ChatResponse(
        conversation_id=conv_id,
        response=agent_output["response"],
        plan=agent_output["plan"],
        tool_calls=agent_output["tool_calls"],
        messages=messages_resp
    )

@app.get("/api/v1/audit-logs", response_model=List[AuditLogResponse])
async def get_audit_logs(
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db)
):
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(100).all()
    return logs

@app.get("/audit", response_class=HTMLResponse)
async def get_audit_dashboard(
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db)
):
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(50).all()
    
    rows_html = ""
    for log in logs:
        status_class = "status-success" if log.status == "success" else "status-error"
        status_text = log.status.upper()
        
        # Format code snippets nicely
        try:
            parsed_args = json.loads(log.arguments)
            args_pretty = json.dumps(parsed_args, indent=2)
        except Exception:
            args_pretty = log.arguments

        try:
            parsed_res = json.loads(log.result)
            res_pretty = json.dumps(parsed_res, indent=2)
        except Exception:
            res_pretty = log.result
            
        rows_html += f"""
        <div class="audit-row">
            <div class="row-header">
                <span class="tool-name">🛠️ {log.tool_name}</span>
                <span class="timestamp">{log.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}</span>
                <span class="status-badge {status_class}">{status_text}</span>
            </div>
            <div class="row-meta">
                <strong>API Key:</strong> <code>{log.api_key or "N/A"}</code>
            </div>
            <div class="row-details">
                <details>
                    <summary>View Arguments</summary>
                    <pre><code class="language-json">{args_pretty}</code></pre>
                </details>
                <details style="margin-top: 8px;">
                    <summary>View Result</summary>
                    <pre><code class="language-json">{res_pretty}</code></pre>
                </details>
            </div>
        </div>
        """
        
    if not rows_html:
        rows_html = "<div class='no-logs'>No audit logs recorded yet. Run a chat query to generate activity.</div>"

    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>MCP AI Workspace - Audit Dashboard</title>
        <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&family=JetBrains+Mono:wght@400;700&display=swap" rel="stylesheet">
        <style>
            :root {{
                --bg-color: #08090d;
                --card-bg: rgba(18, 22, 33, 0.7);
                --card-border: rgba(255, 255, 255, 0.08);
                --text-color: #f1f3f9;
                --text-muted: #8c9ba5;
                --accent-color: #6366f1;
                --success-color: #10b981;
                --error-color: #ef4444;
                --font-sans: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                --font-mono: 'JetBrains Mono', monospace;
            }}
            
            body {{
                background-color: var(--bg-color);
                background-image: 
                    radial-gradient(at 0% 0%, rgba(99, 102, 241, 0.15) 0px, transparent 50%),
                    radial-gradient(at 100% 100%, rgba(168, 85, 247, 0.15) 0px, transparent 50%);
                background-attachment: fixed;
                color: var(--text-color);
                font-family: var(--font-sans);
                margin: 0;
                padding: 40px 20px;
                min-height: 100vh;
            }}
            
            .container {{
                max-width: 1000px;
                margin: 0 auto;
            }}
            
            header {{
                text-align: center;
                margin-bottom: 50px;
            }}
            
            h1 {{
                font-size: 2.8rem;
                font-weight: 800;
                margin: 0 0 10px 0;
                background: linear-gradient(135deg, #a78bfa 0%, #6366f1 100%);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
                letter-spacing: -0.05em;
            }}
            
            .subtitle {{
                font-size: 1.1rem;
                color: var(--text-muted);
                margin: 0;
            }}
            
            .refresh-btn {{
                background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%);
                border: none;
                color: white;
                padding: 10px 24px;
                font-size: 1rem;
                font-weight: 600;
                border-radius: 8px;
                cursor: pointer;
                transition: transform 0.2s, box-shadow 0.2s;
                box-shadow: 0 4px 14px rgba(99, 102, 241, 0.4);
                margin-top: 20px;
            }}
            
            .refresh-btn:hover {{
                transform: translateY(-2px);
                box-shadow: 0 6px 20px rgba(99, 102, 241, 0.6);
            }}
            
            .refresh-btn:active {{
                transform: translateY(0);
            }}
            
            .audit-list {{
                display: flex;
                flex-direction: column;
                gap: 20px;
            }}
            
            .audit-row {{
                background: var(--card-bg);
                border: 1px solid var(--card-border);
                border-radius: 12px;
                padding: 24px;
                backdrop-filter: blur(10px);
                box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.2);
                transition: border-color 0.3s, transform 0.3s;
            }}
            
            .audit-row:hover {{
                border-color: rgba(99, 102, 241, 0.4);
                transform: translateY(-2px);
            }}
            
            .row-header {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                margin-bottom: 12px;
            }}
            
            .tool-name {{
                font-size: 1.3rem;
                font-weight: 600;
                color: #e2e8f0;
            }}
            
            .timestamp {{
                font-size: 0.9rem;
                color: var(--text-muted);
                margin-left: auto;
                margin-right: 20px;
            }}
            
            .status-badge {{
                padding: 4px 12px;
                border-radius: 20px;
                font-size: 0.8rem;
                font-weight: 700;
                letter-spacing: 0.05em;
            }}
            
            .status-success {{
                background-color: rgba(16, 185, 129, 0.15);
                color: var(--success-color);
                border: 1px solid rgba(16, 185, 129, 0.3);
            }}
            
            .status-error {{
                background-color: rgba(239, 68, 68, 0.15);
                color: var(--error-color);
                border: 1px solid rgba(239, 68, 68, 0.3);
            }}
            
            .row-meta {{
                font-size: 0.95rem;
                color: var(--text-muted);
                margin-bottom: 16px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.05);
                padding-bottom: 12px;
            }}
            
            .row-meta code {{
                background-color: rgba(255, 255, 255, 0.05);
                padding: 2px 6px;
                border-radius: 4px;
                color: #e2e8f0;
                font-family: var(--font-mono);
                font-size: 0.85rem;
            }}
            
            details {{
                margin-bottom: 10px;
            }}
            
            summary {{
                font-weight: 600;
                color: #cbd5e1;
                cursor: pointer;
                padding: 6px 0;
                user-select: none;
                transition: color 0.2s;
            }}
            
            summary:hover {{
                color: var(--accent-color);
            }}
            
            pre {{
                background-color: #040507;
                border: 1px solid rgba(255, 255, 255, 0.05);
                border-radius: 6px;
                padding: 16px;
                margin: 8px 0 0 0;
                overflow-x: auto;
            }}
            
            code {{
                font-family: var(--font-mono);
                font-size: 0.9rem;
                color: #38bdf8;
            }}
            
            .no-logs {{
                text-align: center;
                padding: 40px;
                color: var(--text-muted);
                border: 1px dashed var(--card-border);
                border-radius: 12px;
                font-size: 1.1rem;
            }}
            
            /* Responsive layout */
            @media (max-width: 600px) {{
                h1 {{
                    font-size: 2rem;
                }}
                .row-header {{
                    flex-direction: column;
                    align-items: flex-start;
                    gap: 8px;
                }}
                .timestamp {{
                    margin-left: 0;
                    margin-right: 0;
                }}
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <header>
                <h1>MCP Agent Audit Logs</h1>
                <p class="subtitle">Production-style log validation and execution tracking dashboard</p>
                <button class="refresh-btn" onclick="window.location.reload()">🔄 Refresh Logs</button>
            </header>
            
            <div class="audit-list">
                {rows_html}
            </div>
        </div>
    </body>
    </html>
    """
    return html_content
