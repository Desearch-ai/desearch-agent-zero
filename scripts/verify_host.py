"""Run only in an isolated Agent Zero source checkout (Python 3.12+).

From that checkout, with the host dependencies installed:
  PYTHONPATH=. python /path/to/this/scripts/verify_host.py /path/to/build/desearch.zip
Inject DESEARCH_API_KEY through the operator's secret manager. No LLM call is made:
this exercises actual installer, Agent context, discovery, tool execution and history.
The installer deletes its input, so this script makes a temporary archive copy.
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from agent import AgentConfig, AgentContext
from plugins._plugin_installer.helpers.install import install_from_zip

from helpers import plugins, subagents


def sources(value):
    found = []
    if isinstance(value, dict):
        title = value.get("title")
        url = value.get("link") or value.get("url")
        if isinstance(title, str) and title.strip() and isinstance(url, str):
            parsed = urlparse(url)
            if parsed.scheme == "https" and parsed.hostname:
                found.append({"title": title, "url": url})
        for child in value.values():
            found.extend(sources(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(sources(child))
    return found


async def main():
    key = os.environ.get("DESEARCH_API_KEY", "")
    assert key, "Inject the credential through the secret manager"
    assert not Path("usr/plugins/desearch").exists(), "Use a clean isolated host checkout"
    statuses = []

    report = {"runtime": sys.version.split()[0], "checks": []}
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / "desearch.zip"
        shutil.copyfile(sys.argv[1], archive)
        installed = install_from_zip(str(archive))
    assert installed["success"] and installed["plugin_name"] == "desearch"
    # Observe real responses without recording headers, bodies or changing transport.
    from usr.plugins.desearch.helpers import search as installed_client

    original_factory = installed_client._http_client

    async def observe_response(response):
        statuses.append(response.status_code)

    def observed_factory(**kwargs):
        http = original_factory(**kwargs)
        http.event_hooks["response"].append(observe_response)
        return http

    installed_client._http_client = observed_factory
    report["checks"].append("native ZIP installer succeeded")
    context = AgentContext(AgentConfig(mcp_servers="{}"), name="Desearch integration validation")
    agent = context.agent0

    def discover():
        paths = subagents.get_paths(agent, "tools", "desearch_search.py")
        prompts = subagents.get_paths(agent, "prompts", "agent.system.tool.desearch_search.md")
        return paths, prompts

    async def dispatch(query, **extra):
        args = {"query": query, **extra}
        tool = agent.get_tool("desearch_search", None, args, "", None)
        assert type(tool).__name__ == "DesearchSearch"
        await tool.before_execution(**args)
        response = await tool.execute(**args)
        await tool.after_execution(response)
        assert response.break_loop is False
        assert key not in response.message
        return response.message

    try:
        assert all(discover())
        report["checks"].append("native tool and prompt discovery succeeded")
        os.environ.pop("DESEARCH_API_KEY")
        message = await dispatch("Python asyncio documentation")
        assert message.startswith("Set DESEARCH_API_KEY")
        report["checks"].append({"missing_key": message})
        statuses.clear()
        os.environ["DESEARCH_API_KEY"] = "invalid-integration-validation-key"
        message = await dispatch("Python asyncio documentation")
        assert message.startswith("Desearch rejected the search.")
        report["checks"].append({"invalid_key": message, "http_statuses": list(statuses)})
        os.environ["DESEARCH_API_KEY"] = key
        for query in ("Python asyncio official documentation", "NASA James Webb Space Telescope science"):
            payload = json.loads(await dispatch(query))
            links = sources(payload)
            assert links, "No titled HTTPS sources returned through the installed host"
            report["checks"].append({"query": query, "source_count": len(links), "sources": links[:3]})
        assert (await dispatch(" ")).startswith("Query must")
        assert (await dispatch("query", endpoint="https://example.org")).startswith("Desearch accepts only")
        report["checks"].append("native argument rejection succeeded")
        plugins.toggle_plugin("desearch", False)
        assert not any(discover())
        disabled = agent.get_tool("desearch_search", None, {}, "", None)
        assert type(disabled).__name__ == "Unknown"
        report["checks"].append("native disable removed tool and prompt discovery")
        plugins.toggle_plugin("desearch", True)
        assert all(discover())
        report["checks"].append("native re-enable restored discovery")
    finally:
        os.environ["DESEARCH_API_KEY"] = key
        plugins.uninstall_plugin("desearch")
        AgentContext.remove(context.id)
    assert not Path("usr/plugins/desearch").exists()
    assert not any(discover())
    report["checks"].append("native uninstall removed plugin and discovery")
    text = json.dumps(report, indent=2)
    assert key not in text
    print("HOST_VERIFICATION_REPORT_BEGIN")
    print(text)
    print("HOST_VERIFICATION_REPORT_END")


if __name__ == "__main__":
    asyncio.run(main())
