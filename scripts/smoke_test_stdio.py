import asyncio

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    server = StdioServerParameters(
        command="/Volumes/FastVault/firecrawl-mcp/mcp-crawler/venv/bin/python3",
        args=["/Volumes/FastVault/firecrawl-mcp/mcp-crawler/selenium_mcp_server.py"],
        cwd="/Volumes/FastVault/firecrawl-mcp/mcp-crawler",
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Tools:", [t.name for t in tools.tools])

            result = await session.call_tool(
                "extract",
                arguments={
                    "url": "https://example.com",
                    "fields": {
                        "title": "css:h1",
                        "links": {"selector": "css:a", "attribute": "href", "multiple": True},
                    },
                    "headless": True,
                    "wait_for": "css:h1",
                    "wait": 0,
                },
            )
            print("Result:")
            for part in result.content:
                # Typically text content; keep generic to avoid depending on content type.
                if hasattr(part, "text"):
                    print(part.text)
                else:
                    print(part)


if __name__ == "__main__":
    asyncio.run(main())
