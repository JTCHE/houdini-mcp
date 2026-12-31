"""The .hip file: save it, load one, read what is open, or step its undo history."""
import hou

from . import unknown_mode
from ..handlers import scene
from ..rules import playblasts, saved_networks

MODES = ("info", "save", "save_next_version", "load", "undo", "redo", "merge", "list_file")


def MUTATES(params):
    # An undo inside an undo group would undo the group itself.
    return params.get("mode") in ("save", "save_next_version", "load", "merge")


def run(mode="info", path=None, count=1, nodes=None, override_reason=None,
        discard_changes=False):
    if mode == "info":
        report = {**scene.get_scene_info(),
                  "unsaved_changes": hou.hipFile.hasUnsavedChanges()}
        changed = scene.changed_on_disk()
        if changed:
            report["changed_on_disk"] = changed
        return report
    if mode == "save":
        with saved_networks.because(override_reason):
            return _asked(scene.save_scene(path), override_reason)
    if mode == "save_next_version":
        with saved_networks.because(override_reason):
            return _asked(scene.save_next_version(path), override_reason)
    if mode == "load":
        if not path:
            raise ValueError("mode 'load' needs the path of a .hip file.")
        return scene.load_scene(path, discard_changes)
    if mode == "merge":
        if not path or not nodes:
            raise ValueError("mode 'merge' needs path, the .hip file, and nodes, the node "
                             "paths to bring. Read them with mode 'list_file'.")
        return scene.merge_file(path, nodes)
    if mode == "list_file":
        if not path:
            raise ValueError("mode 'list_file' needs path, the .hip file.")
        return scene.list_file(path, nodes)
    if mode in ("undo", "redo"):
        return _step(mode, count)
    raise unknown_mode(mode, MODES)


def _asked(result, reason):
    """The result of a save, with the caches that still have no playblast."""
    playblasts.close(reason)
    request = playblasts.after_save()
    return {**result, "playblast": request} if request else result


def _step(mode, count):
    labels = hou.undos.undoLabels if mode == "undo" else hou.undos.redoLabels
    perform = hou.undos.performUndo if mode == "undo" else hou.undos.performRedo
    done = []
    for _ in range(max(1, count)):
        if not labels():
            break
        done.append(labels()[0])
        perform()
    report = {"undone" if mode == "undo" else "redone": done,
              "next_undo": list(hou.undos.undoLabels()[:5]),
              "next_redo": list(hou.undos.redoLabels()[:5])}
    if len(done) < count:
        report["note"] = f"The history held only {len(done)} step(s) to {mode}."
    return report
