import re
from pathlib import Path
from sqlalchemy import text, inspect as sa_inspect
from sympy import parse_expr
from sympy.parsing.sympy_parser import standard_transformations, implicit_multiplication_application
from mcp.server.fastmcp import FastMCP

from app.config import WORKSPACE_DIR, WORKSPACE_REPORTS_DIR
from app.database import engine, SessionLocal
from app.models.document import Document

# Initialize FastMCP Server
mcp = FastMCP("WorkspaceServer")

# =====================================================================
# PATH VALIDATION & FILE SYSTEM SANDBOXING (Tool Access Policy Layer)
# =====================================================================
def validate_path(path_str: str, write: bool = False) -> Path:
    """
    Validates a filesystem path to enforce sandboxing:
    - filesystem.read/list: restricted to WORKSPACE_DIR
    - filesystem.write: strictly restricted to WORKSPACE_REPORTS_DIR
    - Normalizes paths by stripping redundant prefixes (e.g. workspace/reports/ or workspace/)
      to prevent nested report path issues.
    """
    # Clean and normalize separators
    cleaned_path = path_str.replace("\\", "/").strip("./").strip("/")
    
    if write:
        base_dir = WORKSPACE_REPORTS_DIR
        # Strip redundant workspace/reports or reports prefix if present
        if cleaned_path.startswith("workspace/reports/"):
            cleaned_path = cleaned_path[len("workspace/reports/"):]
        elif cleaned_path.startswith("reports/"):
            cleaned_path = cleaned_path[len("reports/"):]
    else:
        base_dir = WORKSPACE_DIR
        # Strip redundant workspace prefix if present
        if cleaned_path.startswith("workspace/"):
            cleaned_path = cleaned_path[len("workspace/"):]

    # Block absolute paths before resolution to prevent escapes
    if Path(cleaned_path).is_absolute() or Path(path_str).is_absolute():
        raise PermissionError(
            "Access Denied: Absolute paths are not permitted. Use relative paths only."
        )

    # Resolve relative to base directory
    target_path = (base_dir / cleaned_path).resolve()

    # Check if target is inside the allowed base directory
    if not target_path.is_relative_to(base_dir):
        raise PermissionError(
            f"Access Denied: Path must be jailed inside {base_dir.name} directory."
        )
    return target_path

# =====================================================================
# FILESYSTEM TOOLS
# =====================================================================
@mcp.tool()
def list_directory(path: str = ".") -> str:
    """
    Lists directories and files inside the workspace path.
    Enforces filesystem sandboxing (read-only jail to ./workspace).
    """
    try:
        target_dir = validate_path(path, write=False)
        if not target_dir.exists():
            return f"Error: Path '{path}' does not exist."
        if not target_dir.is_dir():
            return f"Error: Path '{path}' is not a directory."

        items = list(target_dir.iterdir())
        if not items:
            return "Directory is empty."

        lines = []
        for item in items:
            file_type = "DIR" if item.is_dir() else "FILE"
            lines.append(f"[{file_type}] {item.name}")
        return "\n".join(lines)
    except Exception as e:
        return f"Permission Error: {str(e)}"

@mcp.tool()
def read_file(path: str) -> str:
    """
    Reads the content of a file from the workspace.
    Enforces filesystem sandboxing (read-only jail to ./workspace).
    """
    try:
        target_file = validate_path(path, write=False)
        if not target_file.exists():
            return f"Error: File '{path}' does not exist."
        if not target_file.is_file():
            return f"Error: Path '{path}' is a directory, not a file."

        return target_file.read_text(encoding="utf-8")
    except Exception as e:
        return f"Error reading file: {str(e)}"

@mcp.tool()
def write_file(path: str, content: str) -> str:
    """
    Writes content to a file inside the reports directory.
    Enforces filesystem sandboxing: filesystem.write is strictly jailed to ./workspace/reports.
    """
    try:
        target_file = validate_path(path, write=True)
        # Ensure parent directories exist
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(content, encoding="utf-8")
        return f"Success: Content written successfully to reports/{target_file.name}"
    except Exception as e:
        return f"Security Error: {str(e)}"

