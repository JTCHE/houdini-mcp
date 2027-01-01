"""Lists of nodes, of node types, and of the nodes with errors."""

import hou

from . import find, match


def list_children(path, recursive=False):
    """List all children of a node."""
    node = find.node(path)
    if recursive:
        children = node.allSubChildren()
    else:
        children = node.children()
    nodes = []
    for child in children:
        nodes.append({
            "name": child.name(),
            "path": child.path(),
            "type": child.type().name(),
        })
    return {"path": path, "count": len(nodes), "children": nodes}


def find_nodes(pattern, node_type=None, root_path="/"):
    """The nodes under a root whose name matches `pattern`, with the pattern
    rules of every other list (see match.matches). Nodes inside a locked asset
    are its machinery, so they are left out."""
    root = find.node(root_path)
    nodes = [{"name": node.name(), "path": node.path(), "type": node.type().name()}
             for node in root.allSubChildren(recurse_in_locked_nodes=False)
             if match.matches(pattern, node.name())
             and (not node_type or match.matches(node_type, node.type().name()))]
    report = {"pattern": pattern, "count": len(nodes), "nodes": nodes[:TYPE_LIMIT]}
    if len(nodes) > TYPE_LIMIT:
        report["cut"] = (f"Only the first {TYPE_LIMIT} of {len(nodes)} nodes. Give a deeper "
                         f"path or a narrower pattern.")
    return report

TYPE_LIMIT = 300


def list_node_types(category=None, pattern=None):
    """The node types of one category whose name or label match `pattern`.

    A category such as Sop holds thousands of types, and a client refuses an
    answer that holds all of them. Past TYPE_LIMIT the list is cut, and the
    answer says by how much.
    """
    categories = hou.nodeTypeCategories()
    if category and category not in categories:
        same = [name for name in categories if name.lower() == category.lower()]
        if not same:
            raise ValueError(f"No category '{category}'. Categories: "
                             f"{', '.join(sorted(categories))}.")
        category = same[0]
    result = []
    for cat_name, cat in categories.items():
        if category and cat_name != category:
            continue
        for name, nt in cat.nodeTypes().items():
            if match.matches(pattern, name, nt.description()):
                result.append({"name": name, "category": cat_name,
                               "label": nt.description()})
    report = {"count": len(result), "types": result[:TYPE_LIMIT]}
    if len(result) > TYPE_LIMIT:
        report["cut"] = (f"Only the first {TYPE_LIMIT} of {len(result)} types. Give "
                         f"category and pattern, for example pattern='*retarget*|*ik*'.")
    return report


def find_error_nodes(root_path="/obj", limit=20, message_chars=600):
    """The nodes under a root that hold an error or a warning.

    Errors come first: a scene with a hundred warnings would otherwise push the
    one error that matters out of the answer. Long messages are cut, and the
    report says how many nodes it did not return.
    """
    root = find.node(root_path)
    bad, warned = [], []
    for node in root.allSubChildren():
        try:
            errors, warnings = node.errors(), node.warnings()
        except hou.OperationFailed:
            continue
        if errors:
            bad.append({"path": node.path(), "type": node.type().name(),
                        "errors": [shortened(text, message_chars) for text in errors]})
        elif warnings:
            warned.append({"path": node.path(), "type": node.type().name(),
                           "warnings": [shortened(text, message_chars) for text in warnings]})
    found = bad + warned
    report = {"root": root_path, "error_count": len(bad),
              "warning_count": len(warned), "nodes": found[:limit]}
    if len(found) > limit:
        report["not_returned"] = (f"{len(found) - limit} more nodes hold an error or a "
                                  f"warning. Raise limit, or give a root_path deeper "
                                  f"in the scene.")
    return report


def shortened(text, most):
    """A message cut to a length a reader can take in."""
    text = text or ""
    return text if len(text) <= most else text[:most] + f" ... [{len(text)} chars]"
