"""Scene management handlers."""
import os
import re
import time
import traceback

import hou

from ..rules import saved_networks


def get_asset_lib_status():
    """Checks if the user toggled asset library usage in hou.session."""
    use_assetlib = getattr(hou.session, "houdinimcp_use_assetlib", False)
    msg = ("Asset library usage is enabled."
           if use_assetlib
           else "Asset library usage is disabled.")
    return {"enabled": use_assetlib, "message": msg}


def get_scene_info():
    """Returns basic info about the current .hip file and a few top-level nodes."""
    try:
        hip_file = hou.hipFile.name()
        scene_info = {
            "name": os.path.basename(hip_file) if hip_file else "Untitled",
            "filepath": hip_file or "",
            "node_count": len(hou.node("/").allSubChildren()),
            "nodes": [],
            "fps": hou.fps(),
            "start_frame": hou.playbar.frameRange()[0],
            "end_frame": hou.playbar.frameRange()[1],
        }

        root = hou.node("/")
        contexts = ["obj", "shop", "out", "ch", "vex", "stage"]
        top_nodes = []

        for ctx_name in contexts:
            ctx_node = root.node(ctx_name)
            if ctx_node:
                children = ctx_node.children()
                for node in children:
                    if len(top_nodes) >= 10:
                        break
                    top_nodes.append({
                        "name": node.name(),
                        "path": node.path(),
                        "type": node.type().name(),
                        "category": ctx_name,
                    })
                if len(top_nodes) >= 10:
                    break

        scene_info["nodes"] = top_nodes
        return scene_info

    except Exception as e:
        traceback.print_exc()
        return {"error": str(e)}


# {file: modification time} at the last load or save of the open file that
# this session saw. A newer time on disk means another process wrote it.
_SEEN = {}


def _key(file_path):
    return os.path.normcase(os.path.abspath(file_path))


def _remember(event_type=None):
    """Keep the time on disk of the open file after a load or a save."""
    if event_type not in (None, hou.hipFileEventType.AfterLoad,
                          hou.hipFileEventType.AfterSave):
        return
    name = hou.hipFile.name()
    if os.path.isfile(name):
        _SEEN[_key(name)] = os.path.getmtime(name)
    # A load or a save starts a new count of the networks that calls change.
    saved_networks.clear()


def _watch():
    """Hear every load and save, also those of the user or of a script. Only
    one callback stays when this module loads again."""
    previous = getattr(hou.session, "houdinimcp_scene_watch", None)
    if previous is not None:
        try:
            hou.hipFile.removeEventCallback(previous)
        except hou.OperationFailed:
            pass
    hou.hipFile.addEventCallback(_remember)
    hou.session.houdinimcp_scene_watch = _remember


_watch()


def changed_on_disk():
    """A sentence when another process wrote the open file after the last load
    or save of this session, else None. The first look takes the file as it
    is then."""
    name = hou.hipFile.name()
    if not os.path.isfile(name):
        return None
    now = os.path.getmtime(name)
    seen = _SEEN.setdefault(_key(name), now)
    if now <= seen:
        return None
    return (f"{name} on disk is newer ({_time(now)}) than the last load or save of this "
            f"session ({_time(seen)}): another process wrote it. A save over it throws that "
            f"work away. Use mode 'save_next_version', or save to another path.")


