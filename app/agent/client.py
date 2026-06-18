import sys
import os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app.config import BASE_DIR

# Setup server parameters to run our app/mcp_server/server.py as a subprocess
server_params = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.mcp_server.server"],
    env={**os.environ, "PYTHONPATH": str(BASE_DIR)}
)

async def call_mcp_tool(tool_name: str, arguments: dict) -> dict:
    """
    Client wrapper that dynamically spawns the MCP server subprocess, 
    executes a single tool call, reads the response, and terminates the subprocess.
    """
    try:
        async with stdio_client(server_params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                # Handshake and initialize
                await session.initialize()
                
                # Execute the tool
                result = await session.call_tool(tool_name, arguments)
                
                text_content = ""
                is_err = getattr(result, "is_error", False)
                
                if result and hasattr(result, "content") and result.content:
                    # Extracts the text payload from the first block
                    text_content = result.content[0].text
                    
                return {
                    "status": "error" if is_err else "success",
                    "result": text_content
                }
    except Exception as e:
        return {
            "status": "error",
            "result": f"MCP Client connection failure: {str(e)}"
        }
