"""The entry point: build the MCP server and run it on stdio."""
from contextlib import asynccontextmanager

from mcp.server.mcpserver import MCPServer

from houdinimcp.rules import house

from . import connection, tools
from .tasks import Tasks

INSTRUCTIONS = """\nThese tools are few on purpose. Each one takes a `mode` and a set of arguments,
and bends to the task instead of being replaced by a script. Read the
description of the tool before you write code: almost every script that agents
write by hand is one mode of one tool here. `execute` is the last resort, not
the first.

Every tool takes one item or a list of them, so a list is one call, not many.

The tools
  session          which Houdini answers; attach to one, start a headless one
  scene_overview   the lists: nodes, objects, cameras, materials, caches
  node_inspect     everything about a node: type, parms, inputs, flags, errors
  node_edit        make, name, move, flag, delete
  connect          wire nodes, break a wire, change input order
  parm_set         write parameters, press buttons, expressions, keyframes
  geometry_inspect what a node cooked: points, prims, attributes, volumes
  cook             compute over frames, write a cache, reset a simulation
  console          what Houdini said, and which nodes hold errors
  capture          a picture of the viewport, and the state of the window
  docs             the official Houdini documentation
  playbar          the current frame, the frame range, playback
  render           ROP nodes: make one, start it, follow the work
  scene_file       the .hip file on disk; undo and redo
  select           which nodes are selected
  hda              digital assets: what is installed, what is inside one
  stage_inspect    the USD stage that a LOP node makes
  pdg              TOP networks and their work items
  batch            several calls in one round trip, all or nothing
  execute          run code in the session. Last resort.
  feedback         report a tool that failed you, or a tool that is missing

The loop: read the node page with docs, build with one batch, read its `check`
(the cooked counts and the nodes with errors), then look with capture. A failed
batch changes nothing, so fix the step it names and send the batch again.

Build in the window that the user has open when it holds the scene: the user
watches the work there. Use a headless session for caches, and for a .hip file
that is not open in a window: call session with
action "start" and `hip`. It starts a headless Houdini and loads the file, and
the session stays for every later call, so the tools here work on it. Do not
write a hython script for it: each script loads the file again.

Houdini fails without an error more often than it fails with one. These facts
cause most wrong results.

1. A parameter write can report success and change nothing: the parameter
   carries an expression or a keyframe, another parameter disables or hides
   it, or a strict range clamps the value. parm_set says so, and execute lists
   such writes in `write_warnings`. Read them.
2. A parameter that reads another node through a channel reference writes to
   that other node, also through `hou.Parm.set` in execute. parm_set refuses
   such a write until you ask for it with follow_reference.
3. A node name gets a numeric suffix when the name is already used. Keep the
   path that the create call returned. Do not look the node up by the name you
   asked for.
4. A cook error hides behind an empty geometry result. geometry_inspect reads
   the errors and the warnings and reports them.
5. A solver keeps its result. After any change inside a Pyro, FLIP, Vellum or
   RBD solver, call cook with mode "sim_reset", or the node gives the old
   result back with no error.
6. The display flag and the render flag are different flags.
7. Inspect before you assume. Confirm a node type, a parameter name, a VEX
   function or a `hou` call with the `docs` tool or in the live session. Do not
   answer from memory about the Houdini API.

How to work in the scene of a user

- Do not lay out the user's network, and never call `layoutChildren` in
  execute. node_edit and connect place each node you make under its inputs;
  a layout of a whole network moves work the user placed by hand. Every
  write that makes, moves or wires nodes, execute included, puts the first
  layout faults it caused in its result as `layout_problems`. Fix them before
  the next step.
- Houdini answers one call at a time. For long work use `background=true`
  (execute, render, batch) and line up the next work the same way: it starts
  when the job before it ends.
- In a Gas Field Wrangle, an `@` binding that is not in "Fields to Write to"
  (`exportlist`) is read-only, and the snippet fails at the first cook with
  "Read-only expression on left side of assignment". When your snippet writes
  a temporary field, put its name in `exportlist`, or set `exportlist` to `*`.
- In batch, give a step an `id` and write "$id" for its path.
- Do not save the user's .hip file unless you are asked to.
- A cache on disk is not written over, unless the user asks for it.

"""


@asynccontextmanager
async def lifespan(server):
    yield {}
    connection.shutdown()


def build() -> MCPServer:
    return MCPServer("HoudiniMCP", instructions=INSTRUCTIONS + house.for_the_agent(), lifespan=lifespan,
                     tools=tools.build(), extensions=[Tasks()])


def main():
    build().run(transport="stdio")