# =====================================================================
# DATABASE TOOLS (Read-Only Policy Enforced)
# =====================================================================
# Comprehensive blacklist of SQL mutation and information-leak keywords
SQL_BLACKLIST = [
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE",
    "REPLACE", "RENAME", "UNION", "ATTACH", "DETACH", "PRAGMA",
    "EXEC", "EXECUTE", "GRANT", "REVOKE",
]

def validate_query_read_only(sql: str) -> bool:
    """
    Parses SQL and blocks database mutations and information-leak queries.
    Only allows queries starting with SELECT.
    """
    sql_upper = sql.strip().upper()
    if not sql_upper.startswith("SELECT"):
        return False

    # Block dangerous keywords using word boundary assertions
    for word in SQL_BLACKLIST:
        pattern = rf"\b{word}\b"
        if re.search(pattern, sql_upper):
            return False

    # Block multiple statements (semicolon injection)
    if ";" in sql:
        return False

    return True

@mcp.tool()
def get_schema() -> str:
    """
    Retrieves the database layout, including all table names and columns.
    Helps the agent formulate correct SQL queries. Works for SQLite & PostgreSQL.
    """
    try:
        inspector = sa_inspect(engine)
        schema_info = []
        for table_name in inspector.get_table_names():
            columns = inspector.get_columns(table_name)
            col_descriptions = [f"{col['name']} ({col['type']})" for col in columns]
            schema_info.append(f"Table: {table_name}\n  Columns: {', '.join(col_descriptions)}")
        return "\n\n".join(schema_info)
    except Exception as e:
        return f"Database Error: {str(e)}"

@mcp.tool()
def run_query(sql: str) -> str:
    """
    Executes a SELECT query on the database.
    Strictly enforces read-only access (blocks modifications).
    """
    if not validate_query_read_only(sql):
        return "Security Violation: Database is read-only. Only SELECT queries are permitted, and mutating statements are blocked."

    session = SessionLocal()
    try:
        result = session.execute(text(sql))
        rows = result.fetchall()
        keys = list(result.keys())

        if not rows:
            return "Query returned 0 rows."

        # Format as simple text table
        header = " | ".join(keys)
        divider = "-" * len(header)
        lines = [header, divider]
        for row in rows:
            lines.append(" | ".join(str(val) for val in row))
        return "\n".join(lines)
    except Exception as e:
        return f"Database Error: {str(e)}"
    finally:
        session.close()

# =====================================================================
# KNOWLEDGE BASE TOOLS
# =====================================================================
@mcp.tool()
def search_documents(query: str) -> str:
    """
    Searches the internal knowledge base documents for relevant files/policies.
    """
    session = SessionLocal()
    try:
        search_term = f"%{query.lower()}%"
        docs = session.query(Document).filter(
            Document.title.ilike(search_term) | Document.content.ilike(search_term)
        ).all()

        if not docs:
            return f"No knowledge base documents matching '{query}' found."

        results = []
        for doc in docs:
            results.append(f"--- Title: {doc.title} (Category: {doc.category}) ---\nContent: {doc.content}")
        return "\n\n".join(results)
    except Exception as e:
        return f"Search Error: {str(e)}"
    finally:
        session.close()

# =====================================================================
# CALCULATOR TOOL (Safe Math via sympy.parse_expr)
# =====================================================================

# Allowed characters: digits, operators, parentheses, whitespace, decimal points
_SAFE_EXPR_PATTERN = re.compile(r'^[\d\s\+\-\*/\.\(\)\^%,eE]+$')

@mcp.tool()
def calculate(expression: str) -> str:
    """
    Safely evaluates mathematical expressions (e.g., '15000 * 3 + 2400').
    Uses sympy.parse_expr with restricted transformations to prevent code injection.
    """
    try:
        # Pre-validate: only allow math characters
        if not _SAFE_EXPR_PATTERN.match(expression):
            return f"Math Evaluation Error: Expression '{expression}' contains disallowed characters. Only numbers, operators (+, -, *, /, ^, %), parentheses, and decimal points are permitted."

        # parse_expr with explicit transformations is safe (unlike sympify)
        transformations = standard_transformations + (implicit_multiplication_application,)
        expr = parse_expr(expression, transformations=transformations, local_dict={}, evaluate=True)
        result = expr.evalf()
        return str(result)
    except Exception as e:
        return f"Math Evaluation Error for '{expression}': {str(e)}"

# Run as stdio server by default if executed directly
if __name__ == "__main__":
    mcp.run(transport="stdio")
