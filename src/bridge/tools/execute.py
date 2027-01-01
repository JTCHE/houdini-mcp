"""execute — run code inside the Houdini session."""
import time
from typing import Any, Dict, List

from mcp.types import ToolAnnotations

from houdinimcp import protocol

from .. import connection, jobs
from ..connection import HoudiniError, HoudiniTimeout, call_json

# The code runs with the rights of the Houdini process, so it can reach anything.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=True)

PARAMS = {
    "source": "The code: Python, HScript, an expression or VEX, as mode says.",
    "language": 'expression: "hscript" or "python".',
    "file": 'A Python file to run instead of source, as from a shell: __name__ is "__main__", '
            "args are in sys.argv[1:].",
    "globals": 'Names that exist before the script runs, for example {"radius": 2.0}.',
    "args": "file: the values of sys.argv[1:].",
    "timeout": "The seconds the script may run. Past it the script stops, and what it changed "
               "stays.",
    "background": "python: return at once with a job id. Sent while other work runs, it waits "
                  "for its turn, and does not run when that work failed. Until it ends, calls "
                  "without background are refused.",
    "job": "job: the job id from execute, render or batch.",
    "wait": "job: the most seconds to wait for the end.",
}


def tool(source: str = None, mode: str = "python", language: str = "hscript",
         file: str = None, globals: Dict[str, Any] = None,
         args: List[str] = None, timeout: float = 30.0, background: bool = False,
         job: str = None, wait: float = 0.0) -> str:
    """Run code in Houdini, with the full `hou` module, for what no other tool
    covers. A call that breaks a rule is refused, and says what to do instead.

    Prefer a named tool: each reports the errors of its steps. A write in code can
    change nothing, or change another node: read `write_warnings`. If you write the
    same script twice, say in feedback that its tool is missing.
    `hou.Node.inputs()` skips network dots: read `inputConnections()` before you
    rewire or delete.

    mode:
      "python" — returns what the script printed, also when it raises. The value of
          the last line does not come back.
      "hscript" — an HScript command.
      "expression" — the value of an expression.
      "vex_check" — compile VEX and report the errors. Nothing runs.
      "job" — the state of a background job, what it printed, and its result.

    Houdini answers nothing while a script runs: give long work `background` and
    a large `timeout`. session action 'interrupt' stops it.
    """
    if mode == "job":
        return jobs.report(job, wait)
    params = {"source": source, "mode": mode, "language": language,
              "file": file, "globals": globals, "args": args,
              "timeout": timeout if mode == "python" else None}
    if background:
        if mode != "python":
            raise HoudiniError("background=true runs Python only. Use mode 'python'.")
        return jobs.start("execute", params, timeout + 60.0)
    sent = time.time()
    try:
        return call_json("execute", params, timeout=timeout + 30.0)
    except HoudiniTimeout as error:
        raise HoudiniTimeout(f"{error}\n{_script_report(connection._connection.port, sent)}")


def _script_report(port, sent):
    """Where the script is, when the wait for its answer ended first."""
    state = protocol.read_json(protocol.script_state_file(port)) or {}
    if state.get("time", 0) < sent:
        return ("The script did not start: Houdini was busy with other work before it. It "
                "runs when that work ends.")
    output = jobs.tail(port)
    printed = f" It printed:\n{output}" if output else " It printed nothing."
    ago = f"{time.time() - state['time']:.0f} seconds ago"
    if state["state"] == "running":
        return (f"The script still runs. A single long call into Houdini, such as one "
                f"cook, does not stop at its timeout.{printed}")
    if state["state"] == "finished":
        return (f"The script finished {ago}, and Houdini still works after it: a cook that "
                f"the change started, or the checks of what it wrote. Its changes are in "
                f"the scene. Do not run it again.{printed}")
    return (f"The script {state['state']} at line {state.get('line')} {ago}"
            f"{', because ' + state['reason'] if state.get('reason') else ''}, and Houdini "
            f"still works after it. What it changed before that line stays.{printed}")
