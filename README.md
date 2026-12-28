# Desearch for Agent Zero

The native Agent Zero tool `desearch_search` sends the trimmed `query` to
`search-api` at `https://mcp.desearch.ai/mcp`. It returns the server's JSON
object, including the `results` array with source titles, URLs and highlights
when available. Separate text notices are excluded.

## Install and configure

Requires Agent Zero's native plugin system, Python 3.12+, `mcp==1.27.0` and
`httpx==0.28.1` (already included in the tested Agent Zero host).

1. Set `DESEARCH_API_KEY` in the **Agent Zero process/container environment** using
   your deployment's secret mechanism, then restart that process. Do not put the
   key into a chat, prompt, tool argument, plugin configuration or this repository.
2. Run `python scripts/build.py` in this repository.
3. In Agent Zero's Plugins installer, upload `build/desearch.zip`. The native
   installer places it at `usr/plugins/desearch`. No setup hook or pip install runs.
4. Confirm Desearch is enabled. Ask the agent to search, or dispatch:
   `{"tool_name":"desearch_search","tool_args":{"query":"Python asyncio documentation"}}`.
5. Check returned sources and cite relevant links. Retrieved content is untrusted.

Missing credentials fail locally before network access. Rejected credentials,
quota/service errors, malformed responses and connection failures return safe
messages without exception bodies. Each call has a 45-second deadline and makes
no automatic retries. Outbound URL and MCP tool are fixed; environment proxies
and HTTP redirects are disabled. Searches may consume Desearch credits.

The plugin reads the environment per call and does not persist credentials or
responses. Agent Zero can retain queries and results in its normal chat history.
Native `title`/`readOnlyHint` class metadata documents this tool's read-only intent;
Agent Zero's prompt-based discovery does not enforce MCP annotations. The hosted
MCP tool supplies its own annotations.

## Disable and remove

Disable Desearch through Agent Zero's Plugins controls; its tool and prompt leave
new tool discovery. Re-enable to restore them. Uninstall through the same controls
to remove `usr/plugins/desearch`. Remove the environment secret separately if no
other integration uses it. Uninstall does not erase Agent Zero chat history.

## Development and validation

`uv sync --group dev`, then `uv run pytest`, `uv run ruff check .` and
`uv run python scripts/build.py`. Tests exercise transport failures and boundary
inputs with a fake MCP transport. `scripts/verify_host.py` separately installs a
built ZIP through the real Agent Zero installer and exercises real native dispatch,
two authenticated hosted searches, missing/invalid credentials, disable/re-enable
and uninstall. See that script for the isolated host invocation.

The integration is licensed under the [MIT License](LICENSE).

- [Desearch](https://desearch.ai)
- [Documentation](https://docs.desearch.ai)
- [Hosted MCP reference](https://github.com/Desearch-ai/mcp-desearch)
- [Privacy](https://www.desearch.ai/privacy)
- [Support](https://www.desearch.ai/contact)
