"""Lists: what is in the scene, and what the scene can use."""
from . import unknown_mode
from ..handlers import (cache, cameras, changes, context, listing, materials, rendering, scene,
                        takes, viewport)

MUTATES = False


def run(mode="scene", path=None, pattern=None, node_type=None, category=None,
        recursive=False, compact=False):
    if mode == "scene":
        return {"scene": scene.get_scene_info(), "summary": context.get_scene_summary()}
    if mode == "network":
        return context.get_network_overview(path or "/obj", pattern, node_type, compact)
    if mode == "children":
        return listing.list_children(path or "/obj", recursive)
    if mode == "search":
        if not pattern:
            raise ValueError("mode 'search' needs a pattern, for example 'geo*'.")
        return listing.find_nodes(pattern, node_type, path or "/")
    if mode == "node_types":
        return listing.list_node_types(category, pattern)
    if mode == "errors":
        return listing.find_error_nodes(path or "/obj")
    if mode == "materials":
        return {"materials": materials.list_materials(path or "/mat"),
                "types": materials.list_material_types()}
    if mode == "takes":
        return {"takes": takes.list_takes(), "current": takes.get_current_take()}
    if mode == "caches":
        return cache.list_caches(path or "/obj")
    if mode == "render_nodes":
        return rendering.list_render_nodes()
    if mode == "cameras":
        return cameras.list_cameras()
    if mode == "changes":
        if not path:
            raise ValueError("mode 'changes' needs path, the network to watch.")
        return changes.changes(path)
    if mode == "viewports":
        return {"panes": viewport.list_panes(), "viewport": viewport.get_viewport_info()}
    raise unknown_mode(mode)
