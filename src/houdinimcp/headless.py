#!/usr/bin/env hython
"""Run the HoudiniMCP TCP server inside hython (no GUI).

The MCP bridge starts this when no Houdini session listens. You can also run it
yourself:

    hython -m houdinimcp.headless

The port comes from the operating system. Set HOUDINIMCP_PORT for a fixed one.
See src/houdinimcp/protocol.py.
"""
import os
import sys

# hython does not see the bridge venv, so the bridge starts this file by path.
# Put the directory that holds the package on the path, then import it.
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import houdinimcp
from houdinimcp import protocol


def write_to_log(port):
    """Send everything that this process prints to a file from now on.

    The bridge reads the pipe of this process only until the server listens.
    After that a full pipe blocks the next print for ever, in the main thread,
    where no interrupt reaches it.
    """
    if sys.stdout.isatty():
        return
    folder = os.path.join(protocol.data_dir(), "headless")
    os.makedirs(folder, exist_ok=True)
    sys.stdout.flush()
    sys.stderr.flush()
    with open(os.path.join(folder, f"{port}.log"), "wb") as log:
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
    sys.stdout.reconfigure(line_buffering=True)


def main():
    # start_server keeps the server on hou.session, where the session tool reads it.
    server = houdinimcp.start_server()
    print(f"Headless HoudiniMCP server ready on port {server.port}", flush=True)
    write_to_log(server.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()
