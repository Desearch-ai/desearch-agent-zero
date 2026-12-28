import importlib.util
import json
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

SPEC = importlib.util.spec_from_file_location("desearch_client", Path(__file__).parents[1] / "helpers/search.py")
client = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(client)


@pytest.fixture
def transport(monkeypatch):
    state = {"calls": [], "payload": '{"results": [{"title": "Example", "url": "https://example.org"}]}'}
    monkeypatch.setenv("DESEARCH_API_KEY", "test-secret")

    @asynccontextmanager
    async def connection(url, **kwargs):
        state["calls"].append((url, kwargs))
        if state.get("error"):
            raise state["error"]
        yield (None, None, None)

    class Session:
        def __init__(self, *args):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def initialize(self):
            state["initialized"] = True

        async def call_tool(self, name, args):
            assert state["initialized"]
            state["tool"] = (name, args)
            return SimpleNamespace(isError=state.get("is_error", False), content=state.get("content", [
                SimpleNamespace(type="text", text=state["payload"])]))

    monkeypatch.setattr(client, "streamablehttp_client", connection)
    monkeypatch.setattr(client, "ClientSession", Session)
    return state


@pytest.mark.parametrize("query", [None, 3, [], "", " \n", "x" * 2001])
async def test_invalid_query_no_network(transport, query):
    with pytest.raises(client.SearchError, match="Query must"):
        await client.search(query)
    assert transport["calls"] == []


@pytest.mark.parametrize("key", ["", "  ", "bad\nheader", "bad\rheader", "bad\x7fheader"])
async def test_bad_key_no_network(monkeypatch, transport, key):
    monkeypatch.setenv("DESEARCH_API_KEY", key)
    with pytest.raises(client.SearchError):
        await client.search("query")
    assert transport["calls"] == []


async def test_missing_key(monkeypatch, transport):
    monkeypatch.delenv("DESEARCH_API_KEY")
    with pytest.raises(client.SearchError, match="Set DESEARCH_API_KEY"):
        await client.search("query")
    assert not transport["calls"]


async def test_forward_protocol_and_preserve_sources(transport):
    expected = {
        "results": [{"url": "https://example.org", "title": "Example", "highlights": ["Snippet"]}],
        "meta": {"notices": []},
    }
    transport["content"] = [
        SimpleNamespace(type="text", text=json.dumps(expected)),
        SimpleNamespace(type="text", text="Additional information"),
    ]
    assert json.loads(await client.search("  sources  ")) == expected
    assert transport["tool"] == ("search-api", {"query": "sources"})
    assert transport["calls"][0][0] == "https://mcp.desearch.ai/mcp"
    assert transport["calls"][0][1]["headers"] == {"x-api-key": "test-secret"}


async def test_max_query(transport):
    await client.search("x" * 2000)
    assert len(transport["tool"][1]["query"]) == 2000


@pytest.mark.parametrize("payload", ["not json", '"text"', "null", "12", "[]", "{}", '{"results":null}'])
async def test_malformed_response(transport, payload):
    transport["payload"] = payload
    with pytest.raises(client.SearchError):
        await client.search("query")


async def test_empty_results_valid(transport):
    transport["payload"] = '{"results":[]}'
    assert json.loads(await client.search("query")) == {"results": []}


async def test_no_readable_content(transport):
    transport["content"] = []
    with pytest.raises(client.SearchError, match="no readable"):
        await client.search("query")


async def test_remote_error_redacted(transport):
    transport.update(is_error=True, payload="rejected test-secret")
    with pytest.raises(client.SearchError) as error:
        await client.search("query")
    assert "test-secret" not in str(error.value)


@pytest.mark.parametrize("error", [TimeoutError("test-secret"), httpx.ConnectError("test-secret"),
                                   RuntimeError("test-secret"), httpx.HTTPStatusError(
                                       "test-secret", request=httpx.Request("POST", client.ENDPOINT),
                                       response=httpx.Response(401))])
async def test_transport_errors_redacted(transport, error):
    transport["error"] = error
    with pytest.raises(client.SearchError) as caught:
        await client.search("query")
    assert "test-secret" not in str(caught.value)


async def test_success_cannot_echo_key(transport):
    transport["payload"] = '{"results":[{"title":"test-secret"}]}'
    assert "test-secret" not in await client.search("query")


async def test_http_policy():
    async with client._http_client() as http:
        assert not http.follow_redirects
        assert not http.trust_env
