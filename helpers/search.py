"""A thin, credential-safe client for the hosted Desearch MCP search-api tool."""

import asyncio
import json
import os

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ENDPOINT = "https://mcp.desearch.ai/mcp"
TIMEOUT_SECONDS = 45


class SearchError(Exception):
    """Contains only messages safe to display in agent history."""


def _http_client(headers=None, timeout=None, auth=None):
    # Do not forward credentials through environment proxies or redirects.
    return httpx.AsyncClient(
        headers=headers, timeout=timeout, auth=auth,
        follow_redirects=False, trust_env=False,
    )


async def search(query: str) -> str:
    """Forward one query; retain the server's source-bearing JSON response."""
    if not isinstance(query, str) or not query.strip() or len(query) > 2000:
        raise SearchError("Query must contain 1–2000 characters and include non-whitespace text.")
    key = os.environ.get("DESEARCH_API_KEY", "").strip()
    if not key:
        raise SearchError("Set DESEARCH_API_KEY in the Agent Zero runtime environment, then retry.")
    if any(ord(char) < 32 or ord(char) == 127 for char in key):
        raise SearchError("DESEARCH_API_KEY contains invalid header characters.")
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with streamablehttp_client(
                ENDPOINT, headers={"x-api-key": key}, timeout=15,
                sse_read_timeout=TIMEOUT_SECONDS, httpx_client_factory=_http_client,
            ) as (reader, writer, _), ClientSession(reader, writer) as session:
                await session.initialize()
                result = await session.call_tool("search-api", {"query": query.strip()})
        if result.isError:
            raise SearchError("Desearch rejected the search. Check the API key, quota and service status.")
        text = next((block.text for block in result.content if block.type == "text"), None)
        if not text:
            raise SearchError("Desearch returned no readable search response.")
        # search-api returns the JSON first and may append a separate text notice.
        payload = json.loads(text)
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise SearchError("Desearch returned an unexpected response format.")
        return json.dumps(payload, ensure_ascii=False).replace(key, "[REDACTED]")
    except SearchError:
        raise
    except TimeoutError:
        raise SearchError("Desearch search timed out. Retry the query later.") from None
    except Exception:  # noqa: BLE001 -- redact SDK exception groups and remote details
        # Transport/protocol exceptions may contain headers or remote error bodies.
        raise SearchError("Desearch search failed. Check the API key, connection and service status.") from None
