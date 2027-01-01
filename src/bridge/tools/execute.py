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
    "mode": 'One of "python", "hscript", "expression", "vex_check", "env", "job".',
    "language": 'expression: "hscript" or "python".',
    "name": 'env: the Houdini variable to read, for example "HIP".',
    "file": 'A Python file to run instead of source, as from a shell: __file__ is its '
            'path, __name__ is "__main__", args are in sys.argv[1:]. The text travels once.',
    "globals": 'Names that exist before the script runs, for example {"radius": 2.0}.',
    "args": "file: the values of sys.argv[1:].",
    "timeout": "The seconds the script may run. Past it, the script stops where it is, "
               "the answer says where, and what it changed stays.",
    "background": "python: return at once with a job id and let the script run. Read it "
                  "with mode job. Sent while other work runs, it waits for its turn. Until "
                  "it ends, calls without background are refused.",
    "job": "job: the job id that background returned, here or in render or batch.",
    "wait": "job: the most seconds to wait for the job to end. The answer comes when it "
            "ends or when the wait is over, with what it printed so far.",
}


def tool(source: str = None, mode: str = "python", language: str = "hscript",
         name: str = None, file: str = None, globals: Dict[str, Any] = None,
         args: List[str] = None, timeout: float = 30.0, background: bool = False,
         job: str = None, wait: float = 0.0) -> str:
    """Run code in Houdini, with the full `hou` module. A call that breaks a rule
    is refused, and says what to do instead.

    Use it for what no other tool covers, and to confirm an API in the live
    session, for example `print(dir(hou.Node))`. The code runs with the rights
    of the Houdini process: it can write files, delete nodes and quit Houdini.

    Do not use it to build a network: one batch of node_edit create, connect
    and parm_set is also one round trip, and each step reports its errors.
    `hou.Node.inputs()` skips network dots and gives the node behind them; use
    `inputConnections()` and `inputItem()` for the real wiring before you
    rewire or delete.

    Prefer a named tool when one exists. A write in code to a parameter that
    holds an expression, that is disabled or hidden, or whose range clamps the
    value changes nothing, and a write to a channel reference changes another
    node. The answer lists each such write in `write_warnings`; read it. If you
    write the same script twice, the named tool for it is missing: say so in
    the feedback at the end of the session.

    mode:
        "python"     — run `source` as Python. Returns stdout and stderr, and
                       keeps them when the script raises. Print what you want
                       to see: the value of the last line does not come back.
        "hscript"    — run `source` as an HScript command.
        "expression" — evaluate `source` as an expression. `language` is
                       "hscript" or "python".
        "vex_check"  — compile `source` as VEX and report the errors. Nothing
                       runs.
        "env"        — read the Houdini variable `name`, for example "HIP".
        "job"        — the state of the background job `job`: queued, running,
                       with what it printed so far, or done or failed,
                       with its result.
                       `wait` waits for the end, up to that many seconds.

    Use `file` for a script that you run again with other values. Houdini
    answers nothing while a script runs: for long work, such as a sweep, use
    `background` with a large `timeout`. session action='interrupt' stops it.
    A job that you send while another one runs starts when that one ends, and
    does not run when that one failed.
    """
    if mode == "job":
        return jobs.report(job, wait)
    params = {"source": source, "mode": mode, "language": language, "name": name,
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
