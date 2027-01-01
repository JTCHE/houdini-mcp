"""Find what a call names, or say what is there instead."""
import difflib

import hou


def node(path):
    """The node at `path`."""
    found = hou.node(path) if path else None
    if found is None:
        raise ValueError(f"Node not found: {path}.{_near(path)}")
    return found


def item(path):
    """The node, network dot, sticky note or network box at `path`."""
    return (hou.item(path) if path else None) or node(path)


def _near(path):
    """The deepest part of `path` that exists, and its children with a close name."""
    parts = str(path or "").strip("/").split("/")
    for count in range(len(parts) - 1, -1, -1):
        above = hou.node("/" + "/".join(parts[:count]))
        if above is not None:
            names = [child.name() for child in above.children()]
            close = difflib.get_close_matches(parts[count], names, n=5, cutoff=0.5)
            return f" {above.path()} exists" + (
                f" and holds {', '.join(close)}." if close else ", with no child of a close name.")
    return ""


def parm(node_path, name):
    """The parameter `name` of the node at `node_path`."""
    owner = node(node_path)
    found = owner.parm(name)
    if found is None:
        raise ValueError(no_parm(owner, name))
    return found


def no_parm(owner, name):
    """The 'no such parameter' message, with the names that are close to it."""
    close = difflib.get_close_matches(name, [parm.name() for parm in owner.parms()],
                                      n=5, cutoff=0.5)
    hint = f" Close names on this node: {', '.join(close)}." if close else ""
    return f"Parameter not found: {name} on {owner.path()}.{hint}"
