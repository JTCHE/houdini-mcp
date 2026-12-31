"""Which calls can change a scene or hold the window. The bridge sends one of
these to a window of the user only after the caller attached to it by name."""

READ_TOOLS = ("capture", "console", "docs", "geometry_inspect", "node_inspect",
              "scene_overview", "session", "stage_inspect")
READ_MODES = {
    "execute": ("env", "job", "vex_check"),
    "hda": ("list", "get", "sections", "section_get"),
    "pdg": ("status", "workitems"),
    "playbar": ("get",),
    "render": ("progress", "settings", "stats", "compare"),
    "scene_file": ("info", "list_file"),
}


def writes(command: str, params: dict) -> bool:
    return command not in READ_TOOLS and \
        params.get("mode") not in READ_MODES.get(command, ())
