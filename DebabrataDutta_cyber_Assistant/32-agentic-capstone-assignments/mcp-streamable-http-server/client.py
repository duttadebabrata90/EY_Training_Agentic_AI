"""LangChain agent client for the Streamable HTTP cybersecurity MCP server.

Install client dependencies:
    python -m pip install langchain langchain-openai langchain-mcp-adapters

Start server.py in a separate terminal, then run:
    python client.py

Groq credentials:
    Set GROQ_API_KEY, or store the key in the workspace file
    shared/key-vault/groq/api.key.

Optional environment variables:
    MCP_SERVER_URL  Defaults to http://127.0.0.1:8000/mcp.
    GROQ_MODEL      Defaults to openai/gpt-oss-20b.
"""

import asyncio
import os
from pathlib import Path

from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI


MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL",
    "http://127.0.0.1:8000/mcp",
)
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")


async def main():
    # Prefer an environment variable so credentials can be managed outside
    # source control. Fall back to the existing workspace key-vault file.
    groq_api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not groq_api_key:
        key_file = (
            Path(__file__).resolve().parents[4]
            / "key-vault"
            / "groq"
            / "api.key"
        )
        if key_file.is_file():
            groq_api_key = key_file.read_text(encoding="utf-8").strip()

    if not groq_api_key:
        raise RuntimeError(
            "Set GROQ_API_KEY or provide a non-empty "
            "shared/key-vault/groq/api.key file."
        )

    # The "http" adapter transport uses MCP Streamable HTTP. The server must
    # already be running, with its endpoint normally available at /mcp.
    mcp_client = MultiServerMCPClient(
        {
            "cybersecurity": {
                "transport": "streamable_http",
                "url": MCP_SERVER_URL,
            }
        }
    )

    # Fetch the server's tools and expose them to the LangChain agent.
    tools = await mcp_client.get_tools()
    print("Available MCP tools:")
    for tool in tools:
        print(f"- {tool.name}: {tool.description}")

    # Groq provides an OpenAI-compatible API, so ChatOpenAI can use its base
    # URL while the model name and API key remain configurable.
    llm = ChatOpenAI(
        model=GROQ_MODEL,
        openai_api_key=groq_api_key,
        openai_api_base=GROQ_BASE_URL,
        temperature=0,
    )

    agent = create_agent(model=llm, tools=tools)
    response = await agent.ainvoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Find recent Apache Struts CVEs and retrieve an "
                        "EPSS score for one of them."
                    ),
                }
            ]
        }
    )

    print("\nAgent response:")
    print(response["messages"][-1].content)


if __name__ == "__main__":
    asyncio.run(main())
