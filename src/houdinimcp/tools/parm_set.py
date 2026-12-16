"""Write parameters: values, expressions, keyframes, links, locks, spares.

A write can be accepted and have no effect, so each result says what the
parameter holds after the write.
"""
from . import run_items, unknown_mode
from ..handlers import animation, cache, chops, parameters, rendering, snapshots, spares

MUTATES = True

MODES = ("value", "press", "expression", "keyframe", "keyframes", "delete_keyframe",
         "revert", "lock", "link", "spare", "render_settings", "chop_export", "snapshot",
         "restore", "diff")


def run(items=None, mode="value", **defaults):
    """Run one mode over one item or a list of items."""
    return run_items(mode, items, defaults, _one)


def _one(mode, item):
    if mode == "value":
        follow = item.get("follow_reference", False)
        live = item.get("allow_live_cache", False)
        if "parameters" in item:
            return parameters.set_parameters(item["path"], item["parameters"], follow, live)
        return parameters.set_parameter(item["path"], item["parm"], item["value"], follow, live)
    if mode == "press":
        return parameters.press_button(item["path"], item["parm"])
    if mode in ("expression", "keyframe", "keyframes"):
        return _with_notes(item, _written(mode, item))
    if mode == "delete_keyframe":
        return animation.delete_keyframe(item["path"], item["parm"], item["frame"])
    if mode == "revert":
        return parameters.revert_parameter(item["path"], item["parm"])
    if mode == "lock":
        return parameters.lock_parameter(item["path"], item["parm"], item.get("locked", True))
    if mode == "link":
        return parameters.link_parameters(item["src_path"], item["src_parm"],
                                          item["path"], item["parm"])
    if mode == "spare":
        specs = item.get("parameters") or [{
            key: given for key, given in (
                ("name", item["name"]), ("label", item.get("label")),
                ("type", item.get("parm_type")), ("default", item.get("default")),
                ("expression", item.get("expression"))) if given is not None}]
        return spares.add_spare_parameters(item["path"], specs)
    if mode == "render_settings":
        return rendering.set_render_settings(item["path"], item["settings"])
    if mode == "chop_export":
        return chops.export_chop_to_parm(item["chop_path"], item["channel_name"],
                                         item["path"], item["parm"])
    if mode == "snapshot":
        return snapshots.snapshot(item["name"], item.get("paths") or [item["path"]])
    if mode == "restore":
        return snapshots.restore(item["name"], _paths(item))
    if mode == "diff":
        return snapshots.diff(item["name"], _paths(item))
    raise unknown_mode(mode, MODES)


def _written(mode, item):
    """Write an expression or keys. A key of 0 on Load from Disk of a File Cache is
    refused like a value write."""
    if mode == "expression":
        from ..handlers import nodes
        return nodes.set_expression(item["path"], item["parm"], item["expression"],
                                    item.get("language", "hscript"))
    keys = [item] if mode == "keyframe" else item["keyframes"]
    parm = parameters.get_parm(item["path"], item["parm"])
    if not item.get("allow_live_cache") and any(
            cache.unticks_load_from_disk(parm, key["value"]) for key in keys):
        raise ValueError(parameters.refused_live_cache())
    if mode == "keyframe":
        return animation.set_keyframe(item["path"], item["parm"], item["frame"], item["value"])
    return animation.set_keyframes(item["path"], item["parm"], item["keyframes"])


def _with_notes(item, report):
    """An expression or a key reports what disables or hides the parameter too."""
    warnings = parameters.write_notes(item["path"], item["parm"])
    return {**report, "warnings": warnings} if warnings else report


def _paths(item):
    """The nodes a restore or a diff is limited to, or None for the whole record."""
    return item.get("paths") or ([item["path"]] if item.get("path") else None)