def _time(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


def save_scene(file_path=None):
    """Save the current scene, optionally to a new path. A save over the open
    file that another process changed is refused."""
    if not file_path or _key(file_path) == _key(hou.hipFile.name()):
        changed = changed_on_disk()
        if changed:
            raise ValueError(f"Nothing was saved. {changed}")
    if file_path:
        hou.hipFile.save(file_path)
    else:
        hou.hipFile.save()
    _remember()
    return {"saved": True, "file": hou.hipFile.name()}


# A version is the last number in the file name: shot_v012.hip, shot.0012.hiplc.
_VERSIONED = re.compile(r"(.*?)(\d+)(\D*)(\.hip(?:lc|nc)?)", re.IGNORECASE)


def save_next_version(file_path=None):
    """Save as the version after the highest one on disk at this moment.

    Two sessions that count the next version each for itself write the same
    file, and the second save throws the first away. The highest version is
    read from the folder now, and the new file is made with an exclusive
    create, so a file that exists is never written over. `file_path` names
    the versioned file when the open file has no number.
    """
    base = os.path.abspath(file_path or hou.hipFile.name()).replace("\\", "/")
    folder, name = os.path.split(base)
    parts = _VERSIONED.fullmatch(name)
    if not parts:
        raise ValueError(f"{name} has no version number. Give path, a file name with a "
                         f"number, for example shot_v001.hip.")
    prefix, digits, suffix, extension = parts.groups()
    if not os.path.isdir(folder):
        raise ValueError(f"There is no folder {folder}.")
    same = re.compile(re.escape(prefix) + r"(\d+)" + re.escape(suffix) + r"\.hip(?:lc|nc)?",
                      re.IGNORECASE)
    versions = sorted(int(found.group(1)) for found in map(same.fullmatch, os.listdir(folder))
                      if found)
    current = int(digits)
    version = max(versions + [current]) + 1
    target = f"{folder}/{prefix}{version:0{len(digits)}d}{suffix}{extension}"
    try:
        os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        raise ValueError(f"Nothing was saved: {target} appeared while this save ran, so "
                         f"another process saves the same versions. Call again.") from None
    report = {"saved": True}
    changed = changed_on_disk()
    try:
        hou.hipFile.save(target)
    except Exception:
        if os.path.getsize(target) == 0:
            os.remove(target)  # the empty file that held the name
        raise
    _remember()
    report["file"] = hou.hipFile.name()
    newer = [version for version in versions if version > current]
    if newer:
        report["newer_versions"] = (
            f"The folder held versions {newer[0]} to {newer[-1]}, newer than version "
            f"{current} that this name came from: another session saved them, and this "
            f"file does not hold their changes.")
    if changed:
        report["changed_on_disk"] = changed
    return report


def load_scene(file_path, discard_changes=False):
    """Load a .hip file. In a window, work that is not saved is never dropped
    without `discard_changes`. hython always reports unsaved changes."""
    if not os.path.isfile(file_path):
        raise ValueError(f"There is no file at {file_path}.")
    if hou.isUIAvailable() and hou.hipFile.hasUnsavedChanges() and not discard_changes:
        raise ValueError(f"Nothing was loaded: {hou.hipFile.name()} is open with changes that "
                         f"are not saved. Save them first (mode 'save_next_version'), or give "
                         f"discard_changes=true when they are yours and not needed.")
    # The save prompt of Houdini cancels the load, and the call returns as if it loaded.
    warnings = None
    try:
        hou.hipFile.load(file_path, suppress_save_prompt=True)
    except hou.LoadWarning as warning:
        # The scene is open. Houdini raises this for a missing asset, for example.
        warnings = warning.instanceMessage()
    _remember()
    if _key(hou.hipFile.path()) != _key(file_path):
        raise RuntimeError(f"Houdini did not load {file_path}: {hou.hipFile.path()} is open.")
    return {"loaded": True, "file": hou.hipFile.name(),
            **({"load_warnings": warnings} if warnings else {})}


def set_frame(frame):
    """Set the current frame in Houdini's playbar."""
    hou.setFrame(frame)
    # Read back: a frame that did not change must not pass for one that did.
    return {"frame": hou.frame()}


# The depth of the node pattern of a merge. hou.hipFile.merge brings a node
# without its children unless the pattern names them too.
MERGE_DEPTH = 12

LIST_SCRIPT = r'''
import json, sys, hou
hou.hipFile.load(sys.argv[1], suppress_save_prompt=True, ignore_load_warnings=True)
roots = sys.argv[2:] or [child.path() for child in hou.node("/").children()]
found = []
for root in roots:
    node = hou.node(root)
    for one in ([node] + list(node.children())) if node else []:
        found.append({"path": one.path(), "type": one.type().name(),
                      "children": len(one.children()),
                      "inputs": [i.path() if i else None for i in one.inputs()]})
print("MCPLIST" + json.dumps(found))
'''


def list_file(file_path, nodes=None):
    """The nodes of another .hip file, read by a separate hython, so the
    session that answers loads nothing. `nodes` are the networks to list;
    without them, the top networks."""
    import json
    import subprocess
    import sys
    if not os.path.isfile(file_path):
        raise ValueError(f"There is no file at {file_path}.")
    hython = os.path.join(hou.getenv("HFS"), "bin",
                          "hython.exe" if sys.platform == "win32" else "hython")
    done = subprocess.run([hython, "-c", LIST_SCRIPT, file_path, *(nodes or ())],
                          capture_output=True, text=True, timeout=600)
    marker = next((line for line in done.stdout.splitlines() if line.startswith("MCPLIST")), None)
    if marker is None:
        raise ValueError(f"hython could not read {file_path}: {done.stderr[-800:]}")
    return {"file": file_path, "nodes": json.loads(marker[len("MCPLIST"):])}


def merge_file(file_path, nodes):
    """Merge `nodes` of another .hip file into this session, each with all its
    children and the wires inside, and report what it made."""
    if not os.path.isfile(file_path):
        raise ValueError(f"There is no file at {file_path}.")
    pattern = " ".join(f"{path.rstrip('/')}{'/*' * depth}"
                       for path in nodes for depth in range(MERGE_DEPTH))
    conflicts = [node.path() for node in hou.hipFile.collisionNodesIfMerged(file_path, pattern)]
    before = {node.path() for node in hou.node("/").allSubChildren()}
    hou.hipFile.merge(file_path, node_pattern=pattern, ignore_load_warnings=True)
    made = sorted(node.path() for node in hou.node("/").allSubChildren()
                  if node.path() not in before)
    top = [path for path in made if not any(path.startswith(other + "/") for other in made)]
    report = {"file": file_path, "made": top, "node_count": len(made)}
    if conflicts:
        report["renamed"] = (f"These names were in use, so Houdini renamed the merged "
                             f"nodes: {', '.join(conflicts)}. Use the paths in `made`.")
    if not made:
        report["note"] = ("Nothing was merged: no node of the file matches these paths. "
                          "Read the paths with mode 'list_file'.")
    return report
