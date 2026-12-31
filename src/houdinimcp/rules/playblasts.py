"""A cache comes with a playblast, most of the time.

A soft rule: it never refuses. The result of the call that wrote the cache asks
for the movie, and so does each save, until a movie of the viewport shows the
cache or a written reason closes it. A headless session writes the cache and
another Houdini with a window draws it, so the movies go in a shared file.
"""
import json
import os
import time

import hou

from .. import protocol
from ..handlers import cache
from . import cache_version, overrides

# key of a cache version -> what was written in this session with no movie yet
_due = {}
_new = []


def _log_file():
    return os.path.join(protocol.data_dir(), "playblasts.jsonl")


def _key(node):
    """One version of a cache on disk, the same for every scene that reads it."""
    return os.path.normcase(os.path.normpath(cache._output_parm(node).evalAtFrame(1)))


def wrote(node, frame_range=(), background=False):
    """Keep the cache that `node` wrote just now."""
    frames = cache_version.frames_of(node, frame_range)
    first = cache._output_parm(node).evalAtFrame(frames[0])
    # Nothing moves in a cache of one frame.
    if len(frames) < 2 or not (background or os.path.isfile(first)):
        return
    key = _key(node)
    _due[key] = {"node": node.path(), "file": first, "frames": [frames[0], frames[-1]],
                 "time": time.time()}
    _new.append(key)


def drew(movie, frame_range):
    """Keep which cache versions the scene read while a movie was drawn."""
    read = []
    for node in hou.node("/").allSubChildren(recurse_in_locked_nodes=False):
        if cache_version.writes_cache(node):
            toggle = node.parm(cache.LOAD_FROM_DISK)
            if toggle is None or toggle.eval():
                read.append(_key(node))
    os.makedirs(protocol.data_dir(), exist_ok=True)
    with open(_log_file(), "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"time": time.time(), "movie": movie,
                                 "frames": list(frame_range), "caches": read}) + "\n")


def after_call():
    """What to say in the result of the call that wrote a cache, or None."""
    written = [key for key in _new if key in _due]
    _new.clear()
    return _request(written)


def after_save():
    """The same for every cache of this session that has no movie yet."""
    return _request(list(_due))


def close(reason):
    """The caches written in this session need no movie, for this reason."""
    if not (reason or "").strip():
        return
    _drop_drawn()
    if _due:
        overrides.write(scene=hou.hipFile.path(), reason=reason.strip(),
                        caches_without_playblast=[entry["file"] for entry in _due.values()])
    _due.clear()


def _drop_drawn():
    if not _due:
        return
    try:
        with open(_log_file(), encoding="utf-8") as handle:
            movies = [json.loads(line) for line in handle if line.strip()]
    except OSError:
        return
    for movie in movies:
        for key in movie["caches"]:
            entry = _due.get(key)
            if entry and movie["time"] >= entry["time"] and \
                    movie["frames"][0] <= entry["frames"][1] and \
                    movie["frames"][1] >= entry["frames"][0]:
                _due.pop(key)


def _request(keys):
    _drop_drawn()
    entries = [_due[key] for key in dict.fromkeys(keys) if key in _due]
    if not entries:
        return None
    cameras = [node.path() for node in hou.nodeType("Object/cam").instances()]
    camera = cameras[0] if len(cameras) == 1 else "<the shot camera>"
    first = min(entry["frames"][0] for entry in entries)
    last = max(entry["frames"][1] for entry in entries)
    place = "" if hou.isUIAvailable() else (
        "save the scene, open it with session action='start_gui' and minimized=true, then ")
    listed = "; ".join(f"{entry['node']} ({entry['file']})" for entry in entries)
    return (f"No playblast shows this cache version yet: {listed}. The user wants one with most "
            f"caches: {place}capture mode='flipbook', camera='{camera}', "
            f"frame_range=[{first:g}, {last:g}], output='<name>.mp4'. A collider or a small "
            f"helper needs none: give the reason as override_reason in cook or in "
            f"scene_file mode 'save'.")
