from typing import TypedDict, List, Dict, Any

class AgentState(TypedDict):
    query: str
    chat_history: List[Dict[str, str]]
    plan: List[str]
    current_step_index: int
    tool_calls: List[Dict[str, Any]]  # Stores log-formatted tool execution calls
    tool_outputs: List[Dict[str, Any]]  # Stores outputs of tool calls
    verification_status: str  # "pending", "passed", "failed"
    verification_feedback: str
    response: str
