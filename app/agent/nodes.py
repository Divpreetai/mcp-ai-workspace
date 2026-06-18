import re
import json
from datetime import datetime
from typing import Any, Union
from sqlalchemy.orm import Session
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.agent.state import AgentState
from app.agent.client import call_mcp_tool
from app.audit import log_tool_execution
from app.config import OPENAI_MODEL

# Helper to extract JSON block from LLM text responses
def extract_json(text: str) -> Union[dict, list]:
    # Try finding markdown code block
    match = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    if match:
        json_str = match.group(1)
    else:
        # Fallback to searching first { or [ to matching end
        json_str = text.strip()
        first_brace = json_str.find("{")
        first_bracket = json_str.find("[")

        start_idx = -1
        if first_brace != -1 and (first_bracket == -1 or first_brace < first_bracket):
            start_idx = first_brace
        elif first_bracket != -1:
            start_idx = first_bracket

        if start_idx != -1:
            # Simple substring slice to the end
            last_brace = json_str.rfind("}" if start_idx == first_brace else "]")
            if last_brace != -1:
                json_str = json_str[start_idx:last_brace+1]

    return json.loads(json_str)

# =====================================================================
# AGENT NODES
# =====================================================================

async def plan_node(state: AgentState) -> dict:
    """
    Plan Node: Reviews the query, history, and available systems to form a
    sequential list of steps (plan) for tool executions.
    """
    model = ChatOpenAI(model=OPENAI_MODEL, temperature=0)

    system_prompt = (
        "You are an expert agent planner. Given a user request, conversation history, "
        "and available systems, create a step-by-step plan of action.\n\n"
        "Workspace Layout:\n"
        "- Database tables: `sales_data` (Q1/Q2 revenue, units, product records), "
        "`documents` (knowledge base articles), `audit_logs` (tool calls).\n"
        "- Filesystem: root path `./workspace` has `q2_marketing_budget.csv` and `product_roadmap.md`.\n"
        "- File write target directory: Save reports directly as a filename (e.g. 'q2_sales_analysis.md') using markdown (.md) format. Do not prepend any directory paths like './workspace/reports/'. The tool handles the directory path for you.\n\n"
        "Available MCP Tools:\n"
        "- `get_schema()`: Inspect database schema structure.\n"
        "- `run_query(sql: str)`: Execute SELECT queries only.\n"
        "- `list_directory(path: str)`: List files inside workspace.\n"
        "- `read_file(path: str)`: Read file contents.\n"
        "- `write_file(path: str, content: str)`: Save content inside the reports directory using a filename (e.g. 'q2_sales_analysis.md').\n"
        "- `search_documents(query: str)`: Query the knowledge base table.\n"
        "- `calculate(expression: str)`: Evaluate mathematical equations securely.\n\n"
        "Generate a structured, logical plan where each step has a clear target. "
        "Output the steps as a JSON list of strings only, e.g.:\n"
        "[\"Step 1 details\", \"Step 2 details\"]\n"
        "Do not include any extra text outside the JSON array."
    )

    current_date = datetime.now().strftime("%Y-%m-%d")
    user_context = (
        f"Current Date: {current_date}\n"
        f"User Query: {state['query']}\n"
        f"Chat History: {state['chat_history']}"
    )

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_context)
    ]

    response = await model.ainvoke(messages)

    try:
        plan = extract_json(response.content)
        if not isinstance(plan, list):
            plan = [str(plan)]
    except Exception:
        # Fallback split lines if LLM fails JSON constraints
        plan = [line.strip() for line in response.content.split("\n") if line.strip()]

    return {"plan": plan, "current_step_index": 0, "tool_calls": [], "tool_outputs": []}

