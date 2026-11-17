"""Agent Zero native tool; networking is confined to the plugin helper."""

from typing import ClassVar

from helpers.tool import Response, Tool
from usr.plugins.desearch.helpers.search import SearchError, search


class DesearchSearch(Tool):
    # Descriptive metadata; Agent Zero discovers the tool through its prompt/file.
    # The hosted MCP tool independently declares its readOnlyHint annotation.
    title = "Desearch web search"
    annotations: ClassVar[dict] = {"title": title, "readOnlyHint": True}

    async def execute(self, query="", **kwargs) -> Response:
        if kwargs:
            return Response(message="Desearch accepts only the query argument.", break_loop=False)
        try:
            return Response(message=await search(query), break_loop=False)
        except SearchError as error:
            return Response(message=str(error), break_loop=False)
