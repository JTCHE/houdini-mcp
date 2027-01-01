"""The entry point: build the MCP server and run it on stdio."""
from contextlib import asynccontextmanager

from mcp.server.mcpserver import MCPServer

from houdinimcp.rules import house

from . import connection, tools
from .tasks import Tasks

# A client can cut the instructions: Claude Code keeps the first 4096 characters.
# So the rules of the user go first, and this text stays short. What belongs to
# one tool goes in the description of that tool.
INSTRUCTIONS = """

How to work

- Each tool bends to the task with a `mode`, and takes one item or a list. Almost
  every script that agents write by hand is one mode of one tool. `execute` is
  the last resort.
- The loop: read the node page with docs, build with one batch, read its `check`,
  then look with capture. Confirm each type, parameter and `hou` call in docs or
  in the session, not from memory.
- Build in the window that the user has open when it holds the scene. For caches
  and for another .hip, use a headless session: session action "start" with `hip`.
  Do not write a hython script.
- Houdini often fails with no error. Read `warnings`, `write_warnings` and
  `layout_problems` in each result, and fix them before the next step.
- After a change inside a solver, call cook with mode "sim_reset", or the node
  gives the old result back.
- Use the path that a create call returned: a name in use gets a suffix.
- Never call `layoutChildren`: the tools place the nodes that you make, and the
  user placed the others by hand.
- Houdini answers one call at a time. Give long work `background=true` (execute,
  render, batch), and queue the next work the same way.
- Save the .hip file, or write over a cache on disk, only when the user asks.
"""


@asynccontextmanager
async def lifespan(server):
    yield {}
    connection.shutdown()


def build() -> MCPServer:
    return MCPServer("HoudiniMCP", instructions=house.for_the_agent() + INSTRUCTIONS,
                     lifespan=lifespan, tools=tools.build(), extensions=[Tasks()])


def main():
    build().run(transport="stdio")
