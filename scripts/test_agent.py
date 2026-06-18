import asyncio
import sys
from app.database import SessionLocal
from app.agent.graph import run_agent_graph

async def test_agent():
    query = "Analyze sales performance for Q2."
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])

    print("Initializing database session...")
    db = SessionLocal()

    print(f"Running LangGraph agent with query: '{query}'...")
    try:
        result = await run_agent_graph(
            query=query,
            chat_history=[],
            api_key="mcp_workspace_dev_api_key_2026",
            db=db
        )
        print("\n" + "="*50)
        print("AGENT ANSWER:")
        print("="*50)
        print(result["response"])

        print("\n" + "="*50)
        print("AGENT PLAN:")
        print("="*50)
        for idx, step in enumerate(result["plan"]):
            print(f"{idx+1}. {step}")

        print("\n" + "="*50)
        print("TOOL CALLS AUDIT:")
        print("="*50)
        for call in result["tool_calls"]:
            print(f"  Tool: {call['tool']} | Args: {call['args']}")

    except Exception as e:
        import traceback
        print(f"\nExecution Error: {str(e)}")
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    # Crucial for Windows: Proactor event loop is required to handle subprocess stdio pipes asynchronously
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(test_agent())
