"""Make, move, name, delete and flag nodes.

Every mode takes one item or a list of items. Houdini adds a numeric suffix
when a name is already used, so each result carries the path that Houdini gave.
"""
from . import run_items, unknown_mode
from ..handlers import (annotations, materials, nodes, placement, split, takes, vex, viewport,
                        wiring)

MUTATES = True


def run(items=None, mode="create", **defaults):
    """Run one mode over one item or a list of items.

    An item is a dictionary of the arguments for the mode. Arguments given
    outside `items` are defaults for every item.
    """
    return run_items(mode, items, defaults, _one)


def _one(mode, item):
    if mode == "create":
        return nodes.create_node(item["node_type"], item["parent_path"], item.get("name"),
                                 item.get("position"), item.get("parameters"),
                                 item.get("input_path"))
    if mode == "delete":
        return nodes.delete_nodes(item.get("paths") or [item["path"]], item.get("force", False))
    if mode == "copy":
        return nodes.copy_nodes(item.get("paths") or [item["path"]],
                                item.get("destination_path"), item.get("suffix"),
                                item.get("names"))
    if mode == "move":
        if "destination_path" in item:
            return nodes.move_node(item["path"], item["destination_path"])
        return nodes.move_on_canvas(item["path"], item["position"])
    if mode == "rename":
        return nodes.rename_node(item["path"], item["new_name"])
    if mode == "flags":
        return nodes.set_node_flags(item["path"], item.get("display"), item.get("render"),
                                    item.get("bypass"))
    if mode == "color":
        return nodes.set_node_color(item["path"], item["color"])
    if mode == "layout":
        return placement.layout_children(item.get("path", "/obj"), item.get("paths"))
    if mode == "insert":
        return wiring.insert_node(item["input_path"], item.get("node_type"), item.get("path"),
                                 item.get("reader"), item.get("name"), item.get("parameters"))
    if mode == "split":
        return split.split(item["path"], item["stages"])
    if mode == "place_chain":
        return wiring.place_chain(item["paths"], item["reader"], item.get("input_index", 0))
    if mode == "wrangle":
        if item.get("path"):
            return vex.write_snippet(item["path"], code=item.get("code"),
                                     code_file=item.get("code_file"),
                                     replace=item.get("replace"),
                                     parm=item.get("parm", "snippet"))
        return vex.create_wrangle(item["parent_path"], item.get("wrangle_type", "attribwrangle"),
                                  item.get("name"), item.get("code", ""),
                                  item.get("code_file"), item.get("input_path"))
    if mode == "material_builder":
        return materials.material_builder(item.get("parent_path"),
                                          item.get("material_type") or "karma",
                                          item.get("name"), item.get("path"))
    if mode == "assign_material":
        return materials.assign_material(item["path"], item["material_path"])
    if mode == "take":
        if item.get("name"):
            return takes.create_take(item["name"], item.get("parent_name"))
        return takes.set_current_take(item["take_name"])
    if mode == "current_network":
        return viewport.set_current_network(item["path"])
    if mode == "note":
        return annotations.create_note(item["parent_path"], item["text"], item.get("name"),
                                 item.get("position"), item.get("color"))
    if mode == "box":
        paths = item["paths"]
        parent = item.get("parent_path") or paths[0].rsplit("/", 1)[0]
        return annotations.create_box(parent, paths, item.get("text"), item.get("name"),
                                item.get("color"))
    raise unknown_mode(mode)
