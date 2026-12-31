"""execute — run code inside the Houdini session."""
import json
import threading
import time
from typing import Any, Dict, List

from mcp.types import ToolAnnotations

from houdinimcp import protocol

from .. import connection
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
                  "with mode job. Until it ends, other calls are refused.",
    "job": "job: the job id that background returned.",
    "wait": "job: the most seconds to wait for the job to end. The answer comes when it "
            "ends or when the wait is over, with what it printed so far.",
}

# Background jobs of this bridge, by id. A job holds the connection while it
# runs, so Houdini answers the next call only when it ends.
JOBS = {}


def tool(source: str = None, mode: str = "python", language: str = "hscript",
         name: str = None, file: str = None, globals: Dict[str, Any] = None,
         args: List[str] = None, timeout: float = 30.0, background: bool = False,
         job: str = None, wait: float = 0.0) -> str:
    """Run code in Houdini, with the full `hou` module, under the rules of the user:
    a refused call says what to do instead.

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
        "job"        — the state of the background job `job`: running, with
                       what it printed so far, or done, with its result.
                       `wait` waits for the end, up to that many seconds.

    Use `file` for a script that you run again with other values. Houdini
    answers nothing while a script runs: for long work, such as a sweep, use
    `background` with a large `timeout`. session action='interrupt' stops it.
    """
    if mode == "job":
        return _job_report(job, wait)
    params = {"source": source, "mode": mode, "language": language, "name": name,
              "file": file, "globals": globals, "args": args,
              "timeout": timeout if mode == "python" else None}
    if background:
        if mode != "python":
            raise HoudiniError("background=true runs Python only. Use mode 'python'.")
        return _start_job(params, timeout)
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
    output = _tail(port)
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


def _start_job(params, budget):
    number = f"job-{len(JOBS) + 1}"
    record = {"job": number, "state": "running", "started": time.monotonic(),
              "timeout": budget}
    JOBS[number] = record

    def work():
        try:
            record["result"] = json.loads(call_json("execute", params,
                                                    timeout=budget + 60.0, label=number))
            record["state"] = "done"
        except Exception as error:
            record["error"] = str(error)
            record["state"] = "failed"
        record["seconds"] = round(time.monotonic() - record["started"], 1)

    threading.Thread(target=work, name=number, daemon=True).start()
    # Return when the job holds the connection, so no later call can slip in
    # before it and the job never waits behind another call.
    deadline = time.monotonic() + 10.0
    while record["state"] == "running" and time.monotonic() < deadline:
        live = connection._connection
        if live is not None and live.running and live.running.get("label") == number:
            record["port"] = live.port
            break
        time.sleep(0.05)
    return json.dumps({"job": number, "state": record["state"],
                       "port": record.get("port"), "timeout": budget,
                       "next": f"Read it with execute mode='job' job='{number}'. Until it "
                               f"ends, other calls are refused; session "
                               f"action='interrupt' stops it."}, separators=(",", ":"))


def _job_report(job, wait=0.0):
    record = JOBS.get(job)
    if record is None:
        raise HoudiniError(f"No job '{job}' in this bridge. Jobs: "
                           f"{', '.join(JOBS) or 'none'}.")
    deadline = time.monotonic() + max(wait, 0.0)
    while record["state"] == "running" and time.monotonic() < deadline:
        time.sleep(0.2)
    report = {key: record[key] for key in ("job", "state", "timeout") if key in record}
    if record["state"] == "running":
        report["seconds"] = round(time.monotonic() - record["started"], 1)
        report["printed_so_far"] = _tail(record.get("port"))
        report["next"] = "Read it again later, or stop it with session action='interrupt'."
    else:
        report["seconds"] = record.get("seconds")
        report.update({key: record[key] for key in ("result", "error") if key in record})
    return json.dumps(report, separators=(",", ":"), default=str)


def _tail(port, most=4000):
    """The end of what the running script has printed. Houdini writes it to a
    file as it goes, on this machine."""
    if not port:
        return None
    try:
        with open(protocol.output_file(port), encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return None
    return text if len(text) <= most else f"...[{len(text) - most} characters]...\n" + text[-most:]
