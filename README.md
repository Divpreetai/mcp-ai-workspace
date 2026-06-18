# MCP AI Workspace

[![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com)
[![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3A?style=for-the-badge)](https://github.com/langchain-ai/langgraph)
[![Model Context Protocol](https://img.shields.io/badge/MCP-Protocol-4285F4?style=for-the-badge)](https://modelcontextprotocol.io)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker)](https://www.docker.com)

**MCP AI Workspace** is a production-style agentic AI system that demonstrates secure tool use through Model Context Protocol servers, LangGraph planning, database queries, filesystem operations, knowledge search, and auditable agent execution.

## GitHub Description
> Enterprise-style AI workspace using MCP, LangGraph, OpenAI, FastAPI, SQL tools, sandboxed filesystem access, audit logging, and tool-enabled agents.

---

## Architecture Overview

The system architecture utilizes the **Model Context Protocol (MCP)** to separate the reasoning agent from the execution of systems tools.

```text
       User
        ↓
   FastAPI Endpoint (Auth & Rate Limited)
        ↓
  LangGraph Agent Loop (Plan → Execute → Verify → Answer)
        ↓
   MCP Client (stdio subprocess transport)
        ↓
   FastMCP Server (Subprocess Sandbox)
 ┌──────┴──────────────┬──────────────────┬──────────────┐
 ↓                     ↓                  ↓              ↓
Filesystem Tool   Database Tool      Search Tool    Calculator Tool
(Sandboxed)       (Read-only SELECT) (Knowledge DB) (Sympy Safe)
```

### Key Components:
1. **LangGraph Planning Loop**: A state machine that guides the LLM to write a plan, call tools sequentially, verify tool outputs against the plan, and generate the final answer.
2. **FastMCP Server**: Running as an isolated Python subprocess communicating over standard input/output (`stdio`).
3. **Tool Access & Security Policies**:
   * **Filesystem Isolation**: Writes are jailed to `./workspace/reports`. Reads are jailed to `./workspace`.
   * **Read-only SQL**: Blocks mutations (`INSERT`, `UPDATE`, `DELETE`, etc.), only allowing `SELECT` statements.
   * **Safe Calculator**: Prevents arbitrary Python code injection by parsing math expressions using `sympy`.
4. **Audit Logger**: Automatically logs every tool invocation (inputs, timestamp, duration, status, and outputs) to the database, queryable via a human-readable API and visually rendered in a sleek HTML dashboard.

---

## Core Use Cases Verified

* **Sales Performance & Financial Analytics**:
  > *"Analyze Q2 sales performance and create a markdown report."*
  > *Execution*: Agent queries PostgreSQL for sales data, reads the Q2 budget CSV from the filesystem, calculates net margins, and writes a markdown report inside the sandboxed `./workspace/reports` directory.
* **Workspace Roadmaps**:
  > *"List files in the workspace and summarize the product roadmap."*
  > *Execution*: Agent lists directory files, reads `product_roadmap.md`, and compiles a summary of in-progress tasks.
* **Customer Margins**:
  > *"Query the database for top customers and calculate average revenue."*
  > *Execution*: Agent pulls customer orders, executes math calculations for average revenues, and outputs the statistics.
* **Knowledge Retrieval & Operations Policy**:
  > *"Search company policies and answer whether refunds are allowed."*
  > *Execution*: Agent executes keyword-matching searches across the database-backed Knowledge Base and explains policy guidelines.

---

## Setup & Running

### Prerequisites
* Python 3.11+ (Conda base or venv)
* OpenAI API Key (configured in `.env`)
* Docker & Docker Compose (optional for PostgreSQL mode)

### 1. Local Run (SQLite Fallback - Default)
1. **Clone the Repo** and navigate to directory.
2. **Create a Virtual Environment**:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Configure Environment**:
   Create a `.env` file from the template:
   ```bash
   copy .env.example .env
   ```
   Provide your `OPENAI_API_KEY` and adjust configurations.
4. **Initialize and Seed Database**:
   ```bash
   python scripts/seed_db.py
   ```
5. **Run tests via CLI**:
   ```bash
   python scripts/test_agent.py
   ```
6. **Start FastAPI Backend**:
   ```bash
   uvicorn app.main:app --reload
   ```
   Open the sleek visual audit dashboard at: `http://127.0.0.1:8000/audit`

### 2. Docker Compose Run (PostgreSQL Production-Style)
Start the entire stack (PostgreSQL + FastAPI App) with one command:
```bash
docker compose up -d
```
The FastAPI container automatically runs migrations and seeds the database before starting.
* **API Endpoints**: `http://localhost:8000/api/v1`
* **Visual Audit Logs**: `http://localhost:8000/audit`

---

## API Endpoints

### `POST /api/v1/chat`
Submit queries to the LangGraph agent.
* **Headers**: `X-API-Key: mcp_workspace_dev_api_key_2026`
* **Request Body**:
  ```json
  {
    "message": "Analyze sales performance for Q2"
  }
  ```

### `GET /api/v1/audit-logs`
Get JSON list of all tool executions.
* **Headers**: `X-API-Key: mcp_workspace_dev_api_key_2026`

### `GET /audit`
Sleek HTML/CSS visual dashboard of tool executions. Does not require auth headers in browsers.

---

## Author & Project Link

* **GitHub Repository**: [mcp-ai-workspace](https://github.com/Divpreetai/mcp-ai-workspace)
* **Author Contact**: [divpreet1012@gmail.com](mailto:divpreet1012@gmail.com)
