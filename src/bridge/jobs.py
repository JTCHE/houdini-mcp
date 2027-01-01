"""Background jobs: one call to Houdini that runs while the client works on.

Houdini answers one call at a time. A job that starts while another call runs
waits for its turn, so a caller can line up the next work and need not wait for
the end of the work before it.
"""
import json
import threading
import time

from houdinimcp import protocol

from . import connection
from .connection import HoudiniError, call_json

# The jobs of this bridge, by id, in the order of their start.
JOBS = {}
# A render or a batch in a job has no limit of its own.
LONG = 7 * 24 * 3600.0


def start(command, params, timeout=LONG):
    """Start the call, or put it behind the work that runs. Returns at once
    with the job id, as JSON."""
    live = connection.connection()
    before = next((one for one in reversed(JOBS.values())
                   if one["state"] in ("queued", "running")), None)
    waits = before is not None or live.running is not None
    number = f"job-{len(JOBS) + 1}"
    record = {"job": number, "command": command, "port": live.port,
              "state": "queued" if waits else "running", "started": time.monotonic()}
    record["thread"] = threading.Thread(target=_work, name=number, daemon=True,
                                        args=(record, before, params, timeout))
    JOBS[number] = record
    record["thread"].start()
    # Return when the job holds the connection, so no later call can slip in
    # before it.
    deadline = time.monotonic() + 10.0
    while not waits and record["state"] == "running" and time.monotonic() < deadline:
        if live.running and live.running.get("label") == number:
            break
        time.sleep(0.05)
    told = (f"It starts when {before['job'] if before else 'the call that runs now'} ends"
            f"{', and does not run if that job fails' if before else ''}. " if waits else "")
    return json.dumps({"job": number, "state": record["state"], "port": live.port,
                       "next": f"{told}Read it with execute mode='job' job='{number}'. Until "
                               f"it ends, a call with background=true waits behind it, and "
                               f"other calls are refused; session action='interrupt' stops "
                               f"the call that runs."}, separators=(",", ":"))


def _work(record, before, params, timeout):
    try:
        if before is not None:
            before["thread"].join()
            if before["state"] == "failed":
                raise HoudiniError(f"It did not run, because {before['job']} before it "
                                   f"failed. Read that job, then send this one again.")
        port = connection.connection().port
        if port != record["port"]:
            raise HoudiniError(f"It did not run: it was for the Houdini on port "
                               f"{record['port']}, and this bridge is now attached to port "
                               f"{port}.")
        result = json.loads(call_json(record["command"], params, timeout=timeout,
                                      label=record["job"], on_turn=lambda: _begin(record)))
        record["result"] = result
        record["state"] = "failed" if result.get("error") else "done"
    except Exception as error:
        record["error"] = str(error)
        record["state"] = "failed"
    record["seconds"] = round(time.monotonic() - record["started"], 1)


def _begin(record):
    record["state"] = "running"
    record["started"] = time.monotonic()


def report(job, wait=0.0):
    record = JOBS.get(job)
    if record is None:
        raise HoudiniError(f"No job '{job}' in this bridge. Jobs: "
                           f"{', '.join(JOBS) or 'none'}.")
    record["thread"].join(max(wait, 0.0))
    found = {"job": job, "state": record["state"]}
    if record["state"] in ("queued", "running"):
        found["seconds"] = round(time.monotonic() - record["started"], 1)
        if record["state"] == "running" and record["command"] == "execute":
            found["printed_so_far"] = tail(record["port"])
        found["next"] = "Read it again later, or stop it with session action='interrupt'."
        if record["state"] == "queued":
            found["next"] = "It waits for the work before it. Read it again later."
    else:
        found["seconds"] = record.get("seconds")
        found.update({key: record[key] for key in ("result", "error") if key in record})
    return json.dumps(found, separators=(",", ":"), default=str)


def tail(port, most=4000):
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