async def execute_step_node(state: AgentState, db: Session, api_key: str) -> dict:
    """
    Execute Step Node: Chooses the tool for the current step, invokes it,
    and appends execution details and results to audit logs.
    """
    current_idx = state["current_step_index"]
    plan = state["plan"]

    if current_idx >= len(plan):
        return {}

    step = plan[current_idx]
    model = ChatOpenAI(model=OPENAI_MODEL, temperature=0)

    system_prompt = (
        "You are a tool calling router. Your job is to select the correct MCP tool and arguments "
        "to fulfill the current step in the agent's plan.\n\n"
        "Plan: " + str(plan) + "\n"
        "Current Step: " + step + "\n"
        "Previous Tool Outputs: " + str(state["tool_outputs"]) + "\n\n"
        "Available Tools:\n"
        "- `get_schema()`: No arguments.\n"
        "- `run_query(sql: str)`: Standard SQL query (SELECT only, read-only).\n"
        "- `list_directory(path: str)`: Relative path under workspace.\n"
        "- `read_file(path: str)`: Relative path of file.\n"
        "- `write_file(path: str, content: str)`: Target report file name using markdown (e.g. 'q2_sales_analysis.md') and content string. Do not prepend directory paths.\n"
        "- `search_documents(query: str)`: Text query to search in knowledge base.\n"
        "- `calculate(expression: str)`: Mathematical expression.\n\n"
        "Output your decision as a JSON object with 'tool' and 'args' keys, e.g.:\n"
        "{\"tool\": \"run_query\", \"args\": {\"sql\": \"SELECT * FROM sales_data LIMIT 5\"}}\n"
        "Ensure argument values are fully specified. Do not output anything other than raw JSON."
    )

    current_date = datetime.now().strftime("%Y-%m-%d")
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"Current Date: {current_date}\nQuery: {state['query']}")
    ]

    response = await model.ainvoke(messages)

    # Parse tool decision with error handling
    try:
        decision = extract_json(response.content)
    except (json.JSONDecodeError, Exception) as e:
        # If LLM returns unparseable JSON, skip this step gracefully
        error_output = {
            "step": step,
            "tool": "unknown",
            "args": {},
            "status": "error",
            "result": f"Failed to parse LLM tool decision: {str(e)}"
        }
        return {
            "current_step_index": current_idx + 1,
            "tool_calls": state["tool_calls"] + [{"tool": "unknown", "args": {}}],
            "tool_outputs": state["tool_outputs"] + [error_output]
        }

    # Extract tool name and args with KeyError protection
    tool_name = decision.get("tool", "unknown")
    tool_args = decision.get("args", {})

    if tool_name == "unknown":
        error_output = {
            "step": step,
            "tool": "unknown",
            "args": tool_args,
            "status": "error",
            "result": "LLM did not specify a valid 'tool' key in its response."
        }
        return {
            "current_step_index": current_idx + 1,
            "tool_calls": state["tool_calls"] + [{"tool": "unknown", "args": tool_args}],
            "tool_outputs": state["tool_outputs"] + [error_output]
        }

    # Execute tool call using the MCP Client
    print(f"  [Agent] Executing tool '{tool_name}' with args {tool_args}", flush=True)
    exec_res = await call_mcp_tool(tool_name, tool_args)

    # Log execution in database audit log table
    log_tool_execution(
        db=db,
        tool_name=tool_name,
        arguments=tool_args,
        result=exec_res["result"],
        status=exec_res["status"],
        api_key=api_key
    )

    # Update state logs
    new_call = {"tool": tool_name, "args": tool_args}
    new_output = {
        "step": step,
        "tool": tool_name,
        "args": tool_args,
        "status": exec_res["status"],
        "result": exec_res["result"]
    }

    return {
        "current_step_index": current_idx + 1,
        "tool_calls": state["tool_calls"] + [new_call],
        "tool_outputs": state["tool_outputs"] + [new_output]
    }

async def verify_node(state: AgentState) -> dict:
    """
    Verify Node: Checks if the completed plan answers the query.
    Allows routing loop recursion back to planning if incomplete.
    """
    model = ChatOpenAI(model=OPENAI_MODEL, temperature=0)

    system_prompt = (
        "You are an agent verification system. Review the original query, the steps executed, "
        "and the output results of each tool. Decide if the query has been fully resolved.\n\n"
        f"Original Query: {state['query']}\n"
        f"Plan Steps: {state['plan']}\n"
        f"Tool Execution Logs: {state['tool_outputs']}\n\n"
        "Assess if the information collected satisfies the query. If a file was supposed to be written, "
        "verify that write_file was successfully run and is inside the reports/ path.\n"
        "Output your assessment as a JSON object with 'status' (either \"passed\" or \"failed\") "
        "and 'feedback' (a description of what remains missing or what to do next):\n"
        "{\"status\": \"passed\", \"feedback\": \"\"}\n"
        "Do not output anything other than raw JSON."
    )

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content="Assess execution status.")
    ]

    response = await model.ainvoke(messages)

    # Parse verification with error handling
    try:
        assessment = extract_json(response.content)
    except (json.JSONDecodeError, Exception):
        # If verification parsing fails, default to "passed" to avoid infinite loops
        return {
            "verification_status": "passed",
            "verification_feedback": "Verification JSON parsing failed; defaulting to passed."
        }

    return {
        "verification_status": assessment.get("status", "passed"),
        "verification_feedback": assessment.get("feedback", "")
    }

async def generate_answer_node(state: AgentState) -> dict:
    """
    Generate Answer Node: Formulates the final summary response for the user.
    """
    model = ChatOpenAI(model=OPENAI_MODEL, temperature=0)

    system_prompt = (
        "You are the final answering node for the agent workspace. Formulate a comprehensive, "
        "professional final response to the user's original query. Use the collected tool outputs.\n"
        "Mention if any reports were written to the reports/ folder.\n"
        "Provide direct values (totals, margins, roadmaps) instead of vague summaries."
    )

    user_context = (
        f"Query: {state['query']}\n"
        f"Steps: {state['plan']}\n"
        f"Tool Logs: {state['tool_outputs']}\n"
        f"Verification Feedback: {state['verification_feedback']}"
    )

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_context)
    ]

    response = await model.ainvoke(messages)
    return {"response": response.content}
