import functools
from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, END

from app.agent.state import AgentState
from app.agent.nodes import plan_node, execute_step_node, verify_node, generate_answer_node

def create_agent_graph(db: Session, api_key: str):
    """
    Constructs the compiled LangGraph StateGraph, injecting active 
    database and auth context into execution nodes.
    """
    # Bind database and auth variables to the execution node dynamically
    execute_bound = functools.partial(execute_step_node, db=db, api_key=api_key)
    
    workflow = StateGraph(AgentState)
    
    # Register graph nodes
    workflow.add_node("plan", plan_node)
    workflow.add_node("execute_step", execute_bound)
    workflow.add_node("verify", verify_node)
    workflow.add_node("generate_answer", generate_answer_node)
    
    # Define start node
    workflow.set_entry_point("plan")
    
    # Plan leads directly to step execution
    workflow.add_edge("plan", "execute_step")
    
    # Execution router: loops until all plan steps are processed
    def route_execution(state: AgentState):
        if state["current_step_index"] < len(state["plan"]):
            return "execute_step"
        return "verify"
        
    workflow.add_conditional_edges(
        "execute_step",
        route_execution,
        {
            "execute_step": "execute_step",
            "verify": "verify"
        }
    )
    
    # Verification router: replans on failure, else responds
    def route_verification(state: AgentState):
        # Safety limit: prevents infinite looping on stubborn tasks
        if len(state["tool_calls"]) >= 10:
            return "generate_answer"
            
        if state["verification_status"] == "passed":
            return "generate_answer"
        # Route back to plan to adjust steps
        return "plan"
        
    workflow.add_conditional_edges(
        "verify",
        route_verification,
        {
            "generate_answer": "generate_answer",
            "plan": "plan"
        }
    )
    
    # Terminal edge
    workflow.add_edge("generate_answer", END)
    
    return workflow.compile()

async def run_agent_graph(query: str, chat_history: list, api_key: str, db: Session) -> dict:
    """
    Client entry point to invoke the compiled agentic state machine.
    """
    compiled_app = create_agent_graph(db, api_key)
    
    initial_state = {
        "query": query,
        "chat_history": chat_history,
        "plan": [],
        "current_step_index": 0,
        "tool_calls": [],
        "tool_outputs": [],
        "verification_status": "pending",
        "verification_feedback": "",
        "response": ""
    }
    
    final_state = await compiled_app.ainvoke(initial_state)
    
    return {
        "response": final_state["response"],
        "plan": final_state["plan"],
        "tool_calls": final_state["tool_calls"]
    }
